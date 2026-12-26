"""Run without Odoo. The installed module uses these same rules."""
from datetime import date
from decimal import Decimal
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import unittest

source = Path(__file__).with_name("brain_expense") / "client.py"
spec = spec_from_file_location("brain_expense_client", source)
client = module_from_spec(spec)
spec.loader.exec_module(client)

DAY = date(2026, 12, 23)
SETTINGS = dict(enabled=True, url="http://enterprise-brain", app_id="demo",
                secret_ref="DEMO", city_code="TAXI", currency="CNY", trigger="all", writeback="sheet")
RESULT = dict(amount="160.00", standard="150.00", excess_amount="10.00", manual_review=False,
              expense_date="2026-12-23", policy_mode="effective_date", currency="CNY",
              policy_date_status="matched", standard_source="auto_from_knowledge_base",
              policy_versions=[{"filename": "市内交通费.txt", "version": 3}])


class ExpenseRules(unittest.TestCase):
    def test_reject_unmatched_or_explicit_policy(self):
        for change in [dict(policy_date_status="overlapping"), dict(standard_source="explicit"),
                       dict(expense_date="2026-12-22")]:
            self.assertIn("人工", client.describe(dict(RESULT, **change), Decimal("160"), DAY))

    def test_one_report_by_day_category_and_currency(self):
        previous = date(2026, 12, 22)
        groups = client.group_totals([
            (DAY, "TAXI", "CNY", 70.01), (DAY, "TAXI", "CNY", 89.99),
            (previous, "TAXI", "CNY", 160), (DAY, "TAXI", "EUR", 35),
            (DAY, "FOOD", "CNY", 100),
        ])
        self.assertEqual(len(groups), 4)
        self.assertEqual(groups[DAY, "TAXI", "CNY"], Decimal("160.00"))
        self.assertEqual(groups[previous, "TAXI", "CNY"], Decimal("160.00"))
        self.assertEqual(json.loads(client.body(DAY, groups[DAY, "TAXI", "CNY"])), {
            "expense_type": "市内交通费", "amount": "160.00", "expense_date": "2026-12-23",
            "policy_mode": "effective_date", "currency": "CNY",
        })

    def test_invalid_lines_never_borrow_city_limit(self):
        groups = client.group_totals([(DAY, "TAXI", "CNY", 11), (DAY, "TAXI", "CNY", -1)])
        self.assertIsNone(groups[DAY, "TAXI", "CNY"])
        for group in [(None, "TAXI", "CNY"), (DAY, "OTHER", "CNY"), (DAY, "TAXI", "USD")]:
            text = client.preview(SETTINGS, group, Decimal("160"))
            self.assertIn("人工", text)
            self.assertNotIn("授权", text)

    def test_versioned_note_and_untrusted_response(self):
        note = client.describe(RESULT, Decimal("160"), DAY)
        for fragment in ["限额 150.00 元", "超出 10.00 元", "市内交通费.txt", "第 3 版", "复核"]:
            self.assertIn(fragment, note)
        manual = client.describe(dict(RESULT, standard=None, manual_review=True, reason="制度日期重叠"), Decimal("160"), DAY)
        self.assertIn("制度日期重叠", manual)
        self.assertIn("人工", manual)
        for extra in [dict(amount="159"), dict(excess_amount="0"), dict(policy_versions=[]),
                      dict(policy_versions=RESULT["policy_versions"] * 2), dict(standard="NaN")]:
            reply = client.describe(dict(RESULT, **extra), Decimal("160"), DAY)
            self.assertIn("人工", reply)
            self.assertNotIn("限额", reply)

    def test_company_config_disabled_bad_secret_reference_and_network(self):
        self.assertIsNone(client.settings(None))
        self.assertIsNone(client.settings('{"enabled":false}'))
        self.assertEqual(client.settings(json.dumps(SETTINGS)), SETTINGS)
        for extra in [dict(secret_ref="../foo"), dict(url="https://example.org"),
                      dict(url="http://user@enterprise-brain"), dict(url="http://8.8.8.8:8888"),
                      dict(url="http://169.254.169.254"), dict(url="http://127.0.0.1"),
                      dict(currency="USD"), dict(trigger="automatic"), dict(enabled="false")]:
            with self.assertRaises(ValueError):
                client.settings(json.dumps(dict(SETTINGS, **extra)))


if __name__ == "__main__":
    unittest.main()
