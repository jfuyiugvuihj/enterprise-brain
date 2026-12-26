from fastapi import HTTPException
from app.agents.contracts import Principal
from app.common import auth
from app.common.permissions import ACTION_APPROVE
from app.integrations import access, flows, published_agents, ticket_runs
from app.integrations.sources.files import configured
from .validate import validate,fail


def reviewer(graph,dept,username=None):
    selected=username or graph.reviewer
    user=auth.get_user(selected) if selected else None
    actor=Principal.from_user(user) if user else None
    if (not actor or actor.status!="active" or ACTION_APPROVE not in actor.permissions
        or dept not in (actor.department,*actor.department_ids) or not auth.principal_is_current(actor)):
        fail(next((n for n in graph.nodes if n.type in ("human.review","http.review")),None),"请选择同部门、有审批权限的复核人。","reviewer")
    return actor


def reviewer_for(graph, dept, amount):
    """Select on the converted CNY value. Overflow belongs to the named fallback."""
    from decimal import Decimal, InvalidOperation
    try:
        value = Decimal(str(amount))
        if not value.is_finite() or value <= 0:
            raise ValueError
    except (InvalidOperation, ValueError):
        fail(next((n for n in graph.nodes if n.type in ("human.review","http.review")),None),
             "金额无法匹配复核规则，请核对金额字段和单位。", "review_policy")
    selected = next((r.reviewer for r in graph.review_policy
                     if value <= Decimal(str(r.up_to))), graph.reviewer)
    return reviewer(graph, dept, selected)


def resolve(graph, *, running=False):
    if graph.plan_id:
        from .canvas_http import attach
        return attach(graph,running=running)
    nodes=validate(graph)
    root=next(n for n in graph.nodes if n.type in ("ticket.received","ledger.read","expense.received","directory.scan"))
    kind=root.type.split(".")[0]
    key=root.binding_id
    if graph.trigger not in ("manual",{"expense":"event","ticket":"incoming","directory":"schedule"}.get(kind)):
        fail(root,"当前流程需要手动选单或启动。","trigger")
    if kind=="directory":
        source=configured().get(key)
        with access.db() as conn:
            row=conn.execute("SELECT * FROM integration_directories WHERE enabled AND source_id=%s",(key,)).fetchone()
        if not source or not row or row['scope']!=source.scope or not source.revision or source.app_id!=graph.app_id:
            fail(root,"请先启用目录并核对授权。")
        return dict(kind=kind,source=key,department=source.department,revision=source.revision,
                    grant=row["revision"],name=source.name),None
    draft=flows.Draft(kind=kind,source=key,title=graph.name,app_id=graph.app_id,metric=graph.metric,
                      publication=nodes["knowledge.ask"].publication if kind=="ticket" else "")
    cfg,app,package=flows.resolve(draft)
    deps=dict(cfg,package_revision=package["installed"]["revision"],actions=sorted(app.allowed_actions),
              departments=sorted(app.allowed_departments),clearance=app.max_clearance)
    if kind in ("ticket","ledger"):
        spec=flows.sources(kind)[key]
        if not spec.revision:
            fail(root,"请先选择通过试连的连接。")
        deps["revision"]=spec.revision
    if kind=="ticket":
        if "http.action" in nodes:
            from app.integrations.connectors.http_action import binding
            node=nodes["http.action"]
            root=nodes["ticket.received"]
            write=nodes["ticket.internal_note"]
            deps["notify"]=binding(node.binding_id,cfg["department"],node.action,node.fields,root.id,write.id)
        if str(spec.group_id)!=root.group:
            fail(root,"请重新选择授权工单组。","group")
        pub=access.publication(draft.publication)
        access.authorized_documents(access.effective_reader(app,pub,None),pub)
    if kind=="expense":
        if flows.mapping_for(graph.app_id,key)["mapping"]["unit"]!=nodes["expense.convert"].unit:
            fail(nodes["expense.convert"],"金额单位与已授权映射不同。","unit")
    if "human.review" in nodes:
        if kind=="expense":
            deps["reviewer_name"]=graph.reviewer
            if graph.review_policy:
                deps["review_policy"]=[dict(r.model_dump(), user_id=str(
                    reviewer(graph,cfg["department"],r.reviewer).user_id)) for r in graph.review_policy]
        deps["reviewer_id"]=str(reviewer(graph,cfg["department"]).user_id)
    return deps,draft


def guard(graph,deps,check=lambda:None,*,running=False):
    check()
    current,draft=resolve(graph,running=running)
    if deps!=current:
        raise HTTPException(409,"连接、资料或复核授权已变化，请重新试跑。")
    return flows.resolve(draft) if draft else None


def evaluate(graph,actor,data,deps,check=lambda:None,*,number=None,external=None,running=False):
    def verify():
        return guard(graph,deps,check,running=running)
    kind=deps["kind"]
    sequence=None
    if graph.plan_id and (external is not None or kind!="http"):
        from .canvas_http import Queries
        if kind=="ticket" and number is None:
            from app.integrations.connectors.zammad import _request
            number=str(_request(flows.sources("ticket")[deps["source"]],"tickets/"+str(data.ticket_id))["number"])
        sequence=Queries(graph,number or data.number,check,running=running)
    after=sequence.after if sequence else None
    if kind=="http":
        if after:
            after("http.start")
        result={}
    elif kind=="ticket":
        result=ticket_runs.suggestion(data.ticket_id,verify,after=after)
        if after:
            after("knowledge.ask")
    elif kind=="ledger":
        result=published_agents.analyze(actor,data.start,data.end,verify,after=after)
    elif kind=="expense":
        if after:
            after("expense.received")
        result=flows.expense_trial(resolve(graph,running=running)[1],data.sample,after=after)
        if graph.review_policy and expense_needs_review(result):
            result["reviewer_name"]=reviewer_for(graph,deps["department"],result["amount"]).username
        if after:
            after("expense.check")
    else:
        from app.integrations.sources.files import directory, candidates
        from app.integrations.sources.nextcloud import Client
        src=configured()[deps["source"]]
        try:
            if src.nextcloud:
                with Client(src) as client:
                    count=len(client.listing())-1
            else:
                with directory(src) as fd:
                    count=len(list(candidates(fd)))
        except (OSError,ValueError):
            raise HTTPException(409,"目录不可用，请检查授权。") from None
        result={"count":count,"source":src.name}
    if sequence:
        sample=sequence.finish()
        from .canvas_http import routed
        if routed(graph):
            from .routes import choose
            sample=choose(graph,deps,sample,data.number,verify,running=running)
        if external is not None:
            external.update(sample)
    verify()
    return result


def expense_needs_review(result):
    from decimal import Decimal
    return bool(result.get("manual_review") or result.get("standard") is None
                or Decimal(str(result.get("excess_amount") or "0")) > 0)


def trial_path(graph, kind, result):
    """Report the validated route up to the first decision a human must make."""
    root = next(n for n in graph.nodes if n.type in {
        "ticket.received", "ledger.read", "expense.received", "directory.scan", "http.start"
    })
    nodes = {n.id: n for n in graph.nodes}
    links = {(src, port): dst for src, port, dst in graph.edges}
    trace, seen, reason = [], set(), ""
    step = root
    while step and step.id not in seen:
        seen.add(step.id)
        port, status = "next", "已核对"
        if step.type == "condition":
            if kind == "expense":
                review = expense_needs_review(result)
                reason = ("缺少有效的费用标准，转人工复核。" if result.get("standard") is None else
                          "本笔费用需要人工复核。" if review else "费用未超额，无需复核，不发送。")
            else:
                review = bool(result.get("reference"))
                reason = "已查到制度依据，待复核内部建议。" if review else "未查到制度依据，不写入。"
            port = "yes" if review else "no"
        elif step.type == "http.check":
            send = bool(result["external"].get("writes")) and not result["external"].get("alternate")
            port = "yes" if send else "no"
            reason = "满足发送条件，等待复核。" if send else "不满足发送条件，已跳过复核和写入。"
        elif step.type == "http.alternate":
            reason = "主业务未满足条件，改走“"+result["external"]["alternate"]+"”。"
            if result["external"].get("writes"):
                status,port="待复核",""
                reason+="另一条业务也需要独立复核。"
        elif step.type == "http.merge":
            reason+="只保留本次实际执行的结果。"
        elif step.type in ("http.review", "human.review"):
            status, port = "待复核", ""
            reason = reason or "正式运行时需另一位有权限的人员复核。"
        elif step.type == "directory.verify":
            status, port, reason = "未同步", "", "预演只检查文件清单，不同步资料。"
        elif step.type in ("manual.stop", "http.end"):
            status, port = "已结束", ""
        elif step.type in ("http.write", "ticket.internal_note", "http.action"):
            break
        if (step.id, port) not in links:
            port = ""
        trace.append(dict(id=step.id, status=status, port=port))
        step = nodes.get(links.get((step.id, port))) if port else None
    return {"steps": trace, "reason": reason}
