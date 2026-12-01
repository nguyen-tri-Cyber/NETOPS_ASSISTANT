"""Configuration supported by the reference starter, before real adapters exist."""
import os
from pathlib import Path

ROOT_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def read_mode(variable: str) -> str:
    mode = os.getenv(variable, "mock")
    if mode not in ("mock", "connected", "real"):
        raise ValueError(
            f"{variable}={mode!r} is unsupported. Use mock, connected or real."
        )
    return mode


def load_local_env(env_path: Path | None = None) -> dict[str, str]:
    """Parse a local gitignored .env file without mutating os.environ."""
    path = env_path or ROOT_ENV_PATH
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values
