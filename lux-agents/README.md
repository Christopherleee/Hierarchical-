# Lux Agents · commercial pilot

This isolated directory contains a sales preview, an operator-issued deposit service and a private cost worksheet. The public code has fictional examples, no customer accounts, no payment credentials and no private control code.

## Run locally

Use Python 3.11+ and Node 20+. No package installation is required for the tests or the static site.

```sh
cd lux-agents
python3 -m unittest discover -s tests -v
node --test tests/web.test.cjs
python3 operator_report.py
python3 -m http.server 8080 --bind 127.0.0.1 --directory web
```

Open http://127.0.0.1:8080 for the customer preview. The worksheet lives at `private/Lux_Pilot_Console.html` and needs no server. Choose a new output filename when regenerating. Never host the repository root, the private directory or a real report. A web server is not required to open the standalone index file if the browser permits local scripts.

## Boundaries

- The call is a prerecorded synthetic sample. The fictional Northstar Heating calendar belongs to one browser tab. Ticket triage and document permissions are scripted examples. A person selecting a role is not authentication. No live telephony, calendars, help desk, RAG, surveillance, tracking or inference are connected.
- The brief is created locally and supports review, copying, TXT download and an email draft with an empty recipient. Nothing is posted. Do not buy ads until a tested intake endpoint, verified contact destination and privacy terms are deployed. Do not embed a signing secret in browser code.
- The sales preview deliberately carries no CI badge. The separate router PR has its own tests. Nothing in this package certifies the private control code or its test count.
- The operator service supports one approved Stripe Checkout card deposit. Default mode is disabled. No charge is collected from this static preview. A signed event plus a processor readback marks the payment for review. It does not activate an agent, initiate a refund or create a subscription.
- See [operator and security guide](docs/PAYMENTS.md) and [first customer plan](docs/LAUNCH.md).

## Handoff across repositories

Keep the routing PR and this PR independently reviewable. The local quote fixture `web/catalog.json` mirrors the supplied v2 US rates. The embedded catalog is checked for equality in CI. It is a fixture, not an alternative production authority. Before release, Muse Lux should export a versioned control-repo price snapshot and verify all rates, overages, invoice credits and refund rules against both the checkout endpoint and the website. Fail the release on a mismatch. Rebuild the browser file after an approved fixture change.

```sh
python3 -c "from pathlib import Path as P; P('web/catalog.js').write_text('window.LUX_CATALOG = '+P('web/catalog.json').read_text(encoding='utf8').strip()+';\\n',encoding='utf8')"
```

Muse Lux owns authenticated lead intake, the private lead ledger, tenant authorization and the control regression suite. Gemini owns the existing v2 HTML, the post-merge connection to the intake endpoint and the badge. Post through a trusted server that holds signing credentials, validates request shape, limits abuse, minimizes personal data and handles retries. Confirm a durable receipt before displaying a success message. Preserve the local brief if delivery fails. Never trust a client quote or role.

Never publish customer messages, profiling data, recovery links, uploaded documents, model prompts, telemetry, order records, processor logs, secrets or generated operating reports to Git. Source changes travel through reviewed branches only. Do not automatically merge or promote agents.
