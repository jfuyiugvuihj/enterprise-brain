from uuid import uuid4
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from app.integrations.access import db
from .schema import Graph
from . import preview


def read(key,conn=None,lock=False):
    if conn is None:
        with db() as c:
            return read(key,c)
    row=conn.execute("SELECT * FROM integration_graphs WHERE id=%s"+(" FOR UPDATE" if lock else ""),(key,)).fetchone()
    if not row:
        raise HTTPException(404,"未找到工作流。")
    return row


def current(key,data,conn=None):
    row=read(key,conn,conn is not None)
    if row["draft_revision"]!=data.draft_revision:
        raise HTTPException(409,f"草稿已由 {row['actor']} 更新至第 {row['draft_revision']} 版，请另存或刷新。")
    return Graph.model_validate(row["graph"])


def require_editable(graph):
    if graph.schema_version < 2:
        raise HTTPException(409, "旧版流程只读，请查看升级差异并另存新版。原流程和历史单不变。")


def save(key,data,actor):
    require_editable(data.graph)
    if data.graph.plan_id:
        from .canvas_http import permit
        permit(data.graph,actor,"configure")
    args=(Jsonb(data.graph.model_dump(mode="json",by_alias=True,exclude_defaults=True)),Jsonb(data.model_dump()["layout"]),actor.username)
    with db() as conn:
        if key:
            original = current(key,data,conn)
            from .canvas_http import check_scope
            check_scope(conn,original.model_dump(),actor)
            require_editable(original)
            conn.execute("""UPDATE integration_graphs SET graph=%s,layout=%s,actor=%s,
                draft_revision=draft_revision+1,changed_at=now() WHERE id=%s""",(*args,key))
        else:
            key=uuid4().hex
            conn.execute("INSERT INTO integration_graphs(graph,layout,actor,id) VALUES(%s,%s,%s,%s)",(*args,key))
        return read(key,conn)


def trial(key,data,actor):
    graph=current(key,data)
    from .canvas_http import permit
    permit(graph,actor,"configure")
    deps,_=preview.resolve(graph)
    external={}
    result=preview.evaluate(graph,actor,data,deps,external=external)
    if deps["kind"]=="ticket":
        result={k:result[k] for k in ("reference","suggestion")}
    if graph.plan_id:
        result["external"]=external
    proof=uuid4().hex
    with db() as conn:
        current(key,data,conn)
        conn.execute("DELETE FROM integration_graph_trials WHERE expires_at<=now()")
        conn.execute("""INSERT INTO integration_graph_trials VALUES(%s,%s,%s,%s,%s,now()+interval '15 minutes')""",
                     (proof,key,data.draft_revision,actor.user_id,Jsonb(deps)))
    return dict(path=preview.trial_path(graph,deps["kind"],result),result=result,trial_id=proof,department=deps["department"],kind=deps["kind"])


def comparison(key,data,conn=None,*,actor=None):
    row=read(key,conn,conn is not None)
    if row["draft_revision"]!=data.draft_revision:
        raise HTTPException(409,"草稿已变化，请重新审查。")
    graph=Graph.model_validate(row["graph"])
    deps,_=preview.resolve(graph)
    prior=None
    if row["active"]:
        if conn is None:
            with db() as c:
                prior=c.execute("SELECT graph FROM integration_graph_versions WHERE id=%s AND version=%s",(key,row["active"])).fetchone()
        else:
            prior=conn.execute("SELECT graph FROM integration_graph_versions WHERE id=%s AND version=%s",(key,row["active"])).fetchone()
    before=prior["graph"] if prior else {}
    if actor and before.get("plan_id"):
        from .canvas_http import check_scope
        check_scope(conn,before,actor)
    previous = {n.id:n.model_dump(exclude_defaults=True)
                for n in Graph.model_validate(before).nodes} if before else {}
    previous_ops = {}
    if before.get("plan_id"):
        def fetch_version(c):
            return c.execute("SELECT definition FROM http_versions WHERE plan=%s AND revision=%s",
                             (before["plan_id"],before["plan_revision"])).fetchone()
        if conn is None:
            with db() as c:
                prior_spec = fetch_version(c)
        else:
            prior_spec = fetch_version(conn)
        if prior_spec:
            previous_ops = {o["id"]:o for o in prior_spec["definition"]["graph"]["steps"]}
        for old in previous.values():
            if old.get("operation"):
                op = previous_ops.get(old["operation"])
                if op and op.get("source_revision"):
                    old["source_revision"]=op["source_revision"]
                old.update(operation=op["name"] if op else "旧操作已停用",
                           version=before["plan_revision"],
                           mapping=[r["to"] for r in op["inputs"]] if op else [])
    current_nodes={n.id:n.model_dump(exclude_defaults=True) for n in graph.nodes}
    labels={"ticket.received":"读取工单","knowledge.ask":"查询制度","condition":"判断依据",
        "human.review":"人工复核","manual.stop":"转人工","ticket.internal_note":"写内部备注",
        "http.action":"发送内网请求","ledger.read":"读取台账","ledger.summary":"汇总",
        "directory.scan":"扫描目录","directory.verify":"核对版本","expense.received":"费用事件",
        "expense.convert":"金额换算","expense.check":"费用核对"}
    labels.update({"http.alternate":"条件不满足时执行另一业务","http.merge":"汇合本次结果"})
    labels.update({"http.start":"指定单据","http.read":"查询外部系统","http.write":"写入外部系统","http.end":"结束","http.review":"第二人复核","http.check":"判断是否发送"})
    if graph.plan_id:
        from .canvas_http import project
        _,spec=project(graph)
        operations={o['id']:o for o in spec["graph"]["steps"]}
    rows=[]
    for n in graph.nodes:
        value=current_nodes[n.id]
        old=previous.pop(n.id,None)
        if n.type=="http.end":
            for key in ("calculations", "merge_fields"):
                if getattr(graph, key) or before.get(key):
                    value[key] = [rule.model_dump() for rule in getattr(graph, key)]
                    if old:
                        old[key] = before.get(key, [])
        if n.type=="http.alternate":
            value.update(operation=deps["routes"]["alternate"]["name"],version=graph.alternate_revision)
            if old and before.get("alternate_id")==graph.alternate_id and before.get("alternate_revision")==graph.alternate_revision:
                old.update(operation=value["operation"],version=graph.alternate_revision)
        if n.type=="http.review" and graph.purchase_policy:
            value.update(publication=graph.purchase_policy,policy_until=graph.policy_until.isoformat())
        if n.operation:
            op=operations[n.operation]
            if op.get("source_revision"):
                value["source_revision"]=op["source_revision"]
            value.update(operation=op["name"],version=graph.plan_revision,
                         mapping=[r["to"] for r in op["inputs"]])
        rows.append(dict(id=n.id,label=labels[n.type],change="新增" if old is None else "修改" if old!=value else "未变",
            config={k:v for k,v in value.items() if k not in ("id","type")},
            previous={k:v for k,v in (old or {}).items() if k not in ("id","type")},
            high_impact=n.type in ("ticket.internal_note","http.action","http.write","http.alternate")))
    for n in previous.values():
        rows.append(dict(id=n["id"],label=labels.get(n["type"],n["type"]),change="删除",config={},previous=n,high_impact=False))
    current_policy=[r.model_dump() for r in graph.review_policy]
    previous_policy=before.get("review_policy",[])
    if current_policy!=previous_policy:
        rows.append(dict(id="review-policy",label="金额复核规则",
            change="新增" if not previous_policy else "修改" if current_policy else "删除",
            config={"review_policy":current_policy} if current_policy else {},
            previous={"review_policy":previous_policy} if previous_policy else {},
            high_impact=False))
    return dict(active=row["active"],draft_revision=row["draft_revision"],department=deps["department"],
        identity=graph.app_id,reviewer=graph.reviewer,nodes=rows,
        previous_graph=before,
        edges_changed=sorted(before.get("edges",[]))!=sorted(list(e) for e in graph.edges),
        previous_edges=before.get("edges",[]),edges=graph.edges)


def publish(key,data,actor):
    with db() as conn:
        graph=current(key,data,conn)
        require_editable(graph)
        deps,_=preview.resolve(graph)
        from .canvas_http import permit
        permit(graph,actor,"publish")
        review=comparison(key,data,conn,actor=actor)
        required={n["id"] for n in review["nodes"] if n["high_impact"]}
        if set(data.confirmed)!=required:
            raise HTTPException(422,"请逐项确认高影响动作。")
        proof=conn.execute("""DELETE FROM integration_graph_trials WHERE id=%s AND revision=%s
            AND trial_id=%s AND actor=%s AND expires_at>now() RETURNING dependencies""",
            (key,data.draft_revision,data.trial_id,actor.user_id)).fetchone()
        if not proof or deps!=proof["dependencies"]:
            raise HTTPException(409,"试跑已失效，请重新核对来源与权限。")
        ver=conn.execute("SELECT COALESCE(MAX(version),0)+1 AS v FROM integration_graph_versions WHERE id=%s",(key,)).fetchone()["v"]
        conn.execute("""INSERT INTO integration_graph_versions(id,version,graph,dependencies,actor)
            SELECT id,%s,graph,%s,%s FROM integration_graphs WHERE id=%s""",(ver,Jsonb(deps),actor.user_id,key))
        from .triggers import switch
        switch(conn,graph,deps,key,ver)
        conn.execute("UPDATE integration_graphs SET active=%s WHERE id=%s",(ver,key))
        return {"version":ver}


def active(key,ver,*,running=False):
    with db() as conn:
        row=conn.execute("""SELECT v.* FROM integration_graph_versions v JOIN integration_graphs g USING(id)
            WHERE v.id=%s AND v.version=%s AND g.active IS NOT NULL AND (%s OR g.active=v.version)""",(key,ver,running)).fetchone()
    if not row:
        raise HTTPException(409,"此版本已停止，请重新选择。")
    graph=Graph.model_validate(row["graph"])
    preview.guard(graph,row["dependencies"],running=running)
    return graph,row["dependencies"]
