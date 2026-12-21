"""Task-specific presentation over the existing version, calculation and evidence records."""
from __future__ import annotations

from datetime import date
import re

from app.agents.policy_deadlines import exact_date_bounds, policy_occurrence_bounds, policy_occurrence_windows
from app.agents.table_audits import table_audit_intent
from app.agents.weekly_change import weekly_question


DATE_RANGE = r'\d{4}[-/]\d{1,2}[-/]\d{1,2}\s*(?:至|到|~|～)\s*\d{4}[-/]\d{1,2}[-/]\d{1,2}'
STATISTIC = r'合计|总额|总计|记录数|平均|均值|中位数|标准差|方差|分位|排序|排名|预算'
POLICY_INTENT = r'制度|规定|凭证|审批要求|提交(?:期限|时限)|政策'
EXPLANATION_INTENT = r'为什么|原因|解释.*(?:增长|变化|下降)'
TARGETED_EDIT = re.compile(r'第?([一二两三四五六七八九十\d]+)(?:题|项|问)[^。；;\n]*?(?:改为|改成|修改为)(.+)')
_BARE_PAYMENT_STATUS = r'状态(?:为|是|仅包含|包含)(?:已批准|已支付|待审批|已驳回)(?:或(?:已批准|已支付|待审批|已驳回))*(?:的?记录)?'
REPORT_TITLE = re.compile(r'标题\s*(?:为|是|[:：])?\s*[「《“"]([^」》”"\r\n]{1,80})[」》”"]')


def receipt_deadline_unit(question: str, filename: str) -> str:
    question = question.removeprefix(f"仅依据以下文件《{filename}》回答：\n")
    intent = question.replace(f"《{filename}》", "").strip()
    match = re.fullmatch(
        r"(?:(?:只|仅)?(?:根据|依据|按|参照)\s*(?:回答)?\s*[：:]\s*)?"
        r"费用发生后\s*(?:几|多少)\s*个?\s*(工作日|自然日|天)\s*(?:内|以内)"
        r"\s*(?:提交|提供)原始凭证[？?。]?(?:\s*请引用原文[。.]?)?",
        intent,
    )
    return match[1] if match else ""


def receipt_deadline_clause(question: str, filename: str, documents: list[dict]) -> str:
    deadline_unit = receipt_deadline_unit(question, filename)
    if not deadline_unit:
        return ""
    unit = re.escape(deadline_unit)
    pattern = rf"费用发生后\s*[0-9一二三四五六七八九十百两]+\s*个?\s*{unit}\s*(?:内|以内)\s*(?:提交|提供)原始凭证"
    clauses = {
        clause.strip()
        for document in documents
        if document.get("source_name") == filename
        for clause in re.findall(r"[^。！？；\n]+[。！？；]?", str(document.get("excerpt") or ""))
        if re.search(pattern, clause)
    }
    return next(iter(clauses)) if len(clauses) == 1 else ""


def quoted_receipt_deadline(question: str, filename: str, documents: list[dict]) -> str:
    """Quote an unambiguous receipt deadline from the requested document."""
    clause = receipt_deadline_clause(question, filename, documents)
    return f"依据《{filename}》的原文：\n\n> {clause}" if clause else ""


# A bare 别 needs a clause boundary or a preceding request word. An explicit
# action can also follow it inline, unless 别 belongs to 类别、级别 or 分别.
BIE_OUTPUT_NEGATION = (
    r"(?:(?<!\w)|(?<=[请也并且先暂就都再]))别"
    r"|(?<![类级分])别(?=(?:再)?(?:生成|制作|导出|下载|画|绘制|查询|检索))"
)


def output_constraints(question: str, *, empty_data: bool = False) -> tuple[str, set[str]]:
    """Remove explicit coordinated refusals from intent, retaining the refused actions."""
    output = r"(?:柱状图|折线图|饼图|图表|图|PDF(?:报告)?|报告|简报)"
    lookup = r"(?:查询|检索)(?:资料|文档|知识库)"
    pattern = (rf"(?:不要|不必|不需要|不需|无需|无须|不|{BIE_OUTPUT_NEGATION})(?:再)?(?:{lookup}\s*(?:或者|以及|或|和|、|及|与)\s*)?(?:生成|制作|导出|下载|画|绘制)?\s*"
               rf"{output}(?:\s*(?:或者|以及|或|和|、|及|与)\s*{output})*")
    prohibited = set()

    def remove(match):
        prefix = re.split(r'[；;。\n]', question[:match.start()])[-1]
        conditional = re.search(r'(?:如果|若|当).*?(?:为空|0行|没有记录|无数据|没有数据)|为空时', prefix)
        if conditional and not empty_data:
            return ''
        text = match.group().lower()
        if '图' in text:
            prohibited.add('chart')
        if re.search(r'pdf|报告|简报', text):
            prohibited.add('export')
        return ''

    return re.sub(pattern, remove, question, flags=re.I), prohibited


def is_plain_monthly_amount_report(question: str) -> bool:
    """Recognize an explicit one-table group sum followed by one chart-free PDF."""
    intent, prohibited = output_constraints(question)
    if prohibited != {'chart'}:
        return False
    return bool(re.fullmatch(
        r'\s*(?:请)?\s*20\d{2}[-年](?:0?[1-9]|1[0-2])月?\s*'
        r'按(?:类别|部门|状态|项目)\s*(?:汇总|合计|统计)(?:费用)?金额\s*[（(]元[）)]\s*'
        r'[，,；;。]\s*(?:并|再)?(?:请)?(?:导出|生成)\s*一份\s*PDF\s*(?:报告|简报)?'
        r'(?:[，,]\s*标题\s*(?:为|是|[:：])?\s*[「《“"][^」》”"\r\n]{1,80}[」》”"])?'
        r'[\s，,；;。]*',
        intent, re.I,
    ))


def is_plain_weekly_sales_report(question: str) -> bool:
    intent, prohibited = output_constraints(question)
    if prohibited != {'chart'}:
        return False
    return bool(re.fullmatch(
        r'\s*20\d{2}-\d{2}-\d{2}\s*至\s*20\d{2}-\d{2}-\d{2}\s*[，,]\s*'
        r'按(?:区域|部门)\s*(?:汇总|合计|统计)\s*净销售额\s*[（(]元[）)]\s*'
        r'(?:[，,]\s*同时给出合计和记录数)?[。；;，,]\s*'
        r'(?:导出|生成)\s*一份\s*PDF\s*[，,]\s*标题是「经营周报 20\d{2}-\d{2}-\d{2}」[\s，,。]*',
        intent, re.I,
    ))


def group_label_order(question: str) -> tuple[str, tuple[str, bool] | None]:
    """Separate a display order on an existing grouping from the calculation."""
    match = re.search(
        r"(?<=[。；;\n])\s*表格\s*(?:请\s*)?按\s*([^\W]+?)\s*(升序|降序)?\s*排序"
        r"(?=\s*(?:[。！？；;\n.!]|$))",
        question,
    )
    if not match:
        return question, None
    groups = re.findall(r"按\s*([^\W]+?)\s*(?:分组|汇总|合计|统计)", question[:match.start()])
    for group in groups:
        if match[1] in (group, f"{group}名称"):
            return question[:match.start()] + question[match.end():], (group, match[2] == "降序")
    return question, None


_WHOLE_ROW_DEDUP = re.compile(
    r'(?:^|[，,；;。\n])\s*(?:请\s*)?(?:先\s*)?(?:仅\s*)?(?:将|把|对|按)?\s*'
    r'(?:整行|(?:内容|所有列|全部字段|整行)?完全相同的?(?:行|记录|数据行))\s*(?:进行)?去重'
    r'(?=\s*(?:后(?!前)|再|[，,；;。\n]|$))'
)


def whole_row_dedup_requested(question: str) -> bool:
    """Only an unambiguous instruction to remove identical rows, never a key-based filter."""
    return bool(_WHOLE_ROW_DEDUP.search(question) and question.count('去重') == 1
                and not re.search(r'是否|不要|无需|不应|不做|不得|避免|请勿|去重前|前后对比', question))


def requires_query_calculation(question: str) -> bool:
    intent, _ = output_constraints(question)
    intent, _ = group_label_order(intent)
    if table_audit_intent(intent):
        return False
    if whole_row_dedup_requested(intent):
        intent = _WHOLE_ROW_DEDUP.sub('', intent)
    return bool(re.search(r'(?:乘以?|除以|[×÷*])\s*[-+]?\d|同比|环比|预算|预测|SQL|相关性|中位|标准差|方差|分位|去重|唯一|排序|降序|升序|排名|排行|前\s*[\d一二三四五六七八九十]+', intent, re.I))


def table_summary_intent(question: str, *, contextual: bool = False) -> bool:
    intent, _ = output_constraints(question)
    by_group = re.search(r'按[^，,。；;\n]{1,18}?(?:(?:分别计算|分组计算)[^。；;\n]+?占比|(?:对比|比较)[^。；;\n]+)', intent)
    return bool((contextual or by_group or weekly_question(intent) or table_audit_intent(intent)
                 or re.search(r'按.+?(?:汇总|合计|统计)|合计|总计|统计|多少|平均|均值|记录数|总数|报告|简报', intent))
                and not requires_query_calculation(intent))


def report_delivery(question: str) -> str:
    """Delivery intent never grants an export that the user explicitly prohibited."""
    intent, prohibited = output_constraints(re.sub(r'《[^》]*》', ' ', question))
    if 'export' in prohibited or not re.search(r'PDF|报告|简报', intent, re.I):
        return ''
    if re.search(r'(?:分别|各自|逐(?:题|项|问)).{0,6}(?:生成|导出)|每(?:题|项|问).{0,12}(?:一份|生成|导出)', intent):
        return 'separate'
    if re.search(r'一(?:份|个)(?:含图|带图)?\s*(?:PDF|报告|简报)', intent, re.I):
        return 'combined'
    return 'ambiguous'


def _output_tail(text: str) -> bool:
    tail = output_constraints(REPORT_TITLE.sub("", text))[0].strip(' \n，,。；;：:')
    field = r'(?:统计期间|期间|合计|记录数|数据来源|来源版本|来源|明细)'
    return not tail or bool(re.fullmatch(
        r'(?:请)?(?:(?:把|将)(?:以上|上述)(?:[一二两三四五六七八九十\d]+项)?'
        r'(?:结果|问题)(?:合并|汇总)(?:成|为)|(?:按每(?:题|项|问)\s*)?(?:分别|各自|逐题)?(?:生成|导出))'
        r'(?:[一二两三四五六七八九十\d]+份)?(?:含图|带图)?\s*PDF(?:\s*(?:报告|简报))?'
        rf'(?:[，,]\s*每份(?:只|仅)?(?:写|列出|展示|包含|保留)(?:[该本]题的?)?'
        rf'{field}(?:\s*(?:、|和|及|以及)\s*{field})*)?', tail, re.I))


def _without_output_tail(item: str) -> str:
    for boundary in re.finditer(r"[？?。；;\n]+", item):
        if _output_tail(item[boundary.end():]):
            return item[:boundary.start()]
    return item


def question_items(question: str) -> list[tuple[str, str]]:
    """Recognize explicit question boundaries, without inventing missing subquestions."""
    markers = list(re.finditer(r'[①②③④⑤⑥⑦⑧⑨⑩]|(?<!\d)(?:10|[1-9])[.、)）](?=\s|[\u4e00-\u9fff])', question))
    if len(markers) >= 2:
        parts = [(marker.group(), question[marker.end():markers[i + 1].start() if i + 1 < len(markers) else len(question)])
                 for i, marker in enumerate(markers)]
    elif markers:
        return []
    else:
        clauses = re.split(r'[？?]', question)
        if not 3 <= len(clauses) <= 11 or not _output_tail(clauses[-1]):
            return []
        parts = list(zip('①②③④⑤⑥⑦⑧⑨⑩', clauses[:-1]))
    result = []
    for label, item in parts:
        result.append((label, _without_output_tail(item).strip(' \n：:；;。？?')))
    return result if all(item for _, item in result) else []


def report_count_conflict(question: str, count: int) -> bool:
    match = re.search(r'([一二两三四五六七八九十\d]+)份', question)
    if report_delivery(question) != 'separate' or not match:
        return False
    number = int(match[1]) if match[1].isdigit() else dict(zip('一二三四五六七八九十', range(1, 11))).get(match[1], 2)
    return number not in (1, count)


def turn_clarification(state: dict) -> str:
    context = state.get('task_context') or state.get('data_context') or {}
    if context.get('clarification'):
        return context['clarification']
    latest = next((str(m.content or '') for m in reversed(state.get('messages') or [])
                   if type(m).__name__ == 'HumanMessage'), '')
    if context.get('report_body') or latest.startswith('请将以下已完成的分析原文排版导出'):
        return ''
    question = context.get('analysis_question') or context.get('query') or latest
    items = question_items(question)
    if "explain_request" in context:
        from app.agents.analysis_checks import NO_BASIS
        return NO_BASIS
    if state.get("data_filename") and not items and not context.get('metric_binding') and not context.get('alert_id'):
        from app.agents.analysis_checks import needs_definition, NO_BASIS
        if (not state.get('document_selection') and not state.get('task_context')
                and is_result_explanation(context.get("execution_question") or latest)):
            return NO_BASIS
        if reason := needs_definition(question):
            return reason
    if not items and not state.get('data_filename'):
        from app.agents.policy_deadlines import EXPENSE_DATE_REQUIRED, expense_date_question

        asks_deadline, occurrence = expense_date_question(question)
        if asks_deadline and occurrence is None:
            return EXPENSE_DATE_REQUIRED
    mode = report_delivery(context.get('execution_question') or latest)
    if not mode and latest != question and not output_constraints(latest)[1]:
        mode = report_delivery(question)
    if len(items) > 1 and mode == 'ambiguous':
        return ('已识别到多个问题。请先说明：把所有结果合成一份PDF，还是每题分别生成一份PDF？'
                '你也可以回复“先只回答，不生成报告”。本轮尚未发起导出操作确认。')
    if items and report_count_conflict(context.get('execution_question') or latest, len(items)):
        return f'已识别到{len(items)}个问题，但要求的报告份数与逐题导出不一致。请说明每份报告包含哪些题，或改为每题一份；本轮尚未发起导出操作确认。'
    return ''


def scoped_question_items(question: str) -> list[tuple[str, str, str]]:
    result = []
    for label, item in question_items(question):
        intent = output_constraints(item)[0]
        lead = re.split(r'[？?]', intent, maxsplit=1)[0]
        asks_statistic = bool(re.search(STATISTIC, intent) and not re.search(EXPLANATION_INTENT, lead))
        if re.search(POLICY_INTENT, intent) and not asks_statistic:
            kind = 'doc'
        elif asks_statistic:
            kind = 'data'
        elif re.search(EXPLANATION_INTENT, intent):
            kind = 'explanation'
        else:
            kind = 'unknown'
        result.append((label, item, kind))
    return result


def refreshable_scoped_answer(question: str, filename: str, *, with_data: bool) -> bool:
    if not with_data:
        return bool(receipt_deadline_unit(question, filename))
    raw = question.removeprefix(f"仅依据以下文件《{filename}》回答：\n")
    items = scoped_question_items(raw)
    kinds = {kind for _, _, kind in items}
    intent, _ = output_constraints(raw)
    return bool({"data", "doc"} <= kinds and "unknown" not in kinds and not TARGETED_EDIT.search(raw)
                and not re.search(r"生成|导出|下载|绘制|画(?:图|柱|折线)|PDF", intent, re.I)
                and all(receipt_deadline_unit(item, filename) for _, item, kind in items if kind == "doc"))


def mixed_deadline_periods(question: str, items: list[tuple[str, str, str]]) -> list[str]:
    if not re.search(r'提交(?:期限|时限)|按(?:时|期)提交', question):
        return []
    explicit = re.findall(DATE_RANGE, question)
    if explicit:
        return list(dict.fromkeys(explicit))
    if not re.search(r'(?:这|上述|以上)(?:两|二|2)个(?:区间|期间|时间段)', question):
        return []
    periods = list(dict.fromkeys(period for _, item, kind in items if kind == 'data'
                                for period in re.findall(DATE_RANGE, item)))
    return periods if len(periods) == 2 else []


def is_scoped_period_review(state: dict, question: str) -> bool:
    """Identify numbered reads the calculation and deadline tools can answer directly."""
    context = state.get('task_context') or state.get('data_context') or {}
    if not state.get('data_filename') or not context.get('version_id'):
        return False
    if not (context.get('requested_documents') or
            (state.get('document_selection') or {}).get('requested_documents')):
        return False
    if any(context.get(key) for key in ('clarification', 'report_body', 'alert_id', 'metric_binding')):
        return False
    analysis = context.get('analysis_question') or question
    for text in (context.get('execution_question') or question, analysis):
        intent, _ = output_constraints(text)
        if re.search(r'画|图|导出|下载|报告|简报|PDF|预审|自查|发起审批|提交审批|不要(?:检索|查询)', intent, re.I):
            return False
    items = scoped_question_items(analysis)
    if {kind for _, _, kind in items} != {'data', 'doc'}:
        return False
    return all(re.search(DATE_RANGE, item) if kind == 'data' else mixed_deadline_periods(item, items)
               for _, item, kind in items)


def independent_period_questions(question: str) -> list[tuple[str, str]]:
    """Split numbered, independently scoped statistics before any calculation."""
    markers = list(re.finditer(r"[①②③④⑤⑥⑦⑧⑨⑩]|(?<!\d)(?:10|[1-9])[.、)）](?=\s|[\u4e00-\u9fff])", question))
    if len(markers) < 2:
        if markers:
            return []  # Mixed numbering must not silently drop a question.
        parts = re.split(r'[？?]', question)
        if not 3 <= len(parts) <= 11 or not _output_tail(parts[-1]):
            return []
        clauses = parts[:-1]
        if not all(re.search(r'合计|总额|总计|记录数|平均|均值|中位数|标准差|方差|分位|排名|预算', item) for item in clauses):
            return []
        prefix = re.split(r'\d{4}(?:[-/]|\s*年\s*)\d{1,2}', clauses[0], maxsplit=1)[0]
        if re.search(r'仅|只|排除|不含|不统计', output_constraints(prefix)[0]):
            return []  # A shared filter needs clarification, not first-question-only scope.
        question = ''.join(label + item for label, item in zip('①②③④⑤⑥⑦⑧⑨⑩', clauses))
        markers = list(re.finditer(r'[①②③④⑤⑥⑦⑧⑨⑩]', question))
    date = r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)"
    month = r"(?<!\d)\d{4}(?:[-/]\d{1,2}(?![\d/-])|\s*年\s*\d{1,2}\s*月(?!\s*\d{1,2}\s*日))"
    range_pattern = rf"{date}\s*(?:至|到|~|～)\s*{date}"
    prefix = question[:markers[0].start()]
    if re.search(date + "|" + month, prefix):
        return []
    scopes: list[str] = []
    items: list[tuple[str, str]] = []
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(question)
        item = _without_output_tail(question[marker.end():end]).strip(" ：:；;。\n")
        ranges = re.findall(range_pattern, item)
        without_ranges = re.sub(range_pattern, "", item)
        months = re.findall(month, without_ranges)
        if len(ranges) + len(months) != 1 or not re.search(r"合计|总额|总计|记录数|平均|均值|多少|中位数|标准差|方差|分位|排名|预算", item):
            return []
        scopes.append((ranges or months)[0])
        items.append((marker.group(), item))
    return items


def alert_task_question(question: str, data_context: dict) -> str:
    """The alert draft appends evidence; that evidence is not a new user instruction."""
    if data_context.get('alert_id'):
        return question.split('\n\n提醒编号：', 1)[0]
    return question


def is_review_question(question: str) -> bool:
    return bool(re.search(r"核查|核验|核对|是否符合|是否满足|合规", question)
                and re.search(r'制度|合规|审批要求|规章|规则|规定|标准', question))


def is_expense_precheck_request(question: str) -> bool:
    """Only an explicit expense self-check may use the amount precheck worker."""
    return bool(re.search(r"预审|自查", question)
                and re.search(r"报销|费用|住宿费|差旅", question)
                and re.search(r"\d+(?:\.\d+)?\s*(?:元|块)|金额\s*\d+|超标|超额|额度|限额", question))


def requested_documents_valid(task: dict, principal) -> bool:
    if not task.get('requested_documents'):
        return True
    from app.documents.catalog import latest_document_version
    from app.rag.filters import resolve_document_retrieval_scope
    scope = resolve_document_retrieval_scope(principal)
    for reference in task.get('requested_documents') or []:
        current = latest_document_version(reference['filename'])
        if (not current or not scope.allows(current)
                or str(current.get('version') or '') != reference['version_id']):
            return False
    return True


def document_selection_context(names: list[str], previous: dict) -> dict:
    """Pin a document-only task to its first selected versions."""
    if not names:
        return {}
    selected = sorted(dict.fromkeys(names))
    earlier = previous.get('requested_documents') or []
    if sorted(item.get('filename') for item in earlier) == selected:
        return {'requested_documents': [dict(item) for item in earlier]}
    from app.documents.catalog import latest_document_version

    return {'requested_documents': [
        {'filename': name, 'version_id': str((latest_document_version(name) or {}).get('version') or '')}
        for name in selected
    ]}


def legacy_document_selection_unpinned(previous: dict) -> bool:
    """Old document-only sessions lack a trustworthy selected-version snapshot."""
    if previous.get('document_selection') or previous.get('task_context'):
        return False
    return any(str(getattr(message, 'content', '')).startswith('仅依据以下文件')
               for message in previous.get('messages') or []
               if type(message).__name__ == 'HumanMessage')


def _with_document_selection(context: dict, documents: list[dict] | None) -> dict:
    context['analysis_question'] = re.sub(r'^仅依据以下文件(?:《[^》\r\n]+》)+回答：\n', '', context['analysis_question'])
    if documents is None:
        return context
    previous = context.get('requested_documents')
    names = sorted(item['filename'] for item in documents)
    if previous is not None and sorted(item['filename'] for item in previous) == names:
        return context
    context.pop('policy_sources', None)
    context['requested_documents'] = [dict(item) for item in documents]
    return context


def _revise_question_item(original: str, replacement: str) -> str:
    """Apply an explicit single condition change without dropping the other filters."""
    replacement = re.split(
        r'[，,。；;]?\s*(?:(?:其他|其余)(?:题|项|条件)?不变|第?[一二两三四五六七八九十\d]+(?:题|项|问).*?(?:不变|保持原样))',
        replacement, maxsplit=1)[0]
    replacement = output_constraints(replacement)[0].strip(' ，,。；;？?')
    date = r'\d{4}[-/]\d{1,2}(?:[-/]\d{1,2})?'
    period = rf'{date}(?:\s*(?:至|到|~|～)\s*{date})?'
    status = r'(?:仅|只)(?:统计|计算|包含|保留|分析|汇总)(?:状态(?:为|是))?(?:已批准|已支付|待审批|已驳回)(?:或(?:已批准|已支付|待审批|已驳回))*(?:的?记录)?'
    if re.fullmatch(period, replacement):
        periods = list(re.finditer(period, original))
        if len(periods) == 1:
            match = periods[0]
            return original[:match.start()] + replacement + original[match.end():]
        return ''
    if re.fullmatch(status, replacement):
        # “统计已支付的金额” embeds a condition in the metric. Do not append
        # a second, conflicting status to that same metric.
        original = re.sub(r'(?<=统计)(?:已批准|已支付|待审批|已驳回)的(?=金额|费用|记录)', '', original)
        prior = re.sub(rf'{status}|{_BARE_PAYMENT_STATUS}', lambda _: replacement, original)
        return prior if prior != original or replacement in prior else prior + '，' + replacement
    # A scoped edit may name a table value without knowing its exact column label.
    # The data tool resolves the quoted value to one actual column or rejects it.
    combined = re.fullmatch(r'(?:仅|只)(?:统计|计算|包含|保留|分析|汇总)(.+?)(?:的)?(已批准|已支付|待审批|已驳回)(?:的?记录)?', replacement)
    category = (combined[1].removesuffix('的') if combined else
                re.sub(r'^(?:仅|只)(?:统计|计算|包含|保留|分析|汇总)', '', replacement))
    inferred = re.fullmatch(r'([^，,。；;、或和及\s「」“”"]{1,24})类别', category)
    qualified = re.fullmatch(r'[^，,。；;、\s]+?(?:为|是|等于|[:：=])\s*[「“"]([^」”"]+)[」”"](?:的?记录)?', category)
    if (inferred or qualified) and category != replacement:
        clause = f'仅统计「{inferred[1]}」' if inferred else f'仅统计{category}'
        lead, *tail = re.split(r'([？?])', original, maxsplit=1)
        if combined:
            # Replace the status on the statistic as well as an existing status filter.
            lead = re.sub(r'(?:已批准|已支付|待审批|已驳回)的(?=金额|费用|记录)', '', lead)
            lead = _revise_question_item(lead, f'仅统计{combined[2]}')
        field = re.split(r'(?:为|是|等于|[:：=])', category, maxsplit=1)[0] if qualified else ''
        if field:
            prior_filter = rf'(?:仅|只)(?:统计|计算|包含|保留|分析|汇总){re.escape(field)}(?:为|是|等于|[:：=])[^，。；;\n？?]+'
            if re.search(prior_filter, lead):
                return ''.join([re.sub(prior_filter, lambda _: clause, lead), *tail])
        return ''.join([lead, '，', clause, *tail])
    if re.search(period, replacement) and re.search(STATISTIC + r'|多少', replacement):
        # Conditions embedded in the statistic cannot be separated reliably.
        # Ask for an explicit scope instead of silently broadening it.
        clauses = re.split(r'[，,；;]', original)
        if re.search(r'部门|状态|工作表|仅|只|超过|大于|小于|不含|排除', clauses[0]):
            return ''
        for clause in clauses[1:]:
            clause = clause.strip()
            if not clause or clause in replacement:
                continue
            if re.fullmatch(status, clause) and re.search(status, replacement):
                continue
            key = re.match(r'(.+?)(?:为|是|超过|大于|小于|等于|[><=])', clause)
            if key and re.search(re.escape(key[1]) + r'(?:为|是|超过|大于|小于|等于|[><=])', replacement):
                # Conflicting updates require a complete, unambiguous condition.
                return ''
            replacement += '，' + clause
        return replacement
    return ''


def _review_calendar_query(question: str, filename: str) -> tuple[str, list[re.Match[str]]]:
    from app.tools.excel import calendar_query_periods, normalize_calendar_query

    references = re.compile(rf"{REPORT_TITLE.pattern}|{re.escape(filename)}") if filename else REPORT_TITLE
    normalized, scope = [], []
    start = 0
    for match in references.finditer(question):
        text = normalize_calendar_query(question[start:match.start()])
        normalized.extend((text, match[0]))
        # Mask references without changing the offsets of actual periods.
        scope.extend((text, " " * len(match[0])))
        start = match.end()
    tail = normalize_calendar_query(question[start:])
    normalized.append(tail)
    scope.append(tail)
    return "".join(normalized), calendar_query_periods("".join(scope))


_NEW_TASK = re.compile(r"新任务|重新发起|改用新版本|换个问题|另一个问题|新问题|换个话题|不接上文")
_AGGREGATE = r"平均[值数]?|均值|合计|总计|求和|中位数"
_CHANGE = r"换成|改成|改为|换为|调整为|改算|再算"
_PAYMENT = r"(?:已批准|已支付|待审批|已驳回)"


def is_result_explanation(question: str) -> bool:
    """An explanation reads the last verified result. Never absorb a second action."""
    text, _ = output_constraints(question.strip())
    text = re.sub(r"(?:不要|不必|不用|无需|不需要|别)(?:再|重新)*(?:重算|计算|统计|分析|算)(?:一遍|一下)?", "", text)
    text = text.strip(" ，,。？?")
    if (_NEW_TASK.search(text) or TARGETED_EDIT.search(text) or question_items(question)
            or re.match(r"^(?:请问)?(?:怎么|如何)计算(?:这张|本|该|下|另)", text)
            or re.search(rf"{_CHANGE}|重算|(?:重新|再|另外|接着|同时|并|顺便|请|帮我)(?:按.+?)?(?:算|计算|统计|分析|汇总)"
                         r"|生成|导出|下载|绘制|画图|列出|查找|找出|查询|(?<!为什么)(?<!为何)[只仅]统计|对比|比较"
                         r"|(?:计算|统计|汇总).+?(?:并|再|然后|且)解释", text)):
        return False
    return bool(re.search(
        r"为什么|为何|原因(?:是什么|呢|[？?]|$)|怎么(?:算|计算|统计|得|来|推导|汇总)|如何(?:算|计算|得|推导)"
        r"|(?:公式|算法|计算(?:过程|方法|方式|口径|步骤|逻辑)|依据|来源)(?:是|呢|在哪|从哪|[？?]|$)"
        r"|(?:解释|说明|讲解|说说).*(?:它|上[一轮次]|刚才|这|结果|数字|数值|结论|合计|均值|平均|公式|依据|原因|计算过程)"
        r"|^(?:请|能否|能不能|可以)?解释(?:一下)?(?:吗)?$", text))


def _aggregate_edit(text: str) -> str:
    match = re.fullmatch(
        rf"(?:请|那|那么|那就|再|如果|还是|把(?:{_AGGREGATE}|汇总))*(?:{_CHANGE}|算一下|看一下|计算|看)?"
        rf"({_AGGREGATE})(?:是多少|多少|呢|吧|吗)?", text)
    if not match:
        return ""
    return {"平均": "平均值", "平均数": "平均值", "均值": "平均值",
            "总计": "合计", "求和": "合计"}.get(match[1], match[1])


def _change_aggregate(original: str, operation: str, filename: str) -> str:
    """Change one operation in place, protecting titles, filenames and quoted values."""
    protected = rf"{REPORT_TITLE.pattern}|《[^》]+》|[「“\"][^」”\"]+[」”\"]"
    if filename:
        protected += "|" + re.escape(filename)
    scope = re.sub(protected, lambda m: " " * len(m[0]), original)
    matches = list(re.finditer(_AGGREGATE, scope)) or list(re.finditer("汇总", scope))
    if len(matches) != 1 or re.search(r"同比|环比|占比|排名|排序|方差|标准差|比例", scope):
        return ""
    start, end = matches[0].span()
    # Both “汇总金额” and “金额合计” are accepted by the table tools. A verb
    # before the column becomes “计算金额平均值”, preserving the group prefix.
    field = re.match(r"([\w（）()％%]+?)(?:是多少|多少|并|以及|同时|且|，|,|。|？|\?|；|;|\s|$)", scope[end:])
    if field and not field[1].startswith(("是", "为", "多少", "并", "且", "及")):
        return original[:start] + "计算" + field[1] + operation + original[end + len(field[1]):]
    prefix = original[:start]
    if operation != "合计" and "汇总" in scope[:start]:
        group = scope.rindex("汇总", 0, start)
        prefix = prefix[:group] + "计算" + prefix[group + 2:]
    return prefix + operation + original[end:]


def _continues_analysis(question: str) -> bool:
    """Only carry criteria across an edit, a reference or a change of presentation."""
    text = question.strip()
    if _NEW_TASK.search(text):
        return False
    if text.startswith('请将以下已完成的分析原文排版导出') or TARGETED_EDIT.search(text):
        return True
    if table_audit_intent(text) or question_items(text):
        return False
    if re.search(r"其他(?:条件)?不变|沿用|上(?:一轮|一题|次|述)|刚才|前面|在此基础|这(?:个数|个结果|个结论|些记录|笔|几笔)", text):
        return True
    if re.match(r"^(?:请)?(?:把.+?改[成为到]|换成|改成|改为|改到|调整为|再算|重新算|只保留|仅保留)", text):
        return True
    if re.fullmatch(r"[\d年月日号季度至到./\s-]+[，,]?重新(?:统计|计算|汇总)[。？?]?", text):
        return True
    if re.search(r"合计|总计|汇总|统计|平均|均值|最高|最低|单据号|多少|金额异常|列出|找出|查询|对比|比较|排名|占比|中位数", text):
        return bool(re.fullmatch(r"(?:请)?(?:只|仅)(?:统计|计算|汇总)(?:已批准|已支付|待审批|已驳回)(?:的)?(?:记录|单据)?[。？?]?", text))
    return bool(re.search(r"报告|导出|画图|图表|生成.*图|解释|为什么|原因|依据|明细|重新生成|继续|呢[？?]?$|工作表|(?:仅|只)(?:看|计算|包含|分析)", text)
                or re.fullmatch(r"[\d年月日号季度至到./\s-]+[。？?]?", text))


def review_context(question: str, filename: str, previous: dict, dataset: dict,
                   *, documents: list[dict] | None = None) -> dict:
    """Follow-ups retain the user's input criteria, never criteria inferred by a model."""
    same = bool(previous and previous.get("filename") == filename and previous.get("analysis_question")
                and not _NEW_TASK.search(question))
    explain = is_result_explanation(question)
    edit = re.split(r"[，,]?(?:其他|其余)(?:条件)?不变", question, maxsplit=1)[0].strip(" ，,。？?")
    clauses = [item.strip() for item in re.split(r"[，,；;]", edit)]
    edits = [_aggregate_edit(item) for item in clauses]
    operations = [item for item in edits if item]
    operation = operations[0] if operations else ""
    payment = re.fullmatch(rf"(?:请)?(?:把)?(?:状态|{_PAYMENT})?(?:{_CHANGE})({_PAYMENT})(?:的?记录)?", edit)
    grouping = re.fullmatch(rf"(?:请)?(?:{_CHANGE})?按([\w（）()]{{1,18}}?)(?:统计|分组|汇总)", edit)
    if not same and not _NEW_TASK.search(question) and (
            payment or (operation and re.search(rf"{_CHANGE}|那|呢", question))):
        return _with_document_selection({"filename": filename, "analysis_question": question,
            "execution_question": question, "clarification": "请选择原表，并说明要统计的字段与范围。"}, documents)
    status_clause = r"(?:仅|只)(?:统计|计算|包含|保留|分析|汇总)[^，。；;\n]+"
    metric_question = (same and previous.get('metric_binding')
                       and re.search(r'按.+(?:统计|汇总|计算)|(?:计算|统计).*(?:合计|均值|平均|记录数|最大|最小)|'
                                     r'(?:合计|均值|平均值|最大值|最小值).*(?:多少|是)', question))
    if same and (operation or payment or grouping or metric_question or explain or _continues_analysis(question)):
        saved = dict(previous)
        saved.pop('clarification', None)
        saved.pop('explain_request', None)
        saved['execution_question'] = question
        if question.startswith('请将以下已完成的分析原文排版导出'):
            return _with_document_selection(saved, documents)
        for key in ('report_body', 'report_source_documents', 'report_calculation_request_id', 'mixed_report_sources'):
            saved.pop(key, None)
        if explain:
            return _with_document_selection(saved, documents)
        target = TARGETED_EDIT.search(question)
        if target:
            numerals = dict(zip('一二三四五六七八九十', range(1, 11)))
            number = int(target[1]) if target[1].isdigit() else numerals.get(target[1], 2 if target[1] == '两' else 0)
            items = question_items(saved['analysis_question'])
            replacement = _revise_question_item(items[number - 1][1], target[2]) if 1 <= number <= len(items) else ''
            if not 1 <= number <= len(items):
                saved['clarification'] = f'原任务有{len(items)}个可识别的问题，请说明要修改哪一题；其他题尚未改动。'
            elif replacement:
                items[number - 1] = (items[number - 1][0], replacement)
                prefix = saved['analysis_question'].split(items[0][0], 1)[0] if items[0][0] in saved['analysis_question'] else ''
                saved['analysis_question'] = prefix + '\n'.join(f'{label} {item}？' for label, item in items)
            else:
                saved['clarification'] = '请明确该题要修改的期间、筛选字段及实际取值，或补充完整统计问题。其他题尚未改动。'
            return _with_document_selection(saved, documents)
        prior = saved["analysis_question"]
        if question_items(prior) and (operation or payment or grouping or re.search(status_clause, edit)):
            saved["clarification"] = "原任务有多个问题，请说明要修改哪一题。其他题尚未改动。"
            return _with_document_selection(saved, documents)
        if operation:
            remainder = [part for part, action in zip(clauses, edits) if not action]
            if (len(operations) > 1 or len(remainder) > 1
                    or (remainder and not re.fullmatch(status_clause, remainder[0]))):
                saved["clarification"] = "请确认要更改的统计方式与筛选条件，原问题尚未改动。"
                return _with_document_selection(saved, documents)
            revised = _change_aggregate(prior, operation, filename)
            if revised:
                saved["analysis_question"] = revised if not remainder else _revise_question_item(revised, remainder[0])
            if not revised or not saved["analysis_question"]:
                saved["analysis_question"] = prior
                saved["clarification"] = f"请说明要对哪个字段计算{operation}，并确认原来的统计范围。"
            return _with_document_selection(saved, documents)
        if grouping:
            groups = list(re.finditer(r"按([\w（）()]{1,18}?)(?:统计|分组|汇总|计算)", prior))
            if len(groups) == 1:
                start, end = groups[0].span(1)
                saved["analysis_question"] = prior[:start] + grouping[1] + prior[end:]
            else:
                saved["clarification"] = "请确认要更改的分组字段和需要统计的指标。"
            return _with_document_selection(saved, documents)
        if metric_question:
            # A complete new metric question changes the goal, while keeping the
            # already selected input version and server-side definition snapshot.
            saved['analysis_question'] = question
            return _with_document_selection(saved, documents)
        if question_items(question):
            saved["analysis_question"] = question
            return _with_document_selection(saved, documents)
        try:
            _, periods = _review_calendar_query(question, filename)
            if len(periods) > 1:
                # Keep all explicit periods for the normal calculation or clarification.
                saved["analysis_question"] = question
                return _with_document_selection(saved, documents)
            if periods:
                prior, previous_periods = _review_calendar_query(saved["analysis_question"], filename)
                if len(previous_periods) > 1:
                    saved["clarification"] = "原任务有多个统计期间，请说明要修改哪一题，或写明新任务的完整范围。"
                    return _with_document_selection(saved, documents)
                period = periods[0][0]
                if previous_periods:
                    start, end = previous_periods[0].span()
                    saved["analysis_question"] = prior[:start] + period + prior[end:]
                else:
                    saved["analysis_question"] = prior + "，" + period
        except ValueError as exc:
            saved["clarification"] = str(exc)
            return _with_document_selection(saved, documents)
        # Replace only the explicitly changed condition, not the entire task.
        changed = re.search(status_clause, "仅统计" + payment[1] if payment else edit)
        if changed:
            clause = changed.group()
            prior = saved["analysis_question"]
            revised = _revise_question_item(prior, clause)
            saved["analysis_question"] = revised or (prior if clause in prior else prior + "，" + clause)
        sheet = r'工作表\s*[「“"]([^」”"]+)[」”"]|[「“"]([^」”"]+)[」”"]\s*工作表'
        changed_sheet = re.search(sheet, question)
        if changed_sheet:
            prior = saved["analysis_question"]
            saved["analysis_question"] = (re.sub(sheet, changed_sheet.group(), prior)
                if re.search(sheet, prior) else prior + "，" + changed_sheet.group())
        if (not (periods or changed or changed_sheet)
                and re.search(r"^(?:请)?(?:把.+?改[成为到]|换成|改成|改为|改到|调整为)|呢[？?]?$", question)
                and not re.search(r"报告|导出|画图|图表|明细|解释|依据", question)):
            saved["clarification"] = "请明确要改的字段和取值，或补充完整统计问题。原来的筛选条件尚未改动。"
        return _with_document_selection(saved, documents)
    return _with_document_selection({"filename": filename, "version_id": dataset.get("version_id", ""),
            "sha256": dataset.get("sha256", ""), "analysis_question": question,
            "execution_question": question}, documents)


def policy_deadline_documents(documents: list[dict], period: str) -> list[dict]:
    """Find deadline clauses in versions that explicitly cover the occurrence dates."""
    requested = exact_date_bounds(period)
    if requested is None:
        return []
    usable = []
    for excerpt, items in _policy_documents_by_version(documents).values():
        windows = policy_occurrence_windows(excerpt)
        if not any(lo <= requested[0] <= requested[1] <= hi for lo, hi in windows):
            continue
        deadlines = {}
        for item in items:
            for part in re.split(r'[。！？；\n]+', str(item.get('excerpt') or '')):
                if (re.search(r'费用发生后\s*[\d一二三四五六七八九十百两]+\s*个?\s*(?:自然日|工作日|天)\s*(?:以内|内)', part)
                        and re.search(r'(?:提交|递交|提供).*(?:材料|凭证)|(?:材料|凭证).*(?:提交|递交|提供)', part)
                        and not re.search(r'退款|补交|例外|除外', part)):
                    deadlines[part.strip()] = item
        if len(deadlines) == 1:
            clause, item = next(iter(deadlines.items()))
            usable.append({**item, 'clause': clause})
    return usable


_POLICY_IDENTITY_FIELDS = ("source_name", "version_id", "index_version_id")


def _policy_documents_by_version(documents: list[dict]):
    groups = {}
    for item in documents:
        if item.get("source_name"):
            identity = tuple(str(item.get(field) or "") for field in _POLICY_IDENTITY_FIELDS)
            groups.setdefault(identity, []).append(item)
    return {key: ("\n".join(dict.fromkeys(str(item.get("excerpt") or "") for item in items)), items)
            for key, items in groups.items()}


def policy_identity(documents: list[dict], *, period: str = "") -> list[dict]:
    if period:
        documents = _applicable_policy_documents(documents, period)
    identities = sorted({tuple(str(item.get(field) or "") for field in _POLICY_IDENTITY_FIELDS)
                         for item in documents if item.get("source_name")})
    return [dict(zip(_POLICY_IDENTITY_FIELDS, values)) for values in identities]


def _applicable_policy_documents(documents: list[dict], period: str) -> list[dict]:
    return list({id(item): item for _, _, items, _ in _policy_review_segments(documents, period)
                 for item in items}.values())


def _policy_review_segments(documents: list[dict], period: str):
    requested = policy_occurrence_bounds(period)
    if requested is None:
        return []
    first, last = (value.toordinal() for value in requested)
    boundaries = {first, last + 1}
    windows = []
    for identity, (excerpt, items) in _policy_documents_by_version(documents).items():
        if not re.search(r"制度|提交期限|报销", excerpt):
            continue
        for start, end in policy_occurrence_windows(excerpt):
            left, right = max(first, start.toordinal()), min(last, end.toordinal())
            if left <= right:
                windows.append((left, right, identity, items))
                boundaries.update((left, right + 1))
    segments = []
    boundaries = sorted(boundaries)
    for start, next_start in zip(boundaries, boundaries[1:]):
        versions = {identity: items for left, right, identity, items in windows if left <= start <= right}
        if len(versions) == 1:
            items, status = next(iter(versions.values())), ""
        else:
            items = []
            status = "多个可见制度版本同时覆盖" if versions else "缺少覆盖该期间的有效制度版本"
        end = date.fromordinal(next_start - 1)
        if segments and segments[-1][2:] == (items, status):
            segments[-1] = (segments[-1][0], end, items, status)
        else:
            segments.append((date.fromordinal(start), end, items, status))
    return segments


def policy_question_reviews(documents: list[dict], question: str) -> list[dict]:
    """Each independent period gets its own applicable evidence and limitations."""
    items = independent_period_questions(question)
    shared = question.split(items[0][0], 1)[0] if items and items[0][0] in question else ''
    return [{'label': label, 'question': (shared + ' ' + item).strip(),
        'policy_sources': policy_identity(documents, period=shared + ' ' + item),
        'body': policy_review_text(documents, period=shared + ' ' + item)} for label,item in items]


def policy_review_text(documents: list[dict], *, period: str, unit_known: bool = False,
                       verified_rows: int | None = None) -> str:
    """Quote permitted policy clauses; missing business evidence stays unverified."""
    lines = ["### 制度依据与核查边界"]
    segments = _policy_review_segments(documents, period)
    if not segments:
        lines.append("未取得唯一且覆盖本次日期范围的制度依据；制度适用性无法判断，请明确制度文件及版本。")
    for start, end, usable, limitation in segments:
        if len(segments) > 1:
            lines.append(f"#### {start.isoformat()} 至 {end.isoformat()}")
        if limitation:
            lines.append(f"{limitation}，制度适用性无法判断，请补充或核对对应制度版本。")
            continue
        source = usable[0]
        excerpt = "\n".join(str(item.get("excerpt") or "") for item in usable)
        business_version = re.search(r"版本[：:]\s*([^；;\n。]+)", excerpt)
        locations = dict.fromkeys(str((item.get('locator') or {}).get('chunk_index', '未记录')) for item in usable)
        lines.append(f"依据：《{source['source_name']}》；制度版本：{business_version.group(1) if business_version else '原文未标注'}；"
                     f"知识库版本：{source.get('version_id') or '未记录'}；定位：片段 {'、'.join(locations)}。")
        for clause in dict.fromkeys(line.strip() for line in excerpt.splitlines()):
            if re.match(r"[一二三四五六七八九十]+[、．.]", clause):
                lines.append(f"> {clause}")
        lines.append("以上为制度原文；审批人金额分档不等于报销额度上限，批准状态不证明已经付款。")
    verification = ("数据事项请以本轮实际计算结果为准；本节仅列制度依据，不证明数据计算已经成功。"
        if verified_rows is None else "已核验：授权范围与筛选结果为0条；没有记录可核验状态或作分组比较。"
        if verified_rows == 0 else "已核验：本次授权数据中的状态、记录数、分组及合计，详见计算事实。")
    lines.extend(["### 已核验与尚待核实", verification,
                  "缺失材料：原始凭证、业务用途说明、真实批准记录；未核验其真实性和完整性。",
                  "无法判断：缺提交日期，不能判断是否按期提交；缺业务材料，不能据此认定全面合规。"])
    if not unit_known:
        lines.append("如金额单位未注明，不能与制度中的元金额比较或据此确定审批人。")
    lines.append("风险建议\n补齐提交日期和缺失材料后再核查。正式审批由业务负责人处理。")
    return "\n\n".join(lines)
