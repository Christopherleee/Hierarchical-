# Stripe deposit operations

## Scope and stop conditions

Operate only after the business has approved the pilot agreement, tax treatment, return policy, support contact and provider account. Use a dedicated account or environment for these events. This adapter supports one USD card deposit of $500, inclusive of any amounts due at that step. It does not calculate tax, support Stripe Connect, sell subscriptions, handle automatic refunds or authorize service. If the deposit needs taxes or a different total, stop and revise the terms and validation together.

1. **Blue · Prepare.** Verify the legal business contact, deliverability, one workflow, measurement window and named approver. Reuse one opaque agreement ID from the private system for the lifetime of a signed agreement. Save the signed terms privately. The command-line approval flag records operator intent but does not authenticate a person. Limit the CLI to a trusted account and audit shell access.
2. **Amber · Test.** In an isolated test environment inject the settings below with a secret manager. Deploy the WSGI factory `pilot_payments:wsgi()` on a managed WSGI server behind HTTPS. Route only POST /stripe/webhook and GET /pilot/return or /pilot/cancel. Keep request bodies, signature headers and session URLs out of access logs. Set body and request timeouts, edge rate limits, clock sync and alerting. Use local durable disk shared by the issuer and webhook worker, one SQLite database per mode. Do not use ephemeral serverless filesystems or unsynchronized replicas.
3. **Green · Reconcile.** Register a Stripe snapshot webhook for checkout.session.completed, checkout.session.expired, charge.refunded and charge.dispute.created. Verify a test payment in the processor dashboard and the matching local state. Test a decline, canceled checkout, delayed callback, webhook redelivery, expiration, refund and dispute before a live launch. Ask a second reviewer to sign off. No live provider test is implied by the offline suite.
4. **Red · Stop.** On unexpected totals, signature failures, unknown agreements, gateway errors, timeouts, holds or uncertain fulfillment, stop service activation. Inspect the original agreement in Stripe. Reconcile missed events by redelivering them after correcting configuration and checking the match. Do not create a second payment link with a new identifier to fix an uncertain request. If the original state remains creating, retry only with the same payload and agreement inside the safety window. A new agreement ID requires explicit reconciliation, invalidation of any old open session and a fresh approval.

## Operator settings

| Variable | Meaning |
|---|---|
| LUX_MODE | Disabled if unset. Use test first. Live also requires LUX_RELEASE set to reviewed after actual release review. |
| STRIPE_SECRET_KEY | Scoped server-side test credential for the intended account. Use the corresponding live credential only in approved live service. |
| STRIPE_WEBHOOK_SECRET | Signing secret for the matching endpoint and mode. Rotate via the secret manager. |
| LUX_PRIVATE_DIR | Absolute path to an operator-only directory on persistent local storage, mode 0700 on POSIX. Encrypt storage and restrict backups. |
| LUX_RETURN_ORIGIN | Trusted merchant HTTPS origin with the return routes, no parameters. |

The CLI refuses redirected output for checkout links. Use only a private terminal. Do not paste the output into CI, a chat with agents or GitHub. The private agreement store supplies a fixed lowercase hex UUID with no hyphens. Only the operator may issue checkout after someone approves the scope.

```sh
python3 pilot_payments.py issue "$AGREEMENT_ID" voice monthly --terms-approved
python3 pilot_payments.py status
python3 operator_report.py --snapshot --output private/review-today.html
```

The report reads aggregate local counts, never the processor itself. It is a snapshot. Recheck the live dashboard before acting.

## Payment decisions

| State | Meaning and response |
|---|---|
| creating | Pending or uncertain creation. Reuse the same idempotency key and persisted agreement. Stop automatic attempts after 23 hours. |
| open | There is an unpaid Checkout session. An abandoned browser is not a payment. |
| expired | Never activate. Confirm expiry before negotiating a new attempt. |
| paid_review | A signed event and a separate provider readback matched the registered session, mode, metadata, USD amount, payment state and intent. Reconcile the dashboard and signed agreement manually. |
| hold | A refund or dispute event was received. Pause and review, including partial refunds. A later completion cannot clear the hold. |

Do not auto-renew or store card numbers. For the pilot, use a Stripe-hosted link delivered privately to the authorized contact. The success page does not establish payment. On conversion, issue the first service invoice only after separate signed acceptance. Charge remaining setup once plus one monthly or annual service period. For Voice, the proposed first invoice is $298 monthly or $2,987 annual after applying the $1 surplus. Confirm the surplus rule in the signed agreement. For a missed target or inability to launch, have an authorized person refund the original charge in Stripe, record the refund reference in the restricted system, notify the buyer, confirm the final settlement, and leave the hold for independent review.

The receiver uses a five-minute signature tolerance, raw bytes, an event-ID uniqueness constraint and a second state check for separately delivered events. The gateway is limited to Stripe's own checkout hostname. Real network outages, delayed events, missing events, operator mistakes and chargebacks remain possible. Daily reconciliation is required operationally. Exclude all customer contact and transaction records from GitHub. Use a tested encrypted backup and a restore drill for the private database. Access review and log-retention settings belong to the operator.

## Reference material

- [Stripe Checkout fulfillment](https://docs.stripe.com/checkout/fulfillment)
- [Stripe webhooks and signature verification](https://docs.stripe.com/webhooks)
- [Stripe API retry keys](https://docs.stripe.com/api/idempotent_requests)
- [OWASP third-party payment integration](https://cheatsheetseries.owasp.org/cheatsheets/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.html)
- [OWASP logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
