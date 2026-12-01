"""Change faults from inside a lab container via docker compose exec only."""
import json
import os
import subprocess
import sys
from pathlib import Path

STATE = Path(os.getenv("LAB_STATE_FILE", "/labstate/mode.json"))
ALLOWED = {"web": {"ok", "503", "latency", "drop"}, "dns": {"ok", "nxdomain", "timeout"},
           "tls": {"ok", "expired"}, "loss": {"ok", "50"}}


def current():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"web": "ok", "dns": "ok"}


def set_fault(kind: str, value: str):
    if os.getenv("LAB_MODE") != "1":
        raise RuntimeError("Fault injection is allowed only in isolated Lab Mode")
    if kind not in ALLOWED or value not in ALLOWED[kind]:
        raise ValueError("Unsupported lab fault")
    if kind == "loss":
        if os.getenv("LAB_NETEM") != "1":
            raise RuntimeError("netem is allowed only in the designated lab host")
        args = (["tc", "qdisc", "del", "dev", "eth0", "root"] if value == "ok" else
                ["tc", "qdisc", "replace", "dev", "eth0", "root", "netem", "loss", "50%"])
        subprocess.run(args, check=True, timeout=5)
    state = current()
    state[kind] = value
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(state), encoding="utf-8")
    temp.replace(STATE)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m labs.v2_lab.control web|dns|tls|loss <allowed-mode>")
    set_fault(sys.argv[1], sys.argv[2])
