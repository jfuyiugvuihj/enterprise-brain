"""Add scoped evidence for selected cross-document questions."""

import re
from collections.abc import Callable

_NEEDS_RELATED = re.compile(r"表单|模板|附件|材料|手续|细则|配套|补充规定|引用|怎么报|如何报")
_DATED = re.compile(r"(?:19|20)\d{2}|\d{1,2}\s*月|过去|历史|去年|上月|上季度|去年同期|旧版|当时|原来|以往")
_EXCLUSIVE = re.compile(r"(?:仅|只)(?:依据|参考|使用|看|读|查|根据)")
_ALLOWED_RELATIONS = {"引用", "要求使用表单"}


def _source_version(hit: dict, indexed_versions: dict[str, str]) -> tuple[str, int] | None:
    name = hit.get("source") or hit.get("filename")
    version = hit.get("document_version_id") or indexed_versions.get(hit.get("index_version_id", ""))
    if name and str(version).isdigit() and int(version) > 0:
        return str(name), int(version)
    return None


def supplement_documents(
    question: str, baseline: list[dict], *,
    read_relations: Callable, retrieve: Callable,
    indexed_versions: dict[str, str] | None = None,
) -> list[dict]:
    if not baseline or not _NEEDS_RELATED.search(question) or _DATED.search(question) or _EXCLUSIVE.search(question):
        return baseline

    versions = indexed_versions or {}
    anchors = {key for hit in baseline if (key := _source_version(hit, versions))}
    if not anchors:
        return baseline

    targets = {}
    baseline_names = {hit.get("source") or hit.get("filename") for hit in baseline}
    for relation in read_relations(anchors):
        if relation.relation not in _ALLOWED_RELATIONS:
            continue
        if (relation.source_entity, relation.source_document_version) not in anchors:
            continue
        if relation.target in baseline_names:
            continue
        targets.setdefault(relation.target, relation.target_document_version)
        if len(targets) == 2:
            break
    if not targets:
        return baseline

    additional = []
    for hit in retrieve(list(targets)):
        key = _source_version(hit, versions)
        if key and targets.get(key[0]) == key[1]:
            additional.append(hit)
            targets.pop(key[0])
    return baseline + additional


def supplement_for_principal(pipeline, principal, query, question, baseline):
    import os

    if os.getenv("PROJECT_GRAPH_RETRIEVAL", "").lower() not in {"1", "true", "yes"} or not baseline:
        return baseline
    from app.knowledge_graph.document_extraction import iter_verified_document_relations
    from app.rag.indexing import read_index_metadata

    versions, _ = read_index_metadata()
    index = {
        item.index_version_id: item.source_version_id.rsplit("|v", 1)[-1]
        for item in versions if "|v" in item.source_version_id
    }
    return supplement_documents(
        question or query,
        baseline,
        read_relations=lambda documents: iter_verified_document_relations(principal, documents=documents),
        retrieve=lambda targets: pipeline.search_for_principal(
            query, principal, top_k=4, document_names=targets,
        )[0],
        indexed_versions=index,
    )
