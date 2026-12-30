"""MGL-1 Turn 10. Stdlib-only inference routing. No tools or business actions.

The host authenticates the task, authorizes retrieval, supplies a trusted Guard
and owns execution approval. Only trusted deployment code constructs adapters.
"""
from __future__ import annotations

import json
import os
import socket
import stat
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Callable, Protocol

try:
    import fcntl
except ImportError:  # Windows deployments must run one writer process.
    fcntl = None

OSS, FRONTIER = "oss", "frontier"
ROUTINE = frozenset({"availability", "faq", "doc_lookup", "triage"})
COMPLEX = frozenset({"verification", "dispute", "multi_doc", "synthesis"})
PRICE = {OSS: Decimal("0.0008"), FRONTIER: Decimal("0.028")}  # demo USD/task
LOCK = threading.Lock()


class Verdict(Enum):
    ALLOW = "allow"
    REVIEW = "review"
    DENY = "deny"


class Unavailable(Exception):
    """Transport unavailable before a usable completion. No raw body attached."""


class AuditUnavailable(Exception):
    """Callers must stop and reconcile. A provider call may have occurred."""


@dataclass(frozen=True, slots=True)
class Task:
    text: str = field(repr=False)
    kind: str = "faq"
    complexity: int = 0
    high_verification: bool = False
    allow_frontier: bool = False  # trusted egress approval, never customer input

    def valid(self) -> bool:
        return (type(self.text) is str and 0 < len(self.text) <= 16000
                and bool(self.text.strip()) and type(self.kind) is str
                and self.kind in ROUTINE | COMPLEX
                and type(self.complexity) is int and 0 <= self.complexity <= 100
                and type(self.high_verification) is bool and type(self.allow_frontier) is bool)

    def tier(self) -> str:
        if self.high_verification or self.kind in COMPLEX or self.complexity >= 60 or len(self.text) > 3000:
            return FRONTIER
        return OSS


@dataclass(frozen=True, slots=True)
class Usage:
    text: str = field(repr=False)
    token_in: int
    token_out: int

    def valid(self) -> bool:
        return (type(self.text) is str and 0 < len(self.text) <= 32000 and bool(self.text.strip())
                and all(type(n) is int and 0 <= n <= 10_000_000
                        for n in (self.token_in, self.token_out)))


@dataclass(frozen=True, slots=True)
class Decision:
    request_id: str
    verdict: Verdict
    tier: str
    text: str | None = field(repr=False)
    reason: str


class Guard(Protocol):
    def check(self, task: Task, tier: str, phase: str, answer: str | None) -> Verdict:
        """Authorize each destination before sending and the candidate before release."""
        ...


@dataclass(frozen=True)
class Tariff:
    """Flat per dispatch plus optional token charges. All amounts are USD."""
    fixed: Decimal
    per_million_in: Decimal = Decimal(0)
    per_million_out: Decimal = Decimal(0)

    def __post_init__(self):
        for v in (self.fixed, self.per_million_in, self.per_million_out):
            if type(v) is not Decimal or not v.is_finite() or not 0 <= v <= 1_000_000 or v.as_tuple().exponent < -9:
                raise ValueError("invalid tariff")

    def cost(self, incoming: int, outgoing: int) -> Decimal:
        return self.fixed + (incoming * self.per_million_in + outgoing * self.per_million_out) / 1_000_000


class Jsonl:
    """Append only in this interface. The parent directory must be operator-owned."""
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def append(self, record: dict) -> None:
        body = (json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n").encode()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with LOCK:
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(self.path, flags, 0o600)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or (os.name == 'posix' and st.st_mode & 0o077):
                    raise PermissionError("use a private regular file")
                if fcntl:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                if os.write(fd, body) != len(body):
                    raise OSError("incomplete append")
                os.fsync(fd)
            finally:
                os.close(fd)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


@dataclass(frozen=True)
class ChatEndpoint:
    """Full trusted URL. Native Ollama or OpenAI-compatible chat completions."""
    url: str = field(repr=False)
    model: str
    tier: str
    protocol: str = "openai"
    key: str | None = field(default=None, repr=False)
    timeout: float = 10

    def __post_init__(self):
        p = urllib.parse.urlsplit(self.url)
        if not p.hostname or p.username is not None or p.query or p.fragment or any(
                c.isspace() or ord(c) < 32 for c in self.url):
            raise ValueError("invalid endpoint")
        if self.protocol not in ("ollama", "openai") or self.tier not in (OSS, FRONTIER):
            raise ValueError("unknown protocol or tier")
        if self.tier == OSS:
            if p.hostname not in ("127.0.0.1", "::1") or p.scheme not in ("http", "https"):
                raise ValueError("OSS must use a trusted loopback server")
        elif p.scheme != "https" or not self.key or self.protocol != "openai":
            raise ValueError("frontier requires authenticated HTTPS chat completions")
        if not self.model.strip() or not 0 < self.timeout <= 60:
            raise ValueError("invalid deployment settings")

    def __call__(self, task: Task) -> Usage:
        ollama = self.protocol == "ollama"
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "user", "content": task.text}]}
        body.update({"options": {"num_predict": 512}} if ollama else {"max_tokens": 512})
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        req = urllib.request.Request(self.url, json.dumps(body).encode(), headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        try:
            with opener.open(req, timeout=self.timeout) as response:
                data = response.read(1_048_577)
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
            if code in (408, 429, 500, 502, 503, 504):
                raise Unavailable() from None
            raise ValueError("non-retryable status") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (ConnectionError, TimeoutError, socket.gaierror)):
                raise Unavailable() from None
            raise ValueError("transport configuration") from None
        if len(data) > 1_048_576:
            raise ValueError("oversize response")
        return self.decode(json.loads(data))

    def decode(self, obj: dict) -> Usage:
        if self.protocol == "ollama":
            if obj.get("done") is not True or obj.get("done_reason", "stop") != "stop":
                raise ValueError("incomplete")
            msg = obj["message"]
            incoming, outgoing = obj["prompt_eval_count"], obj["eval_count"]
        else:
            choice, = obj["choices"]
            if choice["finish_reason"] != "stop":
                raise ValueError("not a final answer")
            msg = choice["message"]
            incoming, outgoing = obj["usage"]["prompt_tokens"], obj["usage"]["completion_tokens"]
        if msg.get("role") != "assistant" or any(msg.get(k) for k in ("tool_calls", "function_call", "refusal")):
            raise ValueError("text replies only")
        return Usage(msg["content"], incoming, outgoing)


class Router:
    """At most one local call and one approved escalation. No automatic downgrade."""

    def __init__(self, guard: Guard, oss: Callable[[Task], Usage],
                 frontier: Callable[[Task], Usage] | None, sink: Jsonl,
                 tariffs: dict[str, Tariff] | None = None):
        if not callable(getattr(guard, "check", None)) or not callable(oss):
            raise ValueError("guard and local adapter required")
        self.guard, self.sink = guard, sink
        self.backends = {OSS: oss, FRONTIER: frontier}
        for tier, adapter in self.backends.items():
            if adapter is not None and (not callable(adapter) or getattr(adapter, "tier", tier) != tier):
                raise ValueError("invalid adapter binding")
        self.tariffs = ({k: Tariff(v) for k, v in PRICE.items()} if tariffs is None else dict(tariffs))
        if set(self.tariffs) != set(self.backends) or not all(type(v) is Tariff for v in self.tariffs.values()):
            raise ValueError("provide both tariffs")

    def _check(self, task, tier, phase, answer=None):
        try:
            verdict = self.guard.check(task, tier, phase, answer)
            return verdict if type(verdict) is Verdict else Verdict.DENY
        except Exception:
            return Verdict.DENY

    def route(self, task: Task) -> Decision:
        start, rid = time.monotonic_ns(), uuid.uuid4().hex
        attempts = []
        valid = type(task) is Task and task.valid()
        planned = task.tier() if valid else "none"
        verdict, reason, released = Verdict.DENY, "invalid_task", None
        for tier in ([OSS, FRONTIER] if planned == OSS else [FRONTIER] if valid else []):
            verdict = self._check(task, tier, "before")
            if verdict is not Verdict.ALLOW:
                reason = "guard_before"
                break
            if tier == FRONTIER and not task.allow_frontier:
                verdict, reason = Verdict.REVIEW, "egress_not_authorized"
                break
            backend = self.backends[tier]
            if backend is None:
                verdict, reason = Verdict.REVIEW, "adapter_missing"
                break
            attempt = dict(model_tier=tier, token_in=0, token_out=0, status="unknown")
            attempts.append(attempt)
            try:
                answer = backend(task)
                if type(answer) is not Usage or not answer.valid():
                    raise ValueError("unusable completion")
            except (Unavailable, TimeoutError, ConnectionError):
                attempt["status"] = "unavailable"
                verdict, reason = Verdict.REVIEW, "unavailable"
                if tier == OSS:
                    continue
                break
            except Exception:
                verdict, reason = Verdict.REVIEW, "invalid_response"
                break
            attempt.update(token_in=answer.token_in, token_out=answer.token_out, status="completed")
            verdict = self._check(task, tier, "after", answer.text)
            if verdict is Verdict.ALLOW:
                reason = "fallback" if len(attempts) > 1 else "answered"
                released = answer.text
            else:
                reason = "guard_after"
            break

        actual = attempts[-1]["model_tier"] if attempts else "none"
        incoming = sum(a["token_in"] for a in attempts)
        outgoing = sum(a["token_out"] for a in attempts)
        cost = Decimal(0)
        for a in attempts:
            part = self.tariffs[a["model_tier"]].cost(a["token_in"], a["token_out"])
            cost += part
            a["est_cost_usd"] = float(part)
        event = dict(schema=1, request_id=rid, timestamp=int(time.time()), model_tier=actual,
                     planned_tier=planned, token_in=incoming, token_out=outgoing,
                     tokens=incoming + outgoing, est_cost_usd=float(cost), attempts=attempts,
                     cost_complete=all(a["status"] == "completed" for a in attempts),
                     latency_ms=(time.monotonic_ns() - start) // 1_000_000,
                     guard_verdict=verdict.value, reason=reason)
        try:
            self.sink.append(event)
        except Exception:
            raise AuditUnavailable("telemetry write failed, output withheld") from None
        return Decision(rid, verdict, actual, released, reason)


def configured_router(guard: Guard, telemetry_path: str | Path, env=None, tariffs=None):
    """Resolve only operator-chosen models. No customer-controlled URL or token.

    Ollama and vLLM are servers. Llama and Qwen are model families. Astra and
    Muse Lux identify operator-managed gateways, not assumed public model IDs.
    """
    env = os.environ if env is None else env
    engine = env.get("LUX_OSS_ENGINE", "ollama")
    if engine not in ("ollama", "vllm"):
        raise ValueError("unsupported local engine")
    default = ("http://127.0.0.1:11434/api/chat" if engine == "ollama"
               else "http://127.0.0.1:8000/v1/chat/completions")
    local = ChatEndpoint(env.get("LUX_OSS_URL", default), env["LUX_OSS_MODEL"], OSS,
                         "ollama" if engine == "ollama" else "openai",
                         env.get("LUX_OSS_TOKEN"))
    name = env.get("LUX_FRONTIER", "off")
    if name == "off":
        return Router(guard, local, None, Jsonl(telemetry_path), tariffs)
    if name not in ("gemini", "gpt-6.3-astra", "muse-lux"):
        raise ValueError("unknown frontier service")
    url = env.get("LUX_FRONTIER_URL")
    if not url and name == "gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    if not url:
        raise ValueError("supply the approved HTTPS gateway")
    remote = ChatEndpoint(url, env["LUX_FRONTIER_MODEL"], FRONTIER, key=env["LUX_FRONTIER_TOKEN"])
    return Router(guard, local, remote, Jsonl(telemetry_path), tariffs)
