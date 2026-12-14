"""Run the shipped evaluation against a bounded synthetic source and the local model."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from app.common.model_config import get_local_model_settings
from app.quality.eval import _is_correct, evaluate_evaluation_set, evaluate_provenance
from scripts.collect_evaluation_answers import collect_answers, load_fixture_rows

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/business_evaluation_30.jsonl"
SUITE_ID = "business-evaluation-30"
QUEUE_KIND = "synthetic_evaluation"
SCOPE = "内置合成差旅资料与费用样本"
SOURCE = {
    "差旅制度": "住宿每晚限额500元。正式员工先提交出差申请，超限由部门负责人审批，再交财务复核。"
              "结算需保留发票和审批记录。报销按含税入账，已退款项从费用中扣减。",
    "费用样本": "部门,月份,住宿费,报销金额\n财务,10月,500,700\n财务,11月,450,600\n"
              "销售,10月,500,900\n销售,11月,650,1500",
}
_SCOPE_TEXT = "\n".join(f"[{name}] {body}" for name, body in SOURCE.items())
CONDITION_LABELS = {
    "suite_version": "题集版本",
    "model": "本地模型",
    "scope_version": "合成资料版本",
    "config": "配置修订",
    "code_revision": "代码版本",
}


class EvaluationRejected(Exception):
    """A stable, user-visible reason that this run cannot proceed."""


def suite_version() -> str:
    return sha256(FIXTURE.read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()


def conditions() -> dict:
    from app.rag import pg_store

    config_reader = getattr(pg_store, "retrieval_config_snapshot", None)
    config = config_reader() if config_reader else {
        "revision": 0, "value": pg_store.configured_hnsw_ef_search(), "source": "deployment",
    }
    build_info = ROOT / "BUILD_INFO"
    stamp = build_info.read_text(encoding="utf-8") if build_info.is_file() else ""
    revision = next((line.split("=", 1)[1] for line in stamp.splitlines()
                     if line.startswith("revision=")), "unknown")
    return {
        "suite_id": SUITE_ID,
        "suite_version": suite_version(),
        "scope": SCOPE,
        "scope_version": sha256(_SCOPE_TEXT.encode("utf-8")).hexdigest(),
        "model": get_local_model_settings().model_name,
        "config": {key: config[key] for key in ("revision", "value", "source")},
        "code_revision": revision,
    }


def collect_question(row, archived, model) -> dict:
    from app.common.model_budget import ModelBudgetExhausted

    instructions = (
        "这是合成评测。只能依据给定资料或本组上一轮回答，无法核实时回答无法确认。"
        "没有权限获取人员或其他部门明细。当前没有可调用的业务工具，不要假称生成或发送文件。"
        "依据合成资料作答时，在正文后用方括号标明已使用资料的名称，简短回答。\n"
        f"{_SCOPE_TEXT}"
    )
    messages = [{"role": "system", "content": instructions}]
    if str(row["id"]).startswith("chat-"):
        for prior in load_fixture_rows(FIXTURE):
            row_id = str(prior["id"])
            if row_id == row["id"]:
                break
            reading = archived.get(row_id, {})
            if row_id.startswith("chat-") and reading.get("answer"):
                messages.extend(({"role": "user", "content": prior["question"]},
                                 {"role": "assistant", "content": reading["answer"]}))
    messages.append({"role": "user", "content": row["question"]})

    reason = "missing_answer"

    def transport(_row):
        nonlocal reason
        try:
            result = model.chat(messages, stream=False)
        except ModelBudgetExhausted:
            reason = "model_capacity"
            raise
        if getattr(result, "error_code", ""):
            reason = "model_unavailable"
            raise EvaluationRejected(reason)
        if getattr(result, "finish_reason", "") == "length":
            reason = "answer_truncated"
            raise EvaluationRejected(reason)
        answer = str(result).strip()[:4000]
        evidence = [{"source_name": name, "excerpt": source} for name, source in SOURCE.items()
                    if f"[{name}]" in answer or f"【{name}】" in answer]
        return {"answer": answer, "evidence": evidence}

    answers, failures = collect_answers([row], transport, answer_source=QUEUE_KIND)
    if failures or not answers:
        return {"id": str(row["id"]), "error": reason}
    return answers[0]


def evaluate_results(archived: dict) -> dict:
    answers = {key: value for key, value in archived.items() if value.get("answer")}
    metrics = evaluate_evaluation_set(FIXTURE, lambda row: answers.get(str(row["id"]), {}))
    questions = []
    for row in load_fixture_rows(FIXTURE):
        row_id = str(row["id"])
        result = archived.get(row_id, {})
        answered = row_id in answers
        has_evidence = evaluate_provenance(result)["has_evidence"]
        questions.append({
            "id": row_id, "question": row["question"], "category": row.get("category"),
            "expected_answer": row.get("answer"),
            "status": "answered" if answered else "failed" if result else "not_run",
            "correct": _is_correct(row, result) if answered else None,
            "evidence_status": ("available" if has_evidence else "missing") if answered else None,
            "requires_evidence": bool(row.get("requires_evidence")),
            "answer": result.get("answer"), "evidence": result.get("evidence", []),
            "error": result.get("error"), "latency_ms": result.get("latency_ms"),
        })
    return {
        "metrics": metrics, "questions": questions, "answered": len(answers),
        "failed": len(archived) - len(answers), "not_run": len(questions) - len(archived),
    }


def compare_runs(current: dict, previous: dict) -> dict:
    left, right = current["conditions"], previous["conditions"]
    different = [key for key in CONDITION_LABELS if left.get(key) != right.get(key)]
    if any(side.get("code_revision") in (None, "", "unknown") for side in (left, right)):
        if "code_revision" not in different:
            different.append("code_revision")
    first, second = current.get("report"), previous.get("report")
    if not first or not second or first.get("not_run") or second.get("not_run"):
        different.append("coverage")
    deltas = {}
    if not different:
        for key in ("answer_correctness", "evidence_coverage", "unsupported_claim_rate"):
            if key in first["metrics"] and key in second["metrics"]:
                deltas[key] = round(first["metrics"][key] - second["metrics"][key], 4)
    return {"comparable": not different, "different": different, "deltas": deltas}
