# Reporting Tools — Carbone Direct Printing

[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)
[![Odoo](https://img.shields.io/badge/Odoo-19.0-875A7B.svg)](https://www.odoo.com/)

Bridge module between `dub_reporting_carbone` and the OCA
[`base_report_to_printer`](https://github.com/OCA/report-print-send): Carbone
reports can be sent straight to a printer, as QWeb reports already can.

## Installation

The module is `auto_install`: it is installed automatically as soon as both
`dub_reporting_carbone` and `base_report_to_printer` are installed.

Since 19.0 `base_report_to_printer` only dispatches print jobs: the printer
itself comes from a backend module of the same OCA repository. Carbone reports
go to the backends that print from the server:

- `base_report_to_printer_cups` (needs `pycups`; `libcups2-dev` and
  `python3-dev` are needed only to build it from source);
- `base_report_to_printer_websocket`.

Printers on the `base_report_to_printer_qztray` backend print from the browser
and only QWeb reports: for them a Carbone report is downloaded, with a notice.

## Configuration

Nothing to configure in this module. Use the `base_report_to_printer` settings:

- **Printer**: set it per report (Settings > Technical > Reports) or per user
  (user preferences).
- **Action**: set the report action to "Send to Printer" (per report or per
  user). With any other action the report is downloaded as usual.

Set the printer per report or per user rather than marking a printer as the
global default: when a CUPS printer is resolved, `base_report_to_printer_cups` checks
the CUPS connection on every report action, even when the action then
downloads the file.

## Limits / behaviour

- Only **PDF**, **synchronous** Carbone reports can be printed. Asynchronous
  reports, other output formats and the ZIP produced for several records are
  not sent to a printer: the report is downloaded as usual, with a notice
  explaining why.
- Report actions without records (`active_ids` empty, e.g. wizard reports
  driven only by `data`) are never sent to a printer; they download as before.
- Server-side renders (mail attachments, previews) never print.
- Printers without a server backend (QZ Tray, or no backend module at all)
  never receive Carbone reports: the report is downloaded with a notice.
- If the printer or the render fails, the web client shows the printer warning
  with a **Print** button that downloads the report.
- With multi-thread printers the job runs after the request: success is
  reported before the job runs and a later failure is not shown.
- Before a file goes to a CUPS printer, the module asks the print server once
  (Validate-Job: checked, no job created; 10 seconds timeout) whether it
  accepts the user and password set on the server. When CUPS refuses them the
  print stops at once with an error, logged as a warning, and the web client
  offers the download. Without this check the CUPS library retries a refused
  password without end and the request hangs until the worker is killed. Any
  other answer, or no answer, lets the print go on as before. The check
  applies to every report sent to a CUPS printer, QWeb ones included.
- Odoo 19 does not close the print dialog when a report handler takes over,
  so the handler closes it itself, as the download handlers do.
- The handler is registered in the `ir.actions.report handlers` registry with
  sequence 5. Any other handler that redirects or substitutes report actions
  must register with a sequence below 5 to run first.

## License

LGPL-3
