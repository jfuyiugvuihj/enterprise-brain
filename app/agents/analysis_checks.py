"""Check a table answer against the effective request before it can be reused."""
import re
from math import isfinite

OPERATIONS = {
    "median": r"中位数?",
    "mean": r"平均(?:值|数)?|均值",
    "sum": r"合计|总计|总额|求和",
    "max": r"最大值|最高值",
    "min": r"最小值|最低值",
}
MISMATCH = "未能核对结果与原问题的统计口径，本轮未交付数值。请确认要计算的字段、分组和计算方式。"


def requested_operations(question):
    operations = {op for op, words in OPERATIONS.items() if re.search(words, question)}
    if not operations and re.search(r"按[^，。；]{1,15}汇总", question):
        operations.add("sum")
    return operations


def missing_result(question, answer, facts=()):
    """Check claims in the answer itself. Quoted questions and filenames are not evidence."""
    from app.agents.task_review import question_items
    from app.agents.table_audits import table_audit_intent

    if not question or question_items(question) or table_audit_intent(question):
        return False  # independently scoped responses are checked per item
    wanted = requested_operations(question)
    if not wanted or any(f.get('metric_result') or f.get('audit_answer') for f in facts):
        return False
    body = re.split(r'\n(?:来源|筛选|期间)：', answer, maxsplit=1)[0].replace('*', '')
    if re.search(r'没有符合|无匹配|暂无可|未能核对|没有可计算|缺数据|请先核对|查询失败|未完成', body):
        return False
    group = re.search(r'按([^，。；、\s]{1,16}?)(?:分别|分组|汇总|统计|计算|列出)', question)
    if group and group[1] not in answer and not re.search(r'按周|按月|按日|按年', group[0]):
        return True
    if any(not re.search(rf'(?:{OPERATIONS[op]})[^\n。；]{{0,32}}?[-+]?\d', body)
           for op in wanted):
        return True
    rows = [line.split('|') for line in answer.splitlines() if line.startswith('|')]
    for fact in facts:
        for metric in fact.get('metrics', ()):
            if metric.get('blocked'):
                continue
            for op in wanted & {'mean', 'sum'}:
                value = metric.get(op)
                if value is None:
                    continue
                if not isfinite(value):
                    return True
                column = metric.get("column", "")
                section = body
                if column:
                    sections = [part for part in body.split("\n\n") if part.startswith(column)]
                    if not sections:
                        return True
                    section = sections[0]
                values = re.findall(rf'(?:{OPERATIONS[op]})[：:为是约\s]*([-+]?\d[\d,]*(?:\.\d+)?)', section)
                if not values or any(float(v.replace(',', '')) != float(f'{value:.2f}') for v in values):
                    return True
                if group and group[1] == metric.get('dimension'):
                    by_group = metric.get('group_means' if op == 'mean' else 'groups') or []
                    if not by_group or not any(len(row) > 2 and row[1].strip() == group[1]
                            and re.search(OPERATIONS[op], row[2]) for row in rows):
                        return True
                    for label, number in by_group:
                        shown = f"{number:,.2f}" if number is not None else "缺数据"
                        if not any(len(row) > 2 and row[1].strip() == str(label) and row[2].strip() == shown
                                   for row in rows):
                            return True
    return False


def unverified_answer(state, question):
    data = (state.get('agent_results') or {}).get('data') or {}
    if hasattr(data, 'model_dump'):
        data = data.model_dump()
    if data.get('status') != 'success':
        return False
    context = state.get('task_context') or state.get('data_context') or {}
    answer = (state.get('worker_results') or {}).get('data') or state.get('final_answer') or data.get('answer', '')
    return (not context.get('metric_binding') and
            missing_result(context.get('analysis_question') or question, str(answer)))


def needs_definition(question):
    from app.agents.table_audits import table_audit_intent
    if table_audit_intent(question):
        return ""
    if re.fullmatch(r"(?:请|帮我|麻烦|请帮我)?(?:算|计算|统计|分析|查)(?:下|一下|看看|一下这份数据|一下这个表)?[。？?]?", question.strip()):
        return "请说明要计算的字段、统计方式和筛选范围。本轮未计算。"
    if re.search(r'异常|离群|高风险|可疑', question) and not re.search(
            r'(?:大于|小于|超过|低于|不低于|至少|[><≥≤])\s*\d|零金额|负数|缺失|冲销|异常状态|状态为[「“]?异常', question):
        return "请先说明怎样判定异常，例如要检查哪个字段、阈值是多少。计算占比时也请说明分母范围。本轮未计算。"
    if (re.search(r'利润率|增长率|转化率|达标率|得分|综合评分|加权平均|异常占比', question)
            and not re.search(r'公式|除以|分母|÷|/|权重为|按.+口径', question)):
        return "请先选择已核实的指标，或写明计算公式、分子和分母的范围。本轮未计算。"
    return ""


def expression_matches(frame, question, code):
    """Accept only a complete expression justified by a user-selected field and operation.

    Row filters are applied by the data reader. A model cannot add another
    predicate, substitute a metric, truncate rows or introduce new arithmetic.
    """
    import ast
    from app.tools.excel import compile_explicit_aggregate

    def canonical(text):
        node = ast.parse(text, mode="eval")
        for item in ast.walk(node):
            if isinstance(item, ast.Constant) and type(item.value) is int:
                item.value = float(item.value)
        return ast.dump(node)

    try:
        candidate = canonical(code)
        expected = compile_explicit_aggregate(frame, question)
        if expected:
            return candidate == canonical(expected)
        text = re.sub(r"^(?:请|帮我|请帮我)?(?:计算|统计|查询|列出|给出|求)?", "", question.strip())
        text = re.sub(r"(?:是多少|为多少|多少)?[？?。]?$", "", text)
        if frame.attrs.get("requested_period"):
            text = re.sub(r"^\d{4}-\d\d(?:-\d\d)?(?:至\d{4}-\d\d(?:-\d\d)?)?[，, ]*", "", text)
        numeric = list(frame.select_dtypes(include="number").columns)
        for column in numeric:
            if not isinstance(column, str):
                continue
            field = re.escape(column)
            base = re.split(r"[（(]", column)[0]
            if base and sum(str(c).split('（')[0].split('(')[0] == base for c in numeric) == 1:
                field = f"(?:{field}|{re.escape(base)})"
            for group in [None, *frame.columns]:
                prefix = "" if group is None else rf"按{re.escape(str(group))}(?:分组|分别)?(?:计算|统计|列出)?"
                frame_ref = "df" if group is None else f"df.groupby({group!r}, dropna=False)"
                target = f"{frame_ref}[{column!r}]"
                for op, words in OPERATIONS.items():
                    matched = re.fullmatch(prefix + field + rf"(?:的)?(?:{words})(?:(乘以?|\*|除以|/)(\d+(?:\.\d+)?))?", text)
                    if not matched:
                        continue
                    args = "min_count=1" if op == "sum" else ""
                    wanted = f"{target}.{op}({args})"
                    if matched[1]:
                        sign = '/' if matched[1] in {'除以', '/'} else '*'
                        wanted += f" {sign} {matched[2]}"
                    if candidate == canonical(wanted):
                        return True
            order = re.fullmatch(rf"(?:按)?{field}(?:从高到低|降序|从低到高|升序)(?:排序|排名)?", text)
            if order:
                asc = bool(re.search(r"升序|从低到高", text))
                return candidate == canonical(f"df[{column!r}].sort_values(ascending={asc})")
    except (SyntaxError, TypeError, ValueError, OverflowError, RecursionError):
        return False
    return False


NO_BASIS = ("未找到这段对话中可核实的单一计算结果，或资料版本、可见范围已变化。"
            "请确认所选表格和要解释的统计项。本轮没有重新计算。")


def explain_calculation(config, context):
    """Read one visible calculation for this thread. Do not trust prior response text."""
    from app.agents.tools import _tool_principal, _authorized_dataset_files
    from app.storage.calculations import calculation_storage

    request = context.get("explain_request")
    conf = config.get("configurable") or {}
    session = str(conf.get("thread_id") or "").split(":")[0]
    if not request or not session or not context.get("version_id") or not context.get("filename"):
        return NO_BASIS
    try:
        principal = _tool_principal(config)
        if not principal:
            return NO_BASIS
        bound = {"configurable": {**conf, "data_context": context, "task_context": {},
                                  "data_filename": context["filename"]}}
        files, error = _authorized_dataset_files(bound)
        if error or not files:
            return NO_BASIS
        runs = calculation_storage.number_candidates(principal, session, [request])
    except PermissionError:
        return NO_BASIS
    if len(runs) != 1 or runs[0]["dataset_version_id"] != context["version_id"]:
        return NO_BASIS
    params, result = runs[0]["parameters"], runs[0]["result"]
    if (params.get("filename") != context["filename"] or params.get("role") != principal.role
            or params.get("department") != principal.department
            or sorted(params.get("authorization_department_ids", [])) != sorted(principal.department_ids)
            or params.get("clearance") != principal.clearance):
        return NO_BASIS
    scope = result.get("analysis_scope") or {}
    if not scope or not params.get("query"):
        return NO_BASIS
    operation = requested_operations(params["query"])
    period, filters = scope.get("period", ""), scope.get("filter", "").rstrip("。")
    limits = filters if period in filters else "，".join(filter(None, [period, filters]))
    parts = [f"沿用上次结果，没有重新计算。原问题为“{params['query']}”。",
             f"来源为《{context['filename']}》的{scope.get('sheet') or '单表'}，"
             f"共 {result['rows']} 条记录。{limits}。"]
    if result.get("query_result") is not None and result.get("verified_operation"):
        parts.append(f"上次按指定口径得到 {result['query_result']}。")
        if "median" in operation:
            parts.append("中位数取有效数值排序后的中间值，偶数条时取中间两个数的平均值。")
    elif result.get("metric_result"):
        from app.semantics.execution import metric_answer
        parts.append(metric_answer(result["metric_result"]))
    elif result.get("calculation_basis"):
        for metric in result["calculation_basis"]:
            if metric.get("blocked") or not metric.get("non_null"):
                continue
            count = metric['non_null']
            parts.append(f"{metric['column']}的 {count} 个非空数值相加为 {metric['sum']:,.2f}。"
                         + (f"平均值按合计除以有效条数计算，{metric['sum']:,.2f} ÷ {count} = {metric['mean']:,.2f}。"
                            if "mean" in operation else "缺失值不按零补入。"))
            key = "group_means" if "mean" in operation else "groups"
            if metric.get(key) and re.search(r"按|各|分组", params["query"]):
                groups = [f"{k} {v:,.2f}" if v is not None else f"{k} 无有效值" for k,v in metric[key][:12]]
                parts.append(f"各{metric['dimension']}分别按同一口径计算。" + "、".join(groups)
                             + ("（前 12 组）" if len(metric[key]) > 12 else "") + "。")
    else:
        return NO_BASIS
    if len(parts) == 2:
        return NO_BASIS
    parts.append("这些记录只能说明数值和计算过程，不能单凭它们判定业务原因。")
    return "\n\n".join(parts)
