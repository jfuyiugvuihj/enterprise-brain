"""Bind a published operation sequence to explicit ports on a workflow."""
import os
from fastapi import HTTPException
from app.integrations.access import db
from . import http_pipeline as pipeline
from .validate import fail

TYPES = {"http.start", "http.read", "http.check", "http.review", "http.write", "http.end"}
ROOTS = {"expense.received", "ticket.received", "ledger.read", "http.start"}


def visible(conn, graph, actor):
    from .setup import departments
    ids = [(graph.get(k+"_id"), graph.get(k+"_revision")) for k in ("plan","alternate")
           if graph.get(k+"_id")]
    if not ids:
        return True
    allowed = departments(actor)
    return all(conn.execute(
        """SELECT 1 FROM http_versions WHERE plan=%s AND revision=%s
           AND definition->'graph'->>'department'=ANY(%s)""",
        (key, revision, allowed)).fetchone() for key, revision in ids)


def check_scope(conn, graph, actor):
    if not visible(conn, graph, actor):
        raise HTTPException(403,"当前部门无法使用这项业务，请核对部门和接入版本。")


def permit(graph, actor, role):
    if graph.plan_id:
        from app.api.v1.http_operations import permit as check
        check(actor, role)
        with db() as c:
            check_scope(c,graph.model_dump(),actor)


def routed(graph):
    # Legacy human review belongs to the host flow, not the inserted HTTP steps.
    return bool(graph.calculations or graph.alternate_id or graph.purchase_policy or
                (graph.reviewer and any(n.type == "http.start" for n in graph.nodes)))


def project(graph, *, running=False):
    """Contract HTTP insertions, then let the existing validator prove legacy invariants."""
    if graph.merge_fields and not graph.alternate_id:
        fail(None, "请先选择另一条业务再设置汇合字段。")
    if routed(graph) or graph.alternate_revision or graph.policy_until:
        from .routes import primary
        return project(primary(graph), running=running)
    nodes = {n.id:n for n in graph.nodes}
    root = [n for n in graph.nodes if n.type in ROOTS]
    if len(nodes)!=len(graph.nodes) or len(root)!=1:
        fail(None,"请选择一个单据来源，并检查重复的步骤编号。")
    root=root[0]
    if not graph.plan_id or graph.plan_revision<1 or os.getenv("EB_HTTP_SELF_SERVICE_ENABLED")!="1":
        fail(root,"请启用自助接入并选用已发布的业务版本。")
    with db() as c:
        # Never follow another workflow handoff, including a recursive one.
        rec=c.execute("SELECT definition FROM http_versions WHERE plan=%s AND revision=%s",
                      (graph.plan_id,graph.plan_revision)).fetchone()
        if not rec or rec["definition"]["graph"]["trigger"]!="manual":
            fail(root,"请选择手动发起的已发布业务。")
        spec=pipeline.live(c,graph.plan_id,graph.plan_revision,running=running)
    g=spec["graph"]
    ports={}
    for src,p,dst in graph.edges:
        if src not in nodes or dst not in nodes or (src,p) in ports:
            fail(nodes.get(src),"出口重复或目标不存在。")
        ports[src,p]=dst
    reached=set()
    def visit(ident,stack):
        if ident in stack:
            fail(nodes[ident],"这里形成了循环，请改连下游步骤。")
        if ident in reached:
            return
        reached.add(ident)
        for (src,_),dst in ports.items():
            if src==ident:
                visit(dst,stack|{ident})
    visit(root.id,set())
    for n in graph.nodes:
        if n.id not in reached:
            fail(n,"步骤不可达，请检查连线。")
        if n.type in ("http.alternate","http.merge"):
            fail(n,"请从“安排后续步骤”选择另一条业务。")
        if n.type=="http.action":
            fail(n,"请移除原通知，避免重复发送。")
        if n.type in TYPES:
            allowed={"id","type"}
            if n.type in ("http.read","http.write"):
                allowed.add("operation")
            if set(n.model_dump(exclude_defaults=True))-allowed:
                fail(n,"操作设置应来自已发布版本。")
    # Only the authorized main path may reach an external operation.
    spine=[]
    cur=root
    while True:
        spine.append(cur)
        port={"condition":"yes","human.review":"approved","http.check":"yes",
              "http.review":"approved","ticket.internal_note":"verified"}.get(cur.type,"next")
        if (cur.id,port) not in ports:
            break
        cur=nodes[ports[cur.id,port]]
    ordered=[n for n in spine if n.type in TYPES]
    expected=[]
    if root.type=="http.start":
        expected.append(("http.start",""))
    writes=[o for o in g["steps"] if o["write"]]
    expected.extend(("http.read",o["id"]) for o in g["steps"] if not o["write"])
    if writes:
        if g.get("condition",{}).get("left"):
            expected.append(("http.check",""))
        expected.append(("http.review",""))
        expected.extend(("http.write",o["id"]) for o in writes)
    if root.type=="http.start" or root.type in ("ledger.read","ticket.received") and writes:
        expected.append(("http.end",""))
    if len(ordered)!=sum(n.type in TYPES for n in graph.nodes):
        fail(root,"退回和未满足条件的分支必须直接结束，不能调用外部系统。")
    for i,n in enumerate(ordered):
        if i>=len(expected) or (n.type,n.operation)!=expected[i]:
            fail(n,"顺序不符合已发布的字段来源，请先读上游单据再复核写入。")
        want={"http.end":set(),"http.check":{"yes","no"},"http.review":{"approved","rejected"}}.get(n.type,{"next"})
        if {p for (s,p) in ports if s==n.id}!=want:
            fail(n,"请补齐步骤出口。")
        for p in want & {"no","rejected"}:
            if ports[n.id,p]!=spine[-1].id or spine[-1].type not in ("http.end","manual.stop"):
                fail(n,"未满足条件或退回时必须结束。")
    if len(ordered)!=len(expected):
        fail(root,"缺少查询、判断或复核步骤，请重新插入业务。")
    old=[n for n in graph.nodes if n.type not in TYPES]
    if root.type=="http.start":
        if old or graph.trigger!="manual" or graph.reviewer or graph.app_id or graph.review_policy:
            fail(root,"独立查单请选择手动发起，不要混用第二个起点。")
        return None,spec
    positions={n.type:i for i,n in enumerate(spine) if n.type not in TYPES}
    boundary=positions.get("condition",positions.get("ledger.summary",0))
    last={"ticket.received":"ticket.internal_note","expense.received":"human.review","ledger.read":"ledger.summary"}[root.type]
    for i,n in enumerate(spine):
        if n.type=="http.read" and i>=boundary:
            fail(n,"请在原流程判断或汇总前取得查询结果。")
        if n.type in ("http.check","http.review","http.write") and i<=positions.get(last,len(spine)):
            fail(n,"外部写入必须在原流程核对通过后。")
    edges=[]
    for src,p,dst in graph.edges:
        if nodes[src].type in TYPES:
            continue
        if nodes[dst].type in TYPES and p in ("no","rejected"):
            fail(nodes[src],"未通过的分支不能继续执行业务。")
        while nodes[dst].type in TYPES and nodes[dst].type!="http.end":
            dst=ports[dst,{"http.check":"yes","http.review":"approved"}.get(nodes[dst].type,"next")]
        if nodes[dst].type=="http.end":
            if src!=spine[positions[last]].id or p!=("verified" if last=="ticket.internal_note" else "next"):
                fail(nodes[src],"该出口不能直接结束。")
            continue
        edges.append((src,p,dst))
    return graph.model_copy(update=dict(nodes=old,edges=edges,plan_id="",plan_revision=0)),spec


def attach(graph, *, running=False):
    from .preview import resolve
    old,spec=project(graph,running=running)
    cfg=spec["graph"]
    if old:
        deps,draft=resolve(old)
        if deps["department"]!=cfg["department"]:
            raise HTTPException(403,"业务与原流程须在同一部门。")
    else:
        deps,draft=dict(kind="http",source=graph.plan_id,department=cfg["department"]),None
    deps["canvas"]={"plan":graph.plan_id,"revision":graph.plan_revision,"targets":spec["deps"]}
    if routed(graph):
        from .routes import dependencies
        deps["routes"]=dependencies(graph,cfg,running=running)
    return deps,draft


class Queries:
    """Advance the same read-only sequence at the edges chosen on the canvas."""

    def __init__(self, graph, number, check, *, running=False):
        if not number or len(number)>128:
            raise HTTPException(422,"请填写业务单号。")
        with db() as c:
            spec=pipeline.live(c,graph.plan_id,graph.plan_revision,running=running)
        self.check=check
        self.steps=pipeline.staged_steps(spec["graph"],spec["deps"],number)
        self.labels={o["id"]:o["name"] for o in spec["graph"]["steps"]}
        self.nodes={n.id:n for n in graph.nodes}
        self.links={src:dst for src,port,dst in graph.edges if port=="next"}

    def after(self, kind):
        anchor=next(n for n in self.nodes.values() if n.type==kind)
        node=self.nodes.get(self.links.get(anchor.id))
        while node and node.type=="http.read":
            self.check()
            op,_=next(self.steps)
            if op!=node.operation:
                fail(node,"查询顺序不一致，请重新选择业务。")
            node=self.nodes.get(self.links.get(node.id))

    def finish(self):
        self.check()
        op,result=next(self.steps)
        if op is not None:
            raise HTTPException(422,"查询未按连线执行，请检查位置。")
        return dict(result,labels=self.labels)


def guard_review(conn,review,actor=None):
    row=conn.execute("""SELECT j.* FROM http_events e
        JOIN integration_jobs j ON e.event_key='canvas/'||j.id WHERE e.review=%s""",(review["id"],)).fetchone()
    if row:
        from .registry import active
        if row["state"] not in ("external","done"):
            raise HTTPException(409,"原流程已取消或未就绪。")
        graph,deps=active(row["workflow"],row["version"],running=True)
        if routed(graph):
            from .routes import recheck
            recheck(graph,deps,row,review,actor)
        from .runner import owner
        permit(graph,owner(row),"run")


_REVIEW_STEPS = {
    "confirmed": ("done", "接收方已经确认"),
    "complete": ("done", "核对结束，无需发送"),
    "returned": ("rejected", "已退回，已确认的单据不会撤回"),
    "changed": ("rejected", "来源数据已变化，请重新发起"),
    "waiting": ("external", "等待接收方写入复核"),
    "unknown": ("external", "待查证接收方记录"),
    "sending": ("external", "正在等待接收方回执"),
}


def finish_review(job, review_id, result):
    from . import jobs
    # A return can happen between creating the review and resuming this job.
    # Take locks in the same order as the review handler.
    with db() as c:
        review = pipeline.review(c, review_id)
        state, title = _REVIEW_STEPS.get(review["state"], _REVIEW_STEPS["unknown"])
        jobs.finish(job, state, title, dict(result or {}, http_review=review_id), conn=c)


def complete(job,graph,result,check):
    check()
    event="canvas/"+job["id"]
    if routed(graph):
        from .routes import submit
        r=submit(graph,job,event,check)
    else:
        r=pipeline.submit(graph.plan_id,graph.plan_revision,job["object_no"],job["owner_id"],event,running=True)
    finish_review(job, r["id"], result)


def sync(conn,review,state):
    from . import jobs
    change=_REVIEW_STEPS.get(state)
    if change:
        row=conn.execute("""UPDATE integration_jobs j SET state=%s,step=%s,changed_at=now(),revision=j.revision+1
        FROM http_events e WHERE e.event_key='canvas/'||j.id AND e.review=%s AND j.state='external'
        AND (j.state,j.step) IS DISTINCT FROM (%s,%s)
        RETURNING j.id,j.step,j.state""",(*change,review,*change)).fetchone()
        if row:
            jobs.step(conn,row,"工作流服务")

