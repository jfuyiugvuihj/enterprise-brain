"""Approved question examples for scoped, deterministic catalog calculations."""
from __future__ import annotations

import re
import unicodedata

from app.semantics import execution, registry


EXAMPLE_PREFIX = "example:"
_MONTH_SLOT = "{月份}"
_MONTH = re.compile(r"(?<![0-9/-])([1-9][0-9]{3})(?:\s*年\s*(0?[1-9]|1[0-2])\s*月|-(0?[1-9]|1[0-2])(?![0-9/-]))")


class AmbiguousMetricExample(ValueError):
    pass


def _normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().rstrip("?!。 ").casefold()


def encode_examples(examples: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    terms = []
    for example in examples:
        normalized = _normalize(example)
        remainder = normalized.replace(_MONTH_SLOT, "")
        if (len(normalized) > 160 or normalized.count(_MONTH_SLOT) != 1
                or not remainder or re.search(r"[{}?!。;\r\n]", remainder) or _MONTH.search(remainder)):
            raise ValueError("示例问法须是一条完整的单月统计问题，且只填写一次{月份}。")
        terms.append(EXAMPLE_PREFIX + normalized)
    return tuple(dict.fromkeys(terms))


def parse_metric_example(question: str) -> tuple[str, str] | None:
    normalized = _normalize(question)
    if len(normalized) > 175 or re.search(r"[{}?!。;\r\n]", normalized):
        return None
    months = list(_MONTH.finditer(normalized))
    if len(months) != 1:
        return None
    month = months[0]
    if re.match(r"\s*[0-9]{1,2}\s*[日号]", normalized[month.end():]):
        return None
    phrase = normalized[:month.start()] + _MONTH_SLOT + normalized[month.end():]
    query = f"统计{month[1]}年{int(month[2] or month[3])}月的数据"
    return EXAMPLE_PREFIX + phrase, query


def resolve_metric_example(example: tuple[str, str], owner_id: str, dataset, *,
                           principal=None) -> tuple[dict, str] | None:
    term, query = example
    scope = {dataset.dataset_id, dataset.filename}
    matches = [
        item for item in registry.effective_definitions(owner_id, principal=principal, dataset=dataset)
        if item.definition_id and term in item.match_terms
        and scope.intersection(item.source_scope) and execution.execution_support(item)["supported"]
    ]
    if len(matches) > 1:
        raise AmbiguousMetricExample("此问法匹配多个已发布指标。请选择一个指标口径后再提问。")
    if matches:
        return execution._snapshot(matches[0]), query
    return None
