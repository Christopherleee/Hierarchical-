# Turn 10 · Model routing for Lux

This is the public spoke adapter. It cannot establish the state of a separate control repository. Run on Python 3.11+ with no package installation. No live account, model ID, or customer text is included.

```sh
python3 -m unittest -v test_oss_model_router
python3 margin_check.py
python3 margin_check.py --cards --extra-monthly 20
```

The first command tests locally with synthetic providers and a loopback HTTP server. The other commands print scenarios, including expected failures. To gate a **closed** cohort, give the separate CLI one private telemetry file per tenant, plan and period. Supply recognized revenue and all other direct costs for the same period including hosting, support, telephony, payment processing, refund costs and any inference costs outside this file. Exclude deposits held for possible refund. Never upload this file to GitHub. Read it only after the writer has rotated it.

```sh
python3 margin_check.py --log /private/closed-period.jsonl --revenue 299 --other-cogs 40
```

Exit 0 means both gates passed on the supplied estimates. Exit 1 means a failure or incomplete coverage. Invalid records exit nonzero. No margin test can prove that a source file includes all traffic, that costs match an invoice, or that a model answered correctly. Reconcile dispatch counts, tokens and fees with independent provider records. Empty cohorts and any unmetered attempt fail. The log is append-only by API, not independently tamper-proof. Protect the containing directory. Use one writer on non-POSIX systems.

## Wire the control plane

```python
from oss_model_router import Task, Verdict, configured_router

def draft_reply(verified_text, control_guard, approved_for_remote, private_path):
    router = configured_router(control_guard, private_path)
    task = Task(text=verified_text, kind="faq", allow_frontier=approved_for_remote)
    decision = router.route(task)
    if decision.verdict is Verdict.ALLOW:
        return decision.text  # untrusted draft only
    return None               # send to human review
```

The trusted host supplies a per-request guard with `check(task, tier, phase, answer)` returning exactly one of `Verdict.ALLOW`, `Verdict.REVIEW`, `Verdict.DENY`. Bind the authenticated principal, tenant, authorized evidence and policy version there. In `before`, verify input policy, scope, approved backend, redaction, consent and quota. In `after`, verify the proposed answer and citations before release. Exceptions and unknown decisions deny. No permissive production guard is bundled. This interface must still be bound to the actual Lux guard and regression tested in the private harness. Never expose task fields or endpoint settings as a customer-controlled request body. A response grants no rights to call tools, book, refund, send or delete.

- Use a trusted local-only deployment. Set `LUX_OSS_ENGINE` to `ollama` or `vllm`, and `LUX_OSS_MODEL` to the installed Llama or Qwen identifier. Optional `LUX_OSS_URL` is a complete literal loopback URL and `LUX_OSS_TOKEN` authenticates the local deployment if required. Default paths are port 11434 /api/chat or port 8000 /v1/chat/completions. Do not use a local proxy or cloud-tagged model that forwards private text.
- Frontier is off by default. A host-approved route needs both `allow_frontier=True` and guard clearance. Set `LUX_FRONTIER` to `gemini`, `gpt-6.3-astra` or `muse-lux`. Set `LUX_FRONTIER_MODEL` and inject `LUX_FRONTIER_TOKEN` through a secret manager. Gemini has a default compatible URL. The other logical names require a trusted HTTPS `LUX_FRONTIER_URL` for an operator-provided chat-completions gateway. These names do not establish available providers, API entitlement, or actual model use. Authorize a single provider per router. For a custom service, supply a trusted callable adapter returning Usage. A socket timeout is not a wall-clock deadline. Bound the overall request with the host worker supervisor.
- The caller sets complexity (0–100) and verification needs. The routing thresholds of 60 and 3,000 characters are tunable heuristics. Verification, disputes, multi-document and synthesis tasks always choose the higher tier. Unavailable higher-tier service never downgrades. A timeout, transport outage or retryable HTTP response may trigger one local-to-frontier fallback. Policy denials, invalid answers and access errors never retry. No more than two dispatches. Do not resubmit an uncertain charge or business action.
- Only the generated request ID, time, decision codes, tier choices, counts, estimated costs, timing and attempts enter the sink. Request text, identities, credentials, responses and exception bodies are excluded. Unmetered attempts retain the flat dispatch estimate and mark the cohort incomplete. An audit failure withholds the draft. Reconcile any incurred cost before resuming.
- No raw conversation profiling. If clients permit feedback, review grouped errors and acceptance rates separately. Propose a versioned change, review edge cases, rerun tests and promote only through a reviewed PR. Do not auto-adjust access or verification thresholds to hit a financial target.

## What the economics actually say

The default costs are **assumptions** of $0.80 and $28 per 1,000 tasks, respectively, from the supplied sales model. They are not token rates. For measured pricing pass `tariffs={...}` with each tier mapped to a `Tariff` built from decimal USD per dispatch plus USD per million input and output tokens. Reconcile cache, special tokens, minimum fees and timeouts separately. Tasks ending on OSS divided by all dispatched tasks gives the observed share. Pre-dispatch denials are counted separately. Successful output checks do not erase the cost of blocked answers.

At 80% local share and no retries, blended cost per 1,000 is $6.24. Subtract estimated dispatch cost and fixed direct costs from revenue, then divide by revenue. A pass requires both share ≥80% and gross margin ≥87%, before rounding.

| Plan | Tasks/mo | Infra/mo | Monthly GM | Annual GM | Monthly with card fee | Annual with card fee |
|---|---:|---:|---:|---:|---:|---:|
| Voice | 2,500 | $22 | 87.42% | 84.90% | 84.42% | 81.99% |
| Support | 4,000 | $32 | 88.59% | 86.31% | 85.63% | 83.40% |
| Docs | 3,000 | $48 | 93.32% | 91.98% | 90.39% | 89.08% |
| Bundle | 9,500 | $78 | 90.84% | 89.01% | 87.92% | 86.11% |

Annual means the specified effective price times 12 paid once. Card scenarios use one illustrative US domestic card fee of 2.9% + $0.30 per payment. These calculations still exclude phone minutes, human review, onboarding, billing add-ons and other real costs. For Voice at $299, 87% leaves $38.87 for all direct costs. Hosting plus the modeled card fee consumes $30.97, leaving only $7.90 for inference, calls and service. Validate on a limited cohort. Never send high-verification traffic to cheaper models just to pass.

## Provider references

- [Ollama chat](https://docs.ollama.com/api/chat)
- [vLLM compatibility](https://docs.vllm.ai/en/latest/serving/openai_compatible_server/)
- [Gemini compatibility](https://ai.google.dev/gemini-api/docs/openai)
- [Stripe US pricing](https://stripe.com/pricing)
