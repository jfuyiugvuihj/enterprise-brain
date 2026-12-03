"""Resolve a dated employee reimbursement question from its applicable policy."""

from datetime import date, timedelta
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


def expense_date_question(question: str) -> tuple[bool, date | None]:
    if not (re.search(r"出差|差旅|报销", question)
            and re.search(r"最晚|截止|提交(?:期限|时限)", question)
            and re.search(r"发生|上周|上个月|上月|昨天|前天|我|这(?:笔|次)", question)):
        return False, None
    dates = set()
    for pattern in _EVENT_DATE:
        for match in pattern.finditer(question):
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
