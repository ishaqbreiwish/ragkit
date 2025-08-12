# app.py
import typer
from typing_extensions import Annotated

def greet(
    name: str,
    uppercase: Annotated[bool, typer.Option("--uppercase", "-u", help="Uppercase the greeting")] = False,
):
    """
    Say hello to NAME.
    """
    greeting = f"Hello, {name}!"
    if uppercase:
        greeting = greeting.upper()
    print(greeting)
