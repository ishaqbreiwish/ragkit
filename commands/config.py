# cli/commands/config.py
# ─────────────────────────────────────────────
# CLI commands for managing configuration.
# Wraps config storage and validation logic.
# ─────────────────────────────────────────────

import json
import os
from pathlib import Path
from typing import Optional

import questionary
import typer
from dotenv import load_dotenv, set_key

# Sub-app for `config` group
config_app = typer.Typer(help="Configuration commands.")

CONFIG_PATH = Path("storage/config.json")
ENV_PATH = Path(".env")
PROVIDERS = ["openai", "anthropic", "groq", "gemini"]


# ─────────────────────────────────────────────
# Utilities
# ─────────────────────────────────────────────
def _ensure_files():
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text("{}", encoding="utf-8")
    if not ENV_PATH.exists():
        ENV_PATH.touch(exist_ok=True)


def _read_json(path: Path) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def mask_secret(secret: str, visible: int = 4) -> str:
    if not secret:
        return ""
    if len(secret) <= visible:
        return secret
    return secret[:visible] + "*" * (len(secret) - visible)


def select_provider(existing_provider: str) -> str:
    default = existing_provider if existing_provider in PROVIDERS else PROVIDERS[0]
    choice = questionary.select(
        "Select the AI model provider:", choices=PROVIDERS, default=default
    ).ask()
    if choice is None:
        raise typer.Exit(code=1)
    return choice


def ask_api_key(existing_raw: str) -> str:
    """
    Show masked current key; if user submits blank, keep existing.
    Input is hidden.
    """
    if existing_raw:
        typer.echo(f"Current API key: {mask_secret(existing_raw)}")
        entered = typer.prompt(
            "Enter your API key (leave blank to keep current)",
            default="",
            hide_input=True,
        )
        return existing_raw if entered == "" else entered
    else:
        return typer.prompt("Enter your API key", hide_input=True)


def ask_max_chunk_tokens(existing: int) -> int:
    return typer.prompt("Max tokens per chunk", default=existing, type=int)


def ask_top_k(existing: int) -> int:
    return typer.prompt("Top-K results to return", default=existing, type=int)


def _parse_scalar(s: str):
    """
    Best-effort parse: JSON first (true/false, numbers, objects), else raw str.
    """
    try:
        return json.loads(s)
    except Exception:
        return s


# ─────────────────────────────────────────────
# Core: interactive wizard
# ─────────────────────────────────────────────
def wizard(existing_provider: str, existing_api_key_raw: str, existing_max_tokens: int, existing_top_k: int) -> dict:
    os.system("cls" if os.name == "nt" else "clear")
    typer.echo("Welcome to the configuration setup wizard!")
    typer.echo("(Press Enter to keep the default value in [brackets])\n")

    while True:
        answers = {
            "provider": select_provider(existing_provider),
            "api_key": ask_api_key(existing_api_key_raw),
            "max_chunk_tokens": ask_max_chunk_tokens(existing_max_tokens),
            "top_k": ask_top_k(existing_top_k),
        }

        typer.echo("\nSummary:")
        typer.echo(f"provider         : {answers['provider']}")
        typer.echo(f"api_key          : {mask_secret(answers['api_key'])}")
        typer.echo(f"max_chunk_tokens : {answers['max_chunk_tokens']}")
        typer.echo(f"top_k            : {answers['top_k']}")

        if typer.confirm("\nSave these settings?", default=True):
            typer.echo("Settings saved.\n")
            return answers

        os.system("cls" if os.name == "nt" else "clear")
        typer.echo("Settings not saved. Re-enter all values:\n")


# ─────────────────────────────────────────────
# One-off setter helper (for CLI args)
# ─────────────────────────────────────────────
def _set_field(key: str, value: str) -> None:
    _ensure_files()
    cfg = _read_json(CONFIG_PATH)

    # Normalize keys / synonyms
    k = key.strip().lower()
    if k in {"tokens", "max_chunk_tokens"}:
        k = "max_chunk_tokens"
        try:
            cfg[k] = int(value)
        except ValueError:
            typer.echo("Error: max_chunk_tokens must be an integer.")
            raise typer.Exit(code=1)
        _write_json(CONFIG_PATH, cfg)
        typer.echo(f"Set {k} = {cfg[k]} in {CONFIG_PATH}")
        return

    if k == "top_k":
        try:
            cfg[k] = int(value)
        except ValueError:
            typer.echo("Error: top_k must be an integer.")
            raise typer.Exit(code=1)
        _write_json(CONFIG_PATH, cfg)
        typer.echo(f"Set {k} = {cfg[k]} in {CONFIG_PATH}")
        return

    if k == "provider":
        val = value.strip().lower()
        if val not in PROVIDERS:
            typer.echo(f"Error: provider must be one of {PROVIDERS}.")
            raise typer.Exit(code=1)
        cfg["provider"] = val
        _write_json(CONFIG_PATH, cfg)
        typer.echo(f"Set provider = {val} in {CONFIG_PATH}")
        return

    if k == "api_key":
        load_dotenv(dotenv_path=ENV_PATH)
        set_key(str(ENV_PATH), "API_KEY", value)
        typer.echo(f"Updated API_KEY in {ENV_PATH}")
        return

    typer.echo("Error: Unknown key. Supported keys: provider, api_key, max_chunk_tokens|tokens, top_k.")
    raise typer.Exit(code=1)


# ─────────────────────────────────────────────
# Public command: config set
# - If called with <key> <value> → one-off set
# - If no args → interactive wizard
# ─────────────────────────────────────────────
@config_app.command("set")
def config_set(
    key: Optional[str] = typer.Argument(None),
    value: Optional[str] = typer.Argument(None),
):
    _ensure_files()

    # Fast-path: direct set
    if key is not None and value is not None:
        _set_field(key, value)
        return

    # Interactive wizard
    load_dotenv(dotenv_path=ENV_PATH)
    existing_cfg = _read_json(CONFIG_PATH)

    provider = existing_cfg.get("provider", PROVIDERS[0])
    max_chunk_tokens = int(existing_cfg.get("max_chunk_tokens", 512))
    top_k = int(existing_cfg.get("top_k", 5))
    api_key_raw = os.getenv("API_KEY", "")

    data = wizard(
        existing_provider=provider,
        existing_api_key_raw=api_key_raw,
        existing_max_tokens=max_chunk_tokens,
        existing_top_k=top_k,
    )

    # Persist config.json (excluding api_key)
    cfg_out = {
        "provider": data["provider"],
        "max_chunk_tokens": int(data["max_chunk_tokens"]),
        "top_k": int(data["top_k"]),
    }
    _write_json(CONFIG_PATH, cfg_out)

    # Persist .env
    set_key(str(ENV_PATH), "API_KEY", data["api_key"])

    # Final echo
    typer.echo(f"Wrote config to {CONFIG_PATH}")
    typer.echo(f"Updated API_KEY in {ENV_PATH}")
