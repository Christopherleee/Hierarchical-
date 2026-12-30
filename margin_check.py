"""Monitor a closed billing period, or reproduce the v2 Pro planning cases."""
from __future__ import annotations

import argparse
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from oss_model_router import OSS, FRONTIER, PRICE

D = Decimal
# These are the effective prices and modeled workload of the supplied HTML.
# For real cohorts pass actual net recognized revenue to audit().
PLAN = dict(voice=(299, 249, 2500, 22), support=(499, 416, 4000, 32),
            docs=(999, 832, 3000, 48), bundle=(1499, 1249, 9500, 78))


def money(n):
    if type(n) not in (int, str, D):
        raise ValueError("enter exact USD")
    a = D(n)
    if not a.is_finite() or not 0 <= a <= 10**12 or a.as_tuple().exponent < -15:
        raise ValueError("invalid USD value")
    return a


def assess(revenue, dispatch_cost, other_costs, local, total, complete):
    """All costs must cover the same period as recognized revenue."""
    revenue, dispatch_cost, other_costs = map(money, (revenue, dispatch_cost, other_costs))
    if revenue <= 0 or type(local) is not int or type(total) is not int or not 0 <= local <= total:
        raise ValueError("positive revenue and consistent task counts required")
    gross = revenue - dispatch_cost - other_costs
    share = D(local) / total if total else D(0)
    return dict(oss_share_pct=round(float(100 * share), 4),
                est_cost_usd=float(dispatch_cost), other_cogs_usd=float(other_costs),
                est_gross_margin_pct=round(float(100 * gross / revenue), 4),
                complete=bool(complete and total),
                passed=bool(total and complete is True and local * 5 >= total * 4
                            and gross * 100 >= revenue * 87))


def audit(path: Path, revenue, other_costs):
    cost, total, local, complete, seen = D(0), 0, 0, True, set()
    with path.open("rb") as f:
        for line in f:
            if not line.endswith(b"\n"):
                raise ValueError("truncated record")
            row = json.loads(line, parse_float=D)
            key = row["request_id"]
            if not isinstance(key, str) or not key or key in seen or row["schema"] != 1:
                raise ValueError("invalid or repeated request")
            seen.add(key)
            attempts = row["attempts"]
            if not isinstance(attempts, list) or len(attempts) > 2:
                raise ValueError("invalid attempts")
            route = [a["model_tier"] for a in attempts]
            if route not in ([], [OSS], [FRONTIER], [OSS, FRONTIER]):
                raise ValueError("invalid route")
            if row["model_tier"] != (route[-1] if route else "none"):
                raise ValueError("invalid tier")
            if row["guard_verdict"] not in ("allow", "deny", "review"):
                raise ValueError("invalid verdict")
            for field in ("token_in", "token_out"):
                counts = [a[field] for a in attempts]
                if any(type(n) is not int or n < 0 for n in counts) or sum(counts) != row[field]:
                    raise ValueError("invalid token count")
            if row["tokens"] != row["token_in"] + row["token_out"]:
                raise ValueError("inconsistent tokens")
            value = sum((money(a["est_cost_usd"]) for a in attempts), D(0))
            if abs(value - money(row["est_cost_usd"])) > D("0.000000001"):
                raise ValueError("attempt cost mismatch")
            cost += value
            if not attempts:
                if row["guard_verdict"] == "allow":
                    raise ValueError("missing attempt")
                continue
            total += 1
            local += route[-1] == OSS
            complete &= row["cost_complete"] is True and all(a["status"] == "completed" for a in attempts)
    result = assess(revenue, cost, other_costs, local, total, complete)
    return dict(records=len(seen), dispatched=total, **result)


def scenario(plan, cycle, share=80, cards=False, extra=0):
    monthly, annual, tasks, fixed = PLAN[plan]
    if type(share) is not int or not 0 <= share <= 100 or cycle not in ("monthly", "annual"):
        raise ValueError("invalid scenario")
    local = tasks * share // 100
    cost = local * PRICE[OSS] + (tasks - local) * PRICE[FRONTIER]
    price, months = (monthly, 1) if cycle == "monthly" else (annual, 12)
    fee = (price * months * D("0.029") + D("0.30")).quantize(D(".01"), rounding=ROUND_HALF_UP)
    # Evaluate the full prepaid year for annual plans to avoid fractional cents.
    out = assess(price * months, cost * months, (fixed + money(extra)) * months + (fee if cards else 0),
                 local * months, tasks * months, True)
    return dict(plan=plan, cycle=cycle, months=months, modeled=True, **out)


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--log", type=Path)
    cmd.add_argument("--revenue")
    cmd.add_argument("--other-cogs")
    cmd.add_argument("--oss-percent", type=int, default=80)
    cmd.add_argument("--cards", action="store_true")
    cmd.add_argument("--extra-monthly", default="0")
    args = cmd.parse_args()
    if args.log:
        if args.other_cogs is None or args.revenue is None:
            cmd.error("provide --revenue and --other-cogs for the complete period")
        try:
            report = audit(args.log, args.revenue, args.other_cogs)
        except (OSError, TypeError, ValueError, KeyError, ArithmeticError):
            cmd.error("invalid or missing telemetry or cost data")
        print(json.dumps(report))
        raise SystemExit(0 if report["passed"] else 1)
    for plan in PLAN:
        for cycle in ("monthly", "annual"):
            print(json.dumps(scenario(plan, cycle, args.oss_percent, args.cards, args.extra_monthly)))
