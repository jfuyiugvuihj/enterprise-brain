"""Bounded choice between two separately authorized manual plans.

Only the original number enters the alternate path. The joined result may
project a typed subset of the selected, authorized read data.
"""
from datetime import date
from decimal import Decimal
import json

from fastapi import HTTPException

from app.integrations import access, knowledge
from . import http_pipeline as pipe
from .validate import fail


def primary(graph):
    if graph.schema_version != 2 or not any(n.type == "http.start" for n in graph.nodes):
        fail(None, "请从独立查单流程升级后再安排分支。")
    if bool(graph.alternate_id) != bool(graph.alternate_revision) or graph.plan_id == graph.alternate_id:
        fail(None, "请选择另一项已发布业务及版本。")
    if bool(graph.purchase_policy) != bool(graph.policy_until):
        fail(None, "请同时选择采购制度助手和有效截止日。")
    if not graph.purchase_policy and graph.review_policy:
        fail(None, "按采购金额分派前，请指定制度助手。")
    if graph.reviewer and not any(n.type == "http.review" for n in graph.nodes):
        fail(None, "没有写入和复核步骤，无需指定复核人。", "reviewer")
    nodes = list(graph.nodes)
    edges = list(graph.edges)
    if graph.alternate_id:
        def single(kind):
            found = [n for n in nodes if n.type == kind]
            if len(found) != 1:
                fail(None, "请保留一个判断、另一路业务、汇合和结束步骤。")
            return found[0]

        check, other, join, end = map(single, ("http.check","http.alternate","http.merge","http.end"))
        if len({n.id for n in nodes}) != len(nodes):
            fail(check,"步骤编号重复。")
        for node in (other, join):
            if set(node.model_dump(exclude_defaults=True)) - {"id","type"}:
                fail(node, "分支只允许使用原业务单号。")
        incoming = [e for e in edges if e[2] == join.id and e[0] != other.id]
        if len(incoming) != 1 or incoming[0][1] != "next" or not any(
                n.id == incoming[0][0] and n.type == "http.write" for n in nodes):
            fail(join,"只能在核实写入后与另一条业务汇合。")
        expected = [(check.id,"no",other.id),(other.id,"next",join.id),(join.id,"next",end.id),incoming[0]]
        touched = [e for e in edges if {other.id,join.id} & {e[0],e[2]}]
        if sorted(touched) != sorted(expected):
            fail(join,"请恢复分支。未通过复核时必须直接结束。")
        nodes = [n for n in nodes if n.id not in (other.id, join.id)]
        edges = [e for e in edges if e not in touched] + [(check.id,"no",end.id),(incoming[0][0],"next",end.id)]
    return graph.model_copy(update=dict(nodes=nodes,edges=edges,calculations=[],merge_fields=[],alternate_id="",alternate_revision=0,
        purchase_policy="",policy_until=None,review_policy=[],reviewer=""))


def policy_reader(graph,department):
    if not graph.policy_until or graph.policy_until < date.today():
        raise HTTPException(409,"采购制度已过期，请人工核对有效版本。未发送。")
    try:
        pub = access.publication(graph.purchase_policy)
        if pub["department"] != department:
            raise HTTPException(403, "采购制度助手与业务部门不一致。")
        reader = access.effective_reader(access.application(pub["app_id"]),pub,None)
        access.authorized_documents(reader,pub)
    except HTTPException as exc:
        if exc.status_code not in (403, 404, 409, 503):
            raise
        raise HTTPException(exc.status_code, "无法核实本部门的采购制度或授权，请人工核对有效版本。未发送。") from exc
    return pub,reader


def merge_schema(fields, left, right):
    def outputs(definition):
        return {step["id"] + "." + r["as"]: (r.get("type", "string"), r.get("unit", ""),
                                             r.get("level", 1), r.get("currency", ""))
                for step in definition["steps"] if not step["write"] for r in step["outputs"]}
    a, b = outputs(left), outputs(right)
    names = set()
    for field in fields:
        if not field.name.strip() or field.name.strip() in names:
            fail(None, "请给汇合结果填写不同的名称。")
        names.add(field.name.strip())
        if field.primary not in a or field.alternate not in b or a[field.primary] != b[field.alternate]:
            fail(None, "请为两条路径选择类型、单位、币种和可见级别相同的查询结果。")
        if a[field.primary][2] != 1:
            fail(None, "受限字段不能用作公共汇合结果。")


def calculation_schema(graph, cfg):
    if not graph.calculations:
        return
    fields = {step["id"]+"."+r["as"]: (r.get("type"), r.get("unit",""), r.get("currency",""))
              for step in cfg["steps"] if not step["write"] for r in step["outputs"]
              if r.get("level",1)==1 and r.get("type") in ("money","number","integer")}
    if graph.alternate_id:
        fields = {m.name: fields[m.primary] for m in graph.merge_fields if m.primary in fields}
    names = {m.name for m in graph.merge_fields}
    for rule in graph.calculations:
        if rule.name in names or rule.name in fields:
            fail(None, "计算结果名称不能与已有字段重复。")
        if rule.left not in fields or fields[rule.left] != fields.get(rule.right):
            fail(None, "请选择两项类型、单位和币种一致的普通数值。分支后只能选择共同结果。")
        names.add(rule.name)


def calculate(rule, values):
    from decimal import InvalidOperation, localcontext
    try:
        a,b = (Decimal(str(values[key])) for key in (rule.left,rule.right))
        if any(not n.is_finite() or abs(n)>10**18 or n.as_tuple().exponent < -12 for n in (a,b)):
            raise ValueError
        with localcontext() as ctx:
            ctx.prec = 40
            result = {"add":a+b,"subtract":a-b,"min":min(a,b),"max":max(a,b)}[rule.operation]
        return format(result,"f")
    except (KeyError, InvalidOperation, ValueError):
        raise HTTPException(409, f"“{rule.name}”缺少有效数值，请核对查询结果。未发送。") from None


def project_results(graph, sample, alternate=False):
    if not graph.merge_fields and not graph.calculations:
        return sample
    merged = {}
    for field in graph.merge_fields:
        step, key = (field.alternate if alternate else field.primary).split(".", 1)
        values = sample["values"].get(step, {})
        if values.get(key) is None:
            raise HTTPException(409, "这条路径未取得汇合字段，请核对来源。未发送。")
        merged[field.name.strip()] = values[key]
    if graph.calculations:
        sources = merged.copy() if graph.alternate_id else {
            step+"."+key: value for step,row in sample["values"].items()
            if isinstance(row,dict) for key,value in row.items()
        }
        for rule in graph.calculations:
            merged[rule.name] = calculate(rule, sources)
    return dict(sample, merged=merged)


def dependencies(graph,cfg,*,running=False):
    from .preview import reviewer
    result={}
    dept=cfg["department"]
    if graph.alternate_id:
        with access.db() as c:
            alt=pipe.live(c,graph.alternate_id,graph.alternate_revision,running=running)
        other=alt["graph"]
        if other["trigger"]!="manual" or other["department"]!=dept or other.get("offset_from"):
            fail(None,"另一条业务须在同部门、手动发起且仅接收原单号。")
        if graph.purchase_policy and any(s["write"] for s in other["steps"]):
            fail(None,"采购充足时只能查询，请选择只读业务。")
        merge_schema(graph.merge_fields,cfg,other)
        result["alternate"]=dict(id=graph.alternate_id,revision=graph.alternate_revision,
                                 name=other["name"],targets=alt["deps"])
    calculation_schema(graph,cfg)
    if graph.purchase_policy:
        if not cfg.get("whole_order"):
            fail(None,"按金额分派需要已核准报价的整单采购。")
        pub,_=policy_reader(graph,dept)
        result["publication"]=[pub["id"],pub["revision"],graph.policy_until.isoformat()]
        last=0
        for rule in graph.review_policy:
            if not rule.up_to or rule.up_to<=last or round(rule.up_to,2)!=rule.up_to or not rule.reviewer:
                fail(None,"请从小到大填写人民币金额上限和复核人，最多两位小数。")
            last=rule.up_to
    if graph.purchase_policy or graph.reviewer:
        result["reviewers"]={}
        for name in [graph.reviewer,*(r.reviewer for r in graph.review_policy)]:
            person=reviewer(graph,dept,name)
            if "admin" not in person.roles:
                fail(None,"采购写入需要有接收方复核权限的管理员。")
            from app.api.v1.http_operations import permit
            permit(person,"review")
            result["reviewers"][name]=str(person.user_id)
    return result


def choose(graph,deps,sample,number,check,*,running=False):
    from .preview import reviewer_for
    if not sample["writes"] and graph.alternate_id:
        check()
        with access.db() as c:
            spec=pipe.live(c,graph.alternate_id,graph.alternate_revision,running=running)
        result=pipe.read_steps(spec["graph"],spec["deps"],number)
        if result["writes"] and graph.reviewer:
            result["routing"] = {"reviewer": graph.reviewer}
        return dict(project_results(graph,result,True),alternate=spec["graph"]["name"],
                    labels={step["id"]:step["name"] for step in spec["graph"]["steps"]})
    if sample["writes"] and graph.purchase_policy:
        quotes=[w.get("quote") for w in sample["writes"]]
        if not all(q and q["currency"]=="CNY" for q in quotes):
            raise HTTPException(409,"请人工核对报价和币种。人民币分档不能合并外币，未发送。")
        net=sum(Decimal(q["net"]) for q in quotes)
        pub,reader=policy_reader(graph,deps["department"])
        try:
            answer=knowledge.answer(f"采购未税总额为 {net:.2f} 元，适用的采购复核制度和审批要求是什么？",
                                    pub,reader,check)
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            raise HTTPException(409,"本地制度查询暂不可用。请人工核对后重新发起，未发送。") from None
        if answer["status"]!="answered" or not answer["citations"]:
            raise HTTPException(409,"没有可核实的采购制度，请人工核对。未发送。")
        selected=reviewer_for(graph,deps["department"],net)
        sample["routing"]=dict(net=format(net,".2f"),reviewer=selected.username,
                               citations=answer["citations"],advice=answer["answer"][:800])
    elif sample["writes"] and graph.reviewer:
        sample["routing"] = {"reviewer": graph.reviewer}
    return project_results(graph,sample)


def submit(graph,job,event,check):
    from . import registry
    _,deps=registry.active(job["workflow"],job["version"],running=True)
    with access.db() as c:
        existing=c.execute("SELECT review FROM http_events WHERE event_key=%s",(event,)).fetchone()
        if existing:
            return {"id":existing["review"]}
        spec=pipe.live(c,graph.plan_id,graph.plan_revision,running=True)
    number=job["object_no"]
    sample=pipe.read_steps(spec["graph"],spec["deps"],number)
    selected=choose(graph,deps,sample,number,check,running=True)
    alt=bool(selected.pop("alternate",None))
    selected.pop("labels",None)
    route=selected.pop("routing",{})
    if "merged" in selected:
        route["merged"]=selected.pop("merged")
    if alt:
        route["alternate"]=deps["routes"]["alternate"]["name"]
    if route.get("reviewer")==job["owner_name"]:
        raise HTTPException(409,"发起人不能复核自己的采购。请调整分工后重新发起。")
    check()
    return pipe.submit(graph.alternate_id if alt else graph.plan_id,
                       graph.alternate_revision if alt else graph.plan_revision,
                       number,job["owner_id"],event,expected=pipe.digest(selected),route=route,running=True)


def recheck(graph,deps,job,review,actor):
    if actor is None:
        return
    data=json.loads(pipe.reveal(review["id"],review["payload"]))
    if review["plan"]==graph.alternate_id:
        with access.db() as c:
            spec=pipe.live(c,graph.plan_id,graph.plan_revision,running=True)
        if pipe.read_steps(spec["graph"],spec["deps"],job["object_no"])["writes"]:
            raise HTTPException(409,"主业务条件已经变化，请退回后重新核对。")
    if graph.purchase_policy or graph.reviewer:
        name=data.get("routing",{}).get("reviewer")
        if not name or deps["routes"]["reviewers"].get(name)!=str(actor):
            raise HTTPException(403,"请由本笔采购的指定复核人确认。")
