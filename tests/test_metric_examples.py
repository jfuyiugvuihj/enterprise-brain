from dataclasses import replace
import pytest
from test_metric_execution import definition, binding

from types import SimpleNamespace
from app.semantics import registry
from app.semantics.examples import parse_metric_example, resolve_metric_example as resolve_example


def resolve_metric_example(question, owner, dataset):
    parsed = parse_metric_example(question)
    return resolve_example(parsed, owner, dataset) if parsed else None


def test_reviewed_examples_resolve_one_metric_and_preserve_the_requested_month(monkeypatch):
    from app.semantics.examples import encode_examples

    dataset = SimpleNamespace(dataset_id="expense-dataset", filename="费用.csv")
    examples = encode_examples(["{月份}有效报销单平均多少钱", "算一下{月份}每笔有效报销的均值？"])
    rows = [definition(match_terms=examples, source_scope=(dataset.dataset_id,))]
    monkeypatch.setattr(registry, "_table_definitions", lambda owner: rows if owner == "owner" else [])
    question = "2026年10月有效报销单平均多少钱？"
    first = resolve_metric_example(question, "owner", dataset)
    second = resolve_metric_example("算一下2026-10每笔有效报销的均值", "owner", dataset)
    assert first == second == (binding(source_scope=(dataset.dataset_id,), match_terms=examples), "统计2026年10月的数据")
    assert resolve_metric_example("算一下2026-11每笔有效报销的均值", "owner", dataset)[1] == "统计2026年11月的数据"
    for different in ("不要统计" + question, question + "顺便统计销售额", "2026年10月作废报销单平均多少钱",
                      "本月有效报销单平均多少钱", "2026-13有效报销单平均多少钱",
                      "2026年10月1日有效报销单平均多少钱", "2026-10至2026-11有效报销单平均多少钱"):
        assert resolve_metric_example(different, "owner", dataset) is None
    assert resolve_metric_example(question, "other", dataset) is None
    assert resolve_metric_example(question, "owner", SimpleNamespace(dataset_id="other", filename="其他.csv")) is None
    rows.append(replace(rows[0], status="retired", definition_version="v2"))
    assert resolve_metric_example(question, "owner", dataset) is None
    rows[:] = [replace(rows[0], verification_state="unverified")]
    assert resolve_metric_example(question, "owner", dataset) is None


def test_reviewed_example_ambiguity_refuses_to_pick_a_formula(monkeypatch):
    from app.semantics.examples import encode_examples, AmbiguousMetricExample

    item = definition(match_terms=encode_examples(["{月份}有效报销单平均多少钱"]))
    monkeypatch.setattr(registry, "_table_definitions", lambda owner: [
        item, replace(item, metric_id="second", definition_id="second"),
    ])
    dataset = SimpleNamespace(dataset_id="id", filename="费用.csv")
    with pytest.raises(AmbiguousMetricExample, match="多个"):
        resolve_metric_example("2026年10月有效报销单平均多少钱", "owner", dataset)


@pytest.mark.parametrize("invalid", ["平均报销额", "{月份}", "{月份}至{月份}的总额", "{月份}费用？另问销售额",
                                     "2026年9月和{月份}费用"])
def test_examples_require_a_single_month_slot_in_one_question(invalid):
    from app.semantics.examples import encode_examples

    with pytest.raises(ValueError, match="示例问法"):
        encode_examples([invalid])
