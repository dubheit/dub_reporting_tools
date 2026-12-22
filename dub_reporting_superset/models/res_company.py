import logging

import requests

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TIMEOUT = 20


class ResCompany(models.Model):
    _inherit = "res.company"

    superset_url = fields.Char(
        string="Superset Server URL",
        help="URL used by the Odoo server to reach Superset "
             "(e.g. http://superset:8088).",
    )
    superset_public_url = fields.Char(
        string="Superset Public URL",
        help="URL used by the browser to load the dashboards. "
             "Leave empty when it is the same as the server URL.",
    )
    superset_username = fields.Char(
        string="Superset Username",
        groups="base.group_system",
        help="Superset account allowed to grant guest tokens.",
    )
    superset_password = fields.Char(
        string="Superset Password",
        groups="base.group_system",
    )

    def _superset_api(self, calls):
        """Log into Superset with the service account and run the given
        API calls in order.

        :param calls: list of ``(method, path, payload)``
        :return: the body of the last response
        """
        self.ensure_one()
        company = self.sudo()
        if not (company.superset_url and company.superset_username
                and company.superset_password):
            raise UserError(self.env._(
                "The Superset server is not configured for the company %s.",
                company.name,
            ))
        base_url = company.superset_url.rstrip("/")
        try:
            # One session for all the calls: the CSRF token is bound to
            # the session cookie Superset sets when it hands it out.
            session = requests.Session()
            login = session.request(
                "POST",
                base_url + "/api/v1/security/login",
                json={
                    "username": company.superset_username,
                    "password": company.superset_password,
                    "provider": "db",
                    "refresh": False,
                },
                timeout=TIMEOUT,
            )
            login.raise_for_status()
            headers = {
                "Authorization": "Bearer %s" % login.json()["access_token"],
            }
            if any(method != "GET" for method, _path, _payload in calls):
                # Superset refuses the writes without a CSRF token, unless
                # the protection is turned off or the endpoint is exempt.
                csrf = session.request(
                    "GET",
                    base_url + "/api/v1/security/csrf_token/",
                    headers=headers,
                    timeout=TIMEOUT,
                )
                csrf.raise_for_status()
                headers = dict(
                    headers,
                    **{"X-CSRFToken": csrf.json()["result"], "Referer": base_url},
                )
            body = None
            for method, path, payload in calls:
                response = session.request(
                    method,
                    base_url + path,
                    headers=headers,
                    json=payload,
                    timeout=TIMEOUT,
                )
                response.raise_for_status()
                body = response.json()
            return body
        except (requests.RequestException, KeyError, ValueError) as error:
            _logger.warning(
                "Superset request failed for company %s: %s", company.id, error,
            )
            raise UserError(self.env._(
                "Superset did not answer as expected. "
                "Check the server settings or try again later."
            )) from error
