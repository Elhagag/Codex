from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError


class SfbPlanLine(models.Model):
    _name = "sfb.plan.line"
    _description = "Sales Forecast Plan Line"
    _order = "period_start, id"

    version_id = fields.Many2one("sfb.version", required=True, ondelete="cascade", index=True)
    cycle_id = fields.Many2one(related="version_id.cycle_id", store=True, index=True)
    company_id = fields.Many2one("res.company", required=True, index=True, default=lambda self: self.env.company)
    branch_id = fields.Many2one("res.company", index=True)
    period_start = fields.Date(required=True, index=True)
    period_end = fields.Date(required=True, index=True)

    sales_team_id = fields.Many2one("crm.team", index=True)
    salesperson_id = fields.Many2one("res.users", index=True)
    partner_id = fields.Many2one("res.partner", index=True)
    partner_category_id = fields.Many2one("res.partner.category", index=True)
    channel_id = fields.Many2one("crm.tag", index=True)
    territory = fields.Char(index=True)
    product_categ_id = fields.Many2one("product.category", index=True)
    product_id = fields.Many2one("product.product", index=True)
    analytic_account_id = fields.Many2one("account.analytic.account", index=True)

    system_qty = fields.Float()
    system_amount = fields.Monetary(currency_field="currency_id")
    manual_qty = fields.Float()
    manual_amount = fields.Monetary(currency_field="currency_id")
    final_forecast_qty = fields.Float(compute="_compute_final_values", store=True)
    final_forecast_amount = fields.Monetary(compute="_compute_final_values", store=True, currency_field="currency_id")
    budget_qty = fields.Float()
    budget_amount = fields.Monetary(currency_field="currency_id")
    actual_qty = fields.Float(readonly=True)
    actual_amount = fields.Monetary(readonly=True, currency_field="currency_id")

    variance_to_budget_qty = fields.Float(compute="_compute_variances", store=True)
    variance_to_budget_amount = fields.Monetary(compute="_compute_variances", store=True, currency_field="currency_id")
    variance_to_forecast_qty = fields.Float(compute="_compute_variances", store=True)
    variance_to_forecast_amount = fields.Monetary(compute="_compute_variances", store=True, currency_field="currency_id")

    forecast_attainment_pct = fields.Float(compute="_compute_accuracy", store=True)
    budget_attainment_pct = fields.Float(compute="_compute_accuracy", store=True)
    bias_amount = fields.Monetary(compute="_compute_accuracy", store=True, currency_field="currency_id")
    mape = fields.Float(compute="_compute_accuracy", store=True)

    currency_id = fields.Many2one(related="version_id.currency_id", store=True)
    adjustment_reason_id = fields.Many2one("sfb.reason.code")
    adjustment_comment = fields.Text()

    _sql_constraints = [
        (
            "sfb_plan_line_period_check",
            "check(period_start <= period_end)",
            "Period start must be before or equal to period end.",
        )
    ]

    @api.depends("system_qty", "manual_qty", "system_amount", "manual_amount")
    def _compute_final_values(self):
        for rec in self:
            rec.final_forecast_qty = rec.system_qty + rec.manual_qty
            rec.final_forecast_amount = rec.system_amount + rec.manual_amount

    @api.depends("budget_qty", "budget_amount", "actual_qty", "actual_amount", "final_forecast_qty", "final_forecast_amount")
    def _compute_variances(self):
        for rec in self:
            rec.variance_to_budget_qty = rec.actual_qty - rec.budget_qty
            rec.variance_to_budget_amount = rec.actual_amount - rec.budget_amount
            rec.variance_to_forecast_qty = rec.actual_qty - rec.final_forecast_qty
            rec.variance_to_forecast_amount = rec.actual_amount - rec.final_forecast_amount

    @api.depends("actual_amount", "final_forecast_amount", "budget_amount")
    def _compute_accuracy(self):
        for rec in self:
            rec.forecast_attainment_pct = (rec.actual_amount / rec.final_forecast_amount * 100.0) if rec.final_forecast_amount else 0.0
            rec.budget_attainment_pct = (rec.actual_amount / rec.budget_amount * 100.0) if rec.budget_amount else 0.0
            rec.bias_amount = rec.final_forecast_amount - rec.actual_amount
            rec.mape = (abs(rec.actual_amount - rec.final_forecast_amount) / abs(rec.actual_amount) * 100.0) if rec.actual_amount else 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            version = self.env["sfb.version"].browse(vals.get("version_id"))
            if version and version.is_locked:
                raise UserError("Cannot add lines on a locked version.")
        return super().create(vals_list)

    def write(self, vals):
        if any(v.version_id.is_locked for v in self):
            raise UserError("Cannot edit lines on a locked version.")
        major_change = any(k in vals for k in ["manual_qty", "manual_amount"]) and vals.get("manual_amount")
        if major_change and not vals.get("adjustment_reason_id"):
            raise UserError("Manual adjustments require a reason code.")
        res = super().write(vals)
        if any(k in vals for k in ["manual_qty", "manual_amount"]):
            self.env["sfb.adjustment.log"].create(
                [
                    {
                        "line_id": line.id,
                        "version_id": line.version_id.id,
                        "user_id": self.env.user.id,
                        "reason_code_id": line.adjustment_reason_id.id,
                        "comment": line.adjustment_comment,
                        "old_manual_qty": 0.0,
                        "new_manual_qty": line.manual_qty,
                        "old_manual_amount": 0.0,
                        "new_manual_amount": line.manual_amount,
                    }
                    for line in self
                ]
            )
        return res

    def _compute_actuals_batch(self, source):
        groups = defaultdict(list)
        for line in self:
            groups[(line.company_id.id, line.period_start, line.period_end)].append(line)

        for (company_id, date_from, date_to), lines in groups.items():
            if source == "sale_order":
                so_domain = [
                    ("company_id", "=", company_id),
                    ("state", "in", ["sale", "done"]),
                    ("date_order", ">=", date_from),
                    ("date_order", "<=", date_to),
                ]
                orders = self.env["sale.order"].search(so_domain)
                amount = sum(orders.mapped("amount_total"))
                qty = sum(orders.order_line.mapped("product_uom_qty"))
            else:
                inv_domain = [
                    ("company_id", "=", company_id),
                    ("move_type", "=", "out_invoice"),
                    ("state", "=", "posted"),
                    ("invoice_date", ">=", date_from),
                    ("invoice_date", "<=", date_to),
                ]
                invoices = self.env["account.move"].search(inv_domain)
                amount = sum(invoices.mapped("amount_total"))
                qty = sum(invoices.invoice_line_ids.filtered(lambda l: not l.display_type).mapped("quantity"))
            for line in lines:
                line.write({"actual_qty": qty, "actual_amount": amount})


class SfbAdjustmentLog(models.Model):
    _name = "sfb.adjustment.log"
    _description = "SFB Manual Adjustment Audit"
    _order = "create_date desc, id desc"

    line_id = fields.Many2one("sfb.plan.line", required=True, ondelete="cascade", index=True)
    version_id = fields.Many2one("sfb.version", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", related="version_id.company_id", store=True, index=True)
    user_id = fields.Many2one("res.users", required=True)
    reason_code_id = fields.Many2one("sfb.reason.code")
    comment = fields.Text()
    old_manual_qty = fields.Float()
    new_manual_qty = fields.Float()
    old_manual_amount = fields.Monetary(currency_field="currency_id")
    new_manual_amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="version_id.currency_id", store=True)
