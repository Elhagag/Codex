from odoo import fields, models


class CrmTeam(models.Model):
    _inherit = "crm.team"

    sfb_branch_id = fields.Many2one(
        "res.company",
        string="Branch Company",
        help="Optional branch/operating company mapping for forecast planning.",
    )
