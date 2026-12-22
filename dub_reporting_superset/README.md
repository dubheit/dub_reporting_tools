# Reporting Tools - Superset

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo](https://img.shields.io/badge/Odoo-18.0-875A7B.svg)](https://www.odoo.com/)

Open **Apache Superset** dashboards inside the Odoo web client. The users
need no Superset account: Odoo decides who may open a dashboard and which
rows each user sees.

## How it works

1. A dashboard is registered in Odoo with the embedded ID given by Superset.
2. When a user opens it, the Odoo server checks the access, logs into
   Superset with a service account and asks for a guest token limited to
   that dashboard and to the row level security clauses of the user.
3. The web client mounts the dashboard with the Superset Embedded SDK and
   refreshes the token before it expires.

The service account never reaches the browser.

## Superset setup

- Superset 6.1 or later. Older versions do not let guest users drill by.
- `superset_config.py`:

  ```python
  FEATURE_FLAGS = {"EMBEDDED_SUPERSET": True}
  GUEST_ROLE_NAME = "Gamma"  # or a role with the permissions guests need
  GUEST_TOKEN_JWT_SECRET = "<random secret>"
  ```

- A service account with the `can_grant_guest_token` permission and
  `can read on SecurityRestApi`, needed to get the CSRF token the writes
  ask for.
- On each dashboard: *Embed dashboard*, then copy the embedded ID. Add the
  Odoo URL to the allowed domains.
- The Superset URL must be reachable by the browser and allow being
  framed by the Odoo URL.

## Odoo setup

- *Settings > Reporting Tools > Apache Superset*: server URL, service
  account and, when the browser uses a different address, the public URL.
- *Settings > Technical > Reporting > Superset Dashboards*: one record per
  dashboard, with the groups allowed to open it and the display options.
- *Create Menu* adds the dashboard under the chosen parent menu. The menu
  follows the name and the groups of the dashboard.

## Row level security

Each rule is a SQL condition added by Superset to the queries of the
dashboard, on one dataset or on all of them:

```
company_id IN ({company_ids})
salesman_id = {user_id}
```

Placeholders are replaced with SQL literals computed for the user who opens
the dashboard: `{user_id}`, `{user_login}`, `{partner_id}`, `{company_id}`,
`{company_ids}`, `{lang}`. Another module can add its own by extending
`dub.superset.dashboard._get_rule_values`.

Only administrators can read or change the rules.

## Language

The dashboard opens in the language of the Odoo user: the locale is sent to
Superset with the `_l_` request argument. A language Superset does not
offer falls back to its default. On the Superset side:

- list the languages in `LANGUAGES` in `superset_config.py`;
- use an image built with the translations compiled (the official images
  leave them out);
- give the `Public` role the `can language pack on Superset` permission:
  the embedded page loads the translations before the guest token exists.

Number and date formats are set once for the whole Superset instance
(`D3_FORMAT`), they do not follow the user.

## Column labels

Superset shows the technical name of a column unless the dataset gives it a
label. *Settings > Technical > Reporting > Superset Datasets* links a
dataset to the Odoo model it reads: *Send Labels* writes the field labels,
in the chosen language, on the columns named like a field of the model. The
other columns are left untouched.

The service account needs write access to the dataset and must be one of
its owners: Superset lets only the owners and the administrators change a
dataset.

## Third-party code

`static/lib/superset_embedded_sdk` is the Apache Superset Embedded SDK
(Apache License 2.0), see the `NOTICE` file next to it.
