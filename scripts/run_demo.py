"""Start all reference services on loopback. Ctrl+C stops all child processes."""
import argparse,os,socket,subprocess,sys,time
import httpx
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from shared.config import load_local_env
SERVICES=[("services.llm_gateway.main:app",8001,{}),("services.mcp_tools.main:app",8002,{}),("services.agent.main:app",8000,{"AGENT_MODE":"connected","LLM_BASE_URL":"http://127.0.0.1:8001","TOOLS_BASE_URL":"http://127.0.0.1:8002"}),("services.frontend.main:app",3000,{"FRONTEND_MODE":"connected","AGENT_BASE_URL":"http://127.0.0.1:8000"})]
def start(mode="connected"):
    if mode not in ("connected", "real"):
        raise ValueError("Demo mode must be connected or real")
    base_env = dict(os.environ)
    if mode == "real":
        for key, value in load_local_env().items():
            if key not in base_env or not base_env[key].strip():
                base_env[key] = value
    if mode == "real" and (not base_env.get("GEMINI_API_KEY", "").strip() or not base_env.get("GEMINI_MODEL", "").strip()):
        raise ValueError("Real demo requires GEMINI_API_KEY and GEMINI_MODEL in environment or .env")
    for _, port, _ in SERVICES:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    procs=[]
    try:
        for app,port,extra in SERVICES:
            env={**base_env,**extra, "LLM_MODE": "gemini" if mode == "real" else "mock",
                 "AGENT_MODE": mode, "FRONTEND_MODE": mode}
            if mode == "real":
                env["MCP_SERVER_URL"] = "http://127.0.0.1:8002/mcp"
                if port == 8002:
                    app = "services.mcp_tools.http_app:app"
            if port != 8001 or mode != "real":
                env.pop("GEMINI_API_KEY", None)
            procs.append(subprocess.Popen([sys.executable,"-m","uvicorn",app,"--host","127.0.0.1","--port",str(port)],cwd=ROOT,env=env))
        with httpx.Client(timeout=1, trust_env=False) as client:
            deadline = time.monotonic() + 30
            pending = {port for _, port, _ in SERVICES}
            while pending and time.monotonic() < deadline:
                if any(p.poll() is not None for p in procs):
                    raise RuntimeError("A service exited during startup")
                for port in list(pending):
                    try:
                        client.get(f"http://127.0.0.1:{port}/health").raise_for_status()
                        pending.remove(port)
                    except httpx.HTTPError:
                        pass
                time.sleep(0.1)
            if pending:
                raise RuntimeError(f"Services not ready: {pending}")
        return procs
    except BaseException:
        stop(procs);raise

def stop(procs):
    for p in procs:
        if p.poll() is None:p.terminate()
    for p in procs:
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["connected", "real"], default="connected")
    args = parser.parse_args()
    procs=start(args.mode)
    try:
        print(f"Demo: http://127.0.0.1:3000 ({args.mode}; connected=MOCK)",flush=True)
        while all(p.poll() is None for p in procs):time.sleep(0.5)
        raise SystemExit("A service stopped. Check logs/port conflicts.")
    except KeyboardInterrupt:pass
    finally:stop(procs)
