"""Leave internal advice on the source record. Only Odoo's native flow changes approval state."""
from datetime import date
from decimal import Decimal
import hashlib
import json
import time

from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import AccessError

from . import client


_INVALID = "本公司预审设置有误，请联系管理员并由财务人工复核。"


def _settings(company):
    raw = company.env["ir.config_parameter"].sudo().get_param(f"brain_expense.{company.id}")
    try:
        return client.settings(raw)
    except (ValueError, RecursionError):
        return False


def _item(line, city_code=None):
    code = line.product_id.default_code
    category = code if city_code is None or code == city_code else (line.product_id.id, line.product_id.name)
    return line.date, category, line.currency_id.name, line.total_amount_currency


def _snapshot(lines):
    return sorted((line.id, line.product_id.id, *_item(line)) for line in lines)


def _note(record, revision, text):
    # Markup interpolation escapes the filename, API reason, category and all other text.
    record.message_post(
        body=Markup("<b>企业智脑 · 费用预审</b> · 第 %s 次<br/>%s") % (revision, text),
        subtype_xmlid="mail.mt_note",
    )


def _check(record, lines, *, submitted):
    config = _settings(record.company_id)
    if config is None:
        return
    if config and config["trigger"] not in ("all", "submit" if submitted else "line"):
        return
    # The caller has already changed the sheet (or the individual line). Lock its source
    # rows through commit so a concurrent edit cannot be followed by an obsolete response.
    lines.flush_recordset()
    if submitted and lines:
        record.env.cr.execute("SELECT id FROM hr_expense WHERE id IN %s ORDER BY id FOR UPDATE", [tuple(lines.ids)])
    snapshot = _snapshot(lines)
    key = json.dumps([record.company_id.id, config, snapshot], default=str, sort_keys=True)
    fingerprint = hashlib.sha256(key.encode()).hexdigest()
    internal = record.sudo()
    if internal.brain_fingerprint == fingerprint:
        return
    revision = internal.brain_revision + 1
    internal.write({"brain_revision": revision, "brain_fingerprint": fingerprint})
    if not config:
        _note(record, revision, _INVALID)
        return
    city_code = config["city_code"]
    groups = client.group_totals(_item(line, city_code) for line in lines)
    deadline = time.monotonic() + 15
    for group, amount in groups.items():
        day, code, currency = group
        if time.monotonic() >= deadline:
            advice = "预审等待时间过长，请财务人工复核。"
        else:
            advice = client.preview(config, group, amount)
        if internal.brain_revision != revision or _snapshot(lines) != snapshot:
            return
        label = "市内交通费" if code == city_code else code[1] or "未选类别"
        scope = "本报表同日合计" if submitted else "单笔金额"
        unit = "元" if currency == "CNY" else currency or "币种待核对"
        value = f"{amount:.2f} {unit}" if amount is not None else "待核对"
        text = f"{day or '日期待补'} · {label} · {scope} {value}。{advice}"
        if not submitted or config["writeback"] in ("sheet", "both"):
            _note(record, revision, text)
        if submitted and config["writeback"] in ("lines", "both"):
            for line in lines.filtered(lambda item: _item(item, city_code)[:3] == group):
                _note(line, revision, text)


class Expense(models.Model):
    _inherit = "hr.expense"

    brain_fingerprint = fields.Char(copy=False, groups="base.group_system")
    brain_revision = fields.Integer(copy=False, groups="base.group_system")

    @api.model
    def _brain_test_connection(self, expense_date="2026-12-23"):
        """Admin-only, synthetic precheck. No document, chatter or settings writes."""
        if not self.env.is_system():
            raise AccessError("仅管理员可试连。")
        config = _settings(self.env.company)
        if config is None:
            return "本公司未启用费用预审。"
        if not config:
            return _INVALID
        group = (date.fromisoformat(expense_date), config["city_code"], config["currency"])
        return client.preview(config, group, Decimal("160.00"))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for line in records:
            _check(line, line, submitted=False)
        return records

    def write(self, vals):
        if not {"company_id", "date", "product_id", "currency_id", "quantity", "price_unit",
                "tax_ids", "total_amount", "total_amount_currency"}.intersection(vals):
            return super().write(vals)
        before = {line.id: (line.company_id, line.product_id, _item(line)) for line in self}
        result = super().write(vals)
        for line in self:
            if before[line.id] != (line.company_id, line.product_id, _item(line)):
                _check(line, line, submitted=False)
        return result


class ExpenseSheet(models.Model):
    _inherit = "hr.expense.sheet"

    brain_fingerprint = fields.Char(copy=False, groups="base.group_system")
    brain_revision = fields.Integer(copy=False, groups="base.group_system")

    def _do_submit(self):
        drafts = self.filtered(lambda sheet: sheet.state == "draft")
        result = super()._do_submit()
        for sheet in drafts.filtered(lambda sheet: sheet.state == "submit"):
            _check(sheet, sheet.expense_line_ids, submitted=True)
        return result

    def _do_reset_approval(self):
        result = super()._do_reset_approval()
        # An explicit reset begins a fresh review, even if only policy/access changed.
        self.sudo().filtered("brain_fingerprint").write({"brain_fingerprint": False})
        return result
