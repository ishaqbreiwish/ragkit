# cli/commands/ingest.py
# ─────────────────────────────────────────────
# CLI command for ingesting a file.
# Demonstrates using stored config in operations.

# app.py
import json, os
from pathlib import Path
import typer

def ingest(
    path: str):
    # get metadata from the file
    stats = os.stat(path)
    metadata = {"size_bytes": stats.st_size}
    print(metadata)