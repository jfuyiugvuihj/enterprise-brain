from app.knowledge_graph.project_graph import ProjectGraph
from app.knowledge_graph.project_types import Edge, Node


def test_a_report_traces_the_actual_old_metric_version():
    policy = Node("document", "费用管理制度.pdf", "2", "费用管理制度.pdf")
    old_metric = Node("metric", "expense-rate", "1", "费用超标率")
    new_metric = Node("metric", "expense-rate", "2", "费用超标率")
    report = Node("report", "monthly", "", "费用月报")
    graph = ProjectGraph(
        [policy, old_metric, new_metric, report],
        [Edge(policy, old_metric, "defines", "定义口径", "第 3 条"),
         Edge(old_metric, report, "used_by", "用于生成", "生成记录")],
    )

    sources = graph.neighborhood(report.key, direction="upstream", depth=2)
    assert [edge["source"] for edge in sources["edges"]] == [old_metric.key, policy.key]
    assert new_metric.key not in [node["key"] for node in sources["nodes"]]
    assert graph.neighborhood(policy.key, direction="downstream", depth=2)["edges"][-1]["target"] == report.key


def test_hidden_intermediate_nodes_cannot_be_used_to_find_visible_reports():
    policy = Node("document", "费用管理制度.pdf", "2", "费用管理制度.pdf")
    restricted = Node("metric", "payroll", "1", "密级口径")
    report = Node("report", "monthly", "", "费用月报")
    edges = [
        Edge(policy, restricted, "defines", "定义口径", "内部依据"),
        Edge(restricted, report, "used_by", "用于生成", "生成记录"),
    ]
    graph = ProjectGraph([policy, report], edges)

    assert graph.neighborhood(restricted.key) is None
    result = graph.neighborhood(policy.key, direction="downstream", depth=3, limit=1)
    assert result["nodes"] == [policy.as_dict()]
    assert result["edges"] == []
    assert result["next_offset"] is None


def test_paginated_partitions_are_deduplicated_and_filter_direction():
    dataset = Node("dataset", "expenses", "v2", "费用表")
    first = Node("alert", "a", "", "超标告警")
    second = Node("report", "b", "", "费用月报")
    one = Edge(dataset, first, "used_by", "计算来源", "固定版本")
    two = Edge(dataset, second, "used_by", "计算来源", "固定版本")
    graph = ProjectGraph([dataset, first, second], [one, one, two])

    assert graph.search("费用", kind="report")["nodes"] == [second.as_dict()]
    page = graph.neighborhood(dataset.key, direction="downstream", limit=1)
    assert page["edges"] == [one.as_dict()]
    assert page["next_offset"] == 1
    page_two = graph.neighborhood(dataset.key, direction="downstream", offset=1, limit=1)
    assert page_two["edges"] == [two.as_dict()]
    assert page_two["next_offset"] is None
    assert graph.neighborhood(dataset.key, direction="upstream")["edges"] == []


def test_graph_can_find_builtin_travel_rule_by_reimbursement_without_exposing_aliases():
    from app.knowledge_graph.project_sources import metric_node
    from app.semantics.registry import _code_definitions

    travel = next(rule for rule in _code_definitions() if rule.metric_id == "expense.travel.total")
    direct = Node("document", "报销规定.txt", "1", "报销规定.txt")
    graph = ProjectGraph([direct, metric_node(travel)], [])

    result = graph.search("报销")["nodes"]
    assert result[0] == direct.as_dict()
    assert result[1]["label"] == "差旅费" and result[1]["matched_by_alias"]
    assert "search_terms" not in result[1]
    assert graph.search("报销", kind="document")["nodes"] == [direct.as_dict()]
    assert "matched_by_alias" not in graph.search("差旅费", kind="metric")["nodes"][0]
