from odoo import fields, models


class SfbSnapshot(models.Model):
    _name = "sfb.snapshot"
    _description = "SFB Version Snapshot"
    _order = "create_date desc"

    name = fields.Char(required=True)
    version_id = fields.Many2one("sfb.version", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", related="version_id.company_id", store=True, index=True)
    payload = fields.Json(required=True)
