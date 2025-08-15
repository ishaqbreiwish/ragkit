# cli/commands/config.py
# ─────────────────────────────────────────────
# CLI commands for managing configuration.
# Wraps config storage and validation logic.

# commands/config.py
import json, os
from pathlib import Path
from typing import Optional, Dict, Any
import typer
import questionary
from dotenv import load_dotenv, set_key

# Sub-app for `config` group
config_app = typer.Typer(help="Configuration commands.")

# 'config set' command which prompts a general wizard
@config_app.command("set")
def config_set(key: Optional[str] = None, value: Optional[Any] = None):
    # set specific value if fields were passed in
    if key:
        if not value:
            print("Error: Missing value. Usage: ragkit config set <key> <value>")
            return
        config_set(key, value)
        return

    # check if the json file exists already
    folder = Path("storage")
    config_file = folder / "config.json"

    if not config_file.is_file():
        config_file.parent.mkdir(parents=True, exist_ok=True)
        config_file.touch(exist_ok=True)

    # set the current paramaters to be whatever is already in the json
    with open(config_file, "r") as f:
        try:
            current_params = json.load(f)
        except json.JSONDecodeError:
            current_params = {}  # fallback if empty/bad file

    # make the default values equal to what is already in the json, if anything
    provider = current_params.get("provider", "")
    max_chunk_tokens = current_params.get("max_chunk_tokens", 512)
    top_k = current_params.get("top_k", 5)

    # check if .env exists already and set api key value
    api_key = ""
    env = Path(".env")
    load_dotenv(dotenv_path=env)

    if not env.is_file(): #create .env if it doesn't exist
        env.touch(exist_ok=True)

    api_key = mask_secret(os.getenv("API_KEY")) # NOTE: this will return none if its empty

    # set data based on the output of an interactive wizard
    data = wizard(key, provider, api_key, max_chunk_tokens, top_k)

    # write data to json
    json_data = {k: v for k, v in data.items() if k != "api_key"}     # filter out api_key

    with open(config_file, "w") as f:
        json.dump(json_data, f, indent=4)

    # write api key to env
    set_key(env, "API_KEY", data["api_key"])

def wizard(key, existing_provider, existing_key, existing_max_tokens, existing_top_k):
    os.system('cls' if os.name == 'nt' else 'clear')
    typer.echo("Welcome to the configuration setup wizard!\n(Press Enter to keep the default value in [brackets])\n")

    while True:
        answers = {
            "provider": select_provider(existing_provider),
            "api_key": ask_api_key(existing_key),
            "max_chunk_tokens": ask_max_chunk_tokens(existing_max_tokens),
            "top_k": ask_top_k(existing_top_k),
        }

        typer.echo("\nSummary:")
        for key, value in answers.items():
            typer.echo(f"{key}: {value}")

        if typer.confirm("Save these settings?", default=True):
            typer.echo("Settings saved.")
            break
        else:
            os.system('cls' if os.name == 'nt' else 'clear')
            typer.echo("\nSettings not saved.")
            typer.echo("Please re-enter all values below:\n")
            continue

    return answers  # this returns as a Python dict

def mask_secret(secret: str, visible: int = 4) -> str:
    """
    Mask a secret, keeping the first `visible` characters and replacing the rest with '*'.
    If the secret is shorter than or equal to `visible`, returns it unchanged.
    """
    if not secret:
        return ""
    if len(secret) <= visible:
        return secret
    return secret[:visible] + "*" * (len(secret) - visible)

def select_provider(existing_provider: str) -> str:
    providers = ["openai", "anthropic", "groq", "gemini"]
    default = existing_provider if existing_provider in providers else providers[0]

    choice = questionary.select(
        "Select the AI model provider:",
        choices=providers,
        default=default
    ).ask()

    if choice is None:  # user pressed Ctrl+C / Esc
        raise typer.Exit(code=1)

    return choice


# function for manipulating specific fields
def config_set(key: str, value:str):
    key = key.lower().strip()

    if config_file.is_file():
        print("config file exists")
    else:
        config_file.parent.mkdir(parents=True, exist_ok=True)
        config_file.touch(exist_ok=True)

    # set the current paramaters to be whatever is already in the json
    with open(config_file, "r") as f:
        try:
            current_params = json.load(f)
        except json.JSONDecodeError:
            current_params = {}  # fallback if empty/bad file


    if key == "tokens" or key == "top_k":
        # check if the json file exists already
        folder = Path("storage")
        config_file = folder / "config.json"

        if not config_file.is_file():
            print("Error: configuration settings have not been set")
            return
        
        with open(config_file, "r") as f:
            data = json.load(f)  
            if key in data:
                data[key] = value
            else: 
                print("Error: configuration settings have not been set")
                return

    elif key == "api_key":
        print("hello2")
    else: 
        print("hello3")


# helper fucntions for each stage of the wizard

# gets api key
def ask_api_key(existing: str) -> str:
    if existing:
        api_key = typer.prompt("Enter your API key", default=existing_key)
    else:
        api_key = typer.prompt("Enter your API key")


def ask_max_chunk_tokens(existing: int) -> int:
    return typer.prompt("Max tokens per chunk", default=existing, type=int)

def ask_top_k(existing: int) -> int:
    return typer.prompt("Top-K results to return", default=existing, type=int)
