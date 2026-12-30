"""Offline synthetic checks. No real models, API credentials or business records."""
import concurrent.futures
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from decimal import Decimal as D
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from margin_check import audit, assess, scenario
from oss_model_router import (OSS, FRONTIER, AuditUnavailable, ChatEndpoint, Jsonl,
                              Router, Tariff, Task, Unavailable, Usage, Verdict, configured_router)


class Spy:
    def __init__(self):
        self.calls = []
        self.policy = {}

    def check(self, task, tier, phase, answer):
        self.calls.append((tier, phase))
        return self.policy.get((tier, phase), Verdict.ALLOW)


class TestRouting(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "costs.jsonl"
        self.guard = Spy()
        self.local = Mock(spec=lambda task: None, return_value=Usage("local-reply", 8, 2))
        self.remote = Mock(spec=lambda task: None, return_value=Usage("remote-reply", 10, 4))
        self.router = Router(self.guard, self.local, self.remote, Jsonl(self.path))
        self.ok = Task("private-prompt", allow_frontier=True)

    def rows(self):
        return [json.loads(x) for x in self.path.read_text().splitlines()]

    def test_pre_and_post_check_local(self):
        self.assertEqual(self.router.route(self.ok).text, "local-reply")
        self.assertEqual(self.guard.calls, [(OSS, "before"), (OSS, "after")])
        self.remote.assert_not_called()

    def test_high_verification_skips_local(self):
        self.router.route(Task("q", high_verification=True, allow_frontier=True))
        self.assertEqual(self.guard.calls, [(FRONTIER, "before"), (FRONTIER, "after")])
        self.local.assert_not_called()

    def test_complexity_threshold(self):
        for n in range(101):
            self.assertEqual(Task("x", complexity=n).tier(), OSS if n < 60 else FRONTIER)
        self.assertEqual(Task("x"*3001).tier(), FRONTIER)
        self.assertEqual(Task("x", kind="dispute").tier(), FRONTIER)

    def test_input_validation(self):
        for t in [Task(""), Task("x", allow_frontier=1), Task("x", complexity=True),
                  Task("x", kind="refund"), Task("x", high_verification="no"), None]:
            self.assertEqual(self.router.route(t).verdict, Verdict.DENY)
        self.assertEqual(self.local.call_count + self.remote.call_count, 0)
        self.assertEqual(len(self.rows()), 6)

    def test_high_verification_no_egress(self):
        self.assertEqual(self.router.route(Task("q", kind="verification")).verdict, Verdict.REVIEW)
        self.local.assert_not_called()
        self.remote.assert_not_called()

    def test_unreachable_local_fallback_and_full_guard(self):
        self.local.side_effect = ConnectionRefusedError()
        d = self.router.route(self.ok)
        self.assertEqual((d.text, d.reason), ("remote-reply", "fallback"))
        self.assertEqual(self.guard.calls, [(OSS, "before"), (FRONTIER, "before"), (FRONTIER, "after")])
        row, = self.rows()
        self.assertEqual((row["model_tier"], row["est_cost_usd"]), (FRONTIER, .0288))
        self.assertFalse(row["cost_complete"])
        self.assertFalse(audit(self.path, 100, 1)["complete"])

    def test_outage_no_consent(self):
        self.local.side_effect = TimeoutError()
        d = self.router.route(Task("x"))
        self.assertIsNone(d.text)
        self.remote.assert_not_called()

    def test_fallback_blocked_by_guard(self):
        self.local.side_effect = Unavailable()
        self.guard.policy[FRONTIER, "before"] = Verdict.DENY
        self.assertEqual(self.router.route(self.ok).verdict, Verdict.DENY)
        self.remote.assert_not_called()

    def test_denied_output_not_retried(self):
        self.guard.policy[OSS, "after"] = Verdict.DENY
        d = self.router.route(self.ok)
        self.assertIsNone(d.text)
        self.remote.assert_not_called()
        self.assertEqual(self.rows()[0]["tokens"], 10)

    def test_frontier_after_check_can_withhold(self):
        self.local.side_effect = Unavailable()
        self.guard.policy[FRONTIER, "after"] = Verdict.REVIEW
        self.assertIsNone(self.router.route(self.ok).text)

    def test_both_unavailable_bounded(self):
        self.local.side_effect = TimeoutError()
        self.remote.side_effect = Unavailable()
        self.assertEqual(self.router.route(self.ok).verdict, Verdict.REVIEW)
        self.assertEqual((self.local.call_count, self.remote.call_count), (1, 1))

    def test_no_frontier_downgrade(self):
        self.remote.side_effect = TimeoutError()
        self.router.route(Task("q", "multi_doc", allow_frontier=True))
        self.local.assert_not_called()

    def test_missing_frontier_requests_review(self):
        router = Router(self.guard, self.local, None, Jsonl(self.path))
        self.assertEqual(router.route(Task("q", "dispute", allow_frontier=True)).reason, "adapter_missing")

    def test_no_retry_on_vendor_policy_error(self):
        self.local.side_effect = ValueError("private-provider-detail")
        self.assertIsNone(self.router.route(self.ok).text)
        self.remote.assert_not_called()
        self.assertNotIn("private-provider-detail", self.path.read_text())

    def test_no_output_on_audit_failure(self):
        self.router.sink.append = Mock(side_effect=OSError())
        with self.assertRaises(AuditUnavailable):
            self.router.route(self.ok)

    def test_guard_fails_closed(self):
        self.guard.check = Mock(side_effect=RuntimeError())
        self.assertIs(self.router.route(self.ok).verdict, Verdict.DENY)
        self.guard.check = Mock(return_value="allow")
        self.assertIs(self.router.route(self.ok).verdict, Verdict.DENY)
        self.assertEqual(self.local.call_count, 0)

    def test_usage_is_strict(self):
        for bad in [Usage("x", -1, 0), Usage("x", True, 1), Usage("", 0, 0), {}, Usage("x", 3.4, 5)]:
            self.local.return_value = bad
            self.assertIsNone(self.router.route(self.ok).text)
        self.remote.assert_not_called()

    def test_no_inputs_or_outputs_in_log(self):
        self.router.route(self.ok)
        raw = self.path.read_text()
        for text in ["private-prompt", "local-reply", "remote-reply"]:
            self.assertNotIn(text, raw)
        r, = self.rows()
        self.assertEqual((r["token_in"], r["token_out"], r["tokens"], r["est_cost_usd"]), (8, 2, 10, .0008))
        self.assertTrue(r["latency_ms"] >= 0 and r["guard_verdict"] == "allow")
        if os.name == "posix":
            self.assertFalse(self.path.stat().st_mode & 0o077)

    def test_append_preserves_bytes(self):
        self.router.route(self.ok)
        prefix = self.path.read_bytes()
        self.router.route(self.ok)
        self.assertTrue(self.path.read_bytes().startswith(prefix))
        self.assertEqual(len(self.rows()), 2)

    def test_parallel_rows(self):
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            list(pool.map(self.router.route, [self.ok]*60))
        self.assertEqual(len({r["request_id"] for r in self.rows()}), 60)

    def test_token_tariffs(self):
        self.router.tariffs[OSS] = Tariff(D(0), D(3), D(9))
        self.router.route(self.ok)
        self.assertEqual(self.rows()[0]["est_cost_usd"], (8*3+2*9)/1e6)
        for v in [D("NaN"), D("-1")]:
            with self.assertRaises(ValueError):
                Tariff(v)

    def test_realized_distribution_with_synthetic_workload(self):
        for i in range(100):
            self.router.route(Task("x", high_verification=i >= 80, allow_frontier=True))
        r = audit(self.path, "100", "10")
        self.assertEqual((r["passed"],r["oss_share_pct"],r["est_cost_usd"]), (True, 80, .624))
        self.router.route(Task("x", high_verification=True, allow_frontier=True))
        self.assertFalse(audit(self.path, "100", "10")["passed"])

    def test_bad_cohort(self):
        self.router.route(self.ok)
        body = self.path.read_bytes()
        for damaged in [body + body, body[:-1], body.replace(b'"tokens":10', b'"tokens":11')]:
            self.path.write_bytes(damaged)
            with self.assertRaises(ValueError):
                audit(self.path, 100, 0)

    def test_all_blocked_not_a_pass(self):
        self.router.route(Task(""))
        self.assertFalse(audit(self.path, 100, 0)["passed"])

    def test_unknown_cost_blocks_even_with_good_mix(self):
        for _ in range(9):
            self.router.route(self.ok)
        self.local.side_effect = TimeoutError()
        self.router.route(self.ok)
        self.assertFalse(audit(self.path, 100, 0)["passed"])

    def test_margin_boundaries(self):
        self.assertTrue(assess(100, 10, 3, 80, 100, True)["passed"])
        self.assertFalse(assess(100, 10, "3.000001", 80, 100, True)["passed"])
        self.assertFalse(assess(100, 0, 0, 79, 100, True)["passed"])
        with self.assertRaises(ValueError):
            assess(0, 0, 0, 0, 0, True)

    def test_all_v2_scenarios(self):
        for plan in ("voice", "support", "docs", "bundle"):
            self.assertTrue(scenario(plan,"monthly")["passed"])
            self.assertEqual(scenario(plan,"annual")["passed"], plan in ("docs","bundle"))
        self.assertFalse(scenario("voice","monthly",cards=True)["passed"])
        self.assertEqual(scenario("voice","monthly")["est_cost_usd"],15.6)

    def test_no_remote_local_mislabel(self):
        with self.assertRaises(ValueError):
            ChatEndpoint("https://remote.example/v1", "model", OSS)
        with self.assertRaises(ValueError):
            ChatEndpoint("http://remote.example/v1","model", FRONTIER,key="demo")
        with self.assertRaises(ValueError):
            Router(self.guard, ChatEndpoint("https://example.org/chat","m", FRONTIER,key="x"), None, Jsonl(self.path))

    def test_explicit_gateways(self):
        env = dict(LUX_OSS_MODEL="qwen", LUX_OSS_ENGINE="vllm")
        self.assertIsNone(configured_router(self.guard,self.path,env).backends[FRONTIER])
        for service in ("gemini","gpt-6.3-astra","muse-lux"):
            e = dict(env, LUX_FRONTIER=service,LUX_FRONTIER_TOKEN="test-only",
                     LUX_FRONTIER_MODEL="example",LUX_FRONTIER_URL="https://example.org/v1/chat/completions")
            router = configured_router(self.guard,self.path,e)
            self.assertNotIn("test-only",repr(router.backends[FRONTIER]))
            self.assertEqual(router.backends[OSS].protocol,"openai")

    def test_chat_completion_decoding(self):
        ep = ChatEndpoint("http://127.0.0.1:9000/v1/chat/completions", "llama", OSS)
        data = {"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"test"}}],
                "usage":{"prompt_tokens":11,"completion_tokens":2}}
        self.assertEqual(ep.decode(data),Usage("test",11,2))
        data["choices"][0]["message"]["tool_calls"] = ["x"]
        with self.assertRaises(ValueError):
            ep.decode(data)

    def test_transport_http_classification(self):
        ep = ChatEndpoint("http://127.0.0.1:9000/v1/chat/completions", "llama", OSS)
        for code, error in [(403,ValueError),(302,ValueError),(429,Unavailable),(503,Unavailable)]:
            with patch("urllib.request.build_opener") as op:
                op.return_value.open.side_effect = urllib.error.HTTPError(ep.url,code,"failed",{},None)
                with self.assertRaises(error):
                    ep(self.ok)

    def test_ollama_loopback_transport(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*_):
                pass
            def do_POST(self):
                self.server.payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"done":true,"message":{"role":"assistant","content":"yes"},"prompt_eval_count":2,"eval_count":1}')
        with HTTPServer(("127.0.0.1",0),Handler) as httpd:
            httpd.timeout=3
            thread=threading.Thread(target=httpd.handle_request,daemon=True)
            thread.start()
            local=ChatEndpoint(f"http://127.0.0.1:{httpd.server_port}/api/chat","llama",OSS,"ollama")
            self.assertEqual(local(self.ok),Usage("yes",2,1))
            thread.join(4)
            self.assertEqual(httpd.payload["messages"][0]["content"],self.ok.text)
            self.assertFalse(httpd.payload["stream"])


if __name__ == "__main__":
    unittest.main()
