from types import SimpleNamespace

from app.agents.evidence import new_evidence_bag, record_document_hits
from app.agents.task_review import quoted_receipt_deadline
from app.common import cache
from app.common.identity import Principal


def test_verified_policy_quote_hits_across_users_and_tracks_current_authority(monkeypatch):
    from app.documents import catalog
    from app.rag import indexing
    from app.semantics.policy_quote_cache import load_quote, quote_source, remember_quote

    name = "费用制度.md"
    source_row = {"version": 1, "classification": 2, "department": "finance", "parse_status": "ready"}
    index = indexing.document_index_id(name)
    active = {"version": "index-v1"}
    monkeypatch.setattr(catalog, "latest_document_version", lambda _: source_row.copy())
    monkeypatch.setattr(indexing, "read_index_metadata", lambda: (
        [SimpleNamespace(index_id=index, status="published", index_version_id=active["version"], retirement=False, chunk_count=1,
                         source_version_id=indexing.document_resource_version_id(name, int(source_row["version"])))],
        {index: active["version"]},
    ))
    monkeypatch.setattr(indexing.PostgresIndexStore, "current_version_ids", lambda *_: {index: active["version"]})
    monkeypatch.setattr(cache, "_redis", cache._MemoryRedis())
    people = [Principal(user_id=user, username=user, department="finance", clearance=2, permissions=["resource:view"])
              for user in ["a", "b"]]
    a = f"只依据《{name}》回答：费用发生后几个工作日内提交原始凭证？"
    b = f"仅依据以下文件《{name}》回答：\n费用发生后多少个工作日以内提供原始凭证？"
    selection = {"requested_documents": [{"filename": name, "version_id": "1"}]}
    source_a = quote_source(a, name, selection, people[0])
    source_b = quote_source(b, name, selection, people[1])
    assert source_a and source_b and source_a.key == source_b.key
    bag = new_evidence_bag()
    record_document_hits(bag, query=a, hits=[{
        "source": name, "document_version_id": "1", "index_version_id": "index-v1",
        "chunk_index": 3, "classification": 2, "department": "finance",
        "content": "费用发生后5个工作日内提交原始凭证。另有表单说明。",
    }])
    slot_a, cold = load_quote(source_a, a)
    assert cold == []
    remember_quote(slot_a, source_a, a, bag["documents"])
    _, hit = load_quote(source_b, b)
    assert "5个工作日" in quoted_receipt_deadline(b, name, hit)
    assert "另有表单说明" not in hit[0]["excerpt"]
    assert hit[0]["locator"]["chunk_index"] == 3

    slot_b, fresh = load_quote(source_b, b, regenerate=True)
    assert slot_b != slot_a and fresh == []
    remember_quote(slot_a, source_a, a, bag["documents"])
    assert load_quote(source_b, b)[1] == []
    source_row["classification"] = 3
    assert quote_source(b, name, selection, people[1]) is None
    source_row["classification"] = 2
    active["version"] = "index-v2"
    assert load_quote(quote_source(b, name, selection, people[1]), b)[1] == []
    source_row["version"] = 2
    assert quote_source(b, name, selection, people[1]) is None

    from app.agents import orchestrator
    source_row["version"] = 1
    active["version"] = "index-v3"
    retrievals = []

    def see_clause(message, config):
        retrievals.append(message.content)
        record_document_hits(config["configurable"]["evidence_bag"], query=message.content, hits=[{
            "source": name, "document_version_id": "1", "index_version_id": active["version"],
            "chunk_index": 8, "classification": 2, "department": "finance",
            "content": "费用发生后7个工作日内提交原始凭证。",
        }])
        return message

    monkeypatch.setattr(orchestrator, "_doc_question_with_evidence", see_clause)
    for subject, question, refresh in [(people[0], a, False), (people[1], b, False), (people[1], b, True)]:
        evidence = new_evidence_bag()
        result = orchestrator._answer_scoped_documents(None, [("", question)], {
            "principal": subject, "evidence_bag": evidence,
            "document_selection": {**selection, "regenerate_quote": refresh},
        }, mixed=subject.user_id == "b")
        assert "7个工作日" in result
        assert evidence["documents"][0]["locator"]["chunk_index"] == 8
    assert retrievals == [a, b]
