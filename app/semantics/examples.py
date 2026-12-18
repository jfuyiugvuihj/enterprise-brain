"""Approved question examples for scoped, deterministic catalog calculations."""
from __future__ import annotations

import re
import unicodedata

from app.semantics import execution, registry


EXAMPLE_PREFIX = "example:"
_MONTH_SLOT = "{月份}"
_MONTH = re.compile(r"(?<![0-9/-])([1-9][0-9]{3})(?:\s*年\s*(0?[1-9]|1[0-2])\s*月|-(0?[1-9]|1[0-2])(?![0-9/-]))")


class AmbiguousMetricExample(ValueError):
    def __init__(self, message, matches=()):
        super().__init__(message)
        self.choices = [{"definition_id": row.definition_id, "metric_name": row.metric_name,
                         "digest": execution.binding_digest(execution._snapshot(row)),
                         "definition_version": row.definition_version, "formula": row.formula,
                         "unit": row.unit, "definition": row.definition, "filters": row.filters,
                         "source": row.verified_document, "section": row.verified_section}
                        for row in matches]


def _normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().rstrip("?!。 ").casefold()


def publication_terms(name: str, aliases: list[str]) -> tuple[str, ...]:
    """Register exact names and aliases alongside the single-month forms."""
    names = registry._dedupe([name, *aliases])
    if not name or any(len(word) > 80 or _normalize(word).startswith(EXAMPLE_PREFIX)
                       or re.search(r"[{}?!。;\r\n]", _normalize(word)) or _MONTH.search(_normalize(word))
                       for word in names):
        raise ValueError("invalid_metric_alias")
    patterns = [pattern.format(term=word) for word in names for pattern in
                ("{{月份}}{term}", "{{月份}}{term}是多少", "{{月份}}的{term}是多少", "请问{{月份}}{term}是多少")]
    return (*names, *encode_examples(patterns))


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
    if not months:
        # The whole question must be an exact published name or alias. Never
        # remove qualifiers such as a department, an exclusion or a time range.
        name = re.fullmatch(r"(?:请问)?([^，,；：:\n]{1,80}?)是多少", normalized)
        if name and not name[1].startswith(EXAMPLE_PREFIX):
            return name[1], "统计当前可见范围内的全部数据"
        return None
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
        if item.definition_id and (
            term in item.match_terms if term.startswith(EXAMPLE_PREFIX) else
            any(_normalize(word) == term and not word.startswith(EXAMPLE_PREFIX)
                for word in item.match_terms)
            and EXAMPLE_PREFIX + _MONTH_SLOT + term + "是多少" in item.match_terms
        )
        and scope.intersection(item.source_scope) and execution.execution_support(item)["supported"]
    ]
    if len(matches) > 1:
        raise AmbiguousMetricExample("有多个计算规则符合这个问题。请核对来源和算法，选择后再发送。", matches)
    if matches:
        return execution._snapshot(matches[0]), query
    return None
