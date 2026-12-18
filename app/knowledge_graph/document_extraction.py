"""Extract explicit document relationships from registered document versions."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import quote, urlencode

from app.common.logger import logger
from app.common.permissions import ACTION_VIEW
from app.documents import catalog
from app.knowledge_graph.service import KnowledgeGraph, Relation
from app.rag.loader import PAGE_SOURCE_OCR, PAGE_SOURCE_TEXT_LAYER, docx_paragraphs, extract_pdf, load_document
from app.storage.persistence import PersistenceWriteError, _AdvisoryFileLock

_JOBS = "knowledge_graph_document_extractions"
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="document-relations")
_RELATIONS = {
    "引用": "引用", "参照": "引用", "依据": "引用",
    "替代": "替代", "代替": "替代", "取代": "替代",
    "要求使用": "要求使用表单", "必须使用": "要求使用表单", "须使用": "要求使用表单",
    "应使用": "要求使用表单", "要求填写": "要求使用表单", "必须填写": "要求使用表单", "须填写": "要求使用表单",
    "应填写": "要求使用表单", "请填写": "要求使用表单",
}
# Match a complete positive clause. Never take a substring out of a negated,
# conditional, or merely quoted clause.
_VERBS = "|".join(_RELATIONS)
_CLUE = r"(?:相关资料|配套文件|参考资料|另见|详见)[ \t]*[：:]?"
_CLAUSE = re.compile(
    rf"(?:^|(?<=[。；;]))[ \t]*(?:[-*][ \t]+)?"
    rf"(?P<quote>(?:本(?:制度|办法|规定|文件|细则|规则|通知|流程|规范|指引)[ \t]*)?"
    rf"(?:(?P<verb>{_VERBS})|{_CLUE})[ \t]*《(?P<title>[^《》\r\n]{{1,255}})》"
    rf"(?:[ \t]*(?:[vV][ \t]*(?P<v>[1-9][0-9]{{0,8}})|第[ \t]*(?P<edition>[1-9][0-9]{{0,8}})[ \t]*版))?"
    rf"[ \t]*(?:[。；;]|$))"
)
_UNAVAILABLE = {"status": "failed", "candidate_count": 0}
_LOCATOR_LABELS = {"page": "页", "paragraph": "段", "line": "行"}


def _key(*values) -> str:
    return sha256(json.dumps(values, ensure_ascii=False).encode("utf-8")).hexdigest()


def _registered(row: dict | None) -> bool:
    return bool(row and row.get("owner_id") and row.get("created_at")
                and row.get("storage_path") and Path(row["storage_path"]).is_file())


def _exact_version(filename: str, version: int) -> dict | None:
    row = next((row for row in catalog.list_document_versions(filename)
                if row["filename"] == filename and row["version"] == version), None)
    return row if _registered(row) else None


def _readable_version(filename, version, principal, *, created_at=None) -> dict | None:
    from app.api.v1.chat import _document_authorization_decision

    current = catalog.latest_document_version(filename)
    if (not _registered(current)
            or not _document_authorization_decision(principal, filename, current, ACTION_VIEW).allowed):
        return None
    row = current if version is None or current["version"] == version else _exact_version(filename, version)
    if row is None or (created_at is not None and row["created_at"] != created_at):
        return None
    if row is not current and not _document_authorization_decision(principal, filename, row, ACTION_VIEW).allowed:
        return None
    return row


def relation_documents_readable(record: Relation, principal) -> bool:
    """Every display of a stored quote requires access to both exact source versions."""
    return bool(
        principal
        and record.source_document_created_at
        and record.target_document_created_at
        and _readable_version(record.source_entity, record.source_document_version, principal,
                              created_at=record.source_document_created_at)
        and _readable_version(record.target, record.target_document_version, principal,
                              created_at=record.target_document_created_at)
    )


def _sections(path: Path):
    extension = path.suffix.lower()
    if extension == ".pdf":
        for page in extract_pdf(str(path)).pages:
            if page.source in {PAGE_SOURCE_TEXT_LAYER, PAGE_SOURCE_OCR}:
                yield {"page": page.page_number}, page.text
    elif extension == ".docx":
        for number, text in enumerate(docx_paragraphs(str(path)), 1):
            yield {"paragraph": number}, text
    elif extension in {".txt", ".md"}:
        for number, text in enumerate(load_document(str(path)).split("\n"), 1):
            yield {"line": number}, text


# Plain prose is a lead for a reviewer, even when it contains a strong verb.
# A full sentence is required so that a negative or an example cannot match midway.
_PROSE = re.compile(
    r"^[ \t]*(?P<quote>(?:(?:办理|处理|提交|核对|登记|填写)[\w、 ]{1,32}时[，,]?[ \t]*)?"
    r"(?:请(?:参照|参考|查阅|查看|阅读|核对)|参照|参考|详见|另见|配套文件|相关资料|参考资料)"
    r"[ \t]*[：:]?[ \t]*(?P<title>[^《》。；;，,：:\r\n]{2,255}?)(?:[ \t]+[vV](?P<v>[1-9][0-9]{0,8})"
    r"|[ \t]*第[ \t]*(?P<edition>[1-9][0-9]{0,8})[ \t]*版)?[ \t]*[。；;]?)[ \t]*$"
)


def _targets(title, version, registered):
    matches = [row for row in registered if row["filename"] == title]
    if not matches:
        matches = [row for row in registered if Path(row["filename"]).stem == title]
    # Don't disclose the existence of a similarly named object in another scope.
    if len(matches) > 1:
        scopes = {(r.get("department"), r.get("classification"), r.get("visibility"), r.get("owner_id"))
                  for r in matches}
        if len(scopes) != 1:
            return []
    result = []
    for row in matches:
        if not _registered(row):
            continue
        target = row if version is None or version == row["version"] else _exact_version(row["filename"], version)
        if target:
            result.append((target, len(matches) > 1))
    return result


def _references(line):
    match = _CLAUSE.match(line)
    if not match:
        plain = _PROSE.fullmatch(line)
        if plain:
            yield plain, "相关资料"
    while match:
        yield match, _RELATIONS.get(match["verb"], "相关资料")
        match = _CLAUSE.match(line, match.end())


def locator_section(locator: dict) -> str:
    name, number = next(iter(locator.items()))
    return f"第 {number} {_LOCATOR_LABELS[name]}"


def document_relation_evidence_href(record: Relation) -> str:
    """Link to the registered historical page or the authorized text excerpt."""
    base = f"/api/v1/documents/{quote(record.source_entity, safe='')}"
    args = {"version_number": record.source_document_version}
    name, number = next(iter(record.source_locator.items()))
    if name == "page":
        return f"{base}/file?{urlencode(args)}#page={number}"
    args["source_" + name] = number
    return f"{base}/preview?{urlencode(args)}"


def _candidates(source: dict):
    registered = catalog.current_documents()
    targets = {}
    emitted = set()
    for locator, text in _sections(Path(source["storage_path"])):
        # PDF and Word parsers may keep line breaks within a page or paragraph.
        for line in text.split("\n"):
            for clause, kind in _references(line):
                title = clause["title"].strip()
                number = clause["v"] or clause["edition"]
                selector = (title, int(number) if number else None)
                if selector not in targets:
                    targets[selector] = _targets(*selector, registered)
                for target, ambiguous in targets[selector]:
                    if not target or target["filename"] == source["filename"] and target["version"] == source["version"]:
                        continue
                    # A cross-reference is a review suggestion, never a binding
                    # citation or a reason to expand the assistant's evidence.
                    relation = "相关资料" if ambiguous else kind
                    identity = (target["filename"], target["version"], target["created_at"], relation)
                    if identity in emitted:
                        continue
                    emitted.add(identity)
                    yield Relation(
                        relation_id=_key(source["filename"], source["version"], source["created_at"], *identity),
                        source_entity=source["filename"],
                        relation=relation,
                        target=target["filename"],
                        source=f'{source["filename"]} v{source["version"]} {locator_section(locator)}',
                        owner_id=source["owner_id"],
                        department_ids=[source["department"]],
                        classification=str(source["classification"]),
                        created_at=source["created_at"],
                        source_document_version=source["version"],
                        source_document_created_at=source["created_at"],
                        target_document_version=target["version"],
                        target_document_created_at=target["created_at"],
                        source_quote=clause["quote"],
                        source_locator=locator,
                    )


def queue_document(filename: str, version: int, *, graph: KnowledgeGraph) -> bool:
    """Persist runnable work for the published catalog identity."""
    store = graph.document_extraction_store()
    if store is None:
        return False
    row = _exact_version(filename, version)
    if row is None or row.get("parse_status") != "ready":
        return False
    job_id = _key(filename, row["version"], row["created_at"])
    enqueue_lock = store.path.with_name(f".{store.path.name}.document-extraction-queue.lock")
    with _AdvisoryFileLock(enqueue_lock):
        job = store.get(_JOBS, job_id)
        if job is None:
            job = {"job_id": job_id, "filename": filename, "version": version, "created_at": row["created_at"]}
        elif job["status"] != "failed":
            return True
        store.upsert(_JOBS, job_id, job | {"status": "queued"})
    return True


def _process_job(graph: KnowledgeGraph, store, job: dict) -> None:
    job_id = job["job_id"]
    job = job | {"status": "running"}
    store.upsert(_JOBS, job_id, job)
    try:
        source = _exact_version(job["filename"], job["version"])
        if source is None or source["created_at"] != job["created_at"]:
            raise ValueError("document_version_unavailable")
        # Keep the resolved target versions across a crash, including one that
        # happens after some rows reached the review ledger.
        if "planned" not in job:
            job["planned"] = [asdict(record) for record in _candidates(source)]
            store.upsert(_JOBS, job_id, job)
        for payload in job["planned"]:
            graph.add_document_candidate(Relation(**payload))
    except Exception as exc:
        logger.warning(f"[DocumentGraph] extraction {job_id} failed: {type(exc).__name__}")
        store.upsert(_JOBS, job_id, job | {"status": "failed"})
        return
    candidate_ids = [record["relation_id"] for record in job.pop("planned")]
    store.upsert(_JOBS, job_id, job | {"status": "complete", "candidate_ids": candidate_ids})


def run_pending_extractions(*, graph: KnowledgeGraph) -> None:
    store = graph.document_extraction_store()
    if store is None:
        return
    lock = _AdvisoryFileLock(store.path.with_name(f".{store.path.name}.document-extraction.lock"), timeout=0)
    try:
        lock.acquire()
    except PersistenceWriteError:
        # A different server process may be draining the same journal.
        return
    try:
        for job in store.list(_JOBS):
            if job["status"] in {"queued", "running"}:
                _process_job(graph, store, job)
    except PersistenceWriteError as exc:
        logger.warning(f"[DocumentGraph] pending work unavailable: {type(exc).__name__}")
    finally:
        lock.release()


def schedule_document_extraction(filename: str, version: int, *, graph: KnowledgeGraph) -> None:
    try:
        if queue_document(filename, version, graph=graph):
            _EXECUTOR.submit(run_pending_extractions, graph=graph)
    except (OSError, ValueError, RuntimeError) as exc:
        logger.warning(f"[DocumentGraph] could not queue extraction: {type(exc).__name__}")


async def recover_document_extractions(graph: KnowledgeGraph) -> None:
    """Resume committed jobs after restart and revisit work queued by other processes."""
    if graph.document_extraction_store() is None:
        return
    loop = asyncio.get_running_loop()
    while True:
        await loop.run_in_executor(_EXECUTOR, lambda: run_pending_extractions(graph=graph))
        await asyncio.sleep(30)


def status_for_document(filename: str, version: int | None, principal, *, graph: KnowledgeGraph) -> dict | None:
    row = _readable_version(filename, version, principal)
    if row is None:
        return None
    store = graph.document_extraction_store()
    if store is None:
        return dict(_UNAVAILABLE)
    try:
        job = store.get(_JOBS, _key(filename, row["version"], row["created_at"]))
        if job is None:
            return {"status": "missing", "candidate_count": 0}
        records = graph.document_relations(principal, relation_ids=set(job.get("candidate_ids", [])))
        return {"status": job["status"], "candidate_count": len(records)}
    except PersistenceWriteError:
        return dict(_UNAVAILABLE)


def iter_verified_document_relations(principal, graph: KnowledgeGraph | None = None, *, documents=None, query: str = ""):
    """Yield scoped exact associations for the project graph and retrieval expansion."""
    if graph is None:
        from app.api.v1.intelligence import _graph

        graph = _graph
    yield from graph.document_relations(principal, verified_only=True, documents=documents, query=query)
