"""Print what `[tool.mutmut] only_mutate` covers, and how big each entry is.

Run via `just mutate-scope`. It exists because the scope is the one number that
decides whether a mutation run is minutes or hours, and reading it otherwise
means opening pyproject.toml and counting by hand. Counted that way, one
issue's statement counts drifted by ~50% after the shared compiler moved into
`_query_common.py`, and nobody noticed.

Statements are counted with coverage's own parser, so the number matches what
coverage reports rather than a hand-rolled AST count.
"""

# The ~50% drift is recorded in #252.

import pathlib
import tomllib

import typer
from coverage.parser import PythonParser


def statements(path: pathlib.Path) -> int:
    """Executable statements in *path*, as coverage counts them."""
    parser = PythonParser(filename=str(path))
    parser.parse_source()
    return len(parser.statements)


def main() -> None:
    """Print the statements in each `only_mutate` entry, and their total."""
    root = pathlib.Path(__file__).resolve().parent.parent
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    entries: list[str] = config["tool"]["mutmut"]["only_mutate"]

    typer.echo("only_mutate:")
    total = 0
    for entry in entries:
        path = root / entry
        if not path.is_file():
            typer.echo(f"  {entry:<44}   MISSING")
            continue
        count = statements(path)
        total += count
        typer.echo(f"  {entry:<44} {count:>5} statements")
    typer.echo(f"  {'TOTAL':<44} {total:>5}")


if __name__ == "__main__":
    typer.run(main)
