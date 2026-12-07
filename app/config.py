"""Local runtime settings loaded from environment variables."""

import os
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Settings:
    agent_mode: Literal["simulation", "ollama"]
    ollama_host: str
    ollama_model: str
    ollama_timeout_seconds: float


def load_settings() -> Settings:
    """Read settings and reject values that could disable the safety limits."""
    mode = os.getenv("AGENT_MODE", "simulation").strip().lower()
    if mode not in {"simulation", "ollama"}:
        raise ValueError("AGENT_MODE must be 'simulation' or 'ollama'")

    host = os.getenv("OLLAMA_HOST", "http://localhost:11434").strip().rstrip("/")
    if not host:
        raise ValueError("OLLAMA_HOST cannot be empty")

    model = os.getenv("OLLAMA_MODEL", "qwen3:8b").strip()
    if not model:
        raise ValueError("OLLAMA_MODEL cannot be empty")

    raw_timeout = os.getenv("OLLAMA_TIMEOUT_SECONDS", "120")
    try:
        timeout = float(raw_timeout)
    except ValueError as error:
        raise ValueError("OLLAMA_TIMEOUT_SECONDS must be a number from 0 to 600") from error
    if not 0 < timeout <= 600:
        raise ValueError("OLLAMA_TIMEOUT_SECONDS must be a number from 0 to 600")

    return Settings(
        agent_mode=mode,  # type: ignore[arg-type]
        ollama_host=host,
        ollama_model=model,
        ollama_timeout_seconds=timeout,
    )
