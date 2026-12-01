"""Configuration supported by the reference starter, before real adapters exist."""
import os


def read_mode(variable: str) -> str:
    mode = os.getenv(variable, "mock")
    if mode not in ("mock", "connected", "real"):
        raise ValueError(
            f"{variable}={mode!r} is unsupported. Use mock, connected or real."
        )
    return mode
