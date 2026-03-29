from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    sfb_actual_source = fields.Selection(
        [
            ("invoice", "Posted Customer Invoices"),
            ("sale_order", "Confirmed Sales Orders"),
        ],
        default="invoice",
        string="SFB Actual Source",
        help="Source used to compute actual values in Sales Forecast & Budget module.",
    )
