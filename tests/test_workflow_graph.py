from fastapi import HTTPException
import pytest
from app.integrations.workflows.schema import Graph
from app.integrations.workflows.validate import validate


def sample():
    return Graph.model_validate(dict(schema=1,name="财务客服内部建议",nodes=[
        dict(id="start",type="ticket.received",binding_id="support",group="travel"),
        dict(id="lookup",type="knowledge.ask",publication="travel_policy",question=dict(node="start",field="question")),
        dict(id="check",type="condition",input=dict(node="lookup",field="has_evidence"),operator="is_true"),
        dict(id="review",type="human.review",role="finance_reviewer"),
        dict(id="write",type="ticket.internal_note",binding_id="support",ticket_from="start",
             suggestion_from="lookup",approval_from="review"),
        dict(id="notify",type="http.action",binding_id="office",action="record_status",
             fields=dict(ticket_no="start.number",status="write.status")),
        dict(id="manual",type="manual.stop")],edges=[
        ("start","next","lookup"),("lookup","next","check"),("check","yes","review"),
        ("check","no","manual"),("review","approved","write"),("review","rejected","manual"),
        ("write","verified","notify")]))


def test_plan():
    assert len(validate(sample()))==7


@pytest.mark.parametrize("edge",[("start","next","start"),("check","no","write"),
                                  ("check","yes","write"),("review","approved","notify")])
def test_unsafe_edges(edge):
    g=sample()
    g.edges=[edge if e[:2]==edge[:2] else e for e in g.edges]
    with pytest.raises(HTTPException) as exc:
        validate(g)
    assert exc.value.detail["node_id"]==edge[0]


def test_missing_branch():
    g=sample()
    g.edges.pop(3)
    with pytest.raises(HTTPException):
        validate(g)


def test_cross_app():
    g=sample()
    g.nodes[5].fields["ticket_no"]="start.question"
    with pytest.raises(HTTPException):
        validate(g)


def test_missing_currency():
    g=sample().model_dump(by_alias=True)
    g["nodes"]=[dict(id="event",type="expense.received",binding_id="expense"),
                dict(id="amount",type="expense.convert",unit="fen"),dict(id="policy",type="expense.check"),
                *[g["nodes"][i] for i in (2,3,6)]]
    g["edges"]=[("event","next","amount"),("amount","next","policy"),("policy","next","check"),
                ("check","yes","review"),("check","no","manual"),("review","approved","manual"),
                ("review","rejected","manual")]
    with pytest.raises(HTTPException) as exc:
        validate(Graph.model_validate(g))
    assert exc.value.detail["field"]=="currency"


@pytest.mark.parametrize("standard,excess,manual,stop", [
    (None, None, False, "review"), (150, 10, False, "review"),
    (150, 0, True, "review"), (150, 0, False, "manual"),
])
def test_expense_trial_stops_at_review_or_exit(standard, excess, manual, stop):
    from app.integrations.workflows.preview import trial_path

    graph = Graph.model_validate(dict(schema=1, name="费用",
        nodes=[dict(id=k,type=t) for k,t in [
            ("source","expense.received"),("convert","expense.convert"),
            ("limit","expense.check"),("branch","condition"),
            ("review","human.review"),("manual","manual.stop")]],
        edges=[("source","next","convert"),("convert","next","limit"),
               ("limit","next","branch"),("branch","yes","review"),
               ("branch","no","manual"),("review","approved","manual"),
               ("review","rejected","manual")]))
    path = trial_path(graph, "expense",
                      dict(standard=standard,excess_amount=excess,manual_review=manual))
    assert path["steps"][-1]["id"] == stop
    assert path["steps"][-1]["status"] == ("待复核" if stop == "review" else "已结束")
    assert path["steps"][3]["port"] == ("yes" if stop == "review" else "no")


def test_condition_refuses_bad_numbers_and_never_turns_missing_into_zero():
    from app.integrations.workflows.http_pipeline import matches_condition
    condition = dict(op="gt",left="order.qty",right="stock.free")
    for value in ("未知",None,"NaN"):
        with pytest.raises(HTTPException) as exc:
            matches_condition(condition, {"order":{"qty":8},"stock":{"free":value}})
        assert exc.value.status_code==422
    assert not matches_condition(condition, {"order":{"qty":8},"stock":{"free":8}})
    assert matches_condition(condition, {"order":{"qty":8},"stock":{"free":0}})


def test_alternate_is_only_reachable_from_negative_condition():
    from app.integrations.workflows.routes import primary

    graph = Graph.model_validate(dict(schema=2,name="采购分支",plan_id="buy",plan_revision=1,
        alternate_id="status",alternate_revision=2,
        nodes=[dict(id=t,type="http."+t) for t in ("start","check","review","write","alternate","merge","end")],
        edges=[("start","next","check"),("check","yes","review"),("check","no","alternate"),
               ("review","approved","write"),("review","rejected","end"),("write","next","merge"),
               ("alternate","next","merge"),("merge","next","end")]))
    contracted=primary(graph)
    assert not contracted.alternate_id and ("check","no","end") in contracted.edges
    assert ("write","next","end") in contracted.edges
    for edge in (("review","rejected","alternate"),("merge","next","write"),("alternate","next","review")):
        with pytest.raises(HTTPException):
            primary(graph.model_copy(update={"edges":[*graph.edges,edge]}))


def test_expired_policy_and_bad_purchase_totals_require_manual_review():
    from datetime import date
    from app.integrations.workflows.preview import reviewer_for
    from app.integrations.workflows.routes import policy_reader

    graph=Graph.model_validate(dict(schema=2,name="采购",nodes=[dict(id="review",type="http.review")],
                                    edges=[],policy_until=date(2020,1,1)))
    with pytest.raises(HTTPException) as expired:
        policy_reader(graph,"财务部")
    assert expired.value.status_code==409
    for amount in ("NaN","0",None):
        with pytest.raises(HTTPException) as invalid:
            reviewer_for(graph,"财务部",amount)
        assert "金额" in str(invalid.value.detail)

def test_merge_fields_read_only_selected_branch_and_reject_privileged_or_incompatible_values():
    from app.integrations.workflows.schema import MergeField
    from app.integrations.workflows.routes import merge_schema, project_results

    field = MergeField(name="库存", primary="stock.available", alternate="warehouse.free")
    single = sample().model_copy(update={"merge_fields": [field]})
    with pytest.raises(HTTPException, match="汇合需要两条路径"):
        validate(single)

    def source(op, key, **attrs):
        col = {"as": key, "type":"integer", "unit":"件", "level":1}
        return {"steps":[{"id":op, "write":False, "outputs":[{**col, **attrs}]}]}

    left = source("stock", "available")
    right = source("warehouse", "free")
    merge_schema([field], left, right)
    data = {"values":{"stock":{"available":0}, "warehouse":{"free":5}}}
    assert project_results(single, data)["merged"] == {"库存":0}
    assert project_results(single, data, True)["merged"] == {"库存":5}
    with pytest.raises(HTTPException, match="未取得汇合字段"):
        project_results(single, {"values":{"stock":{"available":0}}}, True)
    for attrs in ({"type":"string"}, {"unit":"箱"}, {"currency":"USD"}, {"level":2}):
        with pytest.raises(HTTPException):
            merge_schema([field], left, source("warehouse", "free", **attrs))
    with pytest.raises(HTTPException):
        merge_schema([field], source("stock", "available", level=2), source("warehouse", "free", level=2))
    with pytest.raises(HTTPException):
        merge_schema([field, field], left, right)


def test_calculation_runs_only_on_selected_values_and_preserves_decimal_precision():
    from app.integrations.workflows.schema import Calculation, MergeField
    from app.integrations.workflows.routes import calculation_schema, project_results
    config = {"steps":[dict(id="a",write=False,outputs=[
        {"as":key,"type":"money","currency":"CNY"} for key in ("income","cost")])]}
    formula = Calculation(name="结余",left="收入",operation="subtract",right="支出")
    fields = [MergeField(name=label,primary="a."+key,alternate="b."+key)
              for key,label in [("income","收入"),("cost","支出")]]
    graph = sample().model_copy(update=dict(alternate_id="other",merge_fields=fields,calculations=[formula]))
    calculation_schema(graph,config)
    data = {"values":{"a":{"income":"125.00","cost":"25.70"},"b":{"income":"0.30","cost":"0.10"}}}
    assert project_results(graph,data)["merged"]["结余"] == "99.30"
    assert project_results(graph,data,True)["merged"]["结余"] == "0.20"
    for invalid in (None,"NaN","1e99999",True):
        data["values"]["b"]["cost"]=invalid
        with pytest.raises(HTTPException):
            project_results(graph,data,True)
    formula.left="a.income"
    with pytest.raises(HTTPException):
        calculation_schema(graph,config)
    graph.alternate_id=""
    graph.merge_fields=[]
    formula.right="a.cost"
    calculation_schema(graph,config)
    assert project_results(graph,data)["merged"]=={"结余":"99.30"}
    for change in ({"currency":"USD"},{"level":2},{"unit":"箱"},{"type":"string"}):
        col=config["steps"][0]["outputs"][1]
        old=col.copy()
        col.update(change)
        with pytest.raises(HTTPException):
            calculation_schema(graph,config)
        config["steps"][0]["outputs"][1]=old
