"""
Day 7-8: Excel 数据处理
优化 #4 CSV编码, #5 大文件, #6 合并单元格, #1 Excel画像, #2 pandas纠错, #22 沙箱
"""
import ast
from calendar import monthrange
import datetime as _datetime
import os
import io
import re
import math
import importlib.util
import pandas as pd
import openpyxl
from typing import Any
from app.agents.contracts import ErrorEnvelope
from app.common.logger import logger

# ==================== 收口名单 <-> 读引擎 (R336) ====================
#: 单一事实源: 一枚扩展名 -> 本机读它所用的引擎模块名; None = pandas 内置通道, 不需要额外的包。
#: 「平台收哪个后缀」与「用什么读它」必须写在同一行。下一位往这张表里塞 .ods / .numbers 而忘了带
#: 引擎, `unavailable_read_engines()` 现读 `importlib.util.find_spec` 就会当场咬人
#: (尺子与两把反证见 tests/test_r336_read_engine_backs_the_whitelist.py)。结论不许写成常量。
DATA_READ_ENGINES: dict[str, str | None] = {
    ".csv": None,
    ".xlsx": "openpyxl",
}

#: 客户仍然会递上来、但本系统明确不读的后缀: 具名拒绝 + 员工照着做得下去的下一步。
#: `.xls` (Excel 97-2003) 要 xlrd 才读得动, 而 xlrd 不在依赖里 (`pyproject.toml` 只有 openpyxl):
#: 旧实现那句 `engine = "openpyxl" if ext == ".xlsx" else "xlrd"` 是一条必然失败的 import,
#: 而更早一步的 `_fill_merged_cells` 会让 openpyxl 先抛 InvalidFileException, 一路穿到路由变成 500。
#: R336 裁定走「诚实拒绝」这一支, 不新增依赖; 「要不要真支持 2003 老格式」已进业主待裁清单。
#: 将来要翻案, 只需把 .xls 从这张表搬进 `DATA_READ_ENGINES` (值写 xlrd) 并装上依赖, 别处一个字不用改。
REFUSED_DATA_FILE_READS: dict[str, str] = {
    ".xls": (
        "请在 Excel 或 WPS 里打开它，选「另存为」，把保存类型改成「Excel 工作表 (*.xlsx)」"
        "或「CSV (逗号分隔) (*.csv)」，再上传另存出来的那一份。文件名和表格里的内容都不用改。"
    ),
}


class UnsupportedDataFile(ValueError):
    """这一枚后缀在本机没有可用的读引擎: 一句具名拒绝, 不是一条运行时崩溃。

    `code` 复用 app/agents/contracts.py::ErrorEnvelope.code 里已有的 `unsupported_file`
    (app/api/v1/chat.py 的文档上传闸今天吐的就是这一枚), R336 零新增错误码。
    `str(exc)` 是给员工看的那句话: 先告诉他下一步做什么, 再说不支持的是哪个格式。
    """

    code = "unsupported_file"

    def __init__(self, filename: str, extension: str, message: str) -> None:
        super().__init__(message)
        self.filename = filename
        self.extension = extension


def extension_of(name_or_path: str) -> str:
    """小写后缀; 没有后缀回空串。收口名单与读引擎问的都是这一个值。"""
    return os.path.splitext(str(name_or_path))[-1].lower()


def engine_for(extension: str) -> str | None:
    """这张后缀声明用哪个引擎读; 不在名单里回 None (不是「换个默认引擎试试」)。"""
    return DATA_READ_ENGINES.get(extension)


def engine_is_importable(engine: str | None) -> bool:
    """None = pandas 内置通道 (CSV), 恒可用; 其余一律现读 find_spec, 不缓存、不写死。"""
    if engine is None:
        return True
    try:
        return importlib.util.find_spec(engine) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def unavailable_read_engines(table: dict[str, str | None] | None = None) -> dict[str, str]:
    """通用尺子: 名单里每一枚扩展名, 它的引擎在本机 import 得到吗。回量坏的那些。

    空 dict = 白名单每一格脚下都有引擎。非空 = 有人在名单里挂了一枚读不动的格式:
    要么补依赖, 要么把这一格搬去 `REFUSED_DATA_FILE_READS`, 不许留在收口名单里。
    """
    declared = DATA_READ_ENGINES if table is None else table
    return {
        ext: engine
        for ext, engine in declared.items()
        if engine is not None and not engine_is_importable(engine)
    }


def accepted_data_file_extensions() -> frozenset[str]:
    """对外收口名单 = 引擎声明表的键, 现算。第二份手抄的扩展名清单正是本单的病灶。"""
    return frozenset(DATA_READ_ENGINES)


def refuse_data_file(name_or_path: str) -> UnsupportedDataFile | None:
    """这一份能不能读: 能读回 None, 不能读回一枚话已经说好的拒绝 (调用方决定 raise 还是转 400)。

    三种「不能读」各有各的实话, 不许糊成一句 unsupported file type:
      1) 明确不做的格式 (.xls) -> 另存为什么、在哪一步点;
      2) 名单里根本没有的后缀 -> 把名单现算给他看;
      3) 名单里有、引擎却装不上 -> 这是服务器的锅, 说清楚, 并给一条今天就走得通的退路。
    """
    filename = os.path.basename(str(name_or_path))
    ext = extension_of(name_or_path)

    if ext in REFUSED_DATA_FILE_READS:
        return UnsupportedDataFile(
            filename,
            ext,
            "「{0}」是 {1} 老格式，本系统不读它。{2}".format(filename, ext, REFUSED_DATA_FILE_READS[ext]),
        )

    if ext not in DATA_READ_ENGINES:
        return UnsupportedDataFile(
            filename,
            ext,
            "「{0}」不是本系统能读的数据文件{1}。数据分析只收 {2}，请在 Excel 或 WPS 里把表格"
            "「另存为 *.xlsx」或 CSV 之后再上传。".format(
                filename,
                "" if ext else " (没有文件后缀)",
                " / ".join(
                    "「{0}」".format(item) for item in sorted(accepted_data_file_extensions())
                ),
            ),
        )

    engine = DATA_READ_ENGINES[ext]
    if not engine_is_importable(engine):
        return UnsupportedDataFile(
            filename,
            ext,
            "「{0}」这一份文件本身没问题，但这台服务器上缺读 {1} 所需的组件 ({2})，所以本系统读不了它。"
            "请先在 Excel 或 WPS 里把它「另存为 *.csv」再上传，并把这一句转给管理员补组件。".format(
                filename, ext, engine
            ),
        )

    return None


def ensure_data_file_readable(name_or_path: str) -> None:
    """收口名单之外的文件在这里点名拒绝, 早于任何一次磁盘读。"""
    refusal = refuse_data_file(name_or_path)
    if refusal is not None:
        raise refusal

# ==================== 编码检测 (#4) ====================

ENCODINGS = ["utf-8", "gbk", "gb2312", "gb18030", "latin-1"]


def _detect_encoding(file_path: str) -> str:
    """依次尝试编码，返回第一个成功的"""
    for enc in ENCODINGS:
        try:
            with open(file_path, "r", encoding=enc) as f:
                f.read(4096)
            return enc
        except (UnicodeDecodeError, UnicodeError):
            continue
    return "latin-1"  # 兜底


RECEIPT_KEYS = ('单据编号', '单据号', '单号', '订单编号', '订单号', '报销单号')


def read_csv(file_path: str, *, text_columns: tuple[str, ...] = ()) -> pd.DataFrame:
    """读 CSV，自动检测编码"""
    enc = _detect_encoding(file_path)
    logger.info(f"CSV 编码检测: {enc} ({file_path})")
    # A receipt ID is text even in an otherwise numeric column (003 and 3 can coexist).
    options = {"converters": dict.fromkeys((*RECEIPT_KEYS, *text_columns), str)}
    return pd.read_csv(file_path, encoding=enc, **options)

# ==================== 合并单元格填充 (#6) ====================

MERGED_VALUE_RANGES = "merged_value_ranges"


class AmbiguousExcelMerge(ValueError):
    """A merged numeric value cannot be assigned to a selected detail row."""


def excel_merge_can_repeat(header, first_row: int, *, single_column: bool) -> bool:
    if first_row == 1:
        return True
    from app.common.rbac import ROW_CLASSIFICATION_COLUMNS, ROW_DEPARTMENT_COLUMNS

    return single_column and str(header) in (*ROW_CLASSIFICATION_COLUMNS, *ROW_DEPARTMENT_COLUMNS,
                          "状态", "分类", "类型", "类别", "费用类别", "区域", "门店", "产品", "项目",
                          "商品编码", "发票编号", "凭证编号", "客户", "供应商")


def excel_merge_needs_value_review(value, header) -> bool:
    if value is None or isinstance(value, bool):
        return False
    return (isinstance(value, (int, float)) or bool(re.search(
        r"金额|费用|成本|收入|利润|销量|数量|总额|单价|占比|预算|净额|税额|余额", str(header)
    )) or bool(re.fullmatch(r"[-+]?\d[\d,.]*", str(value).strip())))


def merged_value_ranges(frame: pd.DataFrame, columns=None) -> list[dict]:
    ranges = frame.attrs.get(MERGED_VALUE_RANGES, ())
    if frame.empty or not ranges:
        return []
    relevant = set(frame.columns if columns is None else columns)
    return [span for span in ranges if relevant.intersection(span["columns"])
            and ((frame.index >= span["start_index"]) & (frame.index <= span["end_index"])).any()]


def merged_values_for_preview(visible: pd.DataFrame, ranges: list[dict], *, rows_limited: bool):
    """Explain unallocated cells without disclosing hidden rows or their ranges."""
    if not ranges:
        return visible, []
    if not rows_limited:
        regions = "、".join(span["range"] for span in ranges[:5])
        suffix = f"等 {len(ranges)} 处" if len(ranges) > 5 else ""
        return visible, [f"合并续格无独立数值。合并区域 {regions}{suffix} 的数值归属待复核。"]
    visible = visible.copy()
    for span in ranges:
        indexes = visible.index.to_series().between(span["start_index"], span["end_index"])
        visible.loc[indexes, visible.columns.intersection(span["columns"])] = None
    return visible, ["合并续格无独立数值。部分数值归属待复核，暂不展示。"]


def require_unmerged_values(frame: pd.DataFrame, columns) -> None:
    if ranges := merged_value_ranges(frame, columns):
        regions = "、".join(span["range"] for span in ranges[:5])
        raise AmbiguousExcelMerge(f"工作表「{frame.attrs.get('sheet_name', '')}」的合并数值区域 {regions} 归属待复核。"
                                  "请按原始业务口径写明每条记录的金额，或提供一项金额一行的工作表后重新计算。")


def require_unmerged_values_named_in(frame: pd.DataFrame, question: str) -> None:
    affected = {column for span in merged_value_ranges(frame) for column in span["columns"]}
    named = [column for column in affected if any(name and name in question for name in (
        str(column), re.sub(r'[（(][^）)]+[）)]', '', str(column)).strip(),
    ))]
    require_unmerged_values(frame, named)


def _fill_merged_cells(file_path: str, sheet_name: str | None = None) -> pd.DataFrame | None:
    """Expand headings and known categories, retaining numeric merge provenance."""
    wb = openpyxl.load_workbook(file_path, data_only=True)
    try:
        return merged_worksheet_frame(wb[sheet_name] if sheet_name else wb.worksheets[0])
    finally:
        wb.close()


def merged_worksheet_frame(ws) -> pd.DataFrame | None:
    merges = sorted(ws.merged_cells.ranges, key=lambda item: (item.min_row, item.min_col))
    if not merges:
        return None
    data = [list(row) for row in ws.iter_rows(values_only=True)]
    if not data or not data[0]:
        return pd.DataFrame()

    ranges = []
    for merge in merges:
        first_row, first_col = merge.min_row, merge.min_col
        value, header = data[first_row - 1][first_col - 1], data[0][first_col - 1]
        if excel_merge_can_repeat(header, first_row, single_column=first_col == merge.max_col):
            last_row = 1 if first_row == 1 else merge.max_row
            for row in data[first_row - 1:last_row]:
                row[first_col - 1:merge.max_col] = [value] * (merge.max_col - first_col + 1)
        elif excel_merge_needs_value_review(value, header):
            ranges.append({"range": merge.coord, "anchor": merge.start_cell.coordinate,
                           "columns": tuple(data[0][first_col - 1:merge.max_col]),
                           "start_index": first_row - 2, "end_index": merge.max_row - 2})
    df = pd.DataFrame(data[1:], columns=data[0])
    if ranges:
        df.attrs[MERGED_VALUE_RANGES] = tuple(ranges)
    return df

# ==================== 文件加载 ====================

def calendar_dates(values: pd.Series) -> pd.Series:
    """Read calendar values, including integer YYYYMM, without epoch coercion."""
    raw = values.astype(str)
    compact_month = raw.str.fullmatch(r"\d{6}")
    normalized = raw.where(~compact_month, raw.str[:4] + '-' + raw.str[4:])
    return pd.to_datetime(normalized, errors="coerce", format="mixed")


def normalize_calendar_query(query: str) -> str:
    # Expand complete months before the day parser, so a follow-up replaces
    # both endpoints and shares the same inclusive dates as the calculation.
    def month_span(match: re.Match[str]) -> str:
        year, month, last_year, last_month = match.groups()
        last_year = last_year or year
        if not (1 <= int(month) <= 12 and 1 <= int(last_month) <= 12):
            raise ValueError("月份应在 1 月到 12 月之间，请核对统计期间。")
        last_day = monthrange(int(last_year), int(last_month))[1]
        return f"{year}-{month.zfill(2)}-01 至 {last_year}-{last_month.zfill(2)}-{last_day}"

    query = re.sub(
        r"(?<!\d)(\d{4})\s*年\s*(\d{1,2})\s*月\s*(?:至|到|~|～)\s*"
        r"(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月(?!\s*\d+\s*[日号])",
        month_span, query,
    )
    query = re.sub(
        r"(?<!\d)(\d{4})\s*年\s*(\d+)\s*月(?:\s*(\d+)\s*[日号])?",
        lambda match: "-".join(part.zfill(2) for part in match.groups() if part is not None),
        query,
    )
    return re.sub(
        r"(?<![\d/-])((\d{4})[-/](\d{1,2})[-/]\d{1,2})(\s*(?:至|到|~|～)\s*)"
        r"(?:(\d+)\s*月\s*)?(\d+)\s*[日号]",
        lambda match: f"{match[1]}{match[4]}{match[2]}-{(match[5] or match[3]).zfill(2)}-{match[6].zfill(2)}",
        query,
    )


_CALENDAR_MONTH_TOKEN = r"\d{4}[-/]\d{1,2}"
_CALENDAR_DATE_TOKEN = rf"{_CALENDAR_MONTH_TOKEN}[-/]\d{{1,2}}"
_CALENDAR_TOKEN = rf"(?<![\d/-])({_CALENDAR_MONTH_TOKEN}(?:[-/]\d{{1,2}})?)(?![\d/-])"
_CALENDAR_PERIOD_PATTERN = rf"{_CALENDAR_TOKEN}(?:\s*(?:至|到|~|～)\s*{_CALENDAR_TOKEN})?"


def calendar_query_periods(query: str) -> list[re.Match[str]]:
    """Find complete period expressions in a normalized data query."""
    periods = list(re.finditer(_CALENDAR_PERIOD_PATTERN, query))
    # A malformed date must not make a scoped question an unfiltered calculation.
    if re.search(r"(?<!\d)\d{4}[-/](?:\d{3,}|\d{1,2}[-/](?!\d{1,2}(?![\d/-])))", query):
        raise ValueError("日期范围无法确定，请填写有效起止日期。")
    if any(not match[2] and re.match(r"\s*(?:至|到|~|～)\s*(?=\d|今|昨|本月|下月|次日|$)", query[match.end():])
           for match in periods):
        raise ValueError("请填写完整的统计起止日期或一个月份。")
    return periods


def calendar_columns(df: pd.DataFrame) -> list:
    return [column for column in df.columns
            if "日期" in str(column) or "月份" in str(column) or str(column) == "年月"
            or pd.api.types.is_datetime64_any_dtype(df[column])
            or (str(column).endswith("时间") and not pd.api.types.is_numeric_dtype(df[column]))]


def _filter_numeric_conditions(df: pd.DataFrame, query: str):
    import operator
    operations = {'不低于': operator.ge, '不少于': operator.ge, '至少': operator.ge,
        '大于等于': operator.ge, '>=': operator.ge, '不高于': operator.le, '不超过': operator.le,
        '至多': operator.le, '小于等于': operator.le, '<=': operator.le, '大于': operator.gt,
        '超过': operator.gt, '高于': operator.gt, '>': operator.gt, '小于': operator.lt,
        '低于': operator.lt, '<': operator.lt, '等于': operator.eq, '==': operator.eq}
    pattern = '|'.join(map(re.escape, [*operations, '!=', '≠']))
    condition = rf'({pattern})\s*([-+]?\d+(?:\.\d+)?)\s*(万元|千元|亿元|美元|元|%|％|万|千|亿|人|笔|条|件)?'
    conditions = list(re.finditer(condition, query))
    if not conditions:
        return df, query, []
    clauses = [clause for clause in re.split(r'[，。；;\n]', query) if re.search(condition, clause)]
    if any(re.search(r'或者|或|任一|其中之一|不满足|并非|不大于|不小于|不等于|!=|≠', clause) for clause in clauses):
        raise ValueError('数值筛选含有尚未支持的或/否定关系，请拆分问题并明确条件，未改算全表。')
    selected, notes, cleaned = df, [], query
    for match in conditions:
        prefix = re.split(r'[，。；;\n]|且|并且|并', query[:match.start()])[-1].rstrip()
        candidates = []
        for column in df.select_dtypes(include=['number']).columns:
            name = str(column)
            alias = re.sub(r'[（(][^）)]+[）)]', '', name).strip()
            if any(prefix.endswith(key) or prefix.endswith(key + '的') for key in {name, alias}):
                candidates.append(column)
        # Do not read 3万元 as 3元 or 1,000 as 1, or substitute another metric.
        tail = query[match.end():]
        if len(candidates) != 1 or re.match(r'[\d.eE]|,\d|[万千亿%％]', tail):
            raise ValueError('数值筛选的字段或数值无法确定，请写明完整列名和数值，未改算全表。')
        column = candidates[0]
        require_unmerged_values(selected, [column])
        unit = match.group(3) or ''
        declared = re.search(r'[（(]([^）)]+)[）)]', str(column))
        if unit and (not declared or unit != declared.group(1)):
            raise ValueError(f'字段「{column}」与筛选值的单位不一致或未标注，请确认同一单位，未自动换算。')
        op, value = match.group(1), float(match.group(2))
        selected = selected.loc[operations[op](selected[column], value)].copy()
        notes.append(f'{column}{op}{match.group(2)}{unit}')
        cleaned = cleaned.replace(match.group(0), '', 1)
    return selected, cleaned, notes


def filter_explicit_categories(
    df: pd.DataFrame, query: str, *, category_frame: pd.DataFrame | None = None,
    source_filename: str = "", previous_period: bool = False, previous_year: bool = False,
) -> pd.DataFrame:
    """在计算、样本和图表之前执行用户明确引用的分类筛选。"""
    from app.agents.task_review import REPORT_TITLE, whole_row_dedup_requested

    query = REPORT_TITLE.sub('', query)
    if source_filename:
        # The selected filename is a data reference, even if it contains a date or a status.
        query = re.sub(rf'[《「“"]?{re.escape(source_filename)}[》」”"]?(?:\s*[中内])?', "", query)
    query = normalize_calendar_query(query)
    selected, notes = df, []
    domain = df if category_frame is None else category_frame
    periods = calendar_query_periods(query)
    if len({match.groups() for match in periods}) > 1:
        raise ValueError("包含多段统计期间，请逐项明确口径。")
    if (previous_period or previous_year) and not periods:
        raise ValueError("请为规则填写单日、完整的统计起止日期或一个月份。")
    date_columns = calendar_columns(df) if periods else []
    if periods:
        first, last = periods[0].groups()
        by_month = not re.fullmatch(_CALENDAR_DATE_TOKEN, first)
        if last and (by_month or not re.fullmatch(_CALENDAR_DATE_TOKEN, last)):
            raise ValueError("请填写完整的统计起止日期或一个月份。")
        start = pd.to_datetime(first + "-01" if by_month else first, errors="coerce")
        end = pd.to_datetime(last, errors="coerce") if last else start
        if by_month and pd.notna(end):
            end += pd.offsets.MonthEnd(1)
        named_dates = [c for c in date_columns if str(c) in query]
        named_dates = [c for c in named_dates if not any(str(c) in str(other) for other in named_dates if other != c)]
        chosen_dates = named_dates or date_columns
        if len(chosen_dates) != 1 or pd.isna(start) or pd.isna(end) or start > end:
            raise ValueError("日期字段或日期范围无法确定，请明确字段和有效起止日期。")
        if previous_year:
            # Whole months include the last calendar day even in a leap year.
            whole_months = start.day == 1 and end.is_month_end
            if not whole_months and any(d.month == 2 and d.day == 29 for d in (start, end)):
                raise ValueError("去年没有对应的 2 月 29 日，请选择完整月份。")
            if end >= start + pd.DateOffset(years=1):
                raise ValueError("比较去年同期时，请选择不超过一年的范围。")
            start, end = start - pd.DateOffset(years=1), end - pd.DateOffset(years=1)
            if whole_months:
                end += pd.offsets.MonthEnd(0)
        elif previous_period:
            if start.day == 1 and end.is_month_end:
                month_count = (end.year - start.year) * 12 + end.month - start.month + 1
                start, end = start - pd.DateOffset(months=month_count), start - pd.Timedelta(days=1)
            else:
                length = end - start + pd.Timedelta(days=1)
                start, end = start - length, end - length
        date_column = chosen_dates[0]
        raw_dates = df[date_column].astype(str)
        month_precision = ("月份" in str(date_column) or str(date_column) == "年月"
                           or raw_dates.str.fullmatch(rf"{_CALENDAR_MONTH_TOKEN}|\d{{6}}").any())
        if month_precision and (start.day != 1 or not end.is_month_end):
            raise ValueError(f"字段「{date_column}」仅有月度精度，无法判断月内起止日期，请改用完整月份或提供逐日数据。")
        values = calendar_dates(df[date_column])
        if values.isna().any() or not raw_dates.str.contains(r"\d{4}").all():
            raise ValueError(f"日期字段「{date_column}」有缺失或无法识别的日期，未静默忽略。")
        # Offset-bearing timestamps use the calendar day recorded by the source.
        if isinstance(values.dtype, pd.DatetimeTZDtype):
            values = values.dt.tz_localize(None)
        elif values.dtype == object:
            values = values.map(lambda value: pd.Timestamp(value).tz_localize(None))
        selected = df.loc[values.between(start, end + pd.Timedelta(days=1), inclusive="left")].copy()
        label = f"{start:%Y-%m}" if by_month else f"{start:%Y-%m-%d}"
        if not by_month and start != end:
            label += f" 至 {end:%Y-%m-%d}"
        selected.attrs["requested_period"] = f"{label}（{date_column}）"
        notes.append(selected.attrs["requested_period"])
    selected, category_query, numeric_notes = _filter_numeric_conditions(selected, query)
    notes.extend(numeric_notes)
    # Resolve common 已经X wording only against values that really exist in the table.
    columns = select_text_columns(df)
    known_values = {str(v) for c in columns for v in domain[c].dropna().unique()}
    department = next((c for c in columns if str(c) == "部门"), None)
    if department is not None:
        mentioned = [str(value) for value in domain[department].dropna().unique()
            if len(str(value)) > 1 and (
                re.search(rf"(?:仅|只)\s*{re.escape(str(value))}(?=\s|的|发|记|报|，|。|；|;|$)", query)
                or re.search(rf"{re.escape(str(value))}\s*(?:{_CALENDAR_DATE_TOKEN}|\d{{4}}[-/]\d{{1,2}}\b|发生日期|的报销|的记录)", query))]
        if len(mentioned) == 1:
            selected = selected.loc[selected[department].astype(str).eq(mentioned[0])].copy()
            notes.append(f"部门仅包含{mentioned[0]}")
    query = category_query
    for value in sorted(known_values, key=len, reverse=True):
        if value.startswith("已") and len(value) > 1:
            query = query.replace("已经" + value[1:], value)
    metrics = {str(column) for column in df.select_dtypes(include=["number"]).columns}
    metric_names = "|".join(re.escape(name) for name in sorted(metrics, key=len, reverse=True) if name)
    amount_terms = "金额|费用|记录|数据|总额" + ("|" + metric_names if metric_names else "")
    category_amount_pattern = rf"(?:统计|合计|汇总|计算)([^，。；;\n]+?)的\s*(?:{amount_terms})(?!数|量)"
    period_prefix = ""
    if periods:
        date_field = rf"(?:{re.escape(str(date_column))}\s*(?:为|是|等于|[：:=])?\s*)?"
        period_prefix = rf"{date_field}{_CALENDAR_PERIOD_PATTERN}\s*[的内]?\s*"
    # Numbered questions often start directly with "2026年11月商品编码为 X 的净销售额".
    # Bind the named field even when the user omitted the verb "统计".
    fields = "|".join(re.escape(str(c)) for c in columns if c not in date_columns and str(c))
    named_amount = (rf"(?:^|[，。；;\n])\s*(?:{period_prefix})?"
                    rf"(?P<condition>(?:{fields})\s*(?:为|是|等于|[:：=])\s*[^，。；;\n]+?)的\s*(?:{amount_terms})(?!数|量)"
                    if fields else r"(?!)")
    for exclude, pattern in (
        (False, r"(?<![不非])(?:仅|只)(?:统计|计算|包含|保留|分析|汇总)([^，。；;\n]+)"),
        (True, r"(?:排除|不含|不计入|不统计)([^，。；;\n]+)"),
        (True, r"([^，。；;\n]+?)(?:不计入|不统计)(?=[，。；;\n]|$)"),
        (False, category_amount_pattern),
        (False, named_amount),
    ):
        for match in re.finditer(pattern, query):
            # The calendar prefix may itself capture the start and end date.
            clause = match.group("condition" if pattern == named_amount else 1)
            # A short reference such as “复测费用表” can name the selected
            # “CC-308 复测费用核算.xlsx”. Never swallow a real category.
            if pattern == category_amount_pattern and source_filename:
                title = os.path.splitext(os.path.basename(source_filename))[0].split()[-1:]
                short = re.fullmatch(r"([\u4e00-\u9fff]{4,})表", clause.strip())
                if (short and title and re.fullmatch(re.escape(short[1]) + r"(?:表|核算|明细|汇总)?", title[0])
                        and not any(v and v in clause for v in known_values)
                        and not any(str(c) in clause for c in columns)):
                    continue
            # “这张表全部记录的费用金额” specifies scope, not a category.
            if pattern == category_amount_pattern and re.fullmatch(
                r'(?:(?:这张|这份|本|该|所选|当前)?(?:表格|数据表|表|文件)(?:中|内|里)?的?)?'
                r'(?:全部|所有)(?:的)?(?:记录|明细|数据|行)', clause.strip()
            ):
                continue
            # "只统计11月的净销售额（元）合计" requests a numeric aggregation,
            # not a category called "净销售额（元）合计". Only accept an exact
            # numeric column (including any unit), never an unrelated condition.
            if not exclude and period_prefix:
                body = re.sub(rf"^{period_prefix}", "", clause.strip(), count=1)
                if body != clause.strip():
                    metric = re.sub(r"\s*(?:的\s*)?(?:合计|总计|求和|平均值|均值|平均)$", "", body).strip()
                    if metric in metrics:
                        continue
            values = re.findall(r'[「“"]([^」”"]+)[」”"]', clause)
            columns = select_text_columns(df)
            # Prefer the longest explicit column name (复核状态 must not also name 状态).
            named = [c for c in columns if c not in date_columns and str(c) in clause]
            named = [c for c in named if not any(str(c) in str(other) for other in named if other != c)]
            if pattern == category_amount_pattern and len(named) == 1:
                field = re.escape(str(named[0]))
                grouping = rf'按\s*(?:{field}|「{field}」|“{field}”|"{field}")\s*(?:分组)?'
                group_clause = re.sub(rf"^{period_prefix}", "", clause.strip()) if period_prefix else clause.strip()
                if re.fullmatch(grouping, group_clause):
                    continue
            if not values and periods and re.search(_CALENDAR_PERIOD_PATTERN, clause):
                # A combined request can name a date column and one real category
                # value in the same clause. The date range was already applied above;
                # it must not become a candidate value for the category column.
                mentioned = {(c, str(v)) for c in columns if c not in date_columns
                    for v in domain[c].dropna().unique()
                    if len(str(v)) > 1 and str(v) in clause}
                if len(mentioned) == 1:
                    column, value = next(iter(mentioned))
                    named, values = [column], [value]
            if not values:
                raw = clause.strip()
                if period_prefix:
                    raw = re.sub(rf"^{period_prefix}", "", raw)
                for column in named:
                    raw = raw.replace(str(column), "", 1)
                raw = re.sub(r"^(?:为|是|等于|中|的|[:：=])+", "", raw).strip()
                known = {str(v) for c in (named or columns) for v in domain[c].dropna().unique()}
                if raw not in known:
                    raw = re.sub(r"的\s*(?:金额|费用|总额)\s*(?:[（(][^）)]+[）)])?\s*"
                                 r"(?:的\s*)?(?:合计|总计|求和|平均值|均值|平均)?$", "", raw).strip()
                raw = re.sub(r"(?:的)?(?:记录|数据|费用|订单|金额)$", "", raw).strip()
                values = [raw] if raw in known else [v.strip() for v in re.split(r"或者|以及|或|和|与|、", raw)]
                # “仅统计金额” is an operation, not a categorical condition.
                if not named and not any(v in known for v in values):
                    operations = metrics | {"合计", "总金额", "金额合计", "总额", "行数", "总行数", "记录数", "总记录数", "数量", "总数"}
                    operation = raw
                    if period_prefix:
                        operation = re.sub(rf"^{period_prefix}", "", operation)
                    operation = re.sub(r"^(?:这份|这张|该|本|全部|所有|所选|已选|当前选中|选中)的?(?:数据|表格|文件|表)?的?", "", operation)
                    if not raw or not operation or raw in operations or operation in operations:
                        continue
                    raise ValueError("无法确定分类筛选条件，请写明列名及表中实际取值。")
            candidates = named or [
                c for c in columns
                if set(values).issubset(set(domain[c].dropna().astype(str)))
            ]
            if len(candidates) != 1:
                raise ValueError("无法确定筛选字段，请写明列名及表中实际取值。")
            column = candidates[0]
            unknown = set(values) - set(domain[column].dropna().astype(str))
            if unknown:
                raise ValueError(f"字段「{column}」没有取值：{'、'.join(sorted(unknown))}")
            mask = selected[column].astype(str).isin(values)
            selected = selected.loc[~mask if exclude else mask].copy()
            notes.append(f"{column}{'排除' if exclude else '仅包含'}{'、'.join(values)}")
    if whole_row_dedup_requested(query):
        # Work only within the caller's visible and already filtered rows.
        # Keep the source table unchanged, and never collapse an ambiguous merge.
        require_unmerged_values(selected, list(selected.columns))
        before = len(selected)
        selected = selected.drop_duplicates(keep="first").copy()
        notes.append(f"全部字段相同的记录只计一次，去除 {before - len(selected)} 条重复记录")
    if notes:
        # Multiple parser patterns can recognize the same natural-language
        # condition. Keep the provenance readable and deterministic instead of
        # repeating an identical filter in the answer and exported report.
        notes = list(dict.fromkeys(notes))
        selected.attrs["filter_note"] = (
            f"实际筛选：{'；'.join(notes)}；筛选前 {len(df)} 行，筛选后 {len(selected)} 行。"
        )
    return selected


def load_excel(file_path: str, *, query: str = "", text_columns: tuple[str, ...] = (),
               preserve_positions: bool = False) -> pd.DataFrame:
    """统一入口：自动识别收口名单里的格式，处理合并单元格。

    R336：进门先问「这一枚后缀在本机真有读引擎吗」，拒绝发生在任何一次磁盘读之前。
    旧实现把答案押在 `engine = "openpyxl" if ext == ".xlsx" else "xlrd"` 上，而 xlrd 从来
    不在依赖里：客户传一份真 .xls 上来，收到的是一条运行时 import 失败（更早一步还会先在
    openpyxl 的 InvalidFileException 上炸开），不是一句「请另存为 .xlsx」。
    """
    ensure_data_file_readable(file_path)
    ext = extension_of(file_path)

    # 走哪条腿由那张声明表决定，不由读腿里再抄一份后缀判断决定：
    # 引擎写着 None = pandas 内置通道（今天只有 .csv），其余一律 engine_for(ext) 交给 pandas。
    # 上一版这里写的是 `if ext == ".csv"` 加一句 `else "xlrd"`，两处手抄各错一半。
    if engine_for(ext) is None:
        return read_csv(file_path, text_columns=text_columns) if text_columns else read_csv(file_path)

    # 收口名单里剩下的表格格式（今天只有 .xlsx），引擎名从 DATA_READ_ENGINES 现取
    book = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        sheet_names = book.sheetnames
    finally:
        book.close()
    positive = re.sub(r"(?:不要|别|无需|不)(?:读取|读|分析|使用|查看)[^，。；;\n]*", "", query)
    requested = [a or b for a, b in re.findall(
        r'[「“"]([^」”"]+)[」”"]\s*工作表|工作表\s*[「“"]([^」”"]+)[」”"]', positive
    )]
    unknown = [name for name in requested if name not in sheet_names]
    if unknown:
        raise ValueError(f"工作表「{unknown[0]}」不存在；可选：{'、'.join(sheet_names)}")
    matches = list(dict.fromkeys(requested)) or [name for name in sheet_names if name in positive]
    if len(matches) > 1:
        raise ValueError(f"本次分析请选择一张工作表；题目包含：{'、'.join(matches)}")
    sheet_name = matches[0] if matches else sheet_names[0]
    df = _fill_merged_cells(file_path, sheet_name)
    if df is None:
        # Protect literal codes such as "NA" before pandas applies its missing-value rules.
        # Numeric Excel cells stay numeric, so callers can reject ambiguous product IDs.
        def preserve_text(value):
            return '\x01' + value if isinstance(value, str) and value else value

        text_columns = tuple(dict.fromkeys((*RECEIPT_KEYS, *text_columns)))
        options = {"converters": dict.fromkeys(text_columns, preserve_text)}
        df = pd.read_excel(file_path, engine=engine_for(ext), sheet_name=sheet_name, **options)
        for column in df.columns.intersection(text_columns):
            df[column] = df[column].map(lambda value: value[1:] if isinstance(value, str) else value)

    # 清理：删全空行/列
    df.dropna(how="all", inplace=True)
    df.dropna(axis=1, how="all", inplace=True)
    if not preserve_positions and not df.attrs.get(MERGED_VALUE_RANGES):
        df.reset_index(drop=True, inplace=True)
    df.attrs.update(sheet_name=sheet_name, sheet_names=sheet_names)

    return df

# ==================== Excel 数据画像 (#1) ====================

def _is_text_series(series: pd.Series) -> bool:
    """文本列的语义判定：只问 pandas.api.types 这一族谓词，不和字面 dtype 串比较。

    R182：pandas 3 起字符串列的 dtype 是 `str`，旧实现那一支比的是字面「object」，
    真机数据上基本进不去 —— text_columns 常年为空、每列「多少个不同取值」永远不发，
    数据面板等于对客户说「这台机器上没有文本列」。判类别要判语义，不判 dtype 的写法：
    - is_string_dtype 收 str / string，也收装着字符串的 object 列与 category 列；
    - is_object_dtype 再兜住混装列（字符串与数字同列）与全空的 object 列 —— 旧实现
      把它们算作文本列，不收进来就等于让这批列从两份名单里一起消失（假干净）；
    - 数值（含 bool）先出局：一列同时进 numeric 与 text 两份名单，等于对同一列说两次谎。
    日期与时间差不归这两份名单里的任何一份，维持原样。
    """
    if pd.api.types.is_numeric_dtype(series):
        return False
    return bool(pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series))


def select_text_columns(frame: pd.DataFrame) -> list:
    """一帧里文本列的名单 —— 判定复用 `_is_text_series`，本函数不另立第二份谓词。

    R185 把这格口径公开成出口：`app/agents/tools.py` 的 analyze_data 那条腿原先自己写了一份
    `select_dtypes`，只按字面 dtype 串「object」判定；它今天全凭 pandas 3 那条声明要移除的兼容通道
    才勉强捞到 `str` 列（每调一次发一枚 Pandas4Warning），而 `string` / `category` 两族当场漏掉。
    兼容通道一撤，这份名单就从「勉强对」滑成「恒空」，「哪个/谁最XX」那一支随之饿死。

    返回原始列标签而不是 `str(col)`：画像里的 `text_columns` 是给人看的显示名，这一份是要拿去
    `frame[col]` 取数的键，两者同源于同一个谓词，但不能互相顶替。
    """
    return [column for column in frame.columns if _is_text_series(frame[column])]


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """
    生成数据画像：
    - 行列数、列名、类型
    - 数值列统计（均值/最大/最小/缺失）
    - 文本列唯一值数量

    「有列无行」是一张合法的空表画像，不是一条错误。只交了表头的 CSV/Excel 在 pandas 里
    恰好 df.empty 为真，旧实现把它和「真的什么都没解析出来」一起塞进 `{"error": ...}`，
    前端 `v-if="profile"` 判真之后去读 profile.columns.length，上传空表就当场抛。
    现在：空表交回形状完整的画像并带 empty 标记；只有零列才走错误形状，
    错误走既有信封 ErrorEnvelope 与既有稳定码（app/agents/contracts.py）。
    契约与空列口径钉在 tests/test_r170_header_only_dataframe_profile.py。
    """
    row_count = int(len(df))
    column_names = list(df.columns)
    if not column_names:
        return _profile_failure(
            "parse_failed",
            "这份文件没有解析出任何列，无法生成数据画像；请确认文件里有表头行。",
        )

    profile = {
        "rows": row_count,
        "columns": len(column_names),
        "column_count": len(column_names),
        # 0 行不等于统计失败：这是一张开张空表，标记让读的人和界面分得清这两种「空」。
        "empty": row_count == 0,
    }

    merged_columns = {column for span in merged_value_ranges(df) for column in span["columns"]}
    cols_info = []
    numeric_names: list[str] = []
    text_names: list[str] = []
    for col in column_names:
        series = df[col]
        dtype = str(series.dtype)
        missing = int(series.isna().sum())
        missing_pct = round(missing / max(row_count, 1) * 100, 1)
        is_numeric = bool(pd.api.types.is_numeric_dtype(series))
        # 一次判定两处共用：汇总名单与逐列统计键必须由同一个布尔派生，否则两份名单各说各话。
        is_text = _is_text_series(series)

        # 分类按语义谓词走，不按「统计键在不在」走：空表不发统计量，后者会把 float 列说成文本列。
        if is_numeric:
            numeric_names.append(str(col))
        elif is_text:
            text_names.append(str(col))

        info = {
            "name": str(col),
            "dtype": dtype,
            "missing": missing,
            "missing_pct": missing_pct,
        }

        if row_count == 0:
            # 空列的口径，定死不许留白：一个单元格都没有 => missing 0 / missing_pct 0.0；
            # 一个取值都没有 => 唯一值 0 个。数值列不发 min/max/mean/sum —— 0 行的均值不是
            # 一个数，写 0 会把「没有数据」说成「数据是 0」，写 None 会让界面印出「最小 null」。
            info["unique_values"] = 0

        # 数值列
        elif is_numeric and col not in merged_columns:
            info["min"] = _safe_float(series.min())
            info["max"] = _safe_float(series.max())
            info["mean"] = _safe_float(series.mean())
            info["sum"] = _safe_float(series.sum(min_count=1))

        # 文本列
        elif is_text:
            info["unique_values"] = int(series.nunique())

        cols_info.append(info)

    profile["columns"] = cols_info

    # 摘要
    profile["numeric_columns"] = numeric_names
    profile["text_columns"] = text_names
    profile["total_missing"] = int(df.isna().sum().sum())

    # 行数抽样提示 (#5)
    if row_count > 10000:
        profile["warning"] = f"文件较大 ({row_count} 行)，建议抽样分析。统计信息基于全量数据。"

    return profile


def _profile_failure(code: str, message: str) -> dict[str, Any]:
    """画像层的错误形状：只有既有信封，不新造字段与裸码。

    键名 error 是这里本来就在用的那一个，换掉的只是它的值：从「人读得懂、机器读不懂」的裸中文
    换成 app/agents/contracts.py::ErrorEnvelope，码名走封闭枚举，前端 lib/errcodes.js 才有归一的地方。
    除它以外一个键都不给，免得错误形状长得像画像。
    """
    envelope = ErrorEnvelope(code=code, message=message, retryable=False)
    return {"error": envelope.model_dump()}


def _safe_float(val) -> float | None:
    """安全转 float，处理 NaN"""
    try:
        if pd.isna(val):
            return None
        return round(float(val), 2)
    except (ValueError, TypeError):
        return None

# ==================== pandas 纠错 (#2) ====================

# 禁止的危险模块
FORBIDDEN_IMPORTS = {"os", "sys", "subprocess", "shutil", "importlib",
                      "__import__", "eval", "exec", "open", "compile"}


_ALLOWED_QUERY_NAMES = {
    "df",
    "pd",
    "abs",
    "all",
    "any",
    "bool",
    "dict",
    "enumerate",
    "filter",
    "float",
    "int",
    "len",
    "list",
    "map",
    "max",
    "min",
    "range",
    "round",
    "set",
    "sorted",
    "str",
    "sum",
    "tuple",
    "type",
    "zip",
    "True",
    "False",
    "None",
}
_ALLOWED_METHODS = {
    "abs", "all", "any", "astype", "between", "count", "describe", "dropna",
    "fillna", "head", "idxmax", "idxmin", "isna", "max", "mean", "median",
    "min", "nunique", "notna", "reset_index", "round", "sort_values", "std",
    "sum", "tail", "to_dict", "var", "groupby", "agg", "items", "value_counts",
}
_ALLOWED_PD_ATTRS = {"isna", "notna", "to_datetime", "to_numeric", "Series", "DataFrame"}


def _validate_query_ast(code: str) -> str | None:
    try:
        tree = ast.parse(code, mode="eval")
    except SyntaxError as exc:
        return f"查询表达式语法错误: {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in _ALLOWED_QUERY_NAMES:
            return f"禁止使用名称: {node.id}"
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                return "禁止访问私有或内部属性"
            if isinstance(node.value, ast.Name) and node.value.id == "pd":
                if node.attr not in _ALLOWED_PD_ATTRS:
                    return f"禁止使用 pandas 属性: {node.attr}"
            elif node.attr not in _ALLOWED_METHODS and node.attr not in {"loc", "iloc", "columns", "index", "shape", "values", "dtypes"}:
                return f"禁止使用 DataFrame 属性或方法: {node.attr}"
        if isinstance(node, ast.Call):
            function = node.func
            if isinstance(function, ast.Name) and function.id not in _ALLOWED_QUERY_NAMES:
                return f"禁止调用名称: {function.id}"
            if isinstance(function, ast.Attribute) and function.attr not in _ALLOWED_METHODS and function.attr not in _ALLOWED_PD_ATTRS:
                return f"禁止调用方法: {function.attr}"
        if isinstance(node, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef, ast.Import, ast.ImportFrom,
                             ast.Assign, ast.NamedExpr, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
                             ast.Await, ast.Yield, ast.YieldFrom)):
            return f"禁止使用表达式类型: {type(node).__name__}"
    return None


def _query_chart_series(result) -> dict | None:
    """Preserve complete numeric query output before JSON drops index information."""
    import math
    if isinstance(result, pd.Series) and result.index.is_unique:
        labels, values, dimension = list(result.index), result, result.index.name
    elif isinstance(result, pd.DataFrame) and result.shape[1] == 2 and result.columns.is_unique:
        labels, values, dimension = result.iloc[:, 0].tolist(), result.iloc[:, 1], result.columns[0]
    else:
        return None
    if not 2 <= len(values) <= 50 or not pd.api.types.is_numeric_dtype(values.dtype) or pd.api.types.is_bool_dtype(values.dtype):
        return None
    if any(not pd.api.types.is_scalar(label) or pd.isna(label) or not str(label).strip() for label in labels):
        return None
    labels = list(map(str, labels))
    if len(set(labels)) != len(labels):
        return None
    try:
        numbers = [float(value) for value in values]
    except (TypeError, ValueError, OverflowError):
        return None
    if not all(math.isfinite(value) for value in numbers):
        return None
    return {'labels': labels, 'values': numbers, 'dimension': str(dimension or '结果项')}


def compile_explicit_aggregate(df: pd.DataFrame, query: str) -> str | None:
    """Compile a fully specified single-column aggregate question to safe_query syntax."""
    if not isinstance(query, str) or not isinstance(df, pd.DataFrame):
        return None
    text = normalize_calendar_query(query.strip())
    period = re.match(
        r"^(?P<first>\d{4}-\d{2}(?:-\d{2})?)(?:\s*(?:至|到)\s*"
        r"(?P<last>\d{4}-\d{2}(?:-\d{2})?))?\s*",
        text,
    )
    if period:
        first, last = period.group("first"), period.group("last")
        if last and len(first) != len(last):
            return None
        # A single-day calculation can only compile after the date filter ran.
        if ((len(first) == 10 and not last and not df.attrs.get('requested_period'))
                or (len(first) == 7 and last)):
            return None
        for value in (first, last):
            if value is None:
                continue
            try:
                _datetime.datetime.strptime(value, "%Y-%m-%d" if len(value) == 10 else "%Y-%m")
            except ValueError:
                return None
        text = text[period.end():]
    elif re.match(r"^\d{4}-\d{2}(?:-\d{2})?", text):
        # A date-looking but incomplete/invalid prefix must not be reinterpreted as prose.
        return None

    columns = list(df.columns)
    try:
        if len(columns) != len(set(columns)):
            return None
    except TypeError:
        return None
    numeric_columns = []
    for column in columns:
        if not isinstance(column, str):
            continue
        dtype = df[column].dtype
        if pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype):
            numeric_columns.append(column)
    if not numeric_columns:
        return None

    aggregate_names = {
        "中位数": "median", "平均值": "mean", "均值": "mean",
        "合计": "sum", "总计": "sum", "记录数": "count",
    }
    verbs = ("分组", "列出", "计算", "统计")
    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
    suffix = r"(?:是多少|为多少|多少)?[？?]?"
    group_columns = [None, *sorted((c for c in columns if isinstance(c, str)), key=len, reverse=True)]

    expressions = set()
    for metric in sorted(numeric_columns, key=len, reverse=True):
        for group in group_columns:
            prefix = r"按" + re.escape(group) if group is not None else ""
            for verb in ("", *verbs):
                pattern = re.compile(
                    r"^" + prefix + re.escape(verb) + re.escape(metric)
                    + r"(?:的)?(?P<aggregate>中位数|平均值|均值|合计|总计|记录数)"
                    + r"(?P<multiplier>(?:乘以?|\*)" + number + r")?"
                    + suffix + r"$"
                )
                match = pattern.fullmatch(text)
                if not match:
                    continue
                multiplier = match.group("multiplier")
                factor = None
                if multiplier:
                    raw = re.sub(r"^(?:乘以?|\*)", "", multiplier)
                    try:
                        factor = float(raw)
                    except (ValueError, OverflowError):
                        return None
                    if not math.isfinite(factor):
                        return None
                aggregate = aggregate_names[match.group("aggregate")]
                arguments = 'min_count=1' if aggregate == 'sum' else ''
                if group is None:
                    expression = f"df[{metric!r}].{aggregate}({arguments})"
                else:
                    expression = f"df.groupby({group!r}, dropna=False)[{metric!r}].{aggregate}({arguments})"
                expressions.add(f"({expression}) * {factor!r}" if factor is not None else expression)
    return expressions.pop() if len(expressions) == 1 else None


def _query_input_columns(code: str):
    """Return explicitly selected columns, or None for a whole-frame expression."""
    tree = ast.parse(code, mode="eval")
    references = {node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "df"}
    columns = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in {"columns", "index", "shape", "dtypes"}:
            references.discard(node.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len":
            references.difference_update(node.args)
        if not isinstance(node, ast.Subscript):
            continue
        source, column = node.value, node.slice
        if isinstance(source, ast.Attribute) and source.attr == "loc":
            if not isinstance(column, ast.Tuple) or len(column.elts) != 2:
                continue
            source, column = source.value, column.elts[1]
        selected = [column]
        if isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and source.func.attr == "groupby":
            if not source.args:
                continue
            selected.extend(source.args)
            source = source.func.value
        labels = [label for item in selected for label in (item.elts if isinstance(item, ast.List) else [item])]
        if source in references and all(isinstance(item, ast.Constant) and isinstance(item.value, str) for item in labels):
            references.remove(source)
            columns.update(item.value for item in labels)
    return None if references else columns


def safe_query(df: pd.DataFrame, code: str, max_retries: int = 3) -> dict[str, Any]:
    """Execute a single pandas expression after AST allow-list validation."""
    if not isinstance(code, str) or not code.strip():
        return {"error": "查询表达式不能为空", "result": None}

    for forbidden in FORBIDDEN_IMPORTS:
        if forbidden in code:
            return {"error": f"禁止使用 {forbidden}，仅允许 pandas 操作", "result": None}

    last_error = _validate_query_ast(code)
    if last_error:
        return {"error": last_error, "result": None}

    if df.attrs.get(MERGED_VALUE_RANGES):
        try:
            require_unmerged_values(df, _query_input_columns(code))
        except AmbiguousExcelMerge as exc:
            return {"error": str(exc), "result": None, "ambiguous_excel_merge": True}

    local_vars = {"df": df, "pd": pd}
    last_error = None
    for attempt in range(max_retries):
        try:
            result = eval(code, {"__builtins__": _safe_builtins()}, local_vars)
            chart_series = _query_chart_series(result)
            if isinstance(result, pd.DataFrame):
                result = result.head(50).to_dict(orient="records")
            elif isinstance(result, pd.Series):
                result = result.to_dict()
            return {"result": result, "error": None, "chart_series": chart_series}
        except Exception as exc:
            last_error = str(exc)
            logger.warning(f"pandas 查询失败 (第 {attempt + 1}/{max_retries} 次): {last_error}")
            if attempt < max_retries - 1:
                code = _add_hint(code, last_error)
                validation_error = _validate_query_ast(code)
                if validation_error:
                    return {"error": validation_error, "result": None}

    return {"error": f"执行失败 (重试 {max_retries} 次): {last_error}", "result": None}

def _safe_builtins() -> dict:
    """受限的 builtins"""
    allowed = {
        "abs": abs, "all": all, "any": any, "bool": bool,
        "dict": dict, "enumerate": enumerate, "filter": filter,
        "float": float, "int": int, "len": len, "list": list,
        "map": map, "max": max, "min": min, "print": print,
        "range": range, "round": round, "set": set, "slice": slice,
        "sorted": sorted, "str": str, "sum": sum, "tuple": tuple,
        "type": type, "zip": zip, "True": True, "False": False,
        "None": None, "Exception": Exception,
    }
    return allowed


def _add_hint(code: str, error: str) -> str:
    """根据错误信息给代码加提示"""
    hint = f"# 上次执行报错: {error}\n# 请修正后重试\n"
    return hint + code

# ==================== 数据合并 + 更新 (#5 多表, #4 数据更新) ====================

def merge_dataframes(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    """多文件结构相同时，自动纵向合并"""
    if len(dfs) <= 1:
        return dfs[0] if dfs else pd.DataFrame()

    base_cols = set(dfs[0].columns)
    for i, df in enumerate(dfs[1:], 2):
        if set(df.columns) != base_cols:
            raise ValueError(f"第 {i} 个文件列名不一致，无法自动合并")

    merged = pd.concat(dfs, ignore_index=True)
    logger.info(f"合并 {len(dfs)} 个文件，共 {len(merged)} 行")
    return merged


def detect_duplicate_columns(new_df: pd.DataFrame, existing_df: pd.DataFrame) -> bool:
    """检测新数据与已有数据是否结构相同（用于判断替换/追加）"""
    return set(new_df.columns) == set(existing_df.columns)
