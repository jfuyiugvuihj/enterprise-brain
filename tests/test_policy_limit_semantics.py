from decimal import Decimal
from app.approval.assistant import build_precheck, extract_standard, resolve_standard_from_knowledge_base


def test_other_expense_limits_do_not_set_or_conflict_with_requested_standard():
    hits = [
        {"content": "住宿费须登记，摄影费报销上限 913 元。", "source": "通用制度.txt"},
        {"content": "出差酒店报销上限 637 元/晚。", "source": "住宿制度.txt"},
    ]
    result = resolve_standard_from_knowledge_base("住宿费", None, search=lambda *args, **kwargs: hits)
    assert result["standard"] == 637
    assert result["evidence"] == ["住宿制度.txt"]


def test_approval_tiers_are_not_reimbursement_limits():
    assert extract_standard(['金额不超过500元：部门经理审批。金额超过500元且不超过2000元：财务审批。']) is None
    assert extract_standard(['金额不超过500元，由部门经理审批。']) is None


def test_an_explicit_limit_still_applies_when_excess_requires_approval():
    assert extract_standard(['住宿费每晚上限500元，超过部分需部门负责人审批。']) == Decimal('500')


def test_conflicting_limits_require_context_instead_of_taking_minimum():
    assert extract_standard(['甲城市住宿上限500元。乙城市住宿上限800元。']) is None
    assert extract_standard(['住宿上限500元。']) == Decimal('500')


def test_a_single_limit_cannot_override_another_passages_two_limits():
    hits = [
        {'source': '区域细则.pdf', 'chunk_index': 0, 'content': '甲地住宿上限 500 元，乙地住宿上限 800 元。'},
        {'source': '补充说明.pdf', 'chunk_index': 2, 'content': '乙地住宿上限 800 元。'},
    ]
    result = resolve_standard_from_knowledge_base('住宿费', None, search=lambda *args, **kwargs: hits)
    assert result['standard'] is None
    assert result['evidence'] == ['区域细则.pdf chunk=0', '补充说明.pdf chunk=2']


def test_amount_comparison_does_not_claim_full_compliance():
    result = build_precheck(100, 500, '财务', '住宿', ['制度原文'])
    assert result['status'] == '金额未超过所给标准'
    assert '不代表全面合规' in result['recommendation']
