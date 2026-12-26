"""Port signatures are exhaustive. Each permitted path has a specific business meaning."""
from fastapi import HTTPException

PORTS = {
    "ticket.received":{"next":"knowledge.ask"},
    "knowledge.ask":{"next":"condition"},
    "condition":{"yes":"human.review","no":"manual.stop"},
    "human.review":{"approved":"ticket.internal_note","rejected":"manual.stop"},
    "ticket.internal_note":{}, "http.action":{}, "manual.stop":{},
    "ledger.read":{"next":"ledger.summary"},"ledger.summary":{},
    "directory.scan":{"next":"directory.verify"},"directory.verify":{},
    "expense.received":{"next":"expense.convert"},"expense.convert":{"next":"expense.check"},
    "expense.check":{"next":"condition"}
}
CONFIG = {
    "ticket.received":{"binding_id","group"}, "knowledge.ask":{"question","publication"},
    "condition":{"input","operator"}, "human.review":{"role"},
    "ticket.internal_note":{"ticket_from","approval_from","suggestion_from","binding_id"},
    "http.action":{"action","binding_id","fields"},
    "ledger.read":{"binding_id"}, "directory.scan":{"binding_id"},
    "expense.received":{"binding_id"}, "expense.convert":{"currency","unit"}
}


def fail(n,reason,field="edges"):
    raise HTTPException(422,dict(node_id=n.id if n else "",field=field,reason=reason))


def validate(graph):
    if graph.calculations and not graph.plan_id:
        fail(None, "计算前请先选择已发布的查询业务。")
    if graph.merge_fields and not graph.alternate_id:
        fail(None, "汇合需要两条路径。请先选择另一条业务。", "merge_fields")
    if graph.plan_id:
        from .canvas_http import project
        legacy,_=project(graph)
        return validate(legacy) if legacy else {}
    if graph.alternate_id or graph.alternate_revision or graph.purchase_policy or graph.policy_until:
        fail(None,"请为分支和制度选择已发布的采购业务。")
    if graph.plan_revision or any(n.operation or n.type.startswith("http.") and n.type!="http.action" for n in graph.nodes):
        fail(None,"请先选择已发布的跨系统业务。")
    types={n.type:n for n in graph.nodes}
    ids={n.id:n for n in graph.nodes}
    roots=[n for n in graph.nodes if n.type in ("ticket.received","ledger.read","directory.scan","expense.received")]
    if len(roots)!=1:
        fail(None,"请选择一个起点。")
    root=roots[0]
    if graph.review_policy and root.type!="expense.received":
        fail(root,"金额复核规则只适用于费用工作流。","review_policy")
    if len(types)!=len(graph.nodes) or len(ids)!=len(graph.nodes):
        fail(root,"请删除重复步骤或重复编号。")
    ports={n.id:{} for n in graph.nodes}
    for src,port,dst in graph.edges:
        if src not in ids or dst not in ids or port in ports[src]:
            fail(ids.get(src),"连线目标缺失或同一出口有多条连线。")
        ports[src][port]=dst
    seen=set()
    def visit(n):
        if n.id in seen:
            return
        seen.add(n.id)
        spec=dict(PORTS[n.type])
        if n.type=="ticket.internal_note" and "http.action" in types:
            spec["verified"]="http.action"
        if n.type=="human.review" and root.type=="expense.received":
            spec["approved"]="manual.stop"
        if set(spec)!=set(ports[n.id]):
            fail(n,"请补齐所有出口并删除多余分支。")
        for port,target in spec.items():
            dest=ids[ports[n.id][port]]
            if dest.type!=target:
                fail(n,"该出口不能连接此步骤，请检查依据和人工复核路径。")
            visit(dest)
    visit(root)
    for n in graph.nodes:
        if n.id not in seen:
            fail(n,"请连接此步骤或删除孤立节点。")
        extra=set(n.model_dump(exclude_defaults=True))-{"id","type"}-CONFIG.get(n.type,set())
        if extra:
            fail(n,"此步骤不允许传入这些字段。",sorted(extra)[0])
    if not root.binding_id:
        fail(root,"请选择已启用的来源。","binding_id")
    if root.type=="ledger.read" or root.type=="directory.scan":
        return types
    review=types["human.review"]
    if review.role!="finance_reviewer":
        fail(review,"请指定财务复核岗位。","role")
    if graph.review_policy:
        previous=0
        for rule in graph.review_policy:
            if not rule.up_to or rule.up_to<=previous or not rule.reviewer or round(rule.up_to,2)!=rule.up_to:
                fail(review,"金额上限按从小到大填写，最多两位小数。请为每档选好复核人。","review_policy")
            previous=rule.up_to
    check=types["condition"]
    if root.type=="ticket.received":
        lookup=types["knowledge.ask"]
        q=lookup.question
        if not lookup.publication or not q or q.node!=root.id or q.field!="question":
            fail(lookup,"请选择服务端助手并绑定本单来信。","question")
        write=types["ticket.internal_note"]
        if (write.binding_id,write.ticket_from,write.suggestion_from,write.approval_from)!=(
                root.binding_id,root.id,lookup.id,review.id):
            fail(write,"仅允许把本次复核过的建议写回原工单。","binding_id")
        target,field=lookup.id,"has_evidence"
        notify=types.get("http.action")
        if notify and (not notify.action or not notify.binding_id or not notify.fields or
                       any(v not in (root.id+".number",write.id+".status") for v in notify.fields.values())):
            fail(notify,"仅可传递工单号和已确认状态。","fields")
    else:
        amount=types["expense.convert"]
        if amount.currency!="CNY" or amount.unit not in ("fen","yuan"):
            fail(amount,"请选择人民币并明确元或分。","currency")
        target,field=types["expense.check"].id,"over_limit"
    if check.operator!="is_true" or not check.input or (check.input.node,check.input.field)!=(target,field):
        fail(check,"请检查判断依据与上一步的输出。","input")
    return types
