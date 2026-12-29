# sdmxlib.api

## Overview

`sdmxlib.api` is the HTTP-facing layer. `SdmxClient` wraps an `httpx2.Client`
to fetch and parse SDMX REST resources. `RestRegistry` is a context-managed
connection to one endpoint: it keeps fetched artefacts in a `Session` identity
map and can write them through to a `LocalRegistry` store. `FederatedRegistry`
routes URN lookups across several sources by maintenance agency. The package
exports `BearerToken`, `FmrRegistry`, `Provider` and `RestRegistry`. Queries go
through `RestRegistry.query` (structures) and `RestRegistry.obs`
(observations).

## Interface

- `RestRegistry` (`registry.py`): connection to an SDMX REST endpoint. Takes a
  URL or a `ProviderInfo`, plus `api`, `timeout`, `headers`, `id`, `store`,
  `fetch_cache_size`, `latest_ttl`, `csv_media_type` and forwarded
  `HttpxOptions`. A `ProviderInfo` supplies its own `api`, and the `api`
  argument is then ignored. `store=` without an `id` raises `ValueError`.
- `RestRegistry.get` (`registry.py`): reads by URN or `Ref`, with `resolve=`,
  `partial=` and `expect=`. Raises `SdmxConformanceError` for an artefact the
  provider served and the reader refused.
- `RestRegistry.refused`, `registry` and `__contains__` (`registry.py`): the
  `Refusal`s of served artefacts the reader left out; the `InMemoryRegistry`
  every fetched artefact is added to; and membership by `SdmxUrn` or `Ref`
  in the session or the store, with no HTTP.
- `RestRegistry.query` (`registry.py`): builds a `Query[R, A]` (the path
  language over REST) against a local query store.
- `RestRegistry.obs` (`registry.py`): an `ObsQuery` over a dataflow's
  observations. Accepts a `Dataflow`, a `Ref` or a URN.
- `RestRegistry.download` (`registry.py`): downloads data in a required `fmt`.
  With `to` it writes the file and returns its `Path`, checking the suffix
  against `fmt`; without `to` it returns the bytes. The response
  `Content-Type` is checked against `fmt` too.
- `RestRegistry.load`, `scan_csv` and `scan_json` (`registry.py`): load a
  structure message, or scan local CSV or JSON data into an `ObsQuery`.
- `RestRegistry.allowed_codes(dataflow, *, at=None)` (`registry.py`): the
  codes the provider's Allowed constraints leave each component (GH-491).
  It reads the flow with `references=all` (codelists in full), then the DSD
  and each provision agreement for the flow with `references=parents`, and
  applies `sl.allowed_codes` to the constraints attached to any of them. The
  session answers a repeat. FMR 12.5.0's SDMX-ML 2.1 output leaves out a DSD
  with no measure, which 2.1 cannot write.
- `RestRegistry.availability(flow, *, key=None)` (`registry.py`): the
  provider's availability query for the flow, `key` a partial key by
  dimension id (GH-10). It asks `/availability/dataflow/...` on 3.0 and
  `/availableconstraint/...` on 2.1, in `exact` mode for every component,
  and returns an `AvailabilityConstraint`: 3.1's as answered, or 3.0's and
  2.1's Actual constraint converted. A 404 is None. `LocalRegistry` has the
  same call.
- `RestRegistry.check_binding_drift` and `validate_binding` (`registry.py`):
  compare a `DataflowBinding` with what the registry serves.
- `FmrRegistry` and `BearerToken` (`registry.py`): a `RestRegistry` for FMR.
  `auth=` takes a `BearerToken`, sent as an `Authorization` header, or a
  `(user, pass)` tuple, passed to httpx2. Without `api=` it reads the version
  from the endpoint's path: `"3.0"` under FMR's ``/sdmx/v2`` (which reads a
  migration back as 3.0, GH-442), `"2.1"` for any other. It forwards only `HttpxTransportOptions`. `FmrRegistry.submit(msg, *, target,
  action, granularity, only, replace)` loads structures (GH-400): it checks the whole message
  with `check_serialisable` for the `sl.migration.Target`, then posts each
  artefact alone in `model._order.submission_order` (or the message whole),
  or only the artefacts `only` names, in the same order (GH-625), to the
  submission URL, derived from a `/ws/public/` endpoint or given as
  `submit_url=`, and returns a `SubmissionReport`. Each document is written
  by `migration._written.serialized`, which `Applied.written` reads back. Under `action="append"`
  each agency scheme sent goes first and alone (GH-674): one the registry
  lacks is appended, and one it holds is read from the registry, past the
  session cache, and sent under `REPLACE` as `submit.merged` makes it, or
  not at all (`unchanged`) when the registry declares every agency. An
  append sends each artefact `replace` names under `REPLACE`, in its place
  in the order (GH-714), and refuses `replace` with another action, with
  `granularity="message"` or for a URN the message does not hold
  (`tests/unit/api/test_fmr_submit_replace.py`). One at a time, an append
  also sends under `REPLACE` each stable version of an artefact an `APPEND`
  of the same load added at a stable version (GH-720), since FMR refuses
  every other version of an artefact it holds under `APPEND`; a version
  that is not stable, and any version of an artefact the load did not add,
  goes under `APPEND` (`tests/unit/api/test_fmr_submit_later_version.py`).
  Invariant: a `REPLACE` this sends unasked names a stable version, which
  FMR adds, leaves unchanged or refuses, and never overwrites.
  Invariant: an append drops no agency the registry declares
  (`tests/unit/api/test_fmr_submit_append.py`). A submit, accepted or
  refused, drops everything the registry read (GH-679,
  `RestRegistry._forget_read`): the session, the inner `InMemoryRegistry`
  that `registry` returns, the refusals, the `latest` pointers, the fetch
  memo and the client's freshness windows. Invariant: a `get` after a
  `submit` asks FMR (`tests/unit/api/test_fmr_submit_rereads.py`). With
  `store=`, the store keeps its copies and stops answering a pinned URN
  before FMR does; each fetch replaces the copy it holds. An artefact
  handed out before the submit stays as it was read.
- `RestRegistry.download_structures(resource, *, fmt, agency, id, version,
  to)` and `download_all_structures(to, *, fmt, agency)` (`registry.py`,
  GH-402): a structure resource's bytes as the registry sent them, every
  version by default. `fmt` is a `StructureFormat`; an SDMX `Content-Type` is
  held to it, and a generic one (`application/xml`) is checked by the body's
  head (`structure_format.sniff`) before a byte is written. The whole copy
  asks for every resource in `resources.py`, writes `<resource><suffix>`,
  and records a `StructureDownload` per resource (`written` with size and
  SHA-256, `none-held` for a 404, `refused` otherwise) in `downloads.json`.
- `read_all_structures(directory)` (`structure_download.py`, `sl.read_all_structures`):
  such a copy read back as one `StructureMessage`, each written file parsed
  not strict and merged, keeping every read's refusals, losses and
  assumptions; an artefact in two files raises `ValueError`.
- `RESOURCES_21`, `RESOURCES_30` and `resources(api)` (`resources.py`): every
  structure resource each SDMX-REST API names; the registry sweep reads them.
  `SdmxClient` requests a class at its name in lowercase, except a
  `DataConstraint` on the 2.1 API, which is a `contentconstraint` there;
  `tests/unit/api/test_rest_registry.py` checks each modelled class against these
  lists (GH-465).
- `SubmissionReport`, `SubmissionResult`, `SubmissionNotHeldError`,
  `merged`, `results_of` and `submit_url` (`submit.py`): a verdict per
  artefact (`accepted`, `unchanged` for a 200 with no result, `refused` with
  FMR's text); `verify(registry)` reads each accepted artefact back, under
  the URN held, and raises naming any not served. A result is matched to its
  sent URN ignoring case, since FMR names the upper-cased id it holds, which
  becomes `held`; `with_held` reads an unchanged lower-case id back
  upper-cased (one `get` each). `with_follows` names, on a refusal whose
  reason quotes another artefact refused in the same submission (or an item
  of one), that artefact's URN in `follows`. A refused append that would
  replace a held artefact names it in `replaces`, read from FMR's `Error`
  text (GH-673). `merged(sent, held)` is the agency scheme an append sends
  in place of `sent`: the new agencies alone for `SDMX:AGENCIES`, to which
  FMR adds them, and `held` with the new ones for any other scheme, which
  FMR replaces whole; None when `held` declares them all.
- `FederatedRegistry` (`federated.py`): read-only router built from a
  `routing` map (agency id to `RegistryReader`) and an optional `default`.
  Provides `get`, `source_for`, `__contains__` and binding checks. `get`
  reads each source's `get` signature and passes `resolve`/`partial` only to
  a source that takes them; `partial=False` to a source without `partial`
  raises `TypeError`. `__contains__` takes an `SdmxUrn` only and returns
  `False` for anything else.
- `Provider` and `ProviderInfo` (`providers.py`): the built-in endpoints `ECB`,
  `BIS`, `ESTAT`, `IMF`, `OECD` and `SDMX_GLOBAL`, each with its REST API
  version. Look one up by attribute or by subscript. A `ProviderInfo` has
  `url`, `api`, `id` and an optional `csv_media_type`.
- `RegistryUnavailable` (`policy.py`): a source that could not be reached.
  Carries `source_id`, `cause` and `tried`.
- `Session` (`session.py`): identity map keyed by versioned URN. Provides
  `ingest`, `get`, `get_at_least`, `record_parents`, `completeness_for`,
  `first_of_class`, `all_of_class` and `extract`. `Completeness` and
  `completeness_of` rank a fetch's depth from its `detail` and `references`.
  This is a different `Session` from `sdmxlib/session.py`'s DuckDB session.
- `SdmxClient` (`client.py`): the httpx2 wrapper. Provides `get_artefact`,
  `get_artefact_if_changed`, `get_all`, `get_data_at`, `stream_data_at`,
  `download_data`, `forget_freshness`, `close` and the `api` property (the
  REST API version, which decides a request's key slots). `_freshness.py`
  holds the `Freshness` record.
- `HttpxOptions`, `HttpxTransportOptions` and `HttpxAuthOption` (`client.py`):
  closed TypedDicts (PEP 728). `HttpxOptions` is every httpx2 option
  `RestRegistry` forwards; it combines the transport options and the `auth`
  option. `event_hooks` is left out on purpose. `ResponseTooLargeError` is
  defined here too.

## Invariants

- `Provider` cannot be subclassed: `__init_subclass__` raises `TypeError`.
  `Provider["X"]` for an unknown name raises a `KeyError` that lists the
  providers.
- `FederatedRegistry.get` raises `KeyError` when no route matches the URN's
  agency and no default is set. It re-raises `RegistryUnavailable` as is, and
  wraps any other `httpx2.HTTPError` or `OSError` as
  `RegistryUnavailable(source.id, exc, tried=urn)`. It applies `expect` itself
  and returns `None` when the result is a different type.
- `SdmxClient` turns only `httpx2.TransportError` and `OSError` into "source
  unreachable". `get_artefact` and `get_artefact_if_changed` map a 404 to
  `KeyError`; `get_all` and the data methods raise httpx2's
  `HTTPStatusError` for it. A 413 or 414 raises `ResponseTooLargeError`.
- `Session` completeness never goes down: `ingest` keeps the higher of the old
  and new values. Artefacts whose class has no `sdmx_package` are skipped.
- `SdmxClient` caches freshness metadata (ETag, Last-Modified, max-age) only
  for conditional `latest`-version structure calls, keyed by URL and sorted
  params, in a bounded FIFO behind a lock. Within a fresh window such a call
  returns `NOT_MODIFIED` without a request. It never caches response bodies.
- For API versions starting with `3` or `2.0`, the default `Accept` header is
  the SDMX 3.0 structure XML type; for all others it is `application/xml`.
- Concurrent identical `query()` fetches run once, through `SingleFlight`.
  `get()` does not use it. The observation path serialises its fetch and
  ingest under `_data_lock`, one question per table at a time.
- `RestRegistry._settled`, the bounded `latest -> pinned` map, is written
  under `_settled_lock`, and `_raise_if_refused` reads a snapshot of the
  refusal record, so concurrent `get`s neither collide evicting a pointer
  nor fail iterating a refusal record another fetch is adding to (GH-286).
  The refusal record holds one entry per refused artefact for the
  registry's lifetime, as the registry keeps every artefact it accepted, and
  is indexed by class, agency and id, so a lookup reads only the asked
  artefact's refusals (GH-575).
- With `store=` set, a pinned `get` with `resolve=False` or `"parents"` is
  served from the store, when the store holds it, before any HTTP. A `latest`
  URN is never served from the store.
- An `obs()` response DuckDB cannot read raises `SdmxParseError`, and a value
  that does not fit its component's type the "does not fit its component's
  type" `ValueError` (`reading_csv` around the ingest,
  `sdmxlib._read_errors`). `scan_csv` and `scan_json` raise the same two.

## Side Effects

- Makes HTTP GETs through the single `httpx2.Client` that `SdmxClient` owns,
  and POSTs only from `FmrRegistry.submit`, which writes to the registry.
  `download_structures` with `to`, and `download_all_structures`, write files;
  a body refused for its format leaves none.
  The client carries default headers, a timeout (30 s by default) and the
  forwarded options.
- `get_artefact_if_changed` sends conditional requests: a 304 means unchanged
  and a 404 means not found. `stream_data_at` writes the response to a file,
  and `download_data` writes one only when `to` is given.
- `RestRegistry` is a context manager. `close()` closes the HTTP client, and
  also the query store if the registry created it.
- With `store=` set, every fetched artefact is written to that `LocalRegistry`,
  tagged `source_registry=<id>`.
- The query store is created once, under a double-checked lock.
- No automatic retry. A transport failure surfaces as `RegistryUnavailable`.

## Verification

- `tests/unit/api/test_rest_allowed_codes.py` and
  `tests/integration/test_fmr_allowed_codes.py`: `allowed_codes` reads the
  constraints on a flow, its DSD and its agreement, at a stub provider and
  against FMR 12.5.0.
- `tests/unit/local/test_availability_by_key.py`: `availability(key=)` builds the
  key, asks a stub provider, and reads each answer form; the local call
  narrows a stored edition's dimensions by the key.
- Run: `just test` (unit tests) and `just test-integration` (end-to-end
  tests replayed from recorded cassettes, no network).
