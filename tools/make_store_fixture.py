r"""Write a store with an earlier sdmxlib, for the in-place schema upgrade's tests.

`upgrade_schema` takes a store from each version in `UPGRADABLE_FROM` to
`SCHEMA_VERSION`, and its tests read a store that earlier sdmxlib wrote: DDL
restated in a test would drift from what the release created, and the test
would then check the restatement. So this script runs under the release that
wrote the schema, and the store it writes is checked in:

    uv run --no-project --with sdmxlib==0.95.0 --with typer \
        python tools/make_store_fixture.py tests/fixtures/stores/schema-2.52.duckdb.xz

Schema 2.53 was never released: commits `54acc82c` (2.53) and `d700c3eb`
(2.54) both shipped in 0.96.0. Its store is written by the first commit at
2.53, installed from this checkout:

    uv run --no-project --with "sdmxlib @ git+file://$PWD@54acc82c" --with typer \
        python tools/make_store_fixture.py tests/fixtures/stores/schema-2.53.duckdb.xz

Schema 2.54 shipped in 0.96.0 to 0.99.0. Run outside the checkout with
``--isolated``, so the release is imported and this checkout is not:

    cd "$(mktemp -d)" && uv run --no-project --isolated --with sdmxlib==0.99.0 --with typer \
        python "$REPO/tools/make_store_fixture.py" "$REPO/tests/fixtures/stores/schema-2.54.duckdb.xz" \
        --sources "$REPO/tests/fixtures/sdmx_ml30"

The store holds every artefact the SDMX-ML 3.0 fixtures under
`tests/fixtures/sdmx_ml30/` carry that the release can store, so its rows
cover most tables. The test reads the same files into a fresh store and
compares the two. The store is written xz-compressed: DuckDB gives each
table its own blocks, so the 2.52 store is 31 MB on disk and 46 kB in xz.
"""

import lzma
import tempfile
from pathlib import Path
from typing import Annotated

import typer

#: The structure files the store is filled from, relative to the repository.
SOURCES = Path("tests/fixtures/sdmx_ml30")


def main(
    output: Annotated[Path, typer.Argument(help="The xz-compressed store file to write; must not exist.")],
    sources: Annotated[Path, typer.Option(help="Directory of SDMX-ML files to read.")] = SOURCES,
) -> None:
    """Read every file in `sources` into a new store with the installed sdmxlib, and write it to `output` in xz."""
    import sdmxlib as sl  # noqa: PLC0415  (the installed release, imported only when run)
    from sdmxlib.storage.schema import SCHEMA_VERSION  # noqa: PLC0415

    if output.exists():
        typer.echo(f"{output} exists; remove it first", err=True)
        raise typer.Exit(1)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp) / "store.duckdb"
        with sl.LocalRegistry(store) as reg:
            for path in sorted(sources.glob("*.xml")):
                message = sl.parse(path.read_bytes(), registry=reg, strict=False)
                refused = len(getattr(message, "refused", ()) or ())
                typer.echo(f"{path.name}: {refused} refused")
            held = len(reg)
        output.write_bytes(lzma.compress(store.read_bytes(), preset=9))
    typer.echo(f"{output}: {held} artefacts at schema {SCHEMA_VERSION}")


if __name__ == "__main__":
    typer.run(main)
