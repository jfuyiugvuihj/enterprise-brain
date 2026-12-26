"""Expense approval pre-check.

Amounts are decimal values end to end; a missing policy standard stays missing
instead of being replaced by an invented threshold.
"""
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import os
import re

from fastapi import HTTPException

_DEFAULT_CURRENCY_ENV = "APP_DEFAULT_CURRENCY"
_TWO_PLACES = Decimal("0.01")


# Where a pre-check may obtain the standard an amount is compared against.
# ``explicit`` is the historical behaviour -- the caller states the number;
# ``auto_from_knowledge_base`` reads it out of the retrieved policy text, so the figure
# and its provenance both come from the server.
STANDARD_SOURCE_EXPLICIT = "explicit"
STANDARD_SOURCE_AUTO = "auto_from_knowledge_base"
STANDARD_SOURCES = (STANDARD_SOURCE_EXPLICIT, STANDARD_SOURCE_AUTO)

# Refusing a standard source is part of the answer, not a detail of the transport that
# asked, so the wording and the code are written once, here.
INVALID_STANDARD_SOURCE_CODE = "invalid_standard_source"
INVALID_STANDARD_SOURCE_MESSAGE = "standard_source must be explicit or auto_from_knowledge_base"


class IncompletePolicyHistory(Exception):
    """An authorized policy cannot be ruled in or out for the requested day."""


def resolve_standard_source(value, *, silent_default: str) -> str:
    """Resolve where a pre-check may get its standard, refusing a spelling that is not the contract.

    R75: this is the only place that answers it. Both transports -- the session route and
    ``/open`` -- call this, and ``silent_default`` is the only thing either of them may pass
    differently. Silence keeps a transport's own history: ``explicit`` on the session route,
    whose clients were written before the field existed and send a number expecting it used;
    ``auto_from_knowledge_base`` on the open platform, whose applications have no such
    history, so a body number that was never asked for is a caller bug rather than a policy.
    Everything else is one code path for both: ``str``, strip, fold case, test membership of
    ``STANDARD_SOURCES``, refuse a non-member with one stable code and one message. The fold
    covers spelling, never meaning -- ``auto`` is not ``auto_from_knowledge_base``, and a
    reading that blurred the two would compare against a figure the caller invented.
    """
    requested = str(value or "").strip().lower()
    if not requested:
        return silent_default
    if requested not in STANDARD_SOURCES:
        raise HTTPException(
            status_code=400,
            detail={
                "code": INVALID_STANDARD_SOURCE_CODE,
                "message": INVALID_STANDARD_SOURCE_MESSAGE,
            },
        )
    return requested


def to_decimal(value, *, field: str = "amount") -> Decimal:
    """Convert an input to Decimal without going through binary floating point."""
    if isinstance(value, Decimal):
        return value
    if value is None:
        raise ValueError(f"{field} is required")
    if isinstance(value, float):
        value = repr(value)
    try:
        return Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"{field} must be a decimal value") from exc


def default_currency() -> str:
    return (os.getenv(_DEFAULT_CURRENCY_ENV) or "CNY").strip() or "CNY"


def build_precheck(
    amount,
    standard,
    department: str,
    expense_type: str,
    evidence: list[str],
    *,
    currency: str | None = None,
) -> dict:
    """Compare one expense against an explicit policy standard.

    ``standard`` may be ``None``: the result is then explicitly unverifiable rather
    than silently treating the standard as zero.
    """
    amount = to_decimal(amount, field="amount")
    currency_code = (currency or default_currency()).strip() or "CNY"
    has_standard = standard is not None and str(standard).strip() != ""
    standard_value = to_decimal(standard, field="standard") if has_standard else None
    evidence_items = [str(item) for item in (evidence or []) if str(item).strip()]

    if standard_value is None:
        excess = None
        ratio = None
        status = "无法确认"
        risk = "unknown"
        recommendation = "补充制度标准来源后重新预审"
    else:
        if standard_value == 0:
            raise ValueError("standard must be greater than zero")
        excess = max(Decimal("0"), (amount - standard_value).quantize(_TWO_PLACES))
        ratio = ((amount - standard_value) / standard_value).quantize(Decimal("0.0001"))
        if not evidence_items:
            status = "无法确认"
            risk = "unknown"
            recommendation = "补充制度证据后提交人工审批"
        elif excess > 0:
            status = "需人工审批"
            risk = "high" if ratio >= Decimal("0.2") else "warning"
            recommendation = "提交部门负责人及财务复核"
        else:
            status = "金额未超过所给标准"
            risk = "low"
            recommendation = "仅比较金额，不代表全面合规；补齐原始凭证、业务用途、日期及真实批准材料后核验"

    return {
        "department": str(department or ""),
        "expense_type": str(expense_type or ""),
        "amount": amount,
        "standard": standard_value,
        "currency": currency_code,
        "excess_amount": excess,
        "excess_ratio": ratio,
        "risk_level": risk,
        "status": status,
        "approved": False,
        "recommendation": recommendation,
        "evidence": evidence_items,
    }


def precheck_payload(result: dict, *, requested_by: str = "") -> dict:
    """Serialize a pre-check as JSON-safe values, keeping money as decimal strings."""
    payload = dict(result)
    for key in ("amount", "standard", "excess_amount", "excess_ratio"):
        value = payload.get(key)
        payload[key] = None if value is None else str(value)
    if requested_by:
        payload["requested_by"] = requested_by
    return payload

_AMOUNT_PATTERN = re.compile(
    r"(?:(?P<label>报销金额|申请金额|金额|费用|花费|报销|￥|¥|人民币)\s*(?:为|是|[:：])?\s*)?"
    r"(?P<value>\d+(?:[.,]\d+)*)\s*(?P<unit>万元|万|元|块|CNY|RMB|人民币)?", re.I
)
_STANDARD_PATTERNS = (
    re.compile(r"(?:上限|标准|不得超过|不超过|限额|最高)[^0-9]{0,12}(\d+(?:\.\d+)?)\s*(万元|元|块|CNY|RMB)", re.I),
    re.compile(r"(\d+(?:\.\d+)?)[^0-9]{0,6}(?:元/晚|元每晚|元\/晚)"),
)
_EXPENSE_TYPES = {
    "住宿费": ("住宿", "酒店", "宾馆"),
    "差旅费": ("差旅", "出差"),
    "交通费": ("交通", "打车", "机票", "高铁"),
    "餐饮费": ("餐饮", "餐费", "招待"),
}


def parse_expense_request(question: str) -> dict:
    """Extract the expense amount and type the caller actually stated.

    Only explicit decimal amounts are accepted; ambiguous wording returns ``None``
    instead of guessing a business figure.
    """
    text = str(question or "")
    amount = None
    for match in _AMOUNT_PATTERN.finditer(text):
        if re.search(r"(?:标准|限额|上限|预算|不超过|最高)(?:金额)?\s*(?:为|是|[:：])?\s*$", text[:match.start("value")]):
            continue
        raw = match.group("value").replace(",", "")
        unit = match.group("unit") or ""
        if not match.group("label") and (not unit or unit == "万"):
            continue
        try:
            value = Decimal(raw) * (Decimal("10000") if "万" in unit else Decimal("1"))
        except InvalidOperation:
            continue
        if match.group("label"):
            amount = value
            break
        if amount is None:
            amount = value
    expense_type = next(
        (name for name, keywords in _EXPENSE_TYPES.items() if any(keyword in text for keyword in keywords)),
        "",
    )
    return {"amount": amount, "expense_type": expense_type}


def _standard_amounts(excerpt: str, expense_terms: tuple[str, ...] = ()) -> set[Decimal]:
    candidates = set()
    for sentence in re.split(r'[。；;\n]', str(excerpt or '')):
        has_approval = re.search(r'审批|批准|审核|签字', sentence)
        for clause in re.split(r'，|(?<!\d),|,(?!\d)', sentence):
            if expense_terms and not any(term in clause.casefold() for term in expense_terms):
                continue
            if has_approval and (
                re.search(r'审批|批准|审核|签字', clause)
                or not re.search(r'上限|标准|限额|最高', clause)
            ):
                continue
            for pattern in _STANDARD_PATTERNS:
                for match in pattern.finditer(clause):
                    try:
                        value = Decimal(match.group(1))
                        if match.lastindex == 2 and match.group(2) == '万元':
                            value *= Decimal('10000')
                    except InvalidOperation:
                        continue
                    if value > 0:
                        candidates.add(value)
    return candidates


def extract_standard(excerpts: list[str]) -> Decimal | None:
    """Read a single unambiguous monetary standard from the retrieved policy text."""
    candidates = {value for excerpt in excerpts or [] for value in _standard_amounts(excerpt)}
    # Distinct amounts may belong to different cities, roles or versions. Without
    # those conditions, choosing the smallest amount invents a binding standard.
    return next(iter(candidates)) if len(candidates) == 1 else None


def _city_name(value: str) -> str:
    return value.strip().removesuffix("市")


def _lodging_limits(text: str) -> list[tuple[set[str], set[Decimal], bool]]:
    """Keep the city and the amount together, including elided subjects after a comma."""
    limits = []
    for sentence in re.split(r"[。！？\n]", text):
        lodging = False
        for clause in re.split(r"[，,；;]", sentence):
            clause = re.sub(r"\s+", "", clause)
            if re.search(r"交通|车费|伙食|餐费|餐补|补助", clause):
                lodging = False
                continue
            direct = re.search(r"住宿|酒店|宾馆", clause)
            if direct:
                lodging = True
            if not lodging or not (direct or re.search(r"每晚|元/晚", clause)):
                continue
            amounts = _standard_amounts(clause)
            if not amounts:
                continue
            # Only bind whole place names. Never match a suffix of another city or
            # transfer a clause to a city whose name is absent from that clause.
            prefix = re.split(r"住宿|酒店|宾馆|每人|每晚", clause, maxsplit=1)[0]
            prefix = re.sub(r"^(?:出差前往|出差至|出差到|在|赴)", "", prefix).removesuffix("的")
            if not prefix or prefix in {"员工", "出差", "员工出差", "因公出差", "差旅", "报销", "出差人员"}:
                cities = set()
            else:
                cities = {_city_name(item) for item in re.split(r"、|和|及|与|或", prefix) if item}
            nightly = bool(re.search(r"每晚|每夜|元[/／](?:人[/／])?[晚夜]", clause))
            if re.search(r"每(?:次|月|年|周|天|日|趟|间)|元[/／](?:月|次|间)|合计|总额|累计", clause):
                nightly = False
            limits.append((cities, amounts, nightly))
    return limits


_STANDARD_QUERY_SUFFIX = "标准 上限 限额"


def match_expense_type(text: str) -> str:
    """Canonical expense type for free wording, or "" when the alias table matches nothing.

    The caller names an expense however it likes and the retrieval query passes that
    wording through, so the conclusion states separately which category was actually
    recognised. No category is implied for wording the table does not know.
    """
    value = str(text or "")
    return next(
        (name for name, keywords in _EXPENSE_TYPES.items() if any(keyword in value for keyword in keywords)),
        "",
    )


def requested_expense_standard(question: str) -> str:
    """Only narrow a single-category policy lookup, never a mixed or actuals question."""
    if (not re.search(r"上限|标准|限额|最高|每晚|每次能报|能报多少|全额报销|能全报|可以全报", question)
            or re.search(r"台账|明细|凭证|票据|发票|汇总|合计|实际|超标|超额|对照|核查|对比|比较|差异|审批|提交|报表|预算", question)):
        return ""
    matches = [name for name, aliases in _EXPENSE_TYPES.items()
               if name != "差旅费" and any(word in question for word in aliases)]
    return matches[0] if len(matches) == 1 else ""


def expense_standard_passages(question: str, category: str, hits: list[dict], principal) -> list[dict]:
    """Keep the actual clauses, including multiple city tiers, rather than a selected amount."""
    from app.agents.policy_deadlines import policy_occurrence_bounds, policy_occurrence_windows

    terms = _EXPENSE_TYPES[category]
    bounds = policy_occurrence_bounds(question)
    rows = _precheck_policy_versions(hits, principal, expand_history=bool(bounds), lodging=category == "住宿费")
    selected = []
    for row in rows:
        text = str(row.get("content") or "")
        if not _standard_amounts(text, terms):
            continue
        if bounds and not any(first <= bounds[0] and last >= bounds[1]
                              for first, last in policy_occurrence_windows(text)):
            continue
        selected.append(row)
    # Overlapping editions of the same file cannot establish one applicable version.
    versions = {}
    for row in selected:
        versions.setdefault(row.get("source"), set()).add(row.get("document_version_id"))
    return [] if any(len(ids) > 1 for ids in versions.values()) else selected


def retrieve_expense_hits(query: str, principal, top_k: int) -> list[dict]:
    """Ask the shared retrieval pipeline for the policy chunks this principal may read.

    Deliberately swallows nothing: the index holding no such rule and the index being
    unaskable are different answers, and only the first one may turn into an
    unverifiable conclusion.
    """
    from app.agents import tools as agent_tools
    from app.rag.retrieval_pipeline import TIER_FAST

    # The form supplies one expense type and this lookup supplies the policy terms.
    found, _rewritten = agent_tools._get_pipeline().search_for_principal(
        query, principal, top_k=top_k, tier=TIER_FAST
    )
    return list(found)


def _verify_daily_limit(text: str, terms: tuple[str, ...]) -> None:
    for clause in re.split(r"[。；;，,\n]", text):
        amounts = _standard_amounts(clause, terms)
        if not amounts:
            continue
        if (not re.search(r"每天|每日|单日|按日|日(?:限额|上限|标准)|元\s*[/／]\s*(?:人[/／]?)?[天日]", clause)
                or re.search(r"每[次月年周趟]|元[/／][次月年周趟]", clause)):
            raise IncompletePolicyHistory("制度未明确按日限额，请人工核对。")
        if any(value.adjusted() > 15 or value.as_tuple().exponent < -2 for value in amounts):
            raise IncompletePolicyHistory("制度中的限额金额需人工核对。")


def resolve_standard_from_knowledge_base(
    expense_type: str,
    principal,
    *,
    search=None,
    top_k: int = 3,
    expense_date: date | None = None,
    include_details: bool = False,
    require_complete_history: bool = False,
    lodging_city: str = "",
    amount_per_person_night: bool = False,
) -> dict:
    """Read the binding standard out of the knowledge base instead of out of the request.

    One algorithm with the approval worker: retrieve the policy text this principal is
    allowed to see, then accept only one unambiguous limit. The
    returned ``standard`` is ``None`` when no passage states one, and the caller reports a
    missing standard instead of substituting a number, a default, or a value from the
    request. ``search`` is the retrieval seam a test injects.
    """
    expense = str(expense_type or "").strip()
    if not expense:
        return {"standard": None, "evidence": [], "matched_expense_type": ""}
    lodging = bool(re.fullmatch(r"(?:[\u4e00-\u9fff]{2,16}的?)?(?:住宿费?|酒店(?:住宿)?费?|宾馆费?)", expense))
    city = _city_name(lodging_city)
    if lodging:
        inferred = re.fullmatch(r"(.+?)(?:的)?(?:住宿费?|酒店费?|宾馆费?)", expense)
        prefix = _city_name(inferred[1]) if inferred else ""
        if prefix and prefix not in {"出差", "差旅", "酒店", "因公出差", "宾馆"}:
            if city and city != prefix:
                return {"standard": None, "evidence": [], "matched_expense_type": "住宿费",
                        "lodging_notice": "费用类型和住宿城市不一致，请核对后重新自查。"}
            city = prefix
        expense = "住宿费"
    terms = next(
        (aliases for category, aliases in _EXPENSE_TYPES.items() if expense in (category, *aliases)),
        (expense.casefold(),),
    )
    if require_complete_history:
        if not include_details or not expense_date:
            raise ValueError("dated policy lookup requires a date and version details")
        # The current vector index can neither recall superseded clauses nor prove
        # that another applicable policy wasn't ranked below the last hit.
        rows = []
    else:
        reader = search or retrieve_expense_hits
        query = f"{expense} {_STANDARD_QUERY_SUFFIX}"
        hits = reader(query, principal, top_k=top_k if expense_date is None else max(top_k, 12)) or []
        rows = [hit if isinstance(hit, dict) else {"content": str(hit)} for hit in hits]
    if include_details:
        rows = _precheck_policy_versions(rows, principal, expand_history=expense_date is not None,
                                         lodging=lodging, require_complete=require_complete_history)
    date_status = None
    if expense_date is not None:
        from app.agents.policy_deadlines import policy_occurrence_windows

        versions = {}
        for position, row in enumerate(rows):
            if row.get("source"):
                version = row.get("index_version_id") or row.get("document_version_id")
                identity = (row["source"], version or position)
                versions.setdefault(identity, []).append(row)
        matches = []
        for chunks in versions.values():
            texts = [str(chunk.get("content") or "") for chunk in chunks]
            has_amount = any(_standard_amounts(text, terms) for text in texts)
            if not has_amount and not require_complete_history:
                continue
            text = "\n".join(texts)
            if not has_amount and not any(term in text for term in terms):
                continue
            windows = policy_occurrence_windows(text)
            if require_complete_history and not windows:
                raise IncompletePolicyHistory("制度未明确适用日期，请人工核对。")
            if any(start <= expense_date <= end for start, end in windows):
                if require_complete_history:
                    if not has_amount:
                        raise IncompletePolicyHistory("适用制度未明确费用限额，请人工核对。")
                    _verify_daily_limit(text, terms)
                matches.append(chunks)
        date_status = {0: "no_applicable_policy", 1: "matched"}.get(len(matches), "overlapping")
        rows = matches[0] if len(matches) == 1 else []

    candidates: set[Decimal] = set()
    evidence: list[str] = []
    references: list[dict] = []
    all_versioned = True
    limits = []
    for row in rows:
        amounts = _standard_amounts(str(row.get("content") or ""), terms)
        if not amounts:
            continue
        if lodging:
            limits.extend(_lodging_limits(str(row.get("content") or "")))
        candidates.update(amounts)
        source = str(row.get("source") or "unknown")
        chunk = str(row.get("chunk_index", "")).strip()
        entry = f"{source} chunk={chunk}" if chunk else source
        if entry not in evidence:
            evidence.append(entry)
        if include_details:
            if row.get("document_version_id") and source != "unknown":
                item = {"filename": source, "version": int(row["document_version_id"])}
                if item not in references:
                    references.append(item)
            else:
                all_versioned = False

    details = {}
    if lodging and any(cities for cities, _, _ in limits):
        candidates = set()
        if not city:
            details["lodging_notice"] = "制度按城市分档，请补充住宿城市。"
        elif not amount_per_person_night:
            details["lodging_notice"] = "请确认填写的是每人每晚的金额。"
        elif not expense_date:
            details["lodging_notice"] = "请补充费用发生日期，再核对适用版本。"
        elif any(city in cities and not nightly for cities, _, nightly in limits):
            details["lodging_notice"] = "这座城市的制度未明确每人每晚限额，不能直接按单晚比较，请核对原文。"
        else:
            candidates = {amount for cities, amounts, _ in limits if city in cities for amount in amounts}
            if not candidates:
                details["lodging_notice"] = (
                    f"本次查到的制度未列出{city}的住宿限额，其他标准是否适用请向财务核实。"
                    if any(not cities for cities, _, _ in limits) else
                    f"本次查到的制度未列出{city}的住宿限额，也未找到通用限额。请向财务核实，不能据此判断是否超标。"
                )
            elif len(candidates) > 1 or any(not cities for cities, _, _ in limits):
                candidates = set()
                details["lodging_notice"] = "有多项可能适用的住宿标准，请打开制度核对具体条件。"
    elif lodging and amount_per_person_night and any(not nightly for _, _, nightly in limits):
        candidates = set()
        details["lodging_notice"] = "制度未明确每人每晚限额，请核对原文。"
    if lodging and city:
        details["lodging_city"] = city
        details["amount_per_person_night"] = amount_per_person_night
    if include_details:
        from app.agents.policy_deadlines import expense_deadline_answer

        details["policy_documents"] = references
        details["policy_reference_complete"] = all_versioned
        if expense_date is not None:
            applicable = [
                {"source_name": row["source"], "version_id": str(row["document_version_id"]), "excerpt": row["content"]}
                for row in rows if row.get("document_version_id") and row.get("source")
            ]
            details["policy_deadline"] = expense_deadline_answer(expense_date, applicable)
    return {
        # Conflicting passage values require applicability details, not a minimum.
        "standard": next(iter(candidates)) if len(candidates) == 1 else None,
        "evidence": evidence,
        "matched_expense_type": match_expense_type(expense_type),
        **({"policy_date_status": date_status} if date_status else {}),
        **details,
    }


def _precheck_policy_versions(rows, principal, *, expand_history, lodging=False, require_complete=False):
    from pathlib import Path

    from app.common.policy import authorization_decision
    from app.documents.catalog import current_documents, list_document_versions
    from app.rag.filters import resolve_document_retrieval_scope
    from app.rag.indexing import default_metadata_path, read_index_metadata
    from app.rag.loader import load_document, load_txt

    indexed_versions = ()
    if rows:
        try:
            indexed_versions, _ = read_index_metadata(default_metadata_path())
        except (OSError, ValueError, TypeError):
            pass
    by_index = {version.index_version_id: version.source_version_id for version in indexed_versions}
    scope = resolve_document_retrieval_scope(principal)
    names = list(dict.fromkeys(row.get("source") for row in rows if row.get("source")))
    historical = []
    expanded = set()

    def readable(version):
        return scope.allows(version) and authorization_decision(
            principal, {**version, "resource_type": "document"}, require_resource_scope=True,
        ).allowed

    # An optional operator-owned list prevents unrelated uploads from deciding which
    # rules are considered. A missing or unreadable listed file invalidates the result.
    configured = os.environ.get("EXPENSE_POLICY_FILENAMES_JSON")
    selected = None
    if require_complete and configured is not None:
        try:
            entries = json.loads(configured)
            if not isinstance(entries, list) or not entries or not all(
                isinstance(x, str) and x.strip() and Path(x).suffix.lower() in {".txt", ".md"}
                for x in entries
            ):
                raise ValueError
            selected = set(entries)
        except (ValueError, RecursionError) as exc:
            raise IncompletePolicyHistory("制度目录配置无效，请联系管理员核对。") from exc

    def visible_policies():
        # Resolve current access first: an old edition can never reopen a revoked file.
        visible = {}
        for current in current_documents():
            name = current.get("filename") or ""
            if selected is not None and name not in selected:
                continue
            if not readable(current) or current.get("index_status") == "excluded":
                continue
            if Path(name).suffix.lower() not in {".txt", ".md"}:
                if re.search(r"交通|差旅|出差|报销|费用|制度|政策|travel|expense|policy|transit", name, re.I):
                    raise IncompletePolicyHistory("仅支持文本制度，其他格式的历史版本请人工核对。")
                continue
            if current.get("index_status") != "indexed":
                raise IncompletePolicyHistory("制度的索引状态未确认，请人工核对。")
            visible[name] = current["version"]
        if selected is not None and set(visible) != selected:
            raise IncompletePolicyHistory("无法完整核对指定制度，请人工复核。")
        return visible

    if expand_history:
        root = Path(os.getenv("DOCUMENTS_DIR", "./documents")).resolve()
        if require_complete:
            current_versions = visible_policies()
            names = list(current_versions)
        elif lodging:
            # A present-day vector hit can rank below unrelated recent rules or
            # never mention a receipt date covered only by an earlier edition.
            # Use the same authorized current titles and then check each edition.
            for current in current_documents():
                name = current.get("filename") or ""
                if (name not in names and re.search("住宿|酒店|宾馆|出差|差旅", name)
                        and re.search("制度|办法|标准|细则|规定|政策", name)
                        and current.get("index_status") == "indexed" and readable(current)):
                    names.append(name)
        for name in names:
            suffix = Path(name).suffix.lower()
            if suffix not in {".txt", ".md"}:
                continue
            versions = list_document_versions(name, limit=20)
            if require_complete:
                latest = current_versions[name]
                if latest > 20 or latest < 1 or [v["version"] for v in versions] != list(range(latest, 0, -1)):
                    raise IncompletePolicyHistory("制度版本缺失或超过可核对的 20 版，请人工核对。")
                if any(v.get("index_status") != "indexed" for v in versions):
                    raise IncompletePolicyHistory("无法核实全部制度版本，请人工核对。")
            elif versions and not readable(versions[0]):
                expanded.add(name)
                continue
            for version in versions:
                path = Path(version.get("storage_path") or "").resolve()
                if (not readable(version) or version.get("parse_status") != "ready"
                        or path.suffix.lower() != suffix or not path.is_relative_to(root)):
                    if require_complete:
                        raise IncompletePolicyHistory("无法核实制度原件，请人工核对。")
                    continue
                try:
                    if path.stat().st_size > 128 * 1024:
                        if require_complete:
                            raise IncompletePolicyHistory("制度原件过大，请人工核对。")
                        continue
                    content = load_txt(str(path)) if require_complete else load_document(str(path))
                    if require_complete and not content.strip():
                        raise IncompletePolicyHistory("制度原件为空，请人工核对。")
                except (OSError, ValueError):
                    if require_complete:
                        raise IncompletePolicyHistory("制度原件无法读取，请人工核对。") from None
                    continue
                historical.append({
                    "source": name, "document_version_id": str(version["version"]), "content": content,
                    "locator": {"line": 1, "line_end": len(content.splitlines())},
                    **{key: version[key] for key in ("department", "classification", "visibility") if key in version},
                })
                expanded.add(name)
        if require_complete and visible_policies() != current_versions:
            raise IncompletePolicyHistory("核对期间制度版本或权限已更改，请重新核对。")
    for row in rows:
        name = row.get("source")
        if name in expanded:
            continue
        known = str(row.get("document_version_id") or "")
        coordinate = str(by_index.get(row.get("index_version_id"), ""))
        if known.isdecimal() and int(known) > 0:
            version_id = known
        elif name and coordinate.startswith(name + "|v") and coordinate[len(name) + 2:].isdecimal():
            version_id = coordinate[len(name) + 2:]
        else:
            version_id = ""
        historical.append({**row, "document_version_id": version_id})
    return historical
