from odoo import fields, models
from odoo.exceptions import UserError


class SfbAdjustmentWizard(models.TransientModel):
    _name = "sfb.adjustment.wizard"
    _description = "Apply Bulk Manual Adjustment"

    version_id = fields.Many2one("sfb.version", required=True)
    reason_code_id = fields.Many2one("sfb.reason.code", required=True)
    comment = fields.Text(required=True)
    manual_amount_delta = fields.Monetary(required=True, currency_field="currency_id")
    currency_id = fields.Many2one(related="version_id.currency_id")

    def action_apply(self):
        self.ensure_one()
        lines = self.version_id.line_ids
        if not lines:
            raise UserError("No plan lines to adjust.")
        delta = self.manual_amount_delta / len(lines)
        for line in lines:
            line.write(
                {
                    "manual_amount": line.manual_amount + delta,
                    "adjustment_reason_id": self.reason_code_id.id,
                    "adjustment_comment": self.comment,
                }
            )
        return {"type": "ir.actions.act_window_close"}
