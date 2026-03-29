from odoo import api, fields, models


class SfbQuotaLine(models.Model):
    _name = "sfb.quota.line"
    _description = "Sales Quota Line"
    _order = "period_start, id"

    version_id = fields.Many2one("sfb.version", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="version_id.company_id", store=True, index=True)
    branch_id = fields.Many2one("res.company", index=True)
    sales_team_id = fields.Many2one("crm.team", index=True)
    salesperson_id = fields.Many2one("res.users", index=True)
    partner_id = fields.Many2one("res.partner", index=True)
    product_categ_id = fields.Many2one("product.category", index=True)
    product_id = fields.Many2one("product.product", index=True)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    quota_qty = fields.Float()
    quota_amount = fields.Monetary(currency_field="currency_id")
    allocated_forecast_qty = fields.Float()
    allocated_forecast_amount = fields.Monetary(currency_field="currency_id")
    attainment_pct = fields.Float(compute="_compute_attainment", store=True)
    currency_id = fields.Many2one(related="version_id.currency_id", store=True)

    @api.depends("quota_amount", "allocated_forecast_amount")
    def _compute_attainment(self):
        for rec in self:
            rec.attainment_pct = (rec.allocated_forecast_amount / rec.quota_amount * 100.0) if rec.quota_amount else 0.0
