# FMR as an external oracle

Several constructs were only ever tested against ourselves: our writer, our
reader, the vendored XSD. That shows self-consistency, not interoperability —
if we and the XSD share a misreading, nothing can see it (#457). The Fusion
Metadata Registry is the reference SDMX 3.x implementation, so this sends it
our maximal fixture and version shapes, reads back what it serves in every
format, and classifies every difference.

```bash
just fmr-record          # needs a local FMR; writes tests/integration/fmr/<version>/
just test-integration    # replays the recordings offline; part of `just ci`
```

## A local FMR

Never a public registry: recording writes test artefacts and replaces the
`SDMX:AGENCIES` scheme. FMR is published as a container image; on macOS,
Colima is enough to run it:

```bash
brew install colima docker
colima start --cpu 4 --memory 6 --vm-type vz
docker run -d --name fmr -p 127.0.0.1:8080:8080 sdmxio/fmr-mysql:12.4.2
docker run -d --name fmr-12.5 -p 127.0.0.1:8081:8080 sdmxio/fmr-mysql:12.5.0
uv run python -m bench.fmr record --url http://127.0.0.1:8081
```

The image is pinned so the recordings say which FMR made them; the recorder
reads the version from FMR itself (`/ws/fusion/info/product`) and writes under
it. Each version recorded is replayed (`FMR_VERSIONS` in
`tests/support/fmr_oracle.py`), and an adjustment or a difference rule that
holds for some versions only names them (GH-407). A fresh 12.5.0 is not empty:
it ships ECB demo content, which the recorder never reads, since it fetches
and wipes only the test agencies. The admin account is `root` / `password` (`--url`, `FMR_USER`,
`FMR_PASSWORD` override). FMR is free to use under the BIS SDMX Community
Tools Public License; its responses to our own artefacts are what is recorded,
and nothing here suggests its makers endorse sdmxlib.

## What a recording holds

Per document (`2.1-maximal`, `2.1-shape`, `3.0-maximal`, `3.0-shape`):

| file | what |
|---|---|
| `sent.xml` | the document submitted: our writer's output with the ledger's adjustments applied |
| `accepted.json` | the URNs FMR's submission report accepted |
| `necessity.json` | FMR's answer to the document with each adjustment left out in turn |
| `back/<agency>-<format>` | what FMR then served, in SDMX-ML 2.1 and 3.0, SDMX-JSON 1.0 and 2.0 |

And once: `setup.xml` (the agencies and role concepts FMR needs first) and
`fmr.json` (its version, and what it makes of SDMX-ML 3.1 — nothing yet).

## Registry rules

`registry_rules.py` records what FMR does as a registry beyond the XSD, which
the oracle's documents do not exercise. Each behaviour gets a small message of
its own, and the migration's FMR target (GH-399) rests on the recording:

```bash
uv run python -m bench.fmr record-registry-rules --url http://127.0.0.1:8081
```

It writes `<version>/registry-rules/`: each document sent, `outcomes.json`
(FMR's answer to each), and what FMR then serves. Against 12.5.0:

- an `Actual` DataConstraint is refused;
- a later final version that removes codes from the one before is refused
  ("Version is lower then the expected version of 2.0.0"), and one that only
  adds codes is accepted;
- a later final dataflow, metadataflow, provision agreement or metadata
  provision agreement whose structure, dataflow or metadataflow reference
  moves to a new major is refused short of its own next major, and one whose
  reference moves a minor, or that changes only its name or an annotation, is
  accepted;
- under `APPEND`, an artefact held with other content is refused, and so is
  every version of an artefact held at a stable version ("Can not process
  submission with action APPEND as it is attempting to REPLACE the
  structure ..."); a draft, a major-0 or a legacy version held refuses
  nothing, and two stable versions in one message are both accepted;
- an agency scheme held is refused under `APPEND`; under `REPLACE`,
  `SDMX:AGENCIES` keeps its own agencies beside the ones sent, and any other
  agency scheme is replaced whole, short of dropping an agency that
  maintains an artefact;
- two sources that each hold a version below one of the other's lose a
  version loaded one after the other ("Version '1.6.0' is lower then the
  latest version '1.7.0' for this the major release"), and load whole as one
  load in submission order, under `REPLACE` and under `APPEND`;
- an attribute's related dimensions come back in the DSD's order;
- a metadata attribute's `isMultiLingual="false"` TextFormat is dropped,
  which 3.0 reads as multilingual, and its occurrences come back as 1 to
  unbounded.

`tests/integration/test_fmr_registry_rules.py` replays it, and
`tests/integration/test_fmr_combined.py` the combined loads.

## The two ledgers

- **`ledger.py`** — what is removed before FMR will take a document, per FMR
  version (`Adjustment.fmr`). FMR
  refuses some of what the maximal fixture carries, since that fixture sets
  every field rather than meaningful combinations. Each adjustment is classed:
  `fmr-deviation` (the XSD declares it, FMR refuses it), `fmr-bug`, `fmr-gap`
  (no reader at all), `fmr-rule` (a rule in neither the XSD nor the IM), or
  `registry-rule` (the IM's rule, which FMR enforces as a registry). Where FMR
  refused something of ours, the fixture was fixed instead.
- **`tests/support/fmr_differences.py`** — every difference between what was
  sent and what FMR served, read through our reader, beyond what
  `formats.gaps` already declares. Each is `fmr-drops`, `fmr-changes`,
  `fmr-normalises`, `fmr-converts`, `fmr-invalid`, `reader-limit`, `ours` or
  `equivalent`.

Both are checked both ways by the replay test: every adjustment is needed and
every difference is classified, by exactly one rule, and every rule is used.

**Do not trust a 200.** FMR 12.4.2 reported success on a submission it had
silently truncated — it read seven of twenty-eight artefacts, crashed on a
value item with no name, and persisted what it had. The recorder records the
accepted URNs, and the replay test compares counts rather than statuses.
