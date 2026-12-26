"""Convert a reviewed legacy flow into a private draft. Never copy activation or proofs."""
from fastapi import HTTPException
from app.integrations import flows
from app.integrations.connections.store import live
from .schema import Graph,Draft
from .registry import save


def copy(ident,version,actor):
    old=flows.current(ident,enabled=False)
    if not old or old["version"]!=version:
        raise HTTPException(409,"旧流程已变更，请刷新。")
    c=old["config"]
    kind=c["kind"]
    key=c["source"]
    if kind!="expense" and not live(["ticket"] if kind=="ticket" else ["mysql","postgres"],key):
        raise HTTPException(409,"请先接管来源。")
    root=dict(id="start",type=kind+(".read" if kind=="ledger" else ".received"),binding_id=key)
    if kind=="ledger":
        nodes=[root,dict(id="summary",type="ledger.summary")]
        edges=[["start","next","summary"]]
    else:
        if kind=="ticket":
            root["group"]=str(flows.sources(kind)[key].group_id)
            nodes=[root,dict(id="lookup",type="knowledge.ask",publication=c["publication"],
                             question=dict(node="start",field="question"))]
            edges=[["start","next","lookup"]]
        else:
            mapping=flows.mapping_for(c["app_id"],key)
            nodes=[root,dict(id="convert",type="expense.convert",unit=mapping["mapping"]["unit"],currency="CNY"),
                   dict(id="lookup",type="expense.check")]
            edges=[["start","next","convert"],["convert","next","lookup"]]
        nodes.extend([dict(id="check",type="condition",operator="is_true",
                     input=dict(node="lookup",field="has_evidence" if kind=="ticket" else "over_limit")),
                     dict(id="review",type="human.review",role="finance_reviewer"),dict(id="stop",type="manual.stop")])
        edges.extend([["lookup","next","check"],["check","yes","review"],["check","no","stop"],
                      ["review","rejected","stop"],["review","approved","write" if kind=="ticket" else "stop"]])
        if kind=="ticket":
            nodes.append(dict(id="write",type="ticket.internal_note",binding_id=key,ticket_from="start",
                              suggestion_from="lookup",approval_from="review"))
    graph=Graph(schema=2,name=c["title"],app_id=c["app_id"],metric=c.get("metric","daily"),nodes=nodes,edges=edges)
    flows.resolve(flows.Draft(**{k:v for k,v in c.items() if k in flows.Draft.model_fields}))
    return save(None,Draft(draft_revision=0,graph=graph,layout={n["id"]:dict(x=255 if n["id"]=="stop" else 28,
                    y=25+105*i) for i,n in enumerate(nodes)}),actor)
