import pandas as pd

from app.agents.tools import _report_data_facts, _verified_data_answer


def test_lookup_keeps_receipt_currency_and_never_counts_unrelated_rows():
    from app.agents.evidence import search_plan_only
    from app.agents.task_review import table_summary_intent
    from app.agents.tools import _verified_report_sections

    frame = pd.DataFrame({'单据编号': ['X01', 'X02', 'X03', 'X030', 'X04', 'X04'],
                          '销售额': [125.25, None, 80, 56, 40, 90],
                          '币种': ['人民币元', '美元', '美元', '欧元', '美元', '美元']})
    for code, expected, rows in [('X03', '80.00，币种：美元', 1), ('X02', '未填写', 1),
                                 ('X04', '无法确定是哪一笔', 2), ('X09', '没有找到', 0)]:
        question = f'请查询单据编号 {code} 的销售额和币种。'
        assert table_summary_intent(question)
        fact = _report_data_facts('明细.csv', frame, question, version_id='v1')
        answer = _verified_data_answer([fact])
        assert code in answer and expected in answer and '125.25' not in answer
        assert fact['rows'] == rows and not fact['metrics']
        assert all(row[0] == code for row in fact['records'])
        report = str(_verified_report_sections([fact], answer))
        assert expected in report and 'X01' not in report and '指标合计' not in report
    assert search_plan_only('为了查询单据编号 X03 的销售额和币种，我们需要使用数据分析工具来处理相关数据文件。因此，我将派发任务给数据分析子Agent。')
    assert not search_plan_only(answer)


def test_receipt_id_preserves_leading_zeroes_and_distinguishes_missing_row(tmp_path):
    from app.agents.table_audits import receipt_rows, receipt_lookup
    from app.storage.department_mapping import load_rows

    file = tmp_path / '领用.csv'
    file.write_text('日期,单据号,费用金额\n2026-12-03,003,0\n2026-12-04,3,42\n', encoding='utf-8-sig')
    frame = load_rows(file, mapping=None)
    assert frame['单据号'].tolist() == ['003', '3']
    xlsx = file.with_suffix('.xlsx')
    frame.to_excel(xlsx, index=False)
    assert load_rows(xlsx, mapping=None)['单据号'].tolist() == ['003', '3']
    for code in ('003', '03'):
        question = f'单据号{code}的费用金额是多少？'
        rows = receipt_rows(frame, receipt_lookup(question))
        facts = _report_data_facts(file.name, rows, question)
        answer = _verified_data_answer([facts])
        assert '42.00' not in answer
        if code == '003':
            assert '0.00' in answer and '币种：未标注' in answer
        else:
            assert '没有找到' in answer and '未提供日期字段' not in answer


def test_named_row_question_uses_its_value_in_final_answer():
    frame = pd.DataFrame({
        "项目": ["日常费用", "走查标记"],
        "数值": [100, 1025713],
    })

    facts = _report_data_facts("验收.csv", frame, "走查标记这一行的数值是多少？", version_id="v2")
    answer = _verified_data_answer([facts])

    assert "项目＝走查标记" in answer
    assert "数值：1,025,713.00" in answer
    assert "第 2 版" in answer
    assert "1,025,813.00" not in answer


def test_total_question_still_uses_aggregate():
    frame = pd.DataFrame({"项目": ["甲", "乙"], "数值": [100, 200]})

    facts = _report_data_facts("验收.csv", frame, "这张表的数值合计是多少？", version_id="v1")
    answer = _verified_data_answer([facts])

    assert "数值合计：300.00" in answer
    assert "named_rows" not in facts
