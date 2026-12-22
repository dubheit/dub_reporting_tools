from string import Formatter

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class DubSupersetDashboardRule(models.Model):
    _name = "dub.superset.dashboard.rule"
    _description = "Superset Dashboard Row Level Security Rule"
    _order = "sequence, id"

    dashboard_id = fields.Many2one(
        comodel_name="dub.superset.dashboard",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    dataset = fields.Integer(
        string="Superset Dataset ID",
        help="Numeric ID of the Superset dataset the clause applies to. "
             "Leave at 0 to apply it to every dataset of the dashboard.",
    )
    clause = fields.Char(
        required=True,
        help="SQL condition added to the queries of the dashboard, e.g. "
             "company_id IN ({company_ids}) or salesman_id = {user_id}. "
             "The placeholders are replaced with SQL literals computed "
             "for the user who opens the dashboard.",
    )

    @api.constrains("clause")
    def _check_clause(self):
        allowed = set(
            self.env["dub.superset.dashboard"]._get_rule_values(self.env.user)
        )
        for rule in self:
            try:
                parsed = list(Formatter().parse(rule.clause))
            except ValueError as error:
                raise ValidationError(self.env._(
                    "The clause is not valid: %s", error,
                )) from error
            for _text, name, spec, conversion in parsed:
                if name is None:
                    continue
                if name not in allowed or spec or conversion:
                    raise ValidationError(self.env._(
                        "Unknown placeholder {%(name)s}. Available "
                        "placeholders: %(allowed)s",
                        name=name,
                        allowed=", ".join(sorted(allowed)),
                    ))

    def _render(self, values):
        """Return the guest token payload of each rule for the given
        placeholder values."""
        result = []
        for rule in self:
            payload = {"clause": rule.clause.format_map(values)}
            if rule.dataset:
                payload["dataset"] = rule.dataset
            result.append(payload)
        return result
