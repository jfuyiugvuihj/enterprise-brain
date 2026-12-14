"""Add scoped evidence for selected cross-document questions."""

import os
import re
from collections.abc import Callable
from pathlib import PurePath

_NEEDS_RELATED = re.compile(r"表单|模板|附件|材料|手续|细则|配套|补充规定|引用|怎么报|如何报")
_DATED = re.compile(r"(?:19|20)\d{2}|\d{1,2}\s*月|过去|历史|去年|上月|上季度|去年同期|旧版|当时|原来|以往")
_EXCLUSIVE = re.compile(r"(?:仅|只)(?:依据|参考|使用|看|读|查|根据)")
_ALLOWED_RELATIONS = {"引用", "要求使用表单"}

def _cross_document_question(question: str) -> bool:
    return bool(_NEEDS_RELATED.search(question) and not (_DATED.search(question) or _EXCLUSIVE.search(question)))


def graph_retrieval_enabled_for(question: str) -> bool:
    return (os.getenv("PROJECT_GRAPH_RETRIEVAL", "").lower() in {"1", "true", "yes"}
            and _cross_document_question(question))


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
    if not baseline or not _cross_document_question(question):
        return baseline

    versions = indexed_versions or {}
    anchors = {key for hit in baseline if (key := _source_version(hit, versions))}
    if not anchors:
        return baseline

    targets: dict[str, tuple[int, tuple[str, int]]] = {}
    baseline_names = {hit.get("source") or hit.get("filename") for hit in baseline}
    for relation in read_relations(anchors):
        if relation.relation not in _ALLOWED_RELATIONS:
            continue
        anchor = (relation.source_entity, relation.source_document_version)
        if anchor not in anchors:
            continue
        if relation.target in baseline_names:
            continue
        targets.setdefault(relation.target, (relation.target_document_version, anchor))
        if len(targets) == 2:
            break
    if not targets:
        return baseline

    by_anchor: dict[tuple[str, int], list[dict]] = {}
    for hit in retrieve(list(targets)):
        key = _source_version(hit, versions)
        target = targets.get(key[0]) if key else None
        if target and target[0] == key[1]:
            by_anchor.setdefault(target[1], []).append(hit)
            del targets[key[0]]
    if not by_anchor:
        return baseline
    # Reserve space near the matched policy before the final context pack trims the tail.
    combined = []
    for hit in baseline:
        combined.append(hit)
        combined.extend(by_anchor.pop(_source_version(hit, versions), ()))
    return combined


def supplement_for_principal(pipeline, principal, query, question, baseline):
    if not baseline or not graph_retrieval_enabled_for(question or query):
        return baseline
    from app.knowledge_graph.document_extraction import iter_verified_document_relations
    from app.rag.indexing import read_index_metadata

    versions, _ = read_index_metadata()
    index = {
        item.index_version_id: item.source_version_id.rsplit("|v", 1)[-1]
        for item in versions if "|v" in item.source_version_id
    }

    def search_companions(targets):
        # The first question can name its governing policy and still ask for a
        # different document. Bias this scoped read towards that known filename.
        trimmed = re.sub(r"《[^》\n]+》", "", query)
        names = " ".join(PurePath(name).stem for name in targets)
        return pipeline.search_for_principal(
            f"{names} {trimmed}", principal, top_k=4, tier="fast", document_names=targets,
        )[0]

    return supplement_documents(
        question or query,
        baseline,
        read_relations=lambda documents: iter_verified_document_relations(principal, documents=documents),
        retrieve=search_companions,
        indexed_versions=index,
    )
