from odoo import fields, models


class SfbApprovalRule(models.Model):
    _name = "sfb.approval.rule"
    _description = "SFB Approval Rule"
    _order = "sequence, id"

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, index=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    role = fields.Selection(
        [
            ("manager", "Manager Review"),
            ("director", "Director Approval"),
            ("finance", "Finance Validation"),
            ("final", "Final Authority"),
        ],
        required=True,
    )
    min_amount = fields.Monetary(currency_field="currency_id")
    max_change_pct = fields.Float(
        help="If absolute adjustment percentage exceeds this value, this role becomes mandatory."
    )
    require_justification = fields.Boolean(default=True)
    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", store=True, readonly=True
    )


class SfbApprovalHistory(models.Model):
    _name = "sfb.approval.history"
    _description = "SFB Approval History"
    _order = "action_date desc, id desc"

    version_id = fields.Many2one("sfb.version", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", related="version_id.company_id", store=True, index=True)
    user_id = fields.Many2one("res.users", required=True, default=lambda self: self.env.user)
    action = fields.Selection(
        [
            ("submit", "Submitted"),
            ("review", "Reviewed"),
            ("approve", "Approved"),
            ("reject", "Rejected"),
            ("lock", "Locked"),
            ("reopen", "Reopened"),
        ],
        required=True,
    )
    role = fields.Selection(
        [
            ("salesperson", "Salesperson"),
            ("manager", "Manager"),
            ("director", "Director"),
            ("finance", "Finance"),
            ("final", "Final Authority"),
        ]
    )
    note = fields.Text()
    action_date = fields.Datetime(default=fields.Datetime.now, required=True)
