import pandas as pd

from app.knowledge_graph.project_business import identified_rows, business_objects
from app.knowledge_graph.project_types import Node


def links(**columns):
    frame = pd.DataFrame(columns)
    return business_objects([(Node("dataset", "orders", "v1", "订单表"), identified_rows(frame))])


def test_same_names_do_not_join_customers_and_free_text_is_not_a_project():
    nodes, edges = links(客户编号=["001", "002"], 客户名称=["澄川", "澄川"], 项目=["CC-304", "提及 CC-305"])
    assert {node.id for node in nodes} == {"001", "002", "CC-304"}
    assert [(e.source.id, e.target.id) for e in edges if e.relation == "customer_project"] == [("001", "CC-304")]


def test_conflicting_names_require_review_instead_of_linking_a_customer():
    nodes, edges = links(客户编号=["C-1", "C-1"], 客户名称=["澄川", "新川"], 项目=["CC-304", "CC-305"])
    assert any("待核对" in n.label for n in nodes)
    assert not any(e.relation == "customer_project" for e in edges)
    assert sorted(e.target.id for e in edges if e.relation == "needs_review") == ["CC-304", "CC-305"]
    assert [e.source.id for e in edges if e.relation == "conflicting_id"] == ["C-1"]


def test_one_project_and_two_customers_show_only_their_own_source_rows():
    _, edges = links(项目编码=["P-1", "P-1", "P-2"], 客户编号=["C-1", "C-1", "C-2"])
    assert sorted((e.source.id, e.target.id) for e in edges if e.relation == "customer_project") == [
        ("C-1", "P-1"), ("C-2", "P-2")
    ]


def test_only_skip_files_that_cannot_contain_business_ids(tmp_path):
    from app.knowledge_graph.project_business import may_contain_identifiers

    path = tmp_path / "records.csv"
    path.write_text("日期,金额\n2026-12-15,123\n", encoding="utf8")
    assert not may_contain_identifiers(path)
    for header in ("项目编号", "客户ID", "项目", "客户"):
        path.write_text(header + ",金额\nP-123,123\n", encoding="utf-8-sig")
        assert may_contain_identifiers(path)
    path.write_text("项目编码,金额\nP-123,123\n", encoding="gbk")
    assert may_contain_identifiers(path)


def test_project_detail_preserves_codes_and_never_matches_similar_ids_or_prose():
    from app.knowledge_graph.project_business import project_rows

    frame = pd.DataFrame({"项目编号": [" CC-304 ", "CC-3041", "CC-305", "0004", 4, None],
                          "任务": ["巡检", "核对", "提及 CC-304", "走访", "准备", "未定"]})
    assert project_rows(frame, "CC-304")["任务"].tolist() == ["巡检"]
    assert project_rows(frame, "CC-304", "核对").empty
    assert project_rows(frame, "CC-304", ".*").empty
    assert project_rows(frame, "CC-304", "cc-304 巡检")["任务"].tolist() == ["巡检"]
    assert project_rows(frame, "0004")["任务"].tolist() == ["走访"]
    assert project_rows(frame, "4").empty
    assert project_rows(frame.assign(项目编码="CC-304"), "CC-304").empty
    assert project_rows(frame.rename(columns={"项目编号": "备注"}), "CC-304").empty


def test_exact_project_code_precedes_lookalikes_even_on_the_first_page():
    from app.knowledge_graph.project_graph import ProjectGraph

    nodes = [Node("project", "CC-304" + str(i), "", "CC-304" + str(i)) for i in range(30)]
    nodes.append(Node("project", "CC-304", "", "设备巡检升级"))
    graph = ProjectGraph(nodes, [])
    result = graph.search("CC-304", kind="project", limit=1)
    assert [node["id"] for node in result["nodes"]] == ["CC-304"]
    assert graph.search("CC-304", offset=result["next_offset"], limit=1)["nodes"][0]["id"] == "CC-3040"
