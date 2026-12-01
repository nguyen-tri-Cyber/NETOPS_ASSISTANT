"""Group 5 Integration & End-to-End Connectivity Checker.

Supports two execution modes:
  - `starter-mock` : Boots all 4 services locally on free loopback ports to verify
                     service-to-service wiring, API contract 0.1, SSE streaming,
                     input validation, and upstream failure reporting.
                     Clearly labeled as MOCK/STARTER (does NOT substitute real T10).
  - `live`         : Connects to already-running services from Groups 1-4 during
                     real integration (02/12-03/12) and reports whether responses
                     are REAL or SIMULATED based on `meta.simulated` and tool events.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class CheckResult:
    check_id: str
    title: str
    mode_label: str
    expected: str
    actual: str
    passed: bool


def _is_port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex((host, port)) != 0


def _pick_port(preferred: int) -> int:
    if _is_port_free(preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def parse_sse_events(response: httpx.Response) -> list[tuple[str, dict[str, object]]]:
    """Parse an SSE HTTP streaming response into (event_name, json_data) tuples."""
    events: list[tuple[str, dict[str, object]]] = []
    event_name: str | None = None
    data_lines: list[str] = []
    for line in response.iter_lines():
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
        elif not line:
            if event_name and data_lines:
                events.append((event_name, json.loads("\n".join(data_lines))))
            event_name = None
            data_lines = []
    return events


def _wait_health(client: httpx.Client, url: str, procs: list[subprocess.Popen[bytes]] | None = None) -> dict[str, object]:
    for _ in range(75):
        if procs and any(p.poll() is not None for p in procs):
            raise RuntimeError(f"Service process exited unexpectedly while waiting for {url}")
        try:
            resp = client.get(f"{url}/health")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError:
            time.sleep(0.2)
    raise RuntimeError(f"Service did not become healthy in time: {url}/health")


def _stop_procs(procs: list[subprocess.Popen[bytes]]) -> None:
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def run_starter_mock_checks() -> list[CheckResult]:
    """Boot the 4 starter services on loopback and verify cross-service integration."""
    llm_port = _pick_port(8001)
    tools_port = _pick_port(8002)
    agent_port = _pick_port(8000)
    frontend_port = _pick_port(3000)

    llm_url = f"http://127.0.0.1:{llm_port}"
    tools_url = f"http://127.0.0.1:{tools_port}"
    agent_url = f"http://127.0.0.1:{agent_port}"
    frontend_url = f"http://127.0.0.1:{frontend_port}"

    specs = [
        ("services.llm_gateway.main:app", llm_port, {}),
        ("services.mcp_tools.main:app", tools_port, {}),
        (
            "services.agent.main:app",
            agent_port,
            {
                "AGENT_MODE": "connected",
                "LLM_BASE_URL": llm_url,
                "TOOLS_BASE_URL": tools_url,
            },
        ),
        (
            "services.frontend.main:app",
            frontend_port,
            {
                "FRONTEND_MODE": "connected",
                "AGENT_BASE_URL": agent_url,
            },
        ),
    ]

    procs: list[subprocess.Popen[bytes]] = []
    results: list[CheckResult] = []
    mode_label = "STARTER-MOCK (connected)"

    try:
        for app_path, port, extra_env in specs:
            env = {**os.environ, **extra_env}
            procs.append(
                subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", app_path, "--host", "127.0.0.1", "--port", str(port)],
                    cwd=str(ROOT),
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )

        with httpx.Client(timeout=20.0, trust_env=False) as client:
            # INT-01: Health & contract version across all 4 services.
            health_map: dict[str, dict[str, object]] = {}
            for name, url in [
                ("llm_gateway", llm_url),
                ("mcp_tools", tools_url),
                ("agent", agent_url),
                ("frontend", frontend_url),
            ]:
                health_map[name] = _wait_health(client, url, procs)

            all_v01 = all(h.get("contract_version") == "0.1" and h.get("status") == "ok" for h in health_map.values())
            results.append(
                CheckResult(
                    check_id="INT-01",
                    title="Health & Contract v0.1 across 4 services",
                    mode_label=mode_label,
                    expected="All 4 /health return status=ok, contract_version=0.1",
                    actual=(
                        f"ports=({frontend_port},{agent_port},{llm_port},{tools_port}), "
                        "versions="
                        + ", ".join(f"{k}:{v.get('contract_version')}" for k, v in health_map.items())
                    ),
                    passed=all_v01,
                )
            )

            # INT-02: Frontend HTML loads.
            ui_resp = client.get(f"{frontend_url}/")
            ui_ok = ui_resp.status_code == 200 and "NetOps Assistant" in ui_resp.text
            results.append(
                CheckResult(
                    check_id="INT-02",
                    title="Frontend UI reachable",
                    mode_label=mode_label,
                    expected="GET / returns HTTP 200 containing 'NetOps Assistant'",
                    actual=f"HTTP {ui_resp.status_code}, len={len(ui_resp.text)}",
                    passed=ui_ok,
                )
            )

            # INT-03: Pairwise Agent/LLM Gateway plan schema.
            plan_resp = client.post(
                f"{llm_url}/v1/plan",
                json={"question": "LMS không truy cập được", "allowed_tools": ["ping_host", "dns_lookup", "check_port"]},
            )
            plan_json = plan_resp.json()
            calls = plan_json.get("calls", [])
            plan_ok = plan_resp.status_code == 200 and 1 <= len(calls) <= 3
            results.append(
                CheckResult(
                    check_id="INT-03",
                    title="Pairwise LLM Gateway /v1/plan",
                    mode_label=mode_label,
                    expected="HTTP 200 with 1..3 tool calls",
                    actual=f"HTTP {plan_resp.status_code}, calls={[c.get('name') for c in calls]}",
                    passed=plan_ok,
                )
            )

            # INT-04: Pairwise Tools scope rejection.
            bad_targets = [{"host": "outside.invalid"}, {"host": "lms.demo.local;whoami"}]
            rejected_all = True
            for args in bad_targets:
                r = client.post(
                    f"{tools_url}/mock/rpc",
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ping_host", "arguments": args}},
                )
                if not r.json().get("result", {}).get("isError"):
                    rejected_all = False
            results.append(
                CheckResult(
                    check_id="INT-04",
                    title="Out-of-scope & injection tool inputs rejected",
                    mode_label=mode_label,
                    expected="isError=true for outside.invalid and command-injection payload",
                    actual=f"all_rejected={rejected_all}",
                    passed=rejected_all,
                )
            )

            # INT-05: End-to-End SSE flow Frontend -> Agent -> LLM -> Tools -> Frontend.
            with client.stream("POST", f"{frontend_url}/api/v1/chat", json={"question": "LMS không truy cập được"}) as r:
                r.raise_for_status()
                events = parse_sse_events(r)
            event_types = [t for t, _ in events]
            tool_names = {str(d.get("name")) for t, d in events if t == "tool_result"}
            deltas = "".join(str(d.get("text", "")) for t, d in events if t == "delta")
            e2e_ok = (
                events[0][0] == "meta"
                and tool_names == {"ping_host", "dns_lookup", "check_port"}
                and len(deltas.strip()) > 0
                and events[-1] == ("done", {"status": "ok"})
            )
            results.append(
                CheckResult(
                    check_id="INT-05",
                    title="E2E SSE Flow (Frontend -> Agent -> LLM -> Tools)",
                    mode_label=mode_label,
                    expected="meta -> tool_start/tool_result(ping,dns,port) -> delta -> done(ok)",
                    actual=f"events={len(events)}, tools={sorted(tool_names)}, simulated={events[0][1].get('simulated')}, last={events[-1]}",
                    passed=e2e_ok,
                )
            )

            # INT-06: Invalid empty chat payload rejected.
            bad_chat = client.post(f"{agent_url}/api/v1/chat", json={"question": ""})
            results.append(
                CheckResult(
                    check_id="INT-06",
                    title="Empty chat question rejected (422)",
                    mode_label=mode_label,
                    expected="HTTP 422 Unprocessable Entity",
                    actual=f"HTTP {bad_chat.status_code}",
                    passed=bad_chat.status_code == 422,
                )
            )

            # INT-07: Upstream LLM failure handled gracefully (no fabricated success).
            procs[0].terminate()
            procs[0].wait(timeout=5)
            with client.stream("POST", f"{frontend_url}/api/v1/chat", json={"question": "kiểm tra DNS"}) as r:
                err_events = parse_sse_events(r)
            has_error = any(t == "error" for t, _ in err_events)
            done_err = err_events[-1] == ("done", {"status": "error"}) if err_events else False
            results.append(
                CheckResult(
                    check_id="INT-07",
                    title="Upstream LLM outage reported via SSE error",
                    mode_label=mode_label,
                    expected="SSE emits error event and done(status=error); no fabricated result",
                    actual=f"has_error={has_error}, last={err_events[-1] if err_events else None}",
                    passed=has_error and done_err,
                )
            )
    finally:
        _stop_procs(procs)

    return results


def run_live_checks(
    frontend_url: str,
    agent_url: str,
    llm_url: str,
    tools_url: str,
    question: str,
) -> list[CheckResult]:
    """Verify already-running services from Groups 1-4 during live integration."""
    results: list[CheckResult] = []
    with httpx.Client(timeout=180.0, trust_env=False) as client:
        # Check health endpoints of all 4 services.
        for cid, label, url in [
            ("LIVE-01", "Frontend /health", frontend_url),
            ("LIVE-02", "Agent /health", agent_url),
            ("LIVE-03", "LLM Gateway /health", llm_url),
            ("LIVE-04", "MCP Tools /health", tools_url),
        ]:
            try:
                resp = client.get(f"{url.rstrip('/')}/health")
                data = resp.json()
                ok = resp.status_code == 200 and data.get("status") == "ok"
                actual = f"HTTP {resp.status_code}, payload={data}"
            except Exception as exc:
                ok = False
                actual = f"Connection failed: {exc}"
            results.append(
                CheckResult(
                    check_id=cid,
                    title=label,
                    mode_label="LIVE",
                    expected="HTTP 200 with status=ok",
                    actual=actual,
                    passed=ok,
                )
            )

        # End-to-end chat flow check.
        try:
            with client.stream("POST", f"{frontend_url.rstrip('/')}/api/v1/chat", json={"question": question}) as resp:
                resp.raise_for_status()
                events = parse_sse_events(resp)
            meta = next((d for t, d in events if t == "meta"), {})
            tool_results = [d for t, d in events if t == "tool_result"]
            deltas = "".join(str(d.get("text", "")) for t, d in events if t == "delta")
            is_sim = bool(meta.get("simulated", True)) or any(bool(tr.get("simulated", False)) for tr in tool_results)
            mode_tag = "LIVE (SIMULATED)" if is_sim else "LIVE (REAL)"
            usage = [d for t, d in events if t == "usage"]
            ok = (not is_sim and len(tool_results) >= 1
                  and any(tr.get("ok") is True for tr in tool_results)
                  and bool(usage) and all(d.get("simulated") is False for d in usage)
                  and len(deltas.strip()) > 0 and events[-1] == ("done", {"status": "ok"}))
            results.append(
                CheckResult(
                    check_id="T10",
                    title="End-to-End Integration Chat Flow",
                    mode_label=mode_tag,
                    expected="meta -> >=1 tool_result -> non-empty delta -> done(ok)",
                    actual=(
                        f"simulated={is_sim}, tools={[tr.get('name') for tr in tool_results]}, "
                        f"delta_chars={len(deltas)}, last={events[-1] if events else None}"
                    ),
                    passed=ok,
                )
            )
        except Exception as exc:
            results.append(
                CheckResult(
                    check_id="T10",
                    title="End-to-End Integration Chat Flow",
                    mode_label="LIVE",
                    expected="meta -> >=1 tool_result -> non-empty delta -> done(ok)",
                    actual=f"Failed: {exc}",
                    passed=False,
                )
            )

    return results


def print_report(results: list[CheckResult], markdown: bool = False) -> bool:
    all_passed = all(r.passed for r in results)
    if markdown:
        print("| ID | Mục kiểm tra / Môi trường | Expected | Actual | Kết quả |")
        print("|---|---|---|---|---|")
        for r in results:
            status = "Pass" if r.passed else "Fail"
            print(f"| {r.check_id} | {r.title} ({r.mode_label}) | {r.expected} | {r.actual} | {status} |")
        return all_passed

    print("\n=== GROUP 5 INTEGRATION CHECK REPORT ===")
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print(f"[{status}] {r.check_id} ({r.mode_label}) | {r.title}")
        print(f"       Expected: {r.expected}")
        print(f"       Actual  : {r.actual}")
    print("\nSUMMARY:", "ALL CHECKS PASSED" if all_passed else "SOME CHECKS FAILED")
    return all_passed


def main() -> int:
    parser = argparse.ArgumentParser(description="Group 5 Cross-Service Integration Verification Runner.")
    parser.add_argument(
        "--mode",
        choices=["starter-mock", "live"],
        default="starter-mock",
        help="`starter-mock` boots local starter services; `live` tests already-running services.",
    )
    parser.add_argument("--frontend-url", default="http://127.0.0.1:3000")
    parser.add_argument("--agent-url", default="http://127.0.0.1:8000")
    parser.add_argument("--llm-url", default="http://127.0.0.1:8001")
    parser.add_argument("--tools-url", default="http://127.0.0.1:8002")
    parser.add_argument("--question", default="LMS không truy cập được")
    parser.add_argument("--markdown", action="store_true", help="Output report as Markdown table.")
    args = parser.parse_args()

    if args.mode == "starter-mock":
        results = run_starter_mock_checks()
    else:
        results = run_live_checks(
            frontend_url=args.frontend_url,
            agent_url=args.agent_url,
            llm_url=args.llm_url,
            tools_url=args.tools_url,
            question=args.question,
        )

    ok = print_report(results, markdown=args.markdown)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
