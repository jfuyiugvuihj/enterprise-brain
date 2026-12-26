from datetime import date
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


def test_lodging_city_and_nightly_basis_are_required_for_city_limits():
    rule = "适用日期：2025-01-01 起。甲城、乙城和丙城的住宿费每人每晚最高 321 元，丁城每晚最高 578 元。交通每天最高 85 元。"
    def check(city="", nightly=True, expense="住宿费", content=rule):
        return resolve_standard_from_knowledge_base(
            expense, None, lodging_city=city, amount_per_person_night=nightly, expense_date=date(2025, 11, 10),
            search=lambda *a, **kw: [{"source": "差旅规定.txt", "content": content}],
        )
    for city in ("甲城", "乙城", "丙城市"):
        assert check(city)["standard"] == 321
    assert check("丁城")["standard"] == 578
    assert check(expense="丁城住宿费")["standard"] == 578
    for basis in ("每次", "每月", "每间每晚", ""):
        single = f"适用日期：2025-01-01 起。丁城住宿费{basis}最高1000元。"
        assert check("丁城", content=single)["standard"] is None
    for row in (check(), check("丁城", False), check("城"), check("未知"), check("甲城", expense="丁城住宿费"),
                check("丁城", content=rule + "丁城住宿费每人每晚最高580元。")):
        assert row["standard"] is None
        assert row["lodging_notice"]
