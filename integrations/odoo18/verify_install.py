"""Pipe into a fresh Odoo 18 shell. Use an isolated ERP and Brain; the HTTP audit is real."""
import json
import os

from odoo import Command


def check(env):
    if (not env.cr.dbname or os.getenv("BRAIN_TEST_DB") != env.cr.dbname
            or env["hr.expense"].search_count([]) or env["hr.expense.sheet"].search_count([])):
        raise RuntimeError("仅在指定的空白隔离测试库中运行，请核对 BRAIN_TEST_DB")
    app = os.environ["BRAIN_TEST_APP"]
    code = os.getenv("BRAIN_TEST_CODE", "EB-CITY")
    url = os.getenv("BRAIN_TEST_URL", "http://enterprise-brain")
    scenario = os.getenv("BRAIN_TEST_CASE", "policy")
    expected = {"second": "限额 120.00 元", "replica": "限额 150.00 元", "policy": "限额 150.00 元", "revoked": "授权不可用", "offline": "未取得可核实",
                "conflict": "日期重叠"}[scenario]
    params = env["ir.config_parameter"]
    key = f"brain_expense.{env.company.id}"
    config = dict(enabled=True, url=url, app_id=app, secret_ref="DEMO", city_code=code,
                  trigger="all", writeback="sheet", currency="CNY")
    from odoo.exceptions import AccessError
    # Exercise the same native settings object used by a company administrator.
    settings = env["res.config.settings"]
    category = env["product.product"].create({
        "name": "市内交通费", "default_code": code, "can_be_expensed": True,
        "supplier_taxes_id": [Command.clear()],
    })
    wizard = settings.create({
        "brain_enabled": True, "brain_url": url, "brain_application": app, "brain_secret_ref": "DEMO",
        "brain_category": category.id, "brain_trigger": "all", "brain_writeback": "sheet",
        "brain_trial_date": "2026-12-23",
    })
    before = params.get_param(key)
    assert expected in wizard.action_brain_trial()["params"]["message"]
    assert params.get_param(key) == before and not env["hr.expense"].search_count([])
    wizard.set_values()
    assert json.loads(params.get_param(key)) == config
    assert settings.get_values()["brain_category"] == category.id

    trial = env["hr.expense"]._brain_test_connection()
    print("试连", trial, flush=True)
    assert expected in trial, trial
    if scenario == "conflict":
        assert "限额" not in trial and "授权不可用" not in trial and "未取得可核实" not in trial

    def user(login, groups):
        return env["res.users"].with_context(no_reset_password=True).create({
            "name": login, "login": login, "email": login + "@example.invalid",
            "company_id": env.company.id, "company_ids": [Command.set([env.company.id])],
            "groups_id": [Command.set([env.ref(g).id for g in groups])],
        })

    staff = user("brain-test-staff", ["base.group_user"])
    manager = user("brain-test-manager", ["base.group_user", "hr_expense.group_hr_expense_manager"])
    employee = staff.employee_id or env["hr.employee"].create({
        "name": staff.name, "user_id": staff.id, "work_contact_id": staff.partner_id.id,
    })
    currency = env.ref("base.CNY")
    currency.active = True
    # The exercise models a domestic company. Do not use a missing FX rate for a CNY report.
    env.company.currency_id = currency
    product = category
    try:
        wizard.with_user(staff).action_brain_trial()
    except AccessError:
        pass
    else:
        raise AssertionError("员工不能试连")

    def expense(day, amount):
        return env["hr.expense"].with_user(staff).create({
            "employee_id": employee.id, "product_id": product.id, "date": day,
            "total_amount_currency": amount, "currency_id": currency.id, "name": "市内交通费",
        })

    def notes(record):
        record.invalidate_recordset(["message_ids"])
        return [str(message.body) for message in record.message_ids if "企业智脑 · 费用预审" in (message.body or "")]

    line = expense("2026-12-23", 60)
    print("员工建单", line.id, notes(line), flush=True)
    assert len(notes(line)) == 1 and expected in notes(line)[0]
    line.write({"total_amount_currency": 70})
    assert len(notes(line)) == 2 and any("单笔金额 70.00 元" in note for note in notes(line))
    line.write({"total_amount_currency": 70})
    assert len(notes(line)) == 2
    lines = line | expense("2026-12-23", 90)
    if scenario == "policy":
        lines |= expense("2026-12-22", 160)
    sheet = env["hr.expense.sheet"].with_user(staff).create({
        "name": "交通费用复核", "employee_id": employee.id,
        "expense_line_ids": [Command.set(lines.ids)],
    })
    sheet.action_submit_sheet()
    reviewed = sheet.with_user(manager)
    result = notes(reviewed)
    print("主管查看", sheet.id, reviewed.state, result, flush=True)
    assert all(item.total_amount == item.total_amount_currency for item in lines)
    assert reviewed.total_amount == (320 if scenario == "policy" else 160), reviewed.total_amount
    print("Report total CNY", reviewed.total_amount)
    assert reviewed.state == "submit" and not sheet.sudo().account_move_ids
    assert any("2026-12-23" in note and "本报表同日合计 160.00 元" in note and expected in note for note in result)
    if scenario == "policy":
        assert len(result) == 2
        assert any("2026-12-23" in note and "超出 10.00 元" in note and "版" in note for note in result)
        assert any("2026-12-22" in note and "超出 80.00 元" in note and "版" in note for note in result)
    elif scenario == "replica":
        assert len(result) == 1 and "超出 10.00 元" in result[0] and "第 1 版" in result[0]
    elif scenario == "second":
        assert len(result) == 1 and "超出 40.00 元" in result[0] and "第 1 版" in result[0]
    else:
        assert len(result) == 1 and "人工" in result[0] and "限额" not in result[0]
    wizard.brain_enabled = False
    wizard.set_values()
    assert not notes(expense("2026-12-23", 33))
    assert notes(reviewed) == result
    print("PASS", scenario, "Odoo 将回滚本次演练数据，不含智脑调用审计。")


try:
    check(env)  # noqa: F821 - supplied by odoo shell
finally:
    env.cr.rollback()  # noqa: F821
