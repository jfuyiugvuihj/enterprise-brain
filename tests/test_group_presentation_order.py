from app.agents.task_review import requires_query_calculation
from app.agents.tools import _verified_data_answer


def test_sorting_existing_group_labels_only_changes_presentation():
    question = ("2026-11-09至2026-11-15，按区域汇总净销售额（元），同时给出合计和记录数。"
                "表格请按区域名称排序。")
    assert not requires_query_calculation(question)
    assert requires_query_calculation(question + "另外求中位数。")
    assert requires_query_calculation(question.replace("按区域名称排序", "按金额降序排序"))
    report = _verified_data_answer([{
        "rows": 2, "filter": "", "period": "2026-11-09 至 2026-11-15", "filename": "销售.csv",
        "sheet": "", "version_id": "v1",
        "metrics": [{"groups": [("西", 200), ("东", 100)], "dimension": "区域",
                     "column": "净销售额", "unit": "元", "sum": 300, "mean": 150, "missing": 0}],
    }], question=question)
    assert "300.00" in report
    assert report.index("| 东 | 100.00 |") < report.index("| 西 | 200.00 |")
