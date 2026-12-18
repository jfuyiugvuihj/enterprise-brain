"""Resolve a dated employee reimbursement question from its applicable policy."""

from datetime import date, timedelta
from calendar import monthrange
import re


EXPENSE_DATE_REQUIRED = "请补充这笔差旅费用的具体发生日期。确认日期后，才能核对当时适用的制度和提交期限。"
_DATE = r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})(?:日)?(?!\d)"
_EVENT_DATE = (
    re.compile(rf"(?:发生(?:日期)?(?:是|于|在|为)?[：:]?|于)\s*{_DATE}"),
    re.compile(rf"{_DATE}\s*(?:我(?:的)?(?:在)?\s*)?(?:出差|发生)"),
)
_DATE_REPLY = re.compile(rf"\s*(?:(?:费用)?发生日期[：:]?\s*)?{_DATE}\s*[。.]?\s*")
_DEADLINE_CLAUSE = re.compile(
    r"(?:费用|差旅(?:费用)?)发生(?:之日)?后\s*(\d{1,3}|[一二两三四五六七八九十])\s*"
    r"个?\s*(自然日|工作日)\s*(?:内|以内)\s*(?:提交|提供)"
)
_DAY_NUMBERS = {**dict(zip("一二三四五六七八九十", range(1, 11))), "两": 2}
_POLICY_DAY = r'(?<!\d)(\d{4})(?:[-/]|[ \t]*年[ \t]*)(\d{1,2})(?:[-/]|[ \t]*月[ \t]*)(\d{1,2})(?!\d)(?:[ \t]*日)?'
_POLICY_RANGE = rf'{_POLICY_DAY}(?:\s*(?:至|到|~|～)\s*(?:{_POLICY_DAY}|(\d{{1,2}})日))?'
_OCCURRENCE_PERIOD = re.compile(
    rf'(?:费用)?发生(?:日期|期间|时间)?\s*(?:是|在|于|为)?\s*[:：]?\s*(?P<period>{_POLICY_RANGE})'
)
_MONTH = re.compile(r'(?<!\d)(20\d{2})(?:[-/]|年\s*)(\d{1,2})(?:月)?(?![\d/-])')
_EFFECTIVE = re.compile(r'生效(?:日(?:期)?|于|自|\s*[:：])|起(?:正式)?(?:生效|施行|执行)|(?:自|从|于)[^。]+(?:生效|施行)$')
_APPLICABLE = re.compile(r'适用(?:于|日期|时间|期间|期|范围)|发生日期自')
_EXCLUDED = re.compile(r'不适用|除外|排除')


def exact_date_bounds(text: str) -> tuple[date, date] | None:
    """Resolve one explicit day or range, including dates with a shared month."""
    match = re.search(_POLICY_RANGE, text)
    if (not match or re.search(_POLICY_DAY, text[match.end():])
            or re.match(r'\s*(?:至|到|~|～)\s*\d', text[match.end():])):
        return None
    try:
        start = date(*map(int, match.group(1, 2, 3)))
        end = (date(*map(int, match.group(4, 5, 6))) if match[4] else
               start.replace(day=int(match[7])) if match[7] else start)
        return (start, end) if start <= end else None
    except ValueError:
        return None


def policy_occurrence_bounds(text: str) -> tuple[date, date] | None:
    """Use a labeled occurrence date before considering the question's period."""
    labeled = {match.group('period') for match in _OCCURRENCE_PERIOD.finditer(text)}
    if labeled:
        return exact_date_bounds(next(iter(labeled))) if len(labeled) == 1 else None
    if re.search(r'提交(?:日期|期间|时间)', text):
        return None
    if re.search(_POLICY_DAY, text):
        return exact_date_bounds(text)
    months = set(_MONTH.findall(text))
    if len(months) != 1:
        return None
    year, month = map(int, months.pop())
    return (date(year, month, 1), date(year, month, monthrange(year, month)[1])) if 1 <= month <= 12 else None


def policy_occurrence_windows(excerpt: str) -> list[tuple[date, date]]:
    """Read occurrence windows from the authorized excerpt of one policy version."""
    effective = []
    applicable = []
    exclusions = []
    excerpt = re.sub(r'([:：])\s*\n\s*(?=\d{4})', r'\1', excerpt)
    for clause in re.split(r'[。！？；;，,\n]+|(?:且|并)(?=适用)', excerpt):
        is_effective = _EFFECTIVE.search(clause)
        is_applicable = _APPLICABLE.search(clause)
        is_excluded = _EXCLUDED.search(clause)
        if not any((is_effective, is_applicable, is_excluded)) or not re.search(_POLICY_DAY, clause):
            continue
        bounds = exact_date_bounds(clause)
        if bounds is None:
            return []
        start, end = bounds
        if is_excluded:
            if start == end:
                tail = re.search(_POLICY_RANGE, clause)
                suffix = clause[tail.end():].lstrip()
                if suffix.startswith(('起', '及以后')):
                    end = date.max
                elif suffix.startswith(('之后', '以后')):
                    if start == date.max:
                        continue
                    start, end = start + timedelta(days=1), date.max
                elif suffix.startswith(('及以前', '及之前')):
                    start = date.min
                elif suffix.startswith(('之前', '以前')):
                    if end == date.min:
                        continue
                    start, end = date.min, end - timedelta(days=1)
            exclusions.append((start, end))
        elif is_applicable:
            if re.search(r'提交(?:日期|时间)', clause) and '发生' not in clause:
                return []
            if start == end and re.search(r'起|之后|以后|发生日期自', clause):
                end = date.max
            applicable.append((start, end))
        elif is_effective:
            effective.append((start, end if start < end else date.max))
    if not effective and not applicable:
        return []
    first = max((start for start, _ in effective), default=date.min)
    last = min((end for _, end in effective), default=date.max)
    windows = [(max(start, first), min(end, last))
               for start, end in (applicable or [(date.min, date.max)])]
    for excluded_start, excluded_end in exclusions:
        retained = []
        for start, end in windows:
            if excluded_end < start or end < excluded_start:
                retained.append((start, end))
                continue
            if start < excluded_start:
                retained.append((start, excluded_start - timedelta(days=1)))
            if excluded_end < end:
                retained.append((excluded_end + timedelta(days=1), end))
        windows = retained
    return [(start, end) for start, end in windows if start <= end]


def expense_date_question(question: str) -> tuple[bool, date | None]:
    named_deadline = re.search(r"最晚|截止|提交(?:期限|时限)", question)
    if not named_deadline:
        # A named policy is a source reference, not evidence of a specific expense.
        question = re.sub(r"《[^》\r\n]+》", "", question)
        if not re.search(r"(?:几|多少)\s*个?\s*(?:自然日|工作日|天|日)\s*(?:之|以)?内\s*(?:提交|提供|递交)", question):
            return False, None
    if not re.search(r"出差|差旅|报销", question):
        return False, None
    matches = [match for pattern in _EVENT_DATE for match in pattern.finditer(question)]
    if named_deadline:
        concrete_expense = re.search(r"发生|上周|上个月|上月|昨天|前天|我|这(?:笔|次)", question)
    else:
        concrete_expense = matches or re.search(r"上周|上个月|上月|昨天|前天|这(?:笔|次)|我(?:的)?(?:出差|差旅|报销)", question)
    if not concrete_expense:
        return False, None
    dates = set()
    for match in matches:
        try:
            dates.add(date(*map(int, match.groups())))
        except ValueError:
            continue
    return True, next(iter(dates)) if len(dates) == 1 else None


def expense_date_reply(question: str) -> date | None:
    match = _DATE_REPLY.fullmatch(question)
    if match:
        try:
            return date(*map(int, match.groups()))
        except ValueError:
            pass
    return None


def expense_deadline_answer(event: date, applicable_documents: list[dict]) -> str:
    clauses = set()
    for document in applicable_documents:
        name = str(document.get("source_name") or "")
        version = str(document.get("version_id") or "")
        for clause in re.findall(r"[^。！？；\n]+[。！？；]?", str(document.get("excerpt") or "")):
            clause = clause.strip()
            found = _DEADLINE_CLAUSE.search(clause)
            if found and name and version:
                days, unit = found.groups()
                clauses.add((name, version, clause, days, unit))
    if len(clauses) != 1:
        return "目前无法确认费用发生当日适用的提交期限。请选用当时有效的制度版本，或向财务负责人核实。"

    name, version, clause, days, unit = clauses.pop()
    source = f"依据《{name}》第 {version} 版：\n\n> {clause}"
    if unit == "工作日":
        return f"{source}\n\n请按企业工作日历确认截止日期。"
    count = int(days) if days.isdigit() else _DAY_NUMBERS[days]
    deadline = event + timedelta(days=count)
    return f"最晚在 {deadline.year}年{deadline.month}月{deadline.day}日 提交。\n\n{source}"
