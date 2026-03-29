from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSfbWorkflow(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.user = self.env.ref("base.user_admin")
        self.cycle = self.env["sfb.cycle"].create(
            {
                "name": "Annual Budget 2027",
                "company_id": self.company.id,
                "date_from": "2027-01-01",
                "date_to": "2027-12-31",
                "periodicity": "month",
                "currency_id": self.company.currency_id.id,
            }
        )
        self.version = self.env["sfb.version"].create({"name": "V1", "cycle_id": self.cycle.id})

    def test_line_calculations(self):
        line = self.env["sfb.plan.line"].create(
            {
                "version_id": self.version.id,
                "company_id": self.company.id,
                "period_start": "2027-01-01",
                "period_end": "2027-01-31",
                "system_qty": 10,
                "system_amount": 1000,
                "manual_qty": 2,
                "manual_amount": 200,
                "budget_qty": 15,
                "budget_amount": 1500,
            }
        )
        self.assertEqual(line.final_forecast_qty, 12)
        self.assertEqual(line.final_forecast_amount, 1200)

    def test_approval_flow(self):
        self.version.action_submit()
        self.assertEqual(self.version.state, "submitted")
