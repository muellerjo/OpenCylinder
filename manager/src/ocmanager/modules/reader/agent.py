"""Encoder agent: the manager on a server, the Proxmark3 on the desk.

    encoder PC (Proxmark3)                         server (manager)
    python3 manager/agent.py --server URL  --->   GET  /api/v1/agent/next     (long poll, API token)
       runs the reader commands locally    <---   {"id": .., "cmds": [..]}
                                           --->   POST /api/v1/agent/result/{id}

The PC only connects OUT to the server (no open port, works behind NAT / a
proxy). An agent belongs to the operator whose API token it uses, so the card
station of that operator uses "their" reader. The agent executes only reader
commands (`hf 14a info`, `hf mfdes …`); anything else is refused on the PC.

The broker is in memory: one manager process (the normal setup). Jobs time out
when no agent answers.
"""

from __future__ import annotations

import itertools
import threading
import time
from collections import deque
from dataclasses import dataclass, field

ONLINE_SECONDS = 40          # an agent that polled within this time counts as connected
POLL_SECONDS = 25            # long-poll duration
ALLOWED = ("hf 14a info", "hf mfdes ")


def allowed(cmd: str) -> bool:
    c = cmd.strip()
    return any(c == a.strip() or c.startswith(a) for a in ALLOWED) and ";" not in c and "\n" not in c


@dataclass
class _Job:
    id: int
    cmds: list[str]
    done: threading.Event = field(default_factory=threading.Event)
    outs: list[str] | None = None
    error: str | None = None


@dataclass
class _Agent:
    queue: deque = field(default_factory=deque)
    pending: dict = field(default_factory=dict)
    last_seen: float = 0.0
    name: str = ""
    cond: threading.Condition = field(default_factory=threading.Condition)


class AgentError(Exception):
    pass


class Broker:
    def __init__(self):
        self._agents: dict[int, _Agent] = {}
        self._lock = threading.Lock()
        self._ids = itertools.count(1)

    def _agent(self, op_id: int) -> _Agent:
        with self._lock:
            return self._agents.setdefault(op_id, _Agent())

    def online(self, op_id: int) -> str | None:
        a = self._agents.get(op_id)
        return (a.name or "encoder agent") if a and time.monotonic() - a.last_seen < ONLINE_SECONDS else None

    # server side (card station)
    def submit(self, op_id: int, cmds: list[str], timeout: float = 150) -> list[str]:
        a = self._agent(op_id)
        job = _Job(next(self._ids), list(cmds))
        with a.cond:
            a.queue.append(job)
            a.pending[job.id] = job
            a.cond.notify_all()
        if not job.done.wait(timeout):
            with a.cond:
                a.pending.pop(job.id, None)
                if job in a.queue:
                    a.queue.remove(job)
            raise AgentError("the encoder agent did not answer — is it still running on the encoder PC?")
        if job.error:
            raise AgentError(f"encoder agent: {job.error}")
        return job.outs

    # agent side (long poll)
    def next(self, op_id: int, name: str = "", wait: float = POLL_SECONDS) -> _Job | None:
        a = self._agent(op_id)
        a.last_seen, a.name = time.monotonic(), name or a.name
        deadline = time.monotonic() + wait
        with a.cond:
            while not a.queue:
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                a.cond.wait(left)
                a.last_seen = time.monotonic()
            return a.queue.popleft()

    def result(self, op_id: int, job_id: int, outs: list[str] | None, error: str | None = None) -> bool:
        a = self._agent(op_id)
        a.last_seen = time.monotonic()
        with a.cond:
            job = a.pending.pop(job_id, None)
        if job is None:
            return False
        job.outs = list(outs or []) + [""] * (len(job.cmds) - len(outs or []))
        job.error = error
        job.done.set()
        return True


class RemoteReader:
    """The card station's reader, when the Proxmark3 sits at the operator's encoder PC."""

    def __init__(self, broker: Broker, op_id: int, name: str):
        self.broker, self.op_id, self.name = broker, op_id, name

    def batch(self, cmds: list[str]) -> list[str]:
        from fastapi import HTTPException
        try:
            return self.broker.submit(self.op_id, cmds)
        except AgentError as e:
            raise HTTPException(503, str(e)) from None


# ------------------------------------------------------------------ the agent program (encoder PC)

def run_agent(server: str, token: str, pm3: str, port: str | None = None, name: str = "", once: bool = False):
    """Poll the server for reader jobs, run them on the local Proxmark3, send the output back."""
    import json
    import socket
    import urllib.error
    import urllib.request

    from ...protocol.encoder import run_pm3_batch

    base = server.rstrip("/") + "/api/v1/agent"
    name = name or socket.gethostname()
    hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "ocm-agent"}

    def call(method, path, body=None, timeout=POLL_SECONDS + 15):
        req = urllib.request.Request(base + path, method=method, headers=hdr,
                                     data=json.dumps(body).encode() if body is not None else None)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"null")

    print(f"encoder agent '{name}' → {server} (Proxmark3: {pm3}). Ctrl+C stops it.", flush=True)
    backoff = 1
    while True:
        try:
            job = call("GET", "/next?name=" + urllib.request.quote(name))
            backoff = 1
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise SystemExit("the server refused the API token (create one under Account & API tokens)")
            print(f"server answered {e.code} — retrying", flush=True)
            time.sleep(min(backoff, 30)); backoff *= 2
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"cannot reach the server ({e}) — retrying", flush=True)
            time.sleep(min(backoff, 30)); backoff *= 2
            continue
        if job:
            bad = [c for c in job["cmds"] if not allowed(c)]
            if bad:
                call("POST", f"/result/{job['id']}", {"error": f"refused non-reader command {bad[0]!r}"})
                continue
            t0 = time.monotonic()
            try:
                outs, err = run_pm3_batch(pm3, port, job["cmds"]), None
            except Exception as e:  # noqa: BLE001 — reported to the server
                outs, err = None, f"reader error: {e}"
            call("POST", f"/result/{job['id']}", {"outs": outs, "error": err})
            print(f"  {len(job['cmds'])} reader command(s) in {time.monotonic() - t0:.1f} s"
                  + (f" — {err}" if err else ""), flush=True)
        if once:
            return
