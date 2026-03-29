from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class SfbVersion(models.Model):
    _name = "sfb.version"
    _description = "Sales Forecast Version"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(required=True, tracking=True)
    cycle_id = fields.Many2one("sfb.cycle", required=True, ondelete="cascade", index=True, tracking=True)
    company_id = fields.Many2one("res.company", related="cycle_id.company_id", store=True, index=True)
    branch_id = fields.Many2one("res.company", string="Branch", domain="[('id', 'in', allowed_company_ids)]", index=True)
    owner_id = fields.Many2one("res.users", default=lambda self: self.env.user, required=True, tracking=True)
    parent_version_id = fields.Many2one("sfb.version", string="Base Version", index=True)
    prior_version_id = fields.Many2one("sfb.version", string="Compared Version", index=True)
    scenario_type = fields.Selection(
        [
            ("base", "Base Case"),
            ("best", "Best Case"),
            ("worst", "Worst Case"),
            ("snapshot", "Snapshot"),
            ("custom", "Custom"),
        ],
        default="base",
        tracking=True,
    )
    state = fields.Selection(
        [
            ("working", "Working"),
            ("submitted", "Submitted"),
            ("under_review", "Under Review"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("archived", "Archived"),
            ("locked", "Locked"),
        ],
        default="working",
        tracking=True,
    )
    submission_date = fields.Datetime(tracking=True)
    approval_date = fields.Datetime(tracking=True)
    is_locked = fields.Boolean(default=False, tracking=True)
    note = fields.Text()

    line_ids = fields.One2many("sfb.plan.line", "version_id")
    quota_line_ids = fields.One2many("sfb.quota.line", "version_id")
    approval_history_ids = fields.One2many("sfb.approval.history", "version_id")
    snapshot_ids = fields.One2many("sfb.snapshot", "version_id")

    total_forecast_amount = fields.Monetary(compute="_compute_amounts", store=True, currency_field="currency_id")
    total_budget_amount = fields.Monetary(compute="_compute_amounts", store=True, currency_field="currency_id")
    total_actual_amount = fields.Monetary(compute="_compute_amounts", store=True, currency_field="currency_id")
    currency_id = fields.Many2one("res.currency", related="cycle_id.currency_id", store=True)
    adjustment_pct = fields.Float(compute="_compute_adjustment_pct", store=True)

    _sql_constraints = [("sfb_version_name_cycle_uniq", "unique(name, cycle_id)", "Version name must be unique per cycle.")]

    @api.depends("line_ids.final_forecast_amount", "line_ids.budget_amount", "line_ids.actual_amount")
    def _compute_amounts(self):
        for rec in self:
            rec.total_forecast_amount = sum(rec.line_ids.mapped("final_forecast_amount"))
            rec.total_budget_amount = sum(rec.line_ids.mapped("budget_amount"))
            rec.total_actual_amount = sum(rec.line_ids.mapped("actual_amount"))

    @api.depends("total_forecast_amount", "total_budget_amount")
    def _compute_adjustment_pct(self):
        for rec in self:
            rec.adjustment_pct = ((rec.total_forecast_amount - rec.total_budget_amount) / rec.total_budget_amount * 100.0) if rec.total_budget_amount else 0.0

    @api.constrains("branch_id", "company_id")
    def _check_branch_company(self):
        for rec in self:
            if rec.branch_id and rec.branch_id != rec.company_id and rec.branch_id.parent_id != rec.company_id:
                raise ValidationError("Branch must belong to the same consolidation company tree.")

    def _assert_editable(self):
        for rec in self:
            if rec.is_locked or rec.state in ("approved", "locked", "archived"):
                raise UserError(_("Locked/approved versions cannot be edited."))

    def write(self, vals):
        if any(field in vals for field in ["name", "line_ids", "quota_line_ids", "note", "owner_id", "scenario_type"]):
            self._assert_editable()
        return super().write(vals)

    def unlink(self):
        self._assert_editable()
        return super().unlink()

    def _log_history(self, action, role, note=None):
        self.env["sfb.approval.history"].sudo().create(
            [{"version_id": v.id, "action": action, "role": role, "note": note} for v in self]
        )

    def action_submit(self):
        for rec in self:
            rec._assert_editable()
            rec.write({"state": "submitted", "submission_date": fields.Datetime.now()})
            rec._log_history("submit", "salesperson", rec.note)
            rec.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=rec.owner_id.id,
                summary="Version submitted",
                note="Sales forecast version submitted for management review.",
            )

    def action_mark_under_review(self):
        if not self.env.user.has_group("sbs_sales_forecast_budget.group_sfb_manager"):
            raise AccessError(_("Only Forecast Managers can move a version to under review."))
        self.write({"state": "under_review"})
        self._log_history("review", "manager")

    def _require_high_level_approval(self):
        self.ensure_one()
        rules = self.env["sfb.approval.rule"].search(
            [("company_id", "=", self.company_id.id), ("active", "=", True)], order="sequence"
        )
        for rule in rules:
            if rule.min_amount and self.total_forecast_amount < rule.min_amount:
                continue
            if rule.max_change_pct and abs(self.adjustment_pct) <= rule.max_change_pct:
                continue
            return rule.role, rule.require_justification
        return "manager", False

    def action_approve(self):
        for rec in self:
            role, need_justification = rec._require_high_level_approval()
            if role == "director" and not self.env.user.has_group("sbs_sales_forecast_budget.group_sfb_director"):
                raise AccessError(_("Director approval is required for this version."))
            if role == "finance" and not self.env.user.has_group("sbs_sales_forecast_budget.group_sfb_finance"):
                raise AccessError(_("Finance approval is required for this version."))
            if need_justification and not rec.note:
                raise UserError(_("A justification note is required by approval rules."))
            rec.write({"state": "approved", "approval_date": fields.Datetime.now()})
            rec._log_history("approve", role)

    def action_reject(self):
        self.write({"state": "rejected"})
        self._log_history("reject", "manager")

    def action_lock(self):
        if not self.env.user.has_group("sbs_sales_forecast_budget.group_sfb_admin"):
            raise AccessError(_("Only Forecast Administrators can lock versions."))
        self.write({"state": "locked", "is_locked": True})
        self._log_history("lock", "final")

    def action_reopen(self):
        if not self.env.user.has_group("sbs_sales_forecast_budget.group_sfb_admin"):
            raise AccessError(_("Only Forecast Administrators can reopen versions."))
        self.write({"state": "working", "is_locked": False})
        self._log_history("reopen", "final")

    def action_create_snapshot(self):
        snapshots = self.env["sfb.snapshot"]
        for rec in self:
            snapshots |= self.env["sfb.snapshot"].create(
                {
                    "version_id": rec.id,
                    "name": f"{rec.name} Snapshot {fields.Date.today()}",
                    "payload": {
                        "line_values": rec.line_ids.read([
                            "period_start",
                            "period_end",
                            "system_qty",
                            "system_amount",
                            "manual_qty",
                            "manual_amount",
                            "budget_qty",
                            "budget_amount",
                            "actual_qty",
                            "actual_amount",
                        ])
                    },
                }
            )
        return {
            "name": "Snapshots",
            "type": "ir.actions.act_window",
            "res_model": "sfb.snapshot",
            "view_mode": "list,form",
            "domain": [("id", "in", snapshots.ids)],
        }

    def action_generate_from_crm(self):
        for rec in self:
            rec._assert_editable()
            domain = [
                ("company_id", "=", rec.company_id.id),
                ("date_deadline", ">=", rec.cycle_id.date_from),
                ("date_deadline", "<=", rec.cycle_id.date_to),
                ("active", "=", True),
            ]
            leads = self.env["crm.lead"].search(domain)
            line_vals = []
            for lead in leads:
                line_vals.append(
                    {
                        "version_id": rec.id,
                        "company_id": rec.company_id.id,
                        "period_start": lead.date_deadline,
                        "period_end": lead.date_deadline,
                        "sales_team_id": lead.team_id.id,
                        "salesperson_id": lead.user_id.id,
                        "partner_id": lead.partner_id.id,
                        "system_amount": lead.expected_revenue * (lead.probability / 100.0),
                        "manual_amount": 0.0,
                    }
                )
            if line_vals:
                self.env["sfb.plan.line"].create(line_vals)

    def action_compute_actuals(self):
        for rec in self:
            rec.line_ids._compute_actuals_batch(rec.company_id.sfb_actual_source)
