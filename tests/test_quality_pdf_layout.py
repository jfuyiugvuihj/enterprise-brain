"""Real PDF rendering regressions; only the output directory is isolated."""
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from app.tools import export


@pytest.fixture
def report_output(tmp_path, monkeypatch):
    monkeypatch.setattr(export, "EXPORT_DIR", str(tmp_path))
    return tmp_path


def chart_file(directory, size=(800, 450)):
    path = directory / "bar_a76f345231.png"
    Image.new("RGB", size, "#8dbce6").save(path)
    return str(path)


def image_draws(reader):
    return sum(page.get_contents().get_data().count(b" Do") for page in reader.pages)


def test_short_report_has_no_disclaimer_only_ending_page(report_output):
    path = export.generate_pdf_report("部门费用报告", [
        {"type": "heading", "content": "核验结果"},
        {"type": "text", "content": "试用-财务：2条已支付记录，合计200.00元。"},
    ])
    pages = [page.extract_text() for page in PdfReader(path).pages]
    assert "报告结束" not in "".join(pages)
    assert "200.00元" in pages[-1]
    assert len(pages) <= 2


def test_summary_explains_mean_denominator_and_unconfirmed_unit(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_report_sections
    frame = pd.DataFrame({'部门': ['财务'] * 3, '金额': [100, None, 300]})
    facts = _report_data_facts('合成-缺失金额.csv', frame, '按部门汇总金额')
    reader = PdfReader(export.generate_pdf_report('费用分析简报', _verified_report_sections([facts], '')))
    text = ''.join(page.extract_text() for page in reader.pages).replace('\n', '')
    assert '参与平均：2条有数值记录' in text
    assert '单位待确认' in text
    assert '400.00' in text and '200.00' in text


def test_missing_group_and_recorded_zero_are_distinct_in_chat_chart_and_pdf(report_output):
    import pandas as pd
    from app.agents.tools import _report_chart_metric, _report_data_facts, _verified_data_answer, _verified_report_sections

    question = '按部门汇总金额'
    frame = pd.DataFrame({'部门': ['甲组', '乙组', '丙组'], '金额（元）': [None, 20, 0]})
    facts = _report_data_facts('费用.csv', frame, question)
    answer = _verified_data_answer([facts], question=question)
    assert '| 甲组 | 缺数据 |' in answer
    assert '| 丙组 | 0.00 |' in answer
    assert facts['metrics'][0]['non_null'] == 2
    assert dict(_report_chart_metric([facts])[1]) == {'乙组': 20, '丙组': 0}
    sections = _verified_report_sections([facts], '')
    group_rows = next(item['rows'] for item in sections if '占筛选合计' in item.get('headers', []))
    assert ['甲组', '缺数据', '不适用'] in group_rows
    assert ['丙组', '0.00', '0.00%'] in group_rows
    report = PdfReader(export.generate_pdf_report('缺失金额核查', sections))
    assert '缺数据' in ''.join(page.extract_text() for page in report.pages)


def test_all_missing_amount_does_not_display_a_zero_total(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_data_answer, _verified_report_sections

    question = '按部门汇总金额'
    frame = pd.DataFrame({'部门': ['甲组'], '金额（元）': [float('nan')]})
    facts = _report_data_facts('费用.csv', frame, question)
    assert '金额（元）合计：缺数据' in _verified_data_answer([facts], question=question)
    sections = _verified_report_sections([facts], '')
    assert sections[0]['cards'][0]['value'] == '缺数据'
    assert all('合计 0.00' not in str(item) for item in sections)


def test_report_resolves_the_named_amount_before_a_presentation_instruction(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_report_sections

    frame = pd.DataFrame({'部门': ['财务', '运营'], '金额（元）': [100, 300], '预算（元）': [900, 900]})
    question = '按部门汇总金额（元）并列出合计，生成一份PDF报告。'
    facts = _report_data_facts('费用.csv', frame, question)
    assert [metric['column'] for metric in facts['metrics']] == ['金额（元）']
    with pytest.raises(ValueError, match='利润（元）'):
        _report_data_facts('费用.csv', frame, question.replace('金额（元）', '利润（元）'))

    pages = PdfReader(export.generate_pdf_report('费用分析简报', _verified_report_sections([facts], ''))).pages
    assert '400.00' in ''.join(page.extract_text() for page in pages)


def test_report_uses_the_requested_group_instead_of_the_date_filter(report_output):
    import pandas as pd
    from app.agents.tools import _report_chart_metric, _report_data_facts, _verified_report_sections

    frame = pd.DataFrame({
        '发生日期': ['2026-01-05', '2026-03-05', '2026-05-05'],
        '费用类别': ['差旅', '办公', '差旅'],
        '金额（元）': [1000, 1500, 2100],
    })
    question = ('按发生日期筛选 2026-01-01 至 2026-06-30，按费用类别汇总金额（元）并列出合计；'
                '导出含图 PDF 报告，附各费用类别的柱状图。')
    facts = _report_data_facts('费用.csv', frame, question)
    metric, groups, _ = _report_chart_metric([facts], question)
    assert metric['dimension'] == '费用类别' and not metric['time_dimension']
    assert dict(groups) == {'差旅': 3100, '办公': 1500}
    assert facts['date_extremes']['column'] == '发生日期'
    pages = PdfReader(export.generate_pdf_report('费用分析简报', _verified_report_sections([facts], ''))).pages
    text = ''.join(page.extract_text() for page in pages)
    assert all(value in text for value in ('费用类别', '3,100.00', '1,500.00', '4,600.00'))


def test_short_verified_answer_pdf_keeps_content_without_a_separate_cover(report_output):
    from app.agents.tools import _report_sections
    sections = _report_sections([{'period': '2026-01 至 2026-02'}], '', '金额合计35元，原分析内容。')
    reader = PdfReader(export.generate_pdf_report('经营分析简报', sections))
    assert len(reader.pages) == 1
    assert '金额合计35元' in reader.pages[0].extract_text()


def test_management_template_starts_with_metrics_and_renders_numeric_table(report_output):
    path = export.generate_pdf_report("费用管理简报", [
        {"type": "summary", "period": "2026-10-01 至 2026-10-09", "cards": [
            {"label": "纳入费用合计", "value": "1,310.00", "hint": "单位未标注"},
            {"label": "纳入记录", "value": "7", "hint": "已批准或已支付"}]},
        {"type": "heading", "content": "01 管理摘要"},
        {"type": "callout", "content": "销售与研发合计900.00，占68.70%。"},
        {"type": "table", "headers": ["部门", "金额", "占比"], "rows": [
            ["试用-销售", "480.00", "36.64%"], ["试用-研发", "420.00", "32.06%"]]},
    ])
    pages = [page.extract_text() for page in PdfReader(path).pages]
    assert len(pages) == 1
    assert all(value in pages[0] for value in ("1,310.00", "01 管理摘要", "部门", "36.64%", "68.70%"))


def test_chart_section_and_legacy_path_embed_once_with_business_caption(report_output):
    chart = chart_file(report_output)
    caption = "按部门汇总已批准或已支付费用（元），财务200.00元。"
    path = export.generate_pdf_report("费用报告", [
        {"type": "chart", "path": chart, "caption": caption},
    ], [chart, str(Path(chart).parent / "." / Path(chart).name)])
    reader = PdfReader(path)
    assert image_draws(reader) == 1
    text = "".join(page.extract_text() for page in reader.pages)
    assert caption in text
    assert Path(chart).name not in text


def test_chart_heading_stays_with_chart_when_first_page_is_nearly_full(report_output):
    chart = chart_file(report_output, (1200, 825))
    path = export.generate_pdf_report("经营分析简报", [
        {"type": "summary", "period": "2026-01 至 2026-06", "cards": [
            {"label": "纳入金额合计", "value": "17,400", "hint": "单位未标注"}]},
        {"type": "heading", "content": "01 管理摘要"},
        {"type": "text", "content": "本轮仅统计授权范围，期间与单位以来源资料为准。" * 22},
        {"type": "heading", "content": "02 分组构成 · 图表解读"},
        {"type": "chart", "path": chart, "caption": "图1：按月分组；单位未标注。"},
    ])
    reader = PdfReader(path)
    containing = [page for page in reader.pages if "02 分组构成" in page.extract_text()]
    assert len(containing) == 1
    assert b" Do" in containing[0].get_contents().get_data()


def test_expense_brief_keeps_chart_with_summary_and_details_in_two_pages(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_report_sections
    frame = pd.DataFrame({"申请编号": [f"SYN-{i:03}" for i in range(1, 8)],
        "发生日期": pd.date_range("2026-10-01", periods=7).strftime("%Y-%m-%d"),
        "部门": ["财务", "财务", "销售", "销售", "研发", "人事", "人事"],
        "费用类别": ["办公"] * 7, "金额": [120, 80, 300, 180, 420, 150, 60],
        "状态": ["已支付"] * 7, "资料类型": ["合成"] * 7})
    facts = _report_data_facts("合成验收-费用明细.csv", frame, "按部门汇总金额",
        version_id="9fb5fa21aa334363b9e20b87901b5fa8:v1", sha256="8" * 64)
    sections = _verified_report_sections([facts], "")
    slot = next(i for i, s in enumerate(sections) if s.get("type") == "chart_slot")
    sections[slot] = {"type": "chart", "path": chart_file(report_output, (1200, 825)),
        "caption": "图1：部门费用构成；单位未标注；来源详见编制口径。"}
    reader = PdfReader(export.generate_pdf_report("费用分析简报", sections))
    assert len(reader.pages) == 2
    assert b" Do" in reader.pages[0].get_contents().get_data()
    assert "管理摘要" in reader.pages[0].extract_text()
    assert "分组图表" in reader.pages[0].extract_text()
    assert "SYN-007" in reader.pages[1].extract_text()
    assert "未标注单位不能视为人民币" in reader.pages[1].extract_text()


def test_expense_brief_without_chart_uses_first_page_for_details(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_report_sections
    frame = pd.DataFrame({"申请编号": ["SYN-001"], "发生日期": ["2026-10-01"],
        "部门": ["财务"], "费用类别": ["办公"], "金额（元）": [80],
        "状态": ["已支付"], "资料类型": ["合成"]})
    facts = _report_data_facts("合成验收-费用明细.csv", frame, "按部门汇总金额",
        version_id="v1", sha256="8" * 64)
    reader = PdfReader(export.generate_pdf_report("费用分析简报", _verified_report_sections([facts], "")))
    body = "".join(page.extract_text() for page in reader.pages)
    assert "指标汇总明细" in reader.pages[0].extract_text()
    assert "分组图表" not in body
    assert "本轮未生成图表" not in body
    assert "未标注单位不能视为人民币" not in body
    assert "元" in body


def test_monthly_brief_does_not_leave_one_appendix_row_on_a_third_page(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_report_sections
    frame = pd.DataFrame({'月份': [f'2026-{i:02}' for i in range(1, 7)],
        '部门': ['财务部'] * 6, '金额（元）': [100, 200, 300, 400, 500, 600]})
    facts = _report_data_facts('qa-query-96edd2be84.csv', frame, '按月份汇总金额（元）与记录数',
        version_id='d05e6dbb39674e63800a9741547978b0:v1', sha256='8' * 64)
    sections = _verified_report_sections([facts], '')
    slot = next(i for i, section in enumerate(sections) if section['type'] == 'chart_slot')
    sections[slot] = {'type': 'chart', 'path': chart_file(report_output, (1043, 791)),
        'caption': '图1：当前授权与筛选范围内的分组构成；单位以坐标轴标注为准；来源与版本详见编制口径。'}
    reader = PdfReader(export.generate_pdf_report('经营分析简报', sections))
    assert len(reader.pages) == 2
    assert '2026-06 财务部 600' in reader.pages[-1].extract_text()


def test_legacy_chart_caption_never_exposes_random_filename(report_output):
    chart = chart_file(report_output)
    path = export.generate_pdf_report("部门费用分析", [], [chart])
    text = "".join(page.extract_text() for page in PdfReader(path).pages)
    assert "部门费用分析" in text
    assert "图1" in text
    assert Path(chart).name not in text


def test_long_title_heading_and_paragraph_remain_inside_page(report_output):
    title = "各业务部门已批准与已支付费用核验" * 5
    heading = "范围与数据来源说明" * 10
    body = "本报告仅分析授权数据；待审批与已驳回不计入。" * 120 + "正文终点。"
    path = export.generate_pdf_report(title, [
        {"type": "heading", "content": heading},
        {"type": "text", "content": body},
        {"type": "text", "content": "后一段应从左边距正常排版。"},
    ])
    reader = PdfReader(path)
    text = "".join(page.extract_text() for page in reader.pages)
    assert "正文终点。" in text and "后一段应从左边距正常排版。" in text
    for page in reader.pages:
        width = float(page.mediabox.width)
        def check_text(fragment, cm, tm, font, size):
            if fragment.strip():
                assert 20 <= tm[4] <= width - 20, (fragment, tm[4])
        page.extract_text(visitor_text=check_text)


def test_heading_moves_with_first_body_line(report_output):
    pdf = export.PDFReport("分页检查")
    pdf.add_page()
    pdf.set_y(pdf.page_break_trigger - 15)
    pdf.heading("需要保留在正文旁的标题", 2)
    pdf.paragraph("这里是标题对应的实际说明。")
    path = str(report_output / "heading.pdf")
    pdf.output(path)
    pages = [page.extract_text() for page in PdfReader(path).pages]
    assert any("需要保留在正文旁的标题" in p and "实际说明" in p for p in pages)


def test_tall_chart_keeps_caption_on_same_page(report_output):
    chart = chart_file(report_output, size=(400, 1200))
    caption = "长图说明：这是实际图表的授权数据范围。" * 4
    path = export.generate_pdf_report("图表报告", [
        {"type": "chart", "path": chart, "caption": caption},
    ])
    reader = PdfReader(path)
    chart_pages = [p for p in reader.pages if b" Do" in p.get_contents().get_data()]
    assert len(chart_pages) == 1
    assert caption in chart_pages[0].extract_text().replace("\n", "")


def test_brief_fits_tall_chart_below_title_without_a_title_only_page(report_output):
    path = export.generate_pdf_report('合成验收长标签图', [
        {'type':'summary', 'cards':[]},
        {'type':'heading', 'content':'完整类别分布'},
        {'type':'chart', 'path':chart_file(report_output, (1000, 1900)), 'caption':'21个类别全部列示。'},
    ])
    reader = PdfReader(path)
    assert len(reader.pages) == 1
    assert b' Do' in reader.pages[0].get_contents().get_data()
    assert '完整类别分布' in reader.pages[0].extract_text()


def test_review_brief_does_not_strand_limitations_on_nearly_empty_third_page(report_output):
    import pandas as pd
    from app.agents.task_review import policy_review_text
    from app.agents.tools import _report_data_facts, _verified_report_sections, _policy_review_sections
    frame = pd.DataFrame({"申请编号": ["SYN-002", "SYN-003", "SYN-004"],
        "发生日期": ["2026-10-02", "2026-10-03", "2026-10-04"],
        "部门": ["试用-财务", "试用-销售", "试用-销售"], "费用类别": ["办公", "差旅", "差旅"],
        "金额": [80, 300, 180], "状态": ["已支付", "已批准", "已批准"], "资料类型": ["合成"] * 3})
    frame.attrs.update(requested_period="2026-10-02 至 2026-10-05（发生日期）",
        filter_note="实际筛选：2026-10-02    至 2026-10-05（发生日期）；状态仅包含已批准、已支付；筛选前10行，筛选后3行。")
    policy = {"source_name": "合成验收-费用制度-现行20261001.pdf", "version_id": "1", "excerpt":
        "版本：V2；生效日：2026-10-01。\n"
        "一、材料：费用明细、原始凭证、业务用途说明和相关批准记录。\n"
        "二、提交期限：费用发生后10个工作日内提交。\n"
        "三、金额不超过500元（含500元）：部门经理审批。\n"
        "四、金额超过500元且不超过2000元（含2000元）：财务负责人审批。\n"
        "五、金额超过2000元：总经理审批。\n"
        "六、批准只表示审批完成，不表示已经付款。\n"
        "七、现行版住宿上限按合成城市住宿标准表；必须提供城市和天数。\n"
        "八、本制度未规定出租车补贴金额和外币换算规则，不得编造。\n"
        "九、2026-09-01版为历史版；不可把旧版期限与本版审批门槛拼接。"}
    facts = _report_data_facts("合成验收-费用明细.csv", frame, "按部门汇总金额",
        version_id="9fb5fa21aa334363b9e20b87901b5fa8:v1", sha256="8" * 64)
    sections = _verified_report_sections([facts], "") + _policy_review_sections(
        policy_review_text([policy], period="2026-10-02 至 2026-10-05"), facts["filename"])
    pages = [p.extract_text() for p in PdfReader(export.generate_pdf_report("费用核查简报", sections)).pages]
    assert len(pages) == 2
    assert all(s in ''.join(pages) for s in ("560.00", "SYN-004", "金额单位未注明", "风险建议", "真人业务验收"))
    assert "2026-10-02    至" not in ''.join(pages)


def test_empty_brief_explains_absent_groups_and_does_not_invent_review_target(report_output):
    import pandas as pd
    from app.agents.tools import _report_data_facts, _verified_report_sections
    facts = _report_data_facts('费用.csv', pd.DataFrame({'部门': pd.Series(dtype=str),
        '金额': pd.Series(dtype=float)}), '按部门汇总金额')
    reader = PdfReader(export.generate_pdf_report('费用核查简报', _verified_report_sections([facts], '')))
    text = ''.join(p.extract_text() for p in reader.pages)
    assert '没有可列示的分组明细' in text and '确认0条' in text
    assert '核对金额较高分组' not in text and '以授权范围内的分组表格为依据' not in text


def test_wide_table_keeps_readable_column_groups_and_unambiguous_row_order(report_output):
    import copy
    section = {'type':'table', 'headers':['部门']+[f'经营指标{i:02}（单位待确认）' for i in range(1,12)],
        'rows':[['同名业务支持中心']+[f'R{row}-C{col:02}' for col in range(1,12)] for row in range(1,4)]}
    original = copy.deepcopy(section)
    path = export.generate_pdf_report('合成验收宽表', [{'type':'summary','cards':[]}, section])
    text = ''.join(p.extract_text() for p in PdfReader(path).pages)
    compact = ''.join(text.split())
    assert all(f'宽表第{i}/3组' in compact for i in range(1,4))
    assert compact.count('表内行序') == 6 and compact.count('同名业务支持中心') == 9
    assert all(f'R{row}-C{col:02}' in compact for row in range(1,4) for col in range(1,12))
    assert section == original

def test_weekly_report_keeps_source_and_filtered_rows_on_one_page(report_output):
    from app.agents.tools import _report_sections

    body = """### 制度依据与核查边界

依据：《合成上线-6b87de72f0-差旅提交制度.txt》；制度版本：原文未标注；知识库版本：2；定位：片段 0。

一、差旅报销材料须在费用发生后10个自然日内提交。

二、退款发生后10个工作日内核对凭证。

以上为制度原文；审批人金额分档不等于报销额度上限，批准状态不证明已经付款。

### 已核验与尚待核实

数据事项请以本轮实际计算结果为准；本节仅列制度依据，不证明数据计算已经成功。

缺失材料：原始凭证、业务用途说明、真实批准记录；未核验其真实性和完整性。

无法判断：缺提交日期，不能判断是否按期提交；缺业务材料，不能据此认定全面合规。

如金额单位未注明，不能与制度中的元金额比较或据此确定审批人。

风险建议
补齐提交日期和缺失材料后再核查。正式审批由业务负责人处理。

当前授权范围内纳入 2 条记录。

净销售额（元）合计：300.00（元）；非空记录均值：150.00。

| 区域 | 净销售额（元）合计 |
| --- | ---: |
| 华东 | 100.00 |
| 华西 | 200.00 |

纳入计算的明细：

| 发生日期 | 区域 | 净销售额（元） |
| --- | --- | ---: |
| 2026-11-11 | 华西 | 200 |
| 2026-11-12 | 华东 | 100 |

展示 2 / 2 条纳入记录；合计仅由上述筛选范围产生。

筛选：实际筛选：2026-11-09 至 2026-11-15（发生日期）；筛选前 3 行，筛选后 2 行。

期间：2026-11-09 至 2026-11-15（发生日期）

来源：合成上线-6b87de72f0-销售台账.csv；工作表：单表；版本：3142a430c5444d2dbfeac27c53995ae5:v1。"""
    sections = _report_sections([{'period': '2026-11-09 至 2026-11-15（发生日期）'}], '', body)
    reader = PdfReader(export.generate_pdf_report('经营周报 2026-11-09', sections))
    assert len(reader.pages) == 1
    text = reader.pages[0].extract_text().replace('\n', '')
    for value in ('知识库版本：2', '10个自然日', '300.00', '2026-11-11 华西 200', '2026-11-12 华东 100',
                  '筛选前 3 行，筛选后 2 行', '3142a430c5444d2dbfeac27c53995ae5:v1', '1 / 1'):
        assert value in text
