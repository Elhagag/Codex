from odoo import fields, models


class SfbReasonCode(models.Model):
    _name = "sfb.reason.code"
    _description = "Forecast Adjustment Reason Code"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    major_override = fields.Boolean(help="Use when this reason is considered a major adjustment.")
    note = fields.Text()

    _sql_constraints = [
        ("sfb_reason_code_unique", "unique(code)", "Reason code must be unique."),
    ]
