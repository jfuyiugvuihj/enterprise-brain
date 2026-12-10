from types import SimpleNamespace

from app.knowledge_graph.project_retrieval import supplement_documents


def _hit(name, version, content):
    return {"source": name, "document_version_id": str(version), "content": content}


def _relation(source, version, target, target_version, kind="要求使用表单"):
    return SimpleNamespace(source_entity=source, source_document_version=version, target=target,
                           target_document_version=target_version, relation=kind)


def test_supplement_uses_only_the_linked_version_and_does_not_add_the_graph_quote():
    baseline = [_hit("差旅制度.pdf", 2, "正文")]
    distractors = [_hit(f"出差工作记录-{index}.pdf", 1, "未提到附件") for index in range(4)]
    relationships = [_relation("差旅制度.pdf", 2, "报销材料.pdf", 3),
                     _relation("差旅制度.pdf", 1, "旧材料.pdf", 1)]
    calls = []

    def lookup(targets):
        calls.append(targets)
        return [_hit("报销材料.pdf", 4, "新版不同内容"), _hit("报销材料.pdf", 3, "应附行程单")]

    result = supplement_documents("出差报销需要提交什么材料？", baseline + distractors,
                                  read_relations=lambda _: relationships, retrieve=lookup)
    assert calls == [["报销材料.pdf"]]
    assert result == baseline + [_hit("报销材料.pdf", 3, "应附行程单")] + distractors


def test_supplement_preserves_single_document_requests_and_date_sensitive_questions():
    baseline = [_hit("差旅制度.pdf", 2, "正文")]

    def fail(*args):
        raise AssertionError("these questions should use only the original retrieval")

    for question in ("仅依据《差旅制度.pdf》回答：\n需要哪些材料？", "2025 年出差需要哪些材料？",
                     "差旅报销的住宿上限是多少？"):
        assert supplement_documents(question, baseline, read_relations=fail, retrieve=fail) == baseline
