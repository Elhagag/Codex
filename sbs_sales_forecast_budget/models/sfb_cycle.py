from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SfbCycle(models.Model):
    _name = "sfb.cycle"
    _description = "Sales Forecast Planning Cycle"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_from desc, id desc"

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True, tracking=True
    )
    branch_ids = fields.Many2many("res.company", string="Branch Scope", tracking=True)
    date_from = fields.Date(required=True, tracking=True)
    date_to = fields.Date(required=True, tracking=True)
    periodicity = fields.Selection(
        [("month", "Monthly"), ("quarter", "Quarterly"), ("year", "Yearly")],
        required=True,
        default="month",
        tracking=True,
    )
    currency_id = fields.Many2one("res.currency", required=True, default=lambda self: self.env.company.currency_id)
    state = fields.Selection(
        [("draft", "Draft"), ("open", "Open"), ("closed", "Closed")],
        default="draft",
        tracking=True,
    )
    is_locked = fields.Boolean(default=False, tracking=True)
    note = fields.Text()
    version_ids = fields.One2many("sfb.version", "cycle_id")
    version_count = fields.Integer(compute="_compute_version_count")

    @api.depends("version_ids")
    def _compute_version_count(self):
        for rec in self:
            rec.version_count = len(rec.version_ids)

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for rec in self:
            if rec.date_from and rec.date_to and rec.date_from > rec.date_to:
                raise ValidationError("Cycle start date cannot be after end date.")

    def action_open(self):
        self.write({"state": "open"})

    def action_close(self):
        self.write({"state": "closed", "is_locked": True})

    def action_reset_draft(self):
        self.write({"state": "draft", "is_locked": False})

    def action_view_versions(self):
        self.ensure_one()
        action = self.env.ref("sbs_sales_forecast_budget.sfb_version_action").read()[0]
        action["domain"] = [("cycle_id", "=", self.id)]
        return action
