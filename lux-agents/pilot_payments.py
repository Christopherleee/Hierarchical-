"""Operator-issued Stripe Checkout for a signed pilot only. No automatic fulfillment.

Python 3.11+ / SQLite. Run webhooks behind an HTTPS reverse proxy and production
WSGI server. Neither the issuing CLI nor the operator report is a web endpoint.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

CATALOG = json.loads((Path(__file__).parent / "web" / "catalog.json").read_text(encoding="utf8"))
DEPOSIT = CATALOG["deposit"] * 100
VERSION = CATALOG["version"]
MAX_BODY = 256 * 1024


class Refused(Exception):
    """No state change, operator action required."""


class RetryLater(Exception):
    """Uncertain outcome. Keep the same agreement identifier."""


def fields(plan, cycle):
    if plan not in CATALOG["plans"] or cycle not in ("monthly", "annual"):
        raise Refused()
    row = CATALOG["plans"][plan]
    setup = row["setup"] * 100
    service = (row["month"] if cycle == "monthly" else row["annual"] * 12) * 100
    return {"deposit": DEPOSIT, "setup_remaining": max(0, setup - DEPOSIT),
            "service_credit": max(0, DEPOSIT - setup), "service": service,
            "first_invoice": service + setup - DEPOSIT}


def validated(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise Refused()
    return value


def https(url, checkout=False):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.username is not None or p.port not in (443,None):
        raise Refused()
    if checkout and p.hostname != "checkout.stripe.com":
        raise Refused()
    if any(c.isspace() or ord(c) < 32 for c in url):
        raise Refused()
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


class Stripe:
    def __init__(self, key, live=False):
        if type(live) is not bool or not key.startswith(("sk_live_", "rk_live_") if live else ("sk_test_", "rk_test_")):
            raise Refused()
        self.key, self.live = key, live

    def request(self, suffix, data=None, idempotency=None):
        headers = {"Authorization": "Bearer " + self.key}
        if idempotency:
            headers["Idempotency-Key"] = idempotency
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        req = urllib.request.Request("https://api.stripe.com/v1/checkout/sessions" + suffix, body, headers)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect()).open(req, timeout=8) as r:
                data = r.read(MAX_BODY + 1)
            if len(data) > MAX_BODY:
                raise RetryLater()
            return json.loads(data)
        except (ValueError, OSError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
            raise RetryLater() from None

    def create(self, data, key):
        return self.request("", data, key)

    def retrieve(self, session_id):
        return self.request("/" + validated(session_id, r"cs_(test|live)_[A-Za-z0-9]{3,160}"))


def verify(raw, header, secret, now):
    """Snapshot webhooks. Verify the exact original bytes before parsing."""
    if not isinstance(secret, bytes) or len(secret) < 24 or not 0 < len(raw) <= MAX_BODY or len(header) > 8192:
        raise Refused()
    pairs = [item.strip().partition("=") for item in header.split(",")]
    stamps = [v for k, _, v in pairs if k == "t"]
    if len(stamps) != 1:
        raise Refused()
    stamp = validated(stamps[0], r"[0-9]{1,12}")
    expected = hmac.digest(secret, stamp.encode() + b"." + raw, "sha256").hex()
    matches = [hmac.compare_digest(sig, expected) for k, _, sig in pairs
               if k == "v1" and re.fullmatch(r"[a-f0-9]{64}", sig)]
    if not any(matches) or abs(now - int(stamp)) > 300:
        raise Refused()
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise Refused() from None
    if not isinstance(data, dict):
        raise Refused()
    return data


@contextmanager
def database(path):
    p = Path(path)
    p.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    if p.is_symlink() or (os.name == "posix" and p.parent.stat().st_mode & 0o077):
        raise Refused()
    fd = os.open(p, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    os.close(fd)
    if os.name == "posix" and p.stat().st_mode & 0o077:
        raise Refused()
    db = sqlite3.connect(p, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS orders (
         ref TEXT PRIMARY KEY, plan TEXT, cycle TEXT, fingerprint TEXT,
         created INTEGER, state TEXT, session TEXT UNIQUE, intent TEXT UNIQUE)""")
        db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, kind TEXT, received INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS holds(intent TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS environment(live INTEGER PRIMARY KEY)")
        yield db
        db.commit()
    finally:
        db.close()


class Book:
    def __init__(self, path, provider, clock=time.time):
        self.path, self.provider, self.clock = path, provider, clock
        if type(provider.live) is not bool:
            raise Refused()

    @contextmanager
    def txn(self):
        with database(self.path) as db:
            row = db.execute("SELECT live FROM environment").fetchone()
            if row is None:
                db.execute("INSERT INTO environment VALUES (?)", (self.provider.live,))
            elif bool(row[0]) != self.provider.live:
                raise Refused()
            yield db

    def issue(self, ref, plan, cycle, return_url, approved=False):
        """Operator only. One durable opaque agreement ID per signed contract."""
        if approved is not True:
            raise Refused()
        validated(ref, r"[0-9a-f]{32}")
        quote = fields(plan, cycle)
        base = https(return_url).rstrip("/")
        if urllib.parse.urlsplit(base).query or urllib.parse.urlsplit(base).fragment:
            raise Refused()
        payload = {"mode":"payment", "payment_method_types[0]":"card",
                   "client_reference_id":ref, "metadata[terms]":VERSION,
                   "metadata[plan]":plan, "metadata[cycle]":cycle,
                   "line_items[0][quantity]":"1", "line_items[0][price_data][currency]":"usd",
                   "line_items[0][price_data][unit_amount]": str(quote["deposit"]),
                   "line_items[0][price_data][product_data][name]":
                       "14-day pilot deposit / " + CATALOG["plans"][plan]["name"],
                   "success_url":base+"/pilot/return", "cancel_url":base+"/pilot/cancel"}
        fp = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        now = int(self.clock())
        with self.txn() as db:
            order = db.execute("SELECT * FROM orders WHERE ref=?", (ref,)).fetchone()
            if order is None:
                db.execute("INSERT INTO orders VALUES (?,?,?,?,?,'creating',NULL,NULL)", (ref,plan,cycle,fp,now))
            elif (order["fingerprint"] != fp or order["state"] not in ("creating","open")
                  or not 0 <= now - order["created"] < 23*3600):
                raise Refused()
        session = self.provider.create(payload, "lux-pilot-" + ref)
        sid = self.match(session, ref, plan, cycle)
        if session.get("status") != "open" or session.get("payment_status") != "unpaid":
            raise Refused()
        link = https(session["url"], True)
        with self.txn() as db:
            cur = db.execute("""UPDATE orders SET session=?,state='open'
             WHERE ref=? AND fingerprint=? AND state IN ('creating','open')
             AND (session IS NULL OR session=?)""", (sid,ref,fp,sid))
            if cur.rowcount != 1:
                raise Refused()
        return link

    def match(self, obj, ref, plan, cycle):
        prefix = "cs_live_" if self.provider.live else "cs_test_"
        sid = validated(obj.get("id"), prefix + r"[A-Za-z0-9]{3,160}")
        expected = {"object":"checkout.session", "client_reference_id":ref,
                    "currency":"usd","amount_total":DEPOSIT, "mode":"payment"}
        if (obj.get("livemode") is not self.provider.live or type(obj.get("amount_total")) is not int
                or any(obj.get(k)!=v for k,v in expected.items())
                or obj.get("metadata")!={"plan":plan,"cycle":cycle,"terms":VERSION}):
            raise Refused()
        return sid

    def receive(self, raw, signature, secret):
        now = int(self.clock())
        event = verify(raw, signature, secret, now)
        eid = validated(event.get("id"), r"evt_[a-zA-Z0-9]{3,160}")
        if event.get("livemode") is not self.provider.live or event.get("account"):
            raise Refused()
        kind = event.get("type")
        if kind not in ("checkout.session.completed","checkout.session.expired",
                        "charge.refunded","charge.dispute.created"):
            return "ignored"
        obj = event["data"]["object"]
        with self.txn() as db:
            if db.execute("SELECT 1 FROM events WHERE id=?", (eid,)).fetchone():
                return "duplicate"
            if kind.startswith("charge."):
                intent = validated(obj.get("payment_intent"), r"pi_[a-zA-Z0-9]{3,160}")
                db.execute("INSERT OR IGNORE INTO holds VALUES (?)", (intent,))
                db.execute("UPDATE orders SET state='hold' WHERE intent=?", (intent,))
                db.execute("INSERT INTO events VALUES (?,?,?)", (eid,kind,now))
                return "hold"
            ref = validated(obj.get("client_reference_id"),r"[0-9a-f]{32}")
            row = db.execute("SELECT * FROM orders WHERE ref=?", (ref,)).fetchone()
            if not row:
                raise Refused()
            if row["state"] == "creating":
                raise RetryLater()
            sid = self.match(obj,ref,row["plan"],row["cycle"])
            if row["session"] != sid:
                raise Refused()
        # Never trust a browser return. Check the current provider state separately.
        current = self.provider.retrieve(sid)
        if self.match(current,ref,row["plan"],row["cycle"]) != sid:
            raise Refused()
        with self.txn() as db:
            if not db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?)",(eid,kind,now)).rowcount:
                return "duplicate"
            row = db.execute("SELECT * FROM orders WHERE ref=?", (ref,)).fetchone()
            if row["state"] != "open":
                return "unchanged"
            if kind.endswith("expired"):
                if current["status"] != "expired" or current["payment_status"] != "unpaid":
                    raise Refused()
                state, intent = "expired", None
            else:
                if any(v.get("payment_status") != "paid" or v.get("status") != "complete" for v in (obj,current)):
                    raise Refused()
                intent = validated(current.get("payment_intent"),r"pi_[a-zA-Z0-9]{3,160}")
                if obj.get("payment_intent") != intent:
                    raise Refused()
                hold = db.execute("SELECT 1 FROM holds WHERE intent=?", (intent,)).fetchone()
                state = "hold" if hold else "paid_review"
            db.execute("UPDATE orders SET state=?,intent=? WHERE ref=?", (state,intent,ref))
            return state

    def summary(self):
        with self.txn() as db:
            return dict(db.execute("SELECT state,count(*) FROM orders GROUP BY state").fetchall())


def application(book, signing):
    """Only a raw webhook and two neutral return pages. No fulfillment route."""
    def app(env, respond):
        path, method = env.get("PATH_INFO"), env.get("REQUEST_METHOD")
        headers=[("Content-Type","text/plain; charset=utf-8"), ("Cache-Control","no-store"),
                 ("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'"),
                 ("X-Content-Type-Options","nosniff"), ("Referrer-Policy","no-referrer")]
        def send(code, text):
            respond(code, headers)
            return [text.encode()]
        if method=="GET" and path in ("/pilot/return","/pilot/cancel"):
            return send("200 OK", "No service has been activated. Your pilot contact will confirm the payment status. If unsure, please do not pay again.")
        if (method,path)!=("POST","/stripe/webhook"):
            return send("404 Not Found","Unknown route")
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= MAX_BODY:
                return send("413 Payload Too Large","Rejected")
            raw = env["wsgi.input"].read(size)
            if len(raw)!=size:
                raise Refused()
            book.receive(raw,env.get("HTTP_STRIPE_SIGNATURE",""),signing)
            return send("200 OK","Received")
        except (Refused, KeyError, ValueError, TypeError, AttributeError):
            return send("400 Bad Request","Rejected")
        except Exception:
            return send("503 Service Unavailable","Reconciliation needed")
    return app


def from_env():
    mode = os.environ.get("LUX_MODE","disabled")
    if mode not in ("test","live"):
        raise Refused()
    if mode=="live" and os.environ.get("LUX_RELEASE")!="reviewed":
        raise Refused()
    provider=Stripe(os.environ["STRIPE_SECRET_KEY"], live=mode=="live")
    signing=os.environ["STRIPE_WEBHOOK_SECRET"].encode()
    if not signing.startswith(b"whsec_") or len(signing)<24:
        raise Refused()
    db = Path(os.environ["LUX_PRIVATE_DIR"])
    if not db.is_absolute():
        raise Refused()
    return Book(db/("pilot-"+mode+".sqlite"),provider),signing


def wsgi():
    return application(*from_env())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    issue=sub.add_parser("issue")
    issue.add_argument("agreement",help="Opaque lower-case UUID hex, fixed per approved agreement")
    issue.add_argument("plan",choices=CATALOG["plans"])
    issue.add_argument("cycle",choices=["monthly","annual"])
    issue.add_argument("--terms-approved",action="store_true")
    sub.add_parser("status")
    args=parser.parse_args()
    try:
        book,_=from_env()
        if args.action=="status":
            print(json.dumps(book.summary()))
        else:
            if not sys.stdout.isatty():
                raise Refused()
            print(book.issue(args.agreement,args.plan,args.cycle,os.environ["LUX_RETURN_ORIGIN"],args.terms_approved))
    except Exception:
        sys.exit("No link released. Verify configuration and reconcile this same agreement with the processor.")
