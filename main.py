# main.py
# ─────────────────────────────────────────────
# Entry point for the CLI application.
# Registers subcommands and launches Typer app.
# ─────────────────────────────────────────────

import typer
from commands.config import config_app
from commands.ingest import ingest

app = typer.Typer(help="CLI for RAGKit, a service that spins out RAG chatbots from inputs")
app.add_typer(config_app, name="config")
app.command()(ingest)

def main():
    app()

if __name__ == "__main__":
    main()