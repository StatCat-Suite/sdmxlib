# Changelog

All notable changes to this project will be documented in this file.

## [0.109.1] - 2026-12-31

### Bug Fixes

- **migration**: Take an agency a source holds over one declared from agency_names in combine (GH-730)

## [0.109.0] - 2026-12-31

### Features

- **migration**: Combine several sources' Applied into one load (GH-727)

## [0.108.1] - 2026-12-30

### Bug Fixes

- **migration**: Leave out an added HierarchyAssociation with the artefact it references (GH-724)

## [0.108.0] - 2026-12-29

### Bug Fixes

- **migration**: Read a held version with the message's content as the message's own (GH-719)

### Features

- **api**: Send a later stable version of an artefact an append load adds under replace (GH-720)

## [0.107.0] - 2026-12-29

### Breaking Changes

- **migration**: Ask about a new version of a held artefact and send it under replace in an append (GH-714)

### Features

- **migration**: Predict what a replace does to an artefact the registry holds (GH-716)

### Miscellaneous

- **deps**: Bump the actions group across 1 directory with 2 updates

## [0.106.0] - 2026-12-24

### Breaking Changes

- **migration**: Count an agency as declared on FMR only when held= says so (GH-710)

## [0.105.0] - 2026-12-23

### Bug Fixes

- **migration**: Leave out what references an artefact an FMR option omits (GH-699)
- **migration**: Ask about a referrer an open option would leave on a draft (GH-702)
- **migration**: Judge occurrences and presentational in FMR's version step (GH-700)
- **migration**: Expect FMR to take the versions of one message it does not judge against each other (GH-697)
- **migration**: Ask about a presentational attribute only for a representation FMR refuses (GH-703)

### Features

- **migration**: Let plan take what the registry holds (GH-696)

## [0.104.1] - 2026-12-23

### Bug Fixes

- **migration**: Expect FMR's refusal of a version below the latest it holds in the same major (GH-692)
- **migration**: Judge FMR's version step against the versions the registry holds (GH-694)

## [0.104.0] - 2026-12-23

### Breaking Changes

- **migration**: Predict FMR's version steps, reserved TIME_PERIOD id, unresolved constraint codes and kept root agencies (GH-687, GH-688)

## [0.103.0] - 2026-12-22

### Breaking Changes

- **migration**: Compare a held artefact with the one written, and path a nested metadata attribute through its parents (GH-684)

## [0.102.0] - 2026-12-22

### Breaking Changes

- **migration**: Predict an append from held content, sent one at a time or as one message (GH-676, GH-677, GH-680, GH-681)

### Bug Fixes

- **api**: FmrRegistry.submit drops what the registry read (GH-679)
- **migration**: Declare every agency above a maintainer (GH-681)

### Features

- **migration**: Ask about a metadata structure FMR refuses for a repeated concept id (GH-681)

## [0.101.0] - 2026-12-21

### Features

- **api**: Add agencies to a held agency scheme under append (GH-674)
- **migration**: Applied.expected_for predicts a load under append (GH-673)

## [0.100.3] - 2026-12-20

### Features

- **inventory**: Record canonical_form in each leaf entry (GH-666)

## [0.100.2] - 2026-12-20

### Documentation

- Link tracker references with a Markdown extension in place of the MkDocs hook (GH-668)
- Build the docs site with Zensical (GH-668)

### Miscellaneous

- **deps**: Move typer to 0.29, in sdmxlib-cli and the dev group
- **deps**: Move pytest-randomly to 5.1
- **deps**: Allow uv_build 0.14 as the build backend
- **deps**: Raise the mkdocs-material floor to 9.8.3
- **deps**: Move deltalake to 1.7, reading the Delta fixture with the datafusion engine

## [0.100.1] - 2026-12-20

### Bug Fixes

- **edition**: Record canonical form 2 for the local_representation text (GH-663)

## [0.100.0] - 2026-12-20

### Breaking Changes

- **model**: A component's own representation is local_representation (GH-622)

### Bug Fixes

- **migration**: Predict FMR dropping a dimension's bare String TextFormat (GH-623)
- **migration**: Block a codelist whose code parents SDMX-ML 3.0 cannot name (GH-624)

### Documentation

- **bench**: Competitor benchmark findings for 2026-12-20

### Features

- **migration**: Ask when X.Y and X.Y.0 are both held (GH-649)
- **api**: Send only some of a message's artefacts with FmrRegistry.submit(only=) (GH-625)
- **migration**: Plan.remediate, the plan's identity-keeping changes as an SDMX 2.1 change set (GH-644)

### Performance

- **api**: Index RestRegistry's refusals by artefact, kept for the registry's lifetime (GH-575)

### Testing

- **fmr**: Record that FMR keeps X.Y and X.Y.0 apart (GH-649)

## [0.99.0] - 2026-12-18

### Breaking Changes

- **data-store**: State the write_observations signature both implementations share (GH-543)
- **storage**: Warn with SdmxWarning when a spine row changes source registry (GH-545)
- **formats**: Remove formats.sdmx_json_1_0 (GH-631)

### Bug Fixes

- **storage**: Bind file paths in ATTACH and SET, and read a quoted attach path back (GH-544)
- **tools**: Catch every docstring line ending in an RST literal-block marker (GH-546)
- List MapDataType, MapEndpoint and local.EditionEngine in __all__ (GH-556)
- **model**: Let a lambda on the left of & and | combine with an item expression (GH-634)
- **api**: Read FmrRegistry's API version from its endpoint path (GH-633)
- **tools**: Make mutation runs reach their mutants again (GH-630)

### Documentation

- **design**: Quality pass design and the 2026-12-17 audit evidence
- **design**: Drop issue references from docstrings in the quality pass
- **design**: EGM review of the quality pass, revision 2 and the public-API split
- **design**: Record the D1 approvals and the quality-pass issues
- **design**: List every runtime cache in caching.md and correct _settled (GH-550)
- State current behaviour in src prose and runtime messages (GH-572)
- State where an issue reference may sit (GH-573)
- **design**: Point query-tree-paths at storage/_edges.py
- Correct statements the code contradicts
- Say what just check runs and list catalog_name in the registry table

### Features

- **model**: Add SdmxlibError as the root of every exception (GH-569)

### Miscellaneous

- **deps**: Bump astral-sh/setup-uv
- **tools**: Add the quality metrics, their ratchets and pyrefly's baseline (GH-542)
- **tools**: Record the comment-reference drop (GH-554)
- **config**: Remove the ruff ignores that measure 0 and date every count (GH-556)
- **tools**: Fail on an issue reference in a docstring (GH-574)
- **tools**: Lint and typecheck tools/ and fix its findings (GH-551)
- **tools**: Ratchet the findings pyrefly's baseline holds, by rule and file (GH-627)
- **deps**: Move the checkers to their latest releases

### Refactoring

- Delete dead code and add the vulture and reachability guards (GH-552)
- Hoist the function-level imports that no cycle needs (GH-553)
- **model**: One Operators mixin for the expression classes' == and != (GH-554)
- Remove nine suppressions and give the rest a reason (GH-555)
- Break the model/_facets and local/builders cycles and move the edge graph to storage (GH-558)
- **model**: Split validation.py into references, advisories and serialisability (GH-559)
- **local**: Move the resolver caches and ref resolution out of registry.py (GH-560)
- **formats**: Split sdmx_ml/_common.py into reader, writer and shared helpers (GH-561)
- **query**: Move Select, Grouped, Page and Resolver to query/_select.py (GH-561)
- **model**: One descendants walk for codelists and lazy hierarchies (GH-562)
- **storage**: One writer and reader for the organisation schemes, one writer for item scheme maps (GH-562)
- **formats**: One streaming core for the SDMX-JSON 1.0 and 2.0 data writers (GH-562)
- **formats**: One spine helper for the SDMX-JSON structure reader (GH-562)
- Quote DuckDB identifiers through one helper (GH-570)
- Type the structure ref and getattr receivers without cast (GH-571)
- **model**: Move InternationalString._from_normalized to model/_istring_build.from_normalized (GH-629)
- **query,local**: Break the query/_select and local/_availability import cycles with protocols (GH-628)

### Testing

- Read the serial marker through request.keywords (GH-542)
- **query**: Cover every q.hcode predicate kind with a differential property (GH-547)
- Assert static fixtures hold their artefacts in place of skipping (GH-548)
- Replay recorded pysdmx answers in place of importorskip (GH-549)
- Replace the 23 type: ignore comments (GH-557)
- One whole-message round trip per SDMX-ML writer fixture (GH-563)
- One whole-message round trip per SDMX-JSON writer fixture (GH-564)
- Compare the store shapes the sentinels cannot build, whole (GH-565)
- Fold literal-only duplicates, merge the sl.read tests, drop export checks (GH-566)
- Cut the unit tier's cost without dropping a test (GH-567)
- Find unit-test fixtures from the repo root (GH-568)
- Mirror src/sdmxlib in tests/unit (GH-568)
- **docs**: Compare output fences with what their block prints (GH-635)
- Schedule the unit tier with xdist worksteal (GH-567)

## [0.98.0] - 2026-12-17

### Features

- **migration**: Match sl.diff paths to read-back changes with Expected.covers (GH-538)

## [0.97.0] - 2026-12-14

### Bug Fixes

- **migration**: Judge the FMR stability questions on the answers Plan.apply is given (GH-520)
- **migration**: Judge dataflows, metadataflows and provision agreements in fmr.next-major (GH-521)
- **migration**: Settle a flow's fmr.next-major question on the answers Plan.apply is given (GH-525)
- **model**: Hold the id and version regexes to their schema types over every string (GH-504)
- **model**: End the finality and late-binding version regexes in \Z (GH-504)
- End every validating regex in \Z and hold each URN part to its pattern (GH-529)
- **migration**: Judge metadata provision agreements in fmr.next-major (GH-532)

### Features

- **migration**: List the questions a stability question depends on, and expose Plan.settled (GH-523)

### Miscellaneous

- **deps**: Bump astral-sh/setup-uv

### Testing

- **bench**: Raise the hcode collect() budget by GH-529's item-id match (GH-529)

## [0.96.2] - 2026-12-08

### Bug Fixes

- **inventory**: Derive the conformance SCHEMA_VERSION from the store schema (GH-509)

### Documentation

- **inventory**: State the cross-schema fast-forward rule in the §6.4 table (GH-514)

### Features

- **inventory**: Add supersede_schema and supersede_schema_all to end a schema rollout (GH-515)

## [0.96.1] - 2026-12-08

### Features

- **storage**: Upgrade a 2.52 or 2.53 store to schema 2.54 in place (GH-510)

## [0.96.0] - 2026-12-08

### Breaking Changes

- **migration**: Plan.apply reports each artefact's fate and the old to new URN map (GH-478)
- **migration**: Agency.unnamed blocks each agency, with what it holds back, and plan(unnamed="omit") leaves it out (GH-480)
- **migration**: Sl.migration.rules(target) lists each rule with a title, an explanation and its options, and Rule declares a catalogue (GH-477)
- **model**: MetadataConstraint read and written in SDMX-ML 2.1, 3.0 and 3.1; a store refuses what it cannot hold (GH-23)
- **storage**: Store and query MetadataConstraint; store schema 2.53 (GH-23)
- Label a value with no name in the asked language in a language it has (GH-499)
- **storage**: Store and query ReportingTaxonomy; store schema 2.54 (GH-24)

### Features

- **api**: Name the refusal a submission refusal follows, and the URN FMR holds an artefact under (GH-481)
- **migration**: Applied.expected predicts what the target does with each migrated artefact (GH-479)
- **migration**: Ask about a semantic version that references a two-part version held elsewhere on an FMR target (GH-488)
- **migration**: Applied.moved resolves an artefact or item URN to its URN in the result (GH-483)
- **model**: Sl.allowed_codes applies a structure's Allowed constraints to its components' codes (GH-491)
- **api**: RestRegistry.allowed_codes reads the constraints on a flow, its DSD and its agreements (GH-491)
- **formats**: Read and write SDMX-ML 2.1 reference metadata, each report a MetadataSet (GH-25)
- **formats**: Read and write MetadataConstraint in SDMX-JSON (GH-23)
- **model**: ReportingTaxonomy read and written in SDMX-ML 2.1, 3.0 and 3.1 (GH-24)
- **api**: Availability(flow, key=) on RestRegistry and LocalRegistry (GH-10)
- **formats**: Read and write ReportingTaxonomy in SDMX-JSON (GH-24)
- **model**: ReportingTaxonomyMap read, written, stored and queried (GH-24)

### Miscellaneous

- **deps**: Bump github/codeql-action/upload-sarif
- **deps**: Pyrefly 1.5.2, with the builtins.str annotations its not-a-type check found

### Refactoring

- Type a cube region's selections and a representation's bounds as they are

## [0.95.0] - 2026-12-03

### Features

- **migration**: Judge DSD and MSD versions in fmr.next-major (GH-474)

## [0.94.0] - 2026-12-03

### Bug Fixes

- **migration**: Renumber an artefact's later final versions with fmr.next-major, and judge concept schemes, category schemes and value lists (GH-467, GH-468)
- **api**: Request a DataProviderScheme as dataproviderscheme, and a 2.1 DataConstraint as contentconstraint (GH-465)
- **migration**: Check top-level agencies against FMR's own SDMX:AGENCIES (GH-464)

### Documentation

- **migration**: Answer fmr.unstable-reference in the cookbook's policy (GH-466)

### Features

- **migration**: Ask about a final artefact that references a draft or major-0 version on an FMR target (GH-466)

## [0.93.0] - 2026-12-01

### Bug Fixes

- **migration**: Add an artefact once when several answers add it equally (GH-448)
- **migration**: Predict FMR dropping a multilingual bare String TextFormat (GH-447)
- **migration**: Rewrite constraints in a form FMR keeps, one key per key set value (GH-452)
- **formats**: Declare occurrence bounds lost without a representation in SDMX-ML 3.x and SDMX-JSON (GH-453)

### Features

- **migration**: State a metadata attribute's maxOccurs for FMR, and predict fmr.min-occurs (GH-443)
- **migration**: Predict FMR serving an unbounded component as bounded by one (GH-452)
- **migration**: Ask about the exclusions FMR inverts, and predict its constraint losses (GH-452)
- **migration**: Predict what FMR does to links, annotation URLs, uri and isExternalReference (GH-452)
- **migration**: Predict FMR serving a period as its first second, and keep end times (GH-452)
- **migration**: Predict the structural details FMR drops or reshapes (GH-452)

## [0.92.0] - 2026-11-30

### Bug Fixes

- **migration**: Check top-level agencies against a held SDMX:AGENCIES (GH-440)
- **model**: Report every path sl.diff finds differing by the same values (GH-442)

### Documentation

- **migration**: Run the omit and read-back examples against the page's own plan (GH-441, GH-442)

### Features

- **migration**: Omit artefacts by URN with their referrers, and list what an artefact references (GH-441)
- **migration**: Predict the text formats and measure relationships FMR serves back changed (GH-442)
- **api**: Let FmrRegistry read through SDMX REST 3.0 (GH-442)

### Miscellaneous

- **deps**: Bump the actions group across 1 directory with 4 updates

### Testing

- **migration**: Name the issue for the unpredicted metadata occurrence bounds (GH-443)
- **model**: Classify the isPartial FMR 12.4.2 drops, which sl.diff now reports (GH-442)

## [0.91.2] - 2026-11-30

### Bug Fixes

- **migration**: Leave out a measure-dimension option that cannot be built (GH-433)
- **migration**: Ask nothing of a codelist already at or past the next major (GH-434)

## [0.91.1] - 2026-11-27

### Performance

- **model**: Skip the language-tag check for a tag already accepted (GH-432)
- **model**: Test the seen-tag set in each lookup before calling normalize_tag (GH-432)

### Testing

- **model**: Call get with a list through cast, as pyrefly requires (GH-432)

## [0.91.0] - 2026-11-27

### Documentation

- **migration**: Document caller rules, the id-case, hierarchy and measure-dimension rules (GH-399)

### Features

- **migration**: Add caller-defined rules to Target, and omit_agencies (GH-427)
- **migration**: Ask about lower-case ids and block case clashes for FMR (GH-426)
- **migration**: Add a HierarchyAssociation for each hierarchy an HCL carried (GH-428)
- **migration**: Offer the MeasureDimension remodels as a question (GH-429)

### Testing

- **storage**: Collect the fsync errno cases on Linux, where ENOTSUP is EOPNOTSUPP

## [0.90.0] - 2026-11-26

### Bug Fixes

- **formats**: Refuse a version hint the SDMX-ML document contradicts
- **model**: Match SDMX 3.0 versions in linear time, and as the XSD does

### Documentation

- **formats**: State that SDMX-JSON 2.0 writes include only when false (GH-412)
- Add a guide to migrating a 2.1 registry to SDMX 3.0 and FMR (GH-399)

### Features

- **model**: Declare annotations and description on MaintainableArtefact (GH-403)
- **model**: Export the SDMX version order as sl.version_key (GH-405)
- **model**: Add SdmxUrn.owner() for an item or component URN (GH-404)
- **formats**: Allow non-NCName code parents in SDMX-ML 3.0.0 by name (GH-398)
- **model**: Add sl.rewrite to change artefacts' identities with references following (GH-406)
- **migration**: Plan and apply the version rules of a 2.1 to 3.x move (GH-399)
- **migration**: Treat annotations of named types as references (GH-399)
- **migration**: Add the structure rules of a 2.1 to 3.x move (GH-399)
- **migration**: Add Target.fmr with the rules FMR 12.5.0 enforces (GH-399)
- **api**: Add FmrRegistry.submit with a verdict per artefact (GH-400)
- **model**: Make the model diff public as sl.diff (GH-401)
- **api**: Add byte-faithful structure downloads, every version by default (GH-402)
- Add the IM's abstract bases, slotted (GH-403)
- **migration**: Predict the SDMX-ML 3.0 constructs FMR 12.5.0 refuses (GH-399)
- **migration**: Declare the agency scheme a sub-agency maintainer needs (GH-399)
- **migration**: Add conflicts() for final versions the target holds otherwise (GH-399)
- **api**: Add sl.read_all_structures to read a structure copy back as one message (GH-402)

### Testing

- **fmr**: Record FMR 12.5.0 and replay every recorded version (GH-407)
- **fmr**: Record FMR 12.5.0's registry rules beyond the XSD (GH-407)
- **fmr**: Name both FMR versions where the ledger's reasons hold for both (GH-407)
- **docs**: Match the migration page's fake registries by hostname

## [0.89.0] - 2026-11-18

### Breaking Changes

- **builders**: Give the time dimension as a TimeRange in availability constraints (GH-392): `build_dataflow_constraint` and `build_component_availability` give the DSD's time dimension as a `KeyValue` whose `time_range` runs from the earliest period's start to the latest period's end, both inclusive and zoneless, with empty `values`; pass `time_dimension="values"` to keep the list of periods. See [Upgrading](https://statcat-suite.github.io/sdmxlib/upgrading/#the-availability-builders-give-the-time-dimension-as-a-range)
- **sdmx_json**: Write a time range's start and end without a zone when given so, a declared deviation from the SDMX-JSON schema ([#496](https://github.com/StatCat-Suite/sdmxlib/blob/main/history/gitlab/issues/496.md)), because the .Stat Data Explorer reads a bound with a zone, or a bare date, as UTC; a zoneless validity date-time is still refused (GH-392)
- **sdmx_json**: Give `start` and `end` bounds to reporting-period time values (`2021-A1`, `2021-T2`, `2021-M06`, `2021-W01`, `2021-D181`) in the SDMX-JSON data writers; a `YYYY-MM-DD` that is not a calendar date, such as `2021-02-30`, loses its bounds (GH-392)

### Documentation

- **spec**: Name tiers= in the pod's pull and readiness check (GH-384)
- **edition**: Make the tiers examples run under the docs tests (GH-384)
- **cookbook**: Describe write_observations mode="merge" (GH-393)
- **spec**: State that a final seal keeps files at the lake's target size (GH-385)

### Features

- **edition**: Add tiers to check_edition and check_on_open (GH-384)
- **local**: Add write_observations mode="merge" keyed on explicit columns (GH-393)

### Refactoring

- **edition**: Merge a final lake's files without max_file_size (GH-385)

### Testing

- **edition**: Seal a final table larger than the lake's target file size (GH-385)

## [0.88.0] - 2026-11-10

### Bug Fixes

- **edition**: Refuse a manifest path that leaves the product on decode (GH-380)

### Documentation

- **design**: Record the owner's Phase 5 decisions on GC, pending/ and the access check
- **design**: Name the local embargoed seal in the §6.4 table
- **design**: State the embargo-on laptop seal in §11.1 step 6
- **design**: State the upload grace period in the retention configuration (GH-382)
- **spec**: State the fold's lifecycle, fork and restore rules (StatCat-Suite/statcatlib#52)
- **spec**: State the embargo hold and the persisted refusal record (StatCat-Suite/statcatlib#52)
- **spec**: State GC's reads, log and discard, and the access check's role (StatCat-Suite/statcatlib#52)
- **spec**: Tombstone discarded editions at restore and bound the admin lease wait (StatCat-Suite/statcatlib#52)
- **plan**: Align Phase 5 with the release job's specification changes (StatCat-Suite/statcatlib#52)
- **spec**: Name the release job as the retire writer (StatCat-Suite/statcatlib#52)
- **inventory**: State that a writer fills artefacts in every entry from Phase 5 (GH-361)
- **spec**: State the manifest path rule (GH-380)

### Features

- **inventory**: Check that a data entry's artefacts survive a commit (GH-361)

## [0.87.0] - 2026-11-06

### Breaking Changes

- **inventory**: Call a custom `Fetch` from worker threads in `LiveInventory.editions()`, `LiveInventory.products()` and `FullInventory.leaves()`; pass `leaf_threads=1` to keep sequential reads (GH-375)

### Documentation

- **spec**: Record the Inventory read cost and the baked-summary decision (StatCat-Suite/statcatlib#98)
- **spec**: Require concurrent leaf reads before Phase 6 (GH-375)
- **plan**: Mark Phase 4 built (StatCat-Suite/statcatlib#98)
- **design**: State the Inventory reader's concurrent leaf reads (GH-375)
- **upgrading**: State that the Inventory reader calls fetch from worker threads (GH-375)

### Features

- **inventory**: Read a version's leaves on a thread pool (GH-375)

## [0.86.0] - 2026-11-05

### Bug Fixes

- **release**: Stop a SIGPIPE from passing a breaking release in release-check-upgrading (GH-369)

### Documentation

- **spec**: Write every blob leaf with an unconditional Put (StatCat-Suite/statcatlib#98)
- **plan**: Restate Phase 4 from the 2026-11-04 scope (StatCat-Suite/statcatlib#98)
- **spec**: Limit the unconditional blob Put to leaves a version changes (StatCat-Suite/statcatlib#98)
- **design**: Move the full corpus to Phase 6 and record the 2026-11-04 Phase 4 decisions (StatCat-Suite/statcatlib#98)
- **design**: Remove the correct rule from Phase 4 and state the actor, clock and upload rules
- **design**: Name the receive profile for the fold's reference check
- **plan**: Add verify_remote to Phase 4's upload check

### Features

- **edition**: Add references=False to check_edition and check_on_open; export decode_manifest (GH-371)

## [0.85.0] - 2026-11-04

### Breaking Changes

- **inventory**: Add the Inventory 1.2 history documents and writer rules, and generate every schema (GH-361)
- **inventory**: Fall back on catalog.json and inventory/HISTORY when CURRENT fails (GH-361)

### Documentation

- **plan**: Mark Phase 3 built
- **plan**: Record the closed Phase 2a follow-ups
- **plan**: Record the Q1 product granularity decision
- **plan**: Record the Q9 and Q10 decisions
- **plan**: Record the Q8 serving package decision
- **plan**: Record the remaining specification PR decisions
- **plan**: Align Phase 5 with the Inventory history log suite design
- **spec**: Specify Inventory 1.2 change lists, history segments and expiry (GH-361)
- **plan**: Link the Phase 5 artefact records to the Inventory 1.2 specification (GH-361)
- **spec**: Specify the Inventory 1.1 routing fields (GH-348)
- **inventory**: Document Inventory 1.2 stage 1 in upgrading, the API reference and EGM.md (GH-361)
- **inventory**: Document the routing fields in upgrading, the API reference and EGM.md (GH-348)

### Features

- **inventory**: Add JSON Schemas for the history formats (GH-361)
- **inventory**: Add the stage-1 history conformance checks (GH-361)
- **inventory**: Add the routing fields dataflows and pull_bytes to LeafEntry, record, reinstate and LiveEdition (GH-348)
- **inventory**: Compute the routing fields from a manifest, route from a live edition and verify an entry (GH-348)
- **inventory**: Add the routing-field conformance check (GH-348)

## [0.84.0] - 2026-11-03

### Bug Fixes

- **local**: Quote the catalog alias so a product id that starts with a digit attaches (GH-356)
  - SQL names every attached catalog in double quotes, so `QueryPlan.main`, `QueryPlan.from_clause` and `Observations.__table__` read `"memory".data.obs`. `docs/upgrading.md` lists the changed strings.

### Documentation

- **spec**: Let a structure edit through item 4 and mark old copies stale (GH-354)
- **spec**: Compare no-home artefacts at release and extend item 8 to full artefacts (GH-354)
- **llms**: Show the quoted catalog a query plan names (GH-356)
- **upgrading**: Note the quoted catalog in plan strings (GH-356)
- **upgrading**: Name 0.84.0 in the quoted-catalog entry (GH-356)

### Features

- **edition**: Let check_edition skip recomputing fingerprints at publish right after a seal (GH-357)
  - `check_edition(..., fingerprints=False)` skips the recompute. The default `None` keeps the recompute at `publish`, and an explicit `False` at `publish` now skips it. On the census edition the publish check took 46 s instead of 774 s.

## [0.83.0] - 2026-11-03

### Bug Fixes

- **storage**: Name the hard-link requirement when create_exclusive fails; tolerate unsupported directory fsync (GH-343)
  - `fsync_directory` ignores `EINVAL`, `ENOTSUP` and `EOPNOTSUPP` and re-raises any other error.
- **edition**: Fsync copied files and directories in copy_edition before the manifest (GH-344)

### Documentation

- **design**: Name the hub tracker and record the met adoption gate (GH-332)
- **design**: Re-plan Phases 4 to 9 against spec v6 (GH-333)
- **design**: Record the EGM review of the plan's third revision (GH-333)
- **design**: Open builders and structure products (GH-347)
- **design**: Record the structure-product split by change rate (GH-347)
- **spec**: Resolve a structure product's references in the other structure products (GH-351)

### Features

- **edition**: Fill an open builder, fill a structure product, check partials against several structure editions (GH-347)
  - New `sdmxlib.edition.fill_edition` and `fill_structures`; `build_edition` keeps its signature and wraps `fill_edition`.
  - `seal` keeps the `partial_of` the previous edition's manifest records for a partial its `partial_of=` does not name.
- **edition**: Resolve a structure product's references in the given structure editions (GH-351)
  - Applies to an edition with no bindings; a data product's references check is unchanged.

## [0.82.0] - 2026-11-02

### Documentation

- **design**: Link statcatlib's catalog-format page from the spec (GH-341)

### Features

- **inventory**: Read roots with an unknown event kind within format 1.x (GH-338)
  - `Event.kind` is typed `str`; see `docs/upgrading.md`.
- **storage**: Fsync the seal journal and manifest through one public create_exclusive (GH-335)
  - Sealing creates `manifest.json` with a hard link (`os.link`), so a second process sealing the same
    edition gets `ManifestError` where its rename used to replace the first manifest. The edition root
    must be on a filesystem with hard links; exFAT, FAT and some FUSE and SMB mounts fail the seal (GH-343).
- **local**: Verify the Inventory's manifest_sha256 when opening an edition (GH-336)
- **inventory**: Export Rule from sdmxlib.inventory and JsonValue from sdmxlib.storage (GH-339)

## [0.81.0] - 2026-11-02

### Documentation

- **edition**: Read Azure with a SAS, and name the extension's two bugs (GH-328)

### Features

- **bench**: Read tier 3 from Azure Blob Storage, with typed arguments (GH-231)
- **bench**: Measure tier 3 in Azure Canada Central with a SAS (GH-231)
- **inventory**: Add the describe event kind, which older readers refuse (GH-334)

### Refactoring

- **scripts**: Parse bench and tools arguments with typer (GH-326)

## [0.80.0] - 2026-10-31

### Breaking Changes

- **edition**: Rename bundle, publication and token to product, edition and edition id (GH-250)
- **data**: Refuse what a data message says that a read cannot keep (GH-284)
- **registry**: Keep a full item scheme over its partial and check the partial (GH-298)

### Documentation

- **edition**: Point the package map and CLAUDE.md at edition/ (GH-250)
- **design**: Revise the sharded catalog spec for products, editions and the Inventory (GH-249)
- **api**: Document the Inventory and a product's editions (GH-251)

### Features

- **inventory**: Add the Inventory's documents, transition rules and reader (GH-251)
- **inventory**: Add the protocol's conformance suite, run against a Delta prototype (GH-252)
- **edition**: One unsealed edition per product, listing, discard and the seal journal (GH-253, GH-254, GH-255, GH-256, GH-257, GH-258, GH-259)
- **validation**: Check values against their text format (GH-297)
- **validation**: Warn on a data structure's nested or incomplete metadata structure (GH-299)

### Performance

- **bundle**: Measure seal cost on census and a CODR table (GH-248)
- **edition**: Carry a table's fingerprint when its files are unchanged (GH-318)

## [0.79.0] - 2026-10-30

### Breaking Changes

- **model**: Normalise language tags to one lowercase, well-formed form (GH-280)
- **model**: Name the value type LocalisedString after the SDMX IM, and add InvalidTagError (GH-280)
- **model**: Make InternationalString a Mapping of LocalisedString (GH-309)

### Bug Fixes

- **model**: Normalise link hreflang and keep a metadata set's names map first (GH-280)
- **model**: Print the competitor report's names as text, and state current behaviour in two docs (GH-309)

### Documentation

- **design**: Design language-tag normalisation, with its EGM review (GH-280)
- **design**: Record the SDMX-JSON tag survey and statcatlib's agreement (GH-280)

### Performance

- **model**: Return a two-letter ASCII tag without the pattern match (GH-280)

## [0.78.0] - 2026-10-29

### Breaking Changes

- **model**: Enumerate a metadata attribute by a codelist only and check its occurrences (GH-28)
- **model**: Check the IM's structure map rules (GH-26)

### Bug Fixes

- **query**: Fetch what a REST projection reads across a path (GH-271)
- **storage**: Bind lang as a parameter in code_map and code_map_for_dsd (GH-262)
- **formats**: Read every data set of an SDMX-JSON data message (GH-264)
- **cli**: Report a malformed flow as a usage error (GH-265)
- **model**: A URN replaced by another class leaves the old class's get_all (GH-263)
- **bundle**: Fold_overlays keeps each partial's cut_from (GH-272)
- **formats**: Record metadata-message read losses and honour lossless for them (GH-288)
- **api**: Guard RestRegistry's pointer map and refusal record against concurrent reads (GH-286)
- **sweep**: Set schema defaults and 2.1's alias form aside as derivable (GH-36)
- **model**: Warn on a late-bound flow of an evolving DSD with no dimension constraint (GH-27)
- **model**: Warn on a constraint value its component's codelist does not hold (GH-29)
- **model**: Check a metadata set against its metadataflow and MSD as a registry adds it (GH-29)
- **local**: Refuse SDMX-CSV data holding a delete row (GH-284)
- **formats**: Write only SDMX-CSV 2.0's four actions (GH-284)
- **formats**: Read an SDMX-CSV header of any width when finding its structure (GH-303)

### Documentation

- Add EGM contracts for the package tree and their drift report
- Move design/archive under history/ for one history root (GH-268)
- Bring the query-language design docs up to date (GH-267)
- Bring the data-plane and registry design docs up to date (GH-267)
- Bring the runtime, parsing and mutation design docs up to date (GH-267)
- Bring the sharded catalog spec and plan up to date (GH-267)
- Replace CLAUDE.md's Key files table with the EGM index (GH-269)

### Miscellaneous

- **model**: Point GH-29's unchecked rules at their own issues (GH-29)

### Refactoring

- **storage**: Finish every read's own DuckDB result and delete completed() (GH-75)

## [0.77.0] - 2026-10-28

### Breaking Changes

- Data reads raise SdmxParseError and one type ValueError (GH-247): `scan_json`, `scan_csv` and a REST `obs()` / `data()` response raise `SdmxParseError` for data that cannot be read and the "does not fit its component's type" `ValueError` for a value that does not fit, in place of msgspec, DuckDB, polars and `csv` exceptions. See [Upgrading](https://statcat-suite.github.io/sdmxlib/upgrading/#data-reads-raise-sdmxparseerror-and-one-type-valueerror)

### Bug Fixes

- A `resolvePeriod` or `epochPeriod` outside its enumeration raises `SdmxParseError` naming the attribute, in the SDMX-ML 3.0 and 3.1 and SDMX-JSON readers; it escaped `sl.parse` as a bare `ValueError` (GH-241)
- An SDMX-JSON data message whose measure mixes integers and decimals (`1` and `-2.25`) reads as one `Float64` column; it raised a polars `TypeError` (GH-247)
- A scanned SDMX-CSV file without a column its structure declares is refused when scanned; with an untyped measure missing, every query on it failed on a binder error (GH-247)

### Testing

- Fuzz the readers with Atheris, weekly and on pull requests that change one: the five behind `sl.parse` (GH-241) and the SDMX-JSON and SDMX-CSV data readers (GH-247). Saved crash inputs replay in `just ci`, and tests pin the SDMX-ML readers' refusal of external entities and entity expansion

## [0.76.2] - 2026-10-28

### Miscellaneous

- Releases are published from GitHub Actions with PyPI trusted publishing. Each file on PyPI carries an attestation naming the repository, workflow and commit that built it, and the GitHub release holds every wheel and sdist with its Sigstore signature (GH-238)

## [0.76.1] - 2026-10-28

### Documentation

- **design**: Keep the EGM review of the catalog plan beside it (GH-136)
- Add SECURITY.md, CONTRIBUTING.md and CODE_OF_CONDUCT.md (GH-219)
- Say how changes are reviewed in CONTRIBUTING.md (GH-220)

## [0.76.0] - 2026-10-28

### Breaking Changes

- **bundle**: A lake table's layout is DuckLake's (GH-205)
- **storage**: A MetadataSet's reported attributes read back in the order written (GH-197)
- **query**: Order observations by codelist position (GH-213)
- **bundle**: Leave sibling dataflows out of a dataflow's structural closure (GH-228)

### Bug Fixes

- **bundle**: A publication holds only its own availability; correct the bundle docs (GH-203)

### Documentation

- **bundle**: Store schema 2.51, final compaction without a sort, and the per-partition ordered stream (GH-205)
- **query**: Say how the observation order follows the stored codelist (GH-213)
- Re-measure the ordered reads and record the order change as breaking (GH-213)
- **design**: Settle the CDN, partial and index contradictions in the catalog spec (GH-136)
- **design**: Add the sharded bundle catalog implementation plan (GH-136)

### Features

- **model**: A partial codelist from a code set, with its ancestors (GH-12)
- **api**: Fetch what refers to an artefact with resolve="all" and "parents" (GH-221)
- **bundle**: Record each partial's cut_from and check it against its full artefact (GH-224)
- **bundle**: Build a bundle from a registry and observation sources (GH-223)

### Performance

- **builders**: Answer availability from stored values when a selection covers them (GH-210)
- **query**: Join no codelist for a key column an explicit order already sorts (GH-213)
- **bench**: Measure tier-3 reads per DuckDB cache setting; build no cache (GH-185)

### Testing

- **bench**: Time the observation reads against the census bundle (GH-205)
- **bench**: Time every kind of observation read inside the largest partition (StatCat-Suite/cpt-builder#27)
- **bench**: Record the Hilbert layout's reads beside written order (StatCat-Suite/cpt-builder#27)
- **bench**: Time availability calls in the observation read matrix (GH-211)
- **bench**: Record the census availability timings; drop an assertion that cannot fail (GH-211)

## [0.75.0] - 2026-10-26

### Breaking Changes

- **api**: Build the REST client on httpx2 (GH-141)
- **bundle**: Verify remote files by any digest the store keeps; record crc32c (GH-181)
- **bundle**: A file's digests are a map by algorithm (GH-181)
- **bundle**: Store each binding's availability at publish; refuse coded values outside their codelist (GH-194)

### Bug Fixes

- **local**: Attach the lake a binding names before handing it out

### Documentation

- **design**: Name the sdmxlib work tier 3 and object storage need (GH-136)

### Features

- **local**: Open a bundle with its data files in object storage (GH-180)
- **bundle**: List a publication's files by tier for any copy tool (GH-182)
- **bundle**: Check a republish against an earlier publication's fingerprints (GH-183)
- Export check_serialisable for a builder's pre-publish check (GH-193)
- **local**: LocalRegistry.write_observations, partitioning the table partition_by names (GH-198)

### Testing

- **bench**: Read the published census-2021-cpt bundle in place; drop the republish

## [0.74.0] - 2026-10-25

### Bug Fixes

- **release**: Publish sdmxlib and sdmxlib-cli each with its own PyPI token
- **bundle**: Read the DuckDB storage version from the active database header (GH-174)

### Documentation

- Record what the sharded bundle catalog built; bring the bundle docs up to 0.73.0 (GH-136)

### Features

- **testing**: Alternative hierarchies over a dimension in synthetic_bundle (GH-99)
- **testing**: Read a dimension's associated hierarchies in profile_bundle (GH-100)

## [0.73.0] - 2026-10-25

### Breaking Changes

- **local**: Open published bundles read-only as BundleRegistry (GH-122)
- **bundle**: Publish into token directories over a shared data/ (GH-123)
- **bundle**: Record engine versions, artefacts, tiers and md5 in manifest 2.0 (GH-124)
- **bundle**: Table, artefact, structure and bundle fingerprints in the manifest (GH-127)
- **bundle**: Flush, rewrite, compact and expire the lake before publishing (GH-128)
- **bundle**: Check references in SQL from the stored references and edges (GH-129)
- **bundle**: Check profiles for publish, receive and open, with a receive stamp (GH-130)
- **bundle**: The effective token covers the applied audience and each merge hook (GH-131)
- **local**: Serve many bundles from one DuckDB engine (GH-133)
- **bundle**: Publish meta.duckdb without the keys reads do not use (GH-165)

### Bug Fixes

- **release**: Skip deleting a release branch GitHub already deleted (GH-89)
- **storage**: Record a concept's core representation and a component map's representation map in artefact_ref (GH-152)

### Documentation

- Link tracker references on the docs site (GH-85)
- **design**: Add the sharded bundle catalog design (GH-136)
- **design**: Correct the statcatlib status in the sharded bundle review (GH-136)
- **design**: Sharded bundle catalog design v4 (GH-136)
- README badges; record the no-byline and install-order conventions (GH-156)
- Adopt the StatCat Suite site block (GH-143)
- **design**: An overlay may change names, applied only by fold_overlays (GH-134)
- **design**: Names stay in meta.duckdb; the labels split is shelved (GH-139)

### Features

- **bundle**: Canonical JSON text of model objects for fingerprints (GH-126)
- **bundle**: Verify remote files by Content-MD5 and reserve the manifest signature (GH-125)
- **formats**: A render version per written format, for cache keys (GH-132)
- **bundle**: Name and description texts in overlays, applied only by fold_overlays (GH-163)

### Miscellaneous

- **ci**: Split the gate into ci-fast and the bundle tier; cap the tier's threads

### Performance

- **local**: Resolve item refs past a cached lazy codelist in one batched read (GH-150)

### Testing

- Stop xdist's per-test worker rename on macOS

## [0.72.1] - 2026-10-23

### Bug Fixes

- **local**: Keep the thread's read cursor open after to_registry (GH-115)

### Documentation

- **claude**: State the commit convention and name the related repos (GH-61)
- **claude**: Add the suite writing-style rules (GH-58)
- Rename 105 headings to the writing-style rules (GH-84)
- Fail the docs build on a link to a missing anchor
- **claude**: Rewrite CLAUDE.md to its writing-style rules (GH-84)
- Rewrite the index and tutorials to the writing-style rules (GH-84)
- Rewrite the cookbook to the writing-style rules (GH-84)
- Rewrite upgrading.md to the writing-style rules (GH-84)
- **design**: Rewrite registry-and-catalog.md to the writing-style rules (GH-84)
- **design**: Rewrite six small design docs to the writing-style rules (GH-84)
- Describe sdmxlib as SDMX for Python: structures, reference metadata and observation data
- **design**: Rewrite three more design docs to the writing-style rules (GH-84)
- **design**: Rewrite query-tree-paths.md to the writing-style rules (GH-84)
- **design**: Rewrite performance.md to the writing-style rules (GH-84)
- **design**: Rewrite query-language-examples.md to the writing-style rules (GH-84)
- **design**: Rewrite data-plane-query.md to the writing-style rules (GH-84)
- **design**: Rewrite query-language-evidence.md to the writing-style rules (GH-84)
- **design**: Rewrite query-pushdown.md to the writing-style rules (GH-84)
- **design**: Rewrite query-language.md to the writing-style rules (GH-84)
- **design**: Rewrite mutation-evidence.md to the writing-style rules (GH-84)
- **bundle**: Write the bundle format specification (GH-98)
- Remove issue references from the user docs (GH-85)
- **model**: Remove issue references from rendered docstrings (GH-85)
- **query**: Remove issue references from rendered docstrings (GH-85)
- Remove issue references from the remaining rendered docstrings (GH-85)
- Archive the GitLab tracker in history/gitlab (GH-85)

### Miscellaneous

- **bundle**: Regenerate the shipped manifest schema after a docstring edit (GH-85)
- Drop stale config, comments and GitLab-era wording (GH-59)
- Verbatim Apache-2.0 LICENSE, PEP 639 metadata, issue tracker link (GH-60)
- Gate question headings and banned phrases (GH-84)

### Testing

- **bundle**: Fix the spec guard's lint findings (GH-98)
- Keep the rendered docstrings free of bare issue references (GH-85)

## [0.72.0] - 2026-10-23

The bundle as a published, checkable artefact (GH-56). See `docs/upgrading.md`.

### Breaking Changes

- **bundle**: sdmxlib owns `bundle.manifest.json`. `LocalRegistry.bundle` reads it when present, and a file there that is not sdmxlib's (a builder's own, without `format_version`) is refused with `sl.ManifestError`: republish the bundle with `sdmxlib.bundle.write_manifest`. A manifest on another store schema is refused with `sl.StoreSchemaError` before `meta.duckdb` is opened

### Features

- **bundle**: `write_manifest` publishes a bundle: a fresh `token` per publication (what caches key on), a sha256 per file, observation counts per dataflow, the store schema version; `bundle(require_manifest=)` and `LocalRegistry.manifest` (GH-66)
- **bundle**: `check_bundle` checks a bundle against its manifest and itself: files, the DuckLake catalog, bindings, and the structural closure (GH-67)
- **bundle**: `fetch_bundle` lands one dataflow from an SDMX REST source as a published bundle, narrowed by SDMX key and period, its provenance in the manifest (format 1.1) (GH-68)
- **testing**: `sdmxlib.testing.synthetic_bundle` builds conforming bundles of any shape from a seed; `profile_bundle` reads the shape of a real one (GH-69)
- **bundle**: annotation overlays: `apply_overlays`, `effective_token` and `fold_overlays` change display annotations without a rebuild (GH-70)
- **cli**: `sdmxlib-cli`, a separate package released with sdmxlib at the same version: `sdmxlib bundle check` and `sdmxlib bundle fetch` (`uv tool install sdmxlib-cli`) (GH-67, GH-68)

### Bug Fixes

- **local**: A bundle opened twice in one process attaches its lake once, instead of failing with "database with name "lake" already exists"

### Documentation

- **upgrading**: sdmxlib owns `bundle.manifest.json`

## [0.71.0] - 2026-10-22

### Breaking Changes

- **storage**: Opening a store that holds artefacts on another store schema version raises the new `sl.StoreSchemaError` instead of emptying it (GH-57). From 0.68 to 0.70.1, `LocalRegistry` and `LocalRegistry.bundle()` dropped and rebuilt the schema on a version mismatch, so a bundle built by 0.67 (schema 2.19) lost every artefact the moment a newer sdmxlib (schema 2.48) opened it, even to read, and the sdmxlib that built it then read it empty too. A cache that can be fetched again opts back in with `LocalRegistry(path, rebuild=True)`; `bundle()` never rebuilds; an empty store or a new file is created or migrated as before. `ReadOnlySchemaError` is now a `StoreSchemaError`
- **storage**: Stores and bundles written by sdmxlib 0.67 or earlier must be rebuilt from their source to be read by 0.68 or later; the store schema moved from 2.19 to 2.48 in 0.68.0, which its changelog did not say. See `docs/upgrading.md`

## [0.70.1] - 2026-10-22

### Bug Fixes

- **api**: `RestRegistry.obs()` asks each provider for CSV the way it answers: Eurostat refused the old `Accept: text/csv` with 406, so no observations could be fetched from it, and BIS answered it with SDMX-ML, which was read as CSV. The media type is per provider (`ProviderInfo.csv_media_type`; ECB's is `text/csv`), else the SDMX-CSV the API version defines, and `RestRegistry(csv_media_type=)` overrides it. A response that is not CSV is refused (GH-50)
- **api**: `RestRegistry.obs()` with an unpinned dataflow URN fetches at the version the dataflow resolved to: BIS and OECD refused `latest` in a data URL with 400 (GH-51)

### Documentation

- **query**: Say why pivot returns a DataFrame
- Pinaxlib is statcatlib, and its schema is statcat.*

## [0.70.0] - 2026-10-22

### Breaking Changes

- **storage**: Move to DuckDB 2.0. A store this version writes cannot be opened by sdmxlib 0.69.x or DuckDB 1.5; a store 0.69.x wrote opens here
- **deps**: Require the latest runtime dependencies: duckdb >=2.0, polars >=2.0, pyarrow >=26, msgspec >=0.22, lxml >=6.1.3, typing-extensions >=4.16 (GH-33). msgspec <0.22 could not import sdmxlib on Python 3.14

### Bug Fixes

- **query**: An observation column whose DSD declares a `Date`, `GregorianDay`, `DateTime`, `Time` or `Boolean` facet is parsed from its text. Every typed result over one failed with "does not fit its component's type", from polars 2.0 for dates and always for the rest
- **formats**: `parse` raises the new `sl.SdmxErrorMessage`, carrying each `(code, text)`, on an SDMX error message instead of reading it as an empty message (GH-31)
- **formats**: Read SDMX-JSON 1.0's attribute and format spellings: `none`, `primaryMeasure`, `textFormat` (GH-30)

### Documentation

- GitHub issues are written GH-N; a bare #N means GitLab

### Performance

- **storage**: Parse the hottest store reads once (GH-39)
- **storage**: Parse the DSD's own reads once too (GH-39)

### Testing

- The fork probe reaps its own hung child (GH-34)

## [0.69.1] - 2026-10-21

### Bug Fixes

- SchemaInspector queries on the thread's own handle
- Cap duckdb below 2

### Miscellaneous

- Describe the lockfile's mirror generically
- Make GitHub the project's home

## [0.69.0] - 2026-10-21

### Breaking Changes

- **query**: A predicate belongs to the relation it was built from
- **model**: A time dimension always has a format
- **model**: A time or measure dimension needs a concept
- **json**: SDMX-JSON data writers take no default language
- **data**: A Dataset labels as a query does
- **query**: Frame is Select
- **query**: An observation result is typed from its DSD
- **registry**: Scan_csv reads a file as an observation query
- Retire reg.data(), DataQuery, sl.dim and Dataset
- Observations() is obs()
- **model**: A node's id where its path belongs is refused
- **registry**: A REST filter nothing narrows is refused
- **model**: An attribute's attachment is required
- **query**: An observation column knows what it holds
- **data**: A measure the DSD leaves untyped is read as its values say

### Bug Fixes

- Every public signature evaluates at runtime on 3.14
- **query**: A grouped aggregate honours where=
- **local**: A store's constructor refuses a connection by name
- **model**: A sentinel on an enumeration or coding format is refused as built
- **api**: AncestorMap.ancestors() returns the public SqlRelation
- **query**: Misuse is refused naming the fix, not by DuckDB
- **binding**: A binding from a DSD maps the measure dimension

### Documentation

- Rewrite llms.txt and llms-dsl.txt, and execute them
- Bring every page up to date with v0.68

### Features

- **api**: Export the exceptions the docs tell callers to catch
- **query**: An observation query exposes its structure
- **query**: An observation query sinks to Parquet, CSV and SDMX-JSON
- **query**: An observation query validates its values
- **query**: An observation query pivots wide
- **registry**: Scan_json reads an SDMX-JSON data message as an observation query

### Miscellaneous

- Name downstream systems by role, not by internal name

## [0.68.0] - 2026-10-20

### Breaking Changes

- A version a format cannot carry is refused with ValidationError
- A "latest" reference is refused in SDMX-ML 2.1 too (#233)
- Finality is derived from the version; 2.1's isFinal is kept as legacy_is_final (#420)
- Versions only SDMX 2.1 accepts are refused at ingest, unless rewritten (#420)
- Drafts are left out of SDMX-ML 2.1, with what references them (#420)
- What an SDMX-ML read cannot hold is recorded, never dropped silently (#422)
- A DSD holds SDMX 3.0's component additions (#422)
- SDMX-JSON records what it cannot hold; an excluding value set is refused (#422)
- A cube region value set can exclude its values (#422)
- A cube region's values and value sets carry their qualifiers (#422)
- Model SDMX 3.x ValueList; a representation may enumerate by one (#422)
- Annotation URLs, sentinel values and time range validity are held (#422)
- Maps are N:M (#422)
- A constraint attaches to several artefacts (#422)
- A 2.1 metadata target holds all its target objects (#422)
- Drop the fields no SDMX format carries (#419)
- Add refuses what no SDMX format can write (#419)
- Readers refuse what add would, and RestRegistry reads on (#419)
- **json**: Check SDMX-JSON formats, and write what they require — #496
- **model**: Refuse a bad id, agency id or version as it is set — #492 stage 1, part 1
- **model**: A name is required, and refused blank as it is set — #492 stage 1, part 2
- **model**: Refuse a zero facet bound or an unbounded time range as it is set — #492 stage 1, part 3
- **model**: Refuse an empty measure relationship as it is set — #497
- **storage**: A store read refuses an artefact add would refuse — #492 stage 1, part 4
- **model**: A Ref is frozen and finds its target on access — #492 stage 2, part 1
- **model**: Every model class is frozen — #492 stage 2, part 2
- **model**: Every whole-artefact rule runs as the artefact is built — #492 stage 2, part 3

### Bug Fixes

- A reference's version is checked against the target format (#429)
- A code whose parent SDMX-ML 3.0.0 cannot name is refused for 3.0 (#432)
- **bench**: Sweep census stops counting schema defaults and empty elements as lost
- LocalRegistry keeps a constraint's data_keys (#437)
- LocalRegistry keeps a component's enumeration_format (#438)
- Every model datetime is held tagged UTC, so a parsed artefact equals its stored self (#440)
- The store keeps every item's uri, value-map validity, level annotations and Agency.parent (#442)
- A 2.1 HierarchicalCodelist in the alias form reads whole (#434)
- LazyHierarchy.materialize() keeps every node's annotations (#443)
- A time dimension's textType must be a time type (#431)
- A reference to a class the target cannot reference is refused (#430)
- **bench**: Sweep census counts a refused write as read, not as lost
- SDMX-ML 3.x writes and reads a hierarchy's levels as a chain (#422)
- An SDMX-ML 2.1 element census, and the misreadings it found (#422)
- Closed-world check refuses a child a restriction prohibits (#422)
- A dimension position may skip a number, not contradict order (#449)
- **bench**: A counted finding's examples leave its sweep key (#450)
- SDMX-JSON writes a wildcarded extension member as the codes it matches (#451)
- **sdmx_json**: Name the structure schema in meta, so pysdmx reads our JSON (#465)
- **sdmx_json**: Cite schemas at json.sdmx.org, where SDMX publishes them
- **sdmx_ml21**: A ContentConstraint without @type is Actual, as the schema defaults (#475)
- **sdmx_ml**: Record what a read assumes, refuse what it cannot assume (#474)
- **sdmx_json**: Refuse the entry, not the document; record what a read assumes (#474)
- **model**: Hold a constraint's keys in key sets, each included or excluded (#479)
- **sdmx_ml21**: A reference without a version names 1.0, as the schema defaults (#476)
- **formats**: A component without an id takes its concept's, as the schema says (#477)
- **sdmx_ml**: Refuse an artefact holding an attribute its schema allows nowhere (#446)
- **sdmx_ml**: Refuse what the frame around the artefacts holds that the schema allows nowhere (#447)
- **validation**: A name blank in any language is refused (#452)
- **validation**: A parent_id names an item of its scheme, and no chain loops (#453)
- **validation**: Name an XML-forbidden character before calling a name blank (#452)
- **validation**: A series attachment names the DSD's dimensions, a group one its groups (#454)
- **validation**: A hierarchical code's level is one of its hierarchy's, never above its depth (#455)
- **sdmx-json**: Carry the dataflow's annotations in data messages
- **fixtures**: The N:M shape maps to codes its codelists hold, at the arity it declares (#457)
- **tools**: Credit import-time mutants to the tests that can see them (#458)
- **formats**: Read xs:boolean one way, 1 and 0 included (#458)
- **tools**: Mutate code that runs at import, and book its breakage as a kill (#458)
- **formats**: The 3.x reader reads 3.x; refuse a dangling level (#458)
- **sdmx_json**: `prepared` states its time zone
- **validation**: Validate a message by checking its artefacts — #492
- **formats**: Read a node naming an undefined level with no level, and record the loss (#501)
- **query**: A version min/max through a fan-out answers instead of refusing (#324)
- **tests**: The fold oracles keep a Hangul syllable whole, as strip_accents does (#494)
- **model**: A later codelist extension wins a code clash (#486)

### Documentation

- The building tutorial pins its external references' versions
- The hierarchies page's fixture gives every node its code
- The last three LOSSES rows are declared losses (#422)
- **bench**: The BIS corpus is 105 codelists and 9,716 codes
- **bench**: What the scale tier found on main after the M22 fixes
- Say what a JSON-read message holds until lost is read, and how to release it (#473)
- A 2.1 reference without a version names 1.0 (#476)
- **tutorial**: A series attribute names its dimensions (#454)
- A hierarchy's broadest level comes first; the root is not unlevelled (#455)
- **hierarchies**: Say how SDMX reads a level chain (#455)

### Features

- **bench**: Registry sweep — parse, store and project live registries (%20)
- **bench**: Sweep analyses large documents in chunks; absorbs Eurostat's quirks
- **bench**: Sweep runs documents in parallel, sized to what the machine has free
- **bench**: Sweep analyses chunks of one document in parallel
- Cube regions hold time ranges and component value sets (#433)
- Availability puts an attribute in the region's components (#433)
- Readers refuse per artefact, and parse() reports every refusal (#435)
- SDMX-ML readers refuse an artefact holding an element the schema allows nowhere (#436)
- Nested items are keyed by path, not leaf id (#439)
- The store resolves every item ref, 2.1 names hierarchy containers (#439)
- Model SDMX 3.x geographic codelists (#422)
- SDMX-JSON reports every key its structs skip; a JSON census (#422)
- Annotations on component lists, groups and 2.1 target objects (#422)
- Annotations on maps, value mappings, regions and keys (#422)
- External references and partial item schemes (#422)
- A format's sequence and time facets; a concept's enumeration format and ISO reference (#422)
- The smaller fields the attribute census found (#422)
- The last attribute drops the attribute census found (#422)
- A data key's components (#422)
- A structure map's date and fixed-value maps (#422)
- SDMX-ML 2.1's own DSD constructs are held (#422)
- SDMX 3.x's com:Link is held (#422)
- What SDMX-JSON's links say is held (#422)
- SDMX-ML 2.1's representation mappings are held (#422)
- A single 3.x measure is written to SDMX-ML 2.1 as OBS_VALUE (#421)
- An extending codelist is written to SDMX-ML 2.1 with what it inherits (#421)
- 2.1 hierarchies are named for their codelist; HCL and HA left out where absent (#421)
- A 2.1 map is named for its structure set; 3.x leaves the set out (#421)
- 3.1 drops a release calendar as a declared gap; AttachmentConstraint conversion declared (#421)
- Model SDMX 3.1's AvailabilityConstraint; an Actual constraint that fits is written as one (#421)
- A 3.x MSD is written to SDMX-ML 2.1 with a marked reporting layer (#421)
- A 2.1 metadataflow is given the targets 3.x requires, derived from its MSD (#421)
- Metadata providers and provision agreements are written to SDMX-ML 2.1 as 2.1 provisioned metadata (#421)
- An attribute's usage and relationship convert across every format (#421)
- Model OrganisationSchemeMap in every format, the store and the query language (#448)
- Uri is a query path on every relation that stores it (#444)
- **bench**: Record what FMR makes of our documents (#457)
- **model**: Model DataConsumerScheme and OrganisationUnitScheme (#469)
- **model**: Warn on IM rules no wire schema enforces (#481, #482, #491)
- **model**: Read and write a message's header (#480)
- **formats**: Write the minimal spelling, and hold what a default means (#503)

### Miscellaneous

- **bench**: Sweep baseline for six registries (%20)
- **bench**: Sweep baselines re-run with the corrected census
- **bench**: Sweep baselines re-run over milestone 20's fixes
- **bench**: Sweep baselines re-run over reader refusals (#419)
- **bench**: ESTAT sweep re-run over gapped dimension positions (#449)
- **bench**: Sweep summaries re-run over example-free keys (#450)
- **bench**: IMF sweep re-run over the 2.1 measure rename (#421)
- **bench**: BIS/ECB/OECD/SDMX/IMF sweep re-run over the hierarchy conversion (#421)
- **bench**: OECD/BIS sweep re-run over the AvailabilityConstraint conversion (#421)
- **bench**: IMF/BIS/OECD/SDMX sweep re-run over the 2.1 MSD layer (#421)
- **bench**: BIS/IMF/OECD/SDMX sweep re-run over metadataflow target derivation (#421)
- **bench**: BIS/ECB/IMF/OECD/SDMX sweep re-run over the attribute conversions (#421)
- Sweep-delta compares against main by default
- **tools**: Port mutmut_forksafe to mutmut 3.8's fork server
- **deps**: Widen uv_build pin to >=0.13.0,<0.14.0
- **deps**: Pyrefly 1.4, src/ and bench/ at zero
- **deps**: Ruff 0.17
- **deps**: Pydoclint 0.11
- **bench**: Install pysdmx's json extra with the compete group

### Performance

- **sdmx_ml**: Read no links from 2.1, and no QName per code (#463)
- **codelist**: Index codelists for a wildcard only when there is one (#462)
- **formats**: Work out what a format cannot hold once per write (#464)
- **sdmx_json**: Find a read's losses when they are asked for (#461)
- **sdmx_json**: Stop paying per item for work an item does not need (#466)
- **sdmx_json**: Build nothing per item that has no link to write or check (#462)
- **sdmx_json**: Read every component's codes in one batch per kind (#441)
- **storage**: Read an artefact's annotations by its indexed column (#426)
- **sdmx_ml**: Name each assumption's path rather than search every artefact for it (#474)
- **model**: Check a plain name with one regex match a language — #492
- **storage**: Read the spine and annotation URLs without correlated subqueries

### Refactoring

- **tests**: One comparison for every external oracle (#457)

### Testing

- **bench**: Sweep tests skip where mutmut has no bench/
- The wire gate over populated artefacts (%20)
- SDMX-JSON 1.0 vendors no metadata schema (structure is vendored now)
- **bench**: Q.hcode's construction budget absorbs #440's two converter calls
- An element census finds what SDMX-ML 3.x readers drop unrecorded (#422)
- An attribute census finds what SDMX-ML readers drop unrecorded (#422)
- The accent rungs of both oracles fold case with lower, as SQL does
- **schemas**: Vendor the SDMX 3.1 information model as text (#456)
- **validation**: A direct test for the provision-agreement and cube-region checks (#456)
- An information-model rule census, guarded both ways (#456)
- FMR 12.4.2 as an independent oracle, replayed in ci (#457)
- Pysdmx 1.20.0 as the SDMX-ML 3.1 oracle, replayed in ci (#457)
- Kill gaps.py's mutation survivors, triage the rest (#458)
- The field census compares text, which it never had (#458)
- Kill the 2.1 reader's mutation survivors, triage the rest (#458)
- Kill the 2.1 writer's mutation survivors, triage the rest (#458)
- Kill the 3.x writer's mutation survivors, triage the rest (#458)
- Kill sdmx_ml/_common.py's mutation survivors, triage the rest (#458)
- Halve the unit tier's cost without changing what it checks
- Kill sdmx_json/_structure_ingest.py's mutation survivors, triage the rest (#458)
- Kill sdmx_json/writer.py's mutation survivors, triage the rest (#458)
- **bench**: Find the bundle the #492 rules accept
- **query**: Pin _window's gaps and delete its dead n_unique entries (#324)

## [0.67.0] - 2026-10-08

### Bug Fixes

- **model**: Every Ref field wraps an SdmxUrn and refuses URN text — #418
- **json**: The structure writer refuses a version its schema cannot carry — #417
- **validation**: Organisation-scheme version is 1.0 in every format — #416

### Miscellaneous

- **test**: Run the unit tier in parallel with pytest-xdist

### Performance

- **storage**: Read each artefact's spine once, and its name and description together — #426

## [0.66.1] - 2026-10-07

### Bug Fixes

- **formats**: Convert data batches with pl.from_arrow again — #427
- **storage**: Clear declared targets when re-adding a Metadataflow or MPA — #428

## [0.66.0] - 2026-10-07

### Bug Fixes

- **types**: Return-widening audit — two declarations corrected, and a guard for the shape
- **types**: A URN parsed from text is SdmxUrn[object]; parse on the class to type it — #399

### Miscellaneous

- Pyrefly is the only type checker; retire basedpyright — #425 step 4

### Testing

- Narrow Optional attribute access with present() — #425 step 1
- Type the test suite for pyrefly — #425 step 2
- One erase helper for Plan roots, stub packages, last misuse lines — #425 step 3

## [0.65.0] - 2026-10-07

### Bug Fixes

- **local**: Refuse a series-attributes sidecar that is not unique on its join keys — #412
- **polars**: Give validation_report and Dataset.pivot a stable order
- **query**: ObsQuery.col() declares Untyped, so SDMX-REST's co/nc/sw/ew are visible — #413

### Features

- **query**: Query.agg and sl.len() — several aggregates over a whole query in one scan — #414

## [0.64.0] - 2026-10-06

### Bug Fixes

- **formats**: The SDMX-JSON data writer reads the codes a message observed — #410
- **query**: Time columns compare instants, whatever zone the literal or session is in — #415

### Documentation

- Binding cost is pandas' absence, not DuckDB's speed — #411
- Cast OBS_VALUE before aggregating it — polars 2 refuses a string mean

### Miscellaneous

- **deps**: Pin basedpyright to 1.39.9 — pyright 1.1.412 regression

### Performance

- **query**: Is_in binds its set as one list parameter, = ANY(?) — #411

## [0.63.0] - 2026-09-28

### Bug Fixes

- **typing**: Ref is covariant — eight Any that were never needed

### Features

- **model**: Ref_to on every item-bearing scheme — #407
- **polars**: Coded_as="string", so validate can actually report — #408
- **csv**: Scan_csv can use the structure the file names — #409

## [0.62.2] - 2026-09-28

### Bug Fixes

- **api**: A written artefact states its URN, and get() takes expect= — #406

## [0.62.1] - 2026-09-28

### Bug Fixes

- **model**: Validate_references resolves item and version-less refs — #404
- **model**: An item URN resolves to the item, at every layer — #405

### Documentation

- **typing**: #399 is a checker deviation, not an overload trade-off

### Refactoring

- **storage**: Item → owner comes off the item class, not a table — #405

## [0.62.0] - 2026-09-23

### Bug Fixes

- **local**: The data plane was unreachable on a real bundle — #387
- **validation**: Walk refs by class shape, not by a hand-listed descent — #148
- **model**: Resolve Refs held in a plain list or tuple — #392
- **model**: All_artefacts() is every slot, and storage says why it refuses — #394
- **model**: The four get()s take the same two things — #370
- **local**: Get() declares the lazy classes it returns — #397
- **local**: Refuse a store whose scans lose rows, and move to duckdb 1.5.5 — #400
- **model**: CodelistLike — one declaration for the eager and lazy codelist — #398
- **model**: Every immutable-collection field converts what it is given — #371

### Documentation

- **hierarchies**: Intersect two subtrees in the engine — #375
- **query**: Record why is_in still binds one placeholder per value — #301
- **discovery**: Document splicing a compiled query into your own SQL — #393
- A guard has to stay able to fail, and eight that had stopped — #403

### Features

- **query**: Order_by(None) declines the total order — #389
- **storage**: Store the two SDMX 2.1 grouping containers — #395
- **query**: Collect() returns the artefact, not object — #396
- **storage**: Storage kinds for the three remaining maps — #395

### Miscellaneous

- **claude**: Drop dead Write() ask rules from settings
- **storage**: Delete a dead istring converter — #154

### Performance

- **storage**: Share the empty istring and the empty Annotations — #377
- **storage**: Collect() looks a level up instead of rebuilding one — #377
- **storage**: Let DuckDB serialise the label maps, not materialise them — #380
- **query**: Collect(annotations=False), refused where it cannot be honoured — #381
- **model**: Decide once per class which fields can hold a Ref — #376
- **registry**: Resolve the item refs asked for, not their whole scheme — #378
- **storage**: Stop materialize building a Level per node to discard it — #154
- **model**: Three fixes in the ref-walk and assignment path — #383 #384 #154
- **query**: Collapse the ancestor EXISTS to a containment test — #349
- **query**: Emit the sidecar join only where a column reads it — #388
- **local**: Bound the resolver cache in items, not entries — #386
- **local**: Derive an item's parent scheme URN once per scheme — %18
- **storage**: Build item URNs once per artefact, not once per item — #139
- **storage**: The cascade runs only the deletes its type can have rows for — #144
- **model**: _by_type is keyed by URN, like _store — #138
- **storage**: The cascade finds annotations by an indexed column — #145

### Refactoring

- **formats**: One v3 reader for 3.0 and 3.1 — #346 option 1, reader half
- **formats**: One v3 writer, and the gap 3.1 was hiding — #346

### Testing

- **bench**: Benchmark against a real bundle, and make the skip audible — #379
- **bench**: Replace %18's unreachable 5x criterion — #382
- **bench**: Replace %18's 1 s / 300 MB criterion with a per-item budget
- **bench**: Read a real bundle's observations — #391
- **bench**: Put the bundle tier's assertions in `just ci` — #390
- **formats**: The fork guard now watches module-level data too — #346
- **types**: Basedpyright over integration, docs and bench — #347
- **types**: Basedpyright over tests/unit — #347
- **bench**: The bundle tier watches the write path — #140
- **bench**: The construction tax is a count, not a clock — #401
- **dev**: A docstring gate with three arms, all at zero — #374
- **query**: Mutation installment 2 — the two discriminator clauses, and a dead runner
- Anchor every test to repo.ROOT, and guard the spelling that got past #252 — #402

## [0.61.0] - 2026-08-25

### Breaking Changes

- **storage**: An absent reference is NULL, not the empty string
- **query**: Where= on every aggregate — collect some of the fan-out — #373

### Bug Fixes

- **tooling**: The index guard cannot scan its own fixtures
- **docs**: The upgrading guide's new blocks run
- **query**: Where= takes one predicate, and says why — #373

### Documentation

- **upgrading**: Bring the guide to 0.61

### Features

- **query**: An association reaches the component it binds — #372
- **query**: Q.hierarchy_applicability — the resolution rule, stated once — #372

## [0.60.0] - 2026-08-24

### Breaking Changes

- **model**: Drop Attribute.related_measure — #360
- **model**: The collections are honestly unhashable — #290

### Bug Fixes

- **formats**: Validity dates on eight maintainables per version; declare the HierarchicalCode name
- **sdmx-ml 2.1**: Annotations on hierarchies, their nodes, and the four map types
- **formats**: DimensionConstraint in 3.1, a Level's uri in JSON, MSD layers declared
- **formats**: A Group's and a Category's uri; declare that an Agency has no parent
- **sdmx-ml 2.1**: The last of #355 — four defects fixed, two declared
- **api**: Every type in a public signature is importable — #299
- **json**: Emit a value's parent in data messages — #365
- **formats**: A <Ref> without @package is read, not dropped — #240
- **bench**: The concurrency bench had rotted to an ImportError

### Documentation

- A tutorial for the query language, beginner to advanced
- A tutorial for querying observations
- **upgrading**: Bring the guide up to 0.60

### Features

- **json**: Carry annotations in data messages — #366
- **model**: Model AnnotationValue, which was read and dropped — #368
- **model**: Model MetadataProvider, so the MPA's provider urn resolves — #315

### Testing

- **formats**: Split the register into declared limits and real defects
- **fixture**: Keep the <xs:choice> sweep #359 asked for
- **tooling**: Gate dead suppressions, and type-check tests/support — #347
- **formats**: Say where the 3.0/3.1 fork differs, and close the drift — #346

## [0.50.0] - 2026-08-20

### Breaking Changes

- **reader**: Reject class-mismatched references at the read boundary
- **formats**: Validate on serialise by default; refuse measure-less 2.1 DSDs
- **validation**: Require a name on every NameableArtefact
- **storage**: Delete ingest_registry — dead since it was written
- **lint**: Turn ANN401 on everywhere; one scoped noqa replaces 3 directory ignores
- **dsl**: Label folding is opt-in, and both DSLs have it (#255)
- **dsl**: One generic predicate AST for both query DSLs (#267)
- **dsl**: Rename to ancestor_at, make self-inclusion an explicit flag
- **dsl**: Make select/group_by lazy, referenced by object
- **typing**: Delete the AnyRef alias, and teach the gate to follow aliases
- **dsl**: Limit composes as a cap, plus the three missing algebraic laws
- **query**: No implicit execution in the four DSLs
- **api**: Query[T] loses the refinement surface that never refined
- **query**: Retire MetadataValueQuery — the first DSL onto the new one
- **query**: Tree relationships, and composite edges to carry them
- **query**: Trim the hop that only recovers a key the row already stores
- **query**: The escape hatch is a terminal, not a step
- **query**: Node.level as an edge, and an inventory that finds the next one
- **query**: A foreign key an edge covers is storage, not API
- **query**: Name every accessor after its SDMX class
- **query**: Provision_agreement.data_provider pointed at the wrong relation
- **query**: Constraints and hierarchy associations — #308 by layout, not machinery
- **query**: Retire ArtefactQuery — the first of the three DSLs to go
- **query**: Count() comparisons in filter position; none() withdrawn
- **query**: Refuse every operator that would silently answer for us
- **query**: Retire CodeQuery and HierarchyNodeQuery — the DSLs are gone
- **query**: The representation surface, and the layout that made it drift
- **model**: Concept.parent — the column existed, the feature never did
- **storage**: Contacts belong to an organisation, not an agency
- **query**: The path language over REST, and reg.query(T) retired
- **data**: The data plane takes no SQL text
- **rest**: The key's shape depends on the API version, so the version is a parameter
- **model**: .urn is a property; urn_for builds one
- **query**: An observation result is named by component id
- **api**: One get(), with resolution depth as a parameter
- **design**: Step 5's alias deletions do not survive the evidence
- **local**: A registry answers for observations, not only artefacts
- Delete FederatedCatalog — a registry is the whole surface
- **formats**: Writers take (dsd, dataflow_ref), not a binding
- **api**: A `latest` URN is a pointer, not a cache key
- **api**: Sl.Registry -> sl.LocalRegistry, materialise_to= -> store=
- **query**: Refuse a relation spliced across two databases
- **api**: Unreachable raises and names itself; absent returns None
- **query**: N_unique counts a null as a value, as polars does
- **api**: The session records how completely a URN resolved, not whether
- **typing**: List[object] for decoded cells, and warnings fail the gate
- **query**: The anti-join was empty, and version.max() said 1.9 > 1.10
- **query**: Edges name their target, so file order is no longer API
- **query**: Union across two databases is refused, as intersect already was
- **query**: Project the accessor's name, and add alias() to rename one
- **query**: [] for an empty fan-out, eager to-many refusal, ordered aggregates
- **json**: SDMX-JSON no longer carries isFinal

### Bug Fixes

- **typing**: Make SdmxUrn[T] covariant; annotate empty-container fallback
- **api**: Stop HttpxOptions narrowing params/cookies below httpx
- **typing**: Close the leaky `-> Any` returns; guard URN-text ref resolution
- **formats**: Validate emitted XML in the property guard; fix 5 conformance bugs
- **docs**: Name the artefacts in tutorial and cookbook examples
- **typing**: Narrow the writer dispatch tables from Any to Callable
- Route messages on the envelope, not on what the content says
- Reject XML-incompatible text at validation and the JSON read boundary
- Escape LIKE metacharacters in query filters; add DSL differential tests
- Eager hierarchy read dropped has_formal_levels; semantic test audit
- Make unserialisable DataStructures fail loudly instead of silently
- Validate() applies the id type the schema actually uses
- Organisation scheme ids are fixed by the schema; add org + hierarchy coverage
- **conformance**: Close all 24 pairs that serialised to invalid documents
- **validation**: Apply NCNameIDType only where the schemas do
- **sdmx-ml 2.1**: Emit the TimeDimension position
- **sdmx-ml 2.1**: Read MetadataStructures instead of discarding them
- Carry enumeration_format in every format, not just 2.1
- **model**: DataConstraint carries a DataKeySet
- **dsl**: Compile annotation predicates as EXISTS, not JOIN (#254)
- **rest**: An empty OR-set matches nothing, in both directions (#256)
- **dsl**: Is_in rejects a bare string instead of iterating it (#261)
- **typing**: Close the Any enforcement gap the docs assumed was closed
- **dsl**: Reject a literal the column cannot hold (#272)
- **session**: Keep cursor_for off the public surface, and say what open_sessions counts
- **query**: Case is a rung on the fold ladder, not the floor of it (#222)
- **validation**: Refuse a versionless reference on 3.0/3.1/json (#233)
- **validation**: Audit every xs:unique, and close the one gap it found (#231)
- **metadata**: Extend conformance coverage to MetadataMessage, and fix what it found (#232)
- **validation**: A MeasureDimension is 2.1-only and must not vanish quietly (#305)
- **sdmx-ml**: A bad constraint role is a conformance error, not a ValueError
- **query**: Parenthesise union branches so a sliced operand parses
- **query**: Order versions numerically — 1.9 before 1.10 (#311)
- **model**: Eight significant version parts, not three — 1.2.3.4 tied with 1.2.3.9
- **model**: Classify version compliance, and refuse it at the writer (#319)
- **storage**: Refuse a bare item where a Ref is declared (#279)
- **storage**: Preserve the instant in a zoneless TIMESTAMP column (#321)
- **storage**: Materialize() answers what the proxy already knew (#322)
- **storage**: Read the spine from one place, not nineteen (#320)
- **storage**: Persist Dataflow.dimension_constraint (#323)
- **storage**: Persist codelist extensions, constraint schedule, level facets (#160)
- **tools**: Run mutmut's parent-side test phases in a forked child (#314)
- **query**: A windowed count counts values, not rows (#304 triage)
- **data**: Refuse a second statement in a composed data-plane query (#297)
- **query**: A column whose type nothing states, and two window bugs (#328)
- **data**: Labelling silently did nothing, and observations now project by id
- **query**: The two data capabilities differ on time, not only on attributes
- **api**: RestRegistry states a thread-safety contract, and meets it
- **tests**: Re-measure value_set; DuckDB binds 25x faster than documented
- **local**: Name the unattached catalog instead of leaking a binder error
- **query**: A REST query answers from its own fetch, not from the store
- **query**: Route a metadataset request to /metadata, not /structure
- **query**: A projected timestamp carries its zone, as the artefact's does
- **formats**: SDMX-ML 3.1 stops dropping what it never learned to carry
- **ml31**: The 3.1 writer was dropping ten kinds of annotation
- **formats**: Is_final — stop emitting it where forbidden, read it where it exists
- **model**: Wire MetadataProvisionAgreement into StructureMessage
- **formats**: Validate what the census writes — 30 conformance errors, four real

### Documentation

- **claude**: Note the just pyrefly implicit-any guard in the typing section
- **reader**: Record the ValueList caveat on the codelist-ref witnesses
- **typing**: Record the measured reason for SdmxUrn's UP046 noqa (#201)
- **storage**: Document the lazy facade properties; removes 20 D102 noqas
- **pyrefly**: Correct the unused-type-ignore rationale (setting unchanged)
- Adopt a written public/private rule; retire SLF001 (#207)
- **formats**: Explain what c/s/m qualify
- The JSON parse boundary is settled, not pending
- Reference the filed issue number (#225, not the assumed #226)
- Reference the filed issue number (#226)
- Reference the filed issue number (#234)
- **claude**: Record the differential-oracle testing discipline
- **dsl**: Correct the reason the class hierarchy is not yet shared
- **design**: Record the IR decision for the query DSLs (#273)
- **sql**: Say why each CompileContext field is dormant, and pin the live one (#268)
- **design**: Record what #280 measured about naming and joining relations
- **design**: The query model belongs in its own namespace, not on the domain classes
- **design**: The path machinery is cheap, and it collides with Ref navigation
- **design**: To-many resolves for filters and strengthens the design; projection does not
- **design**: Fan-out, the array-agg refusal, and every consumer shape checked
- **design**: Naming collides with the REST surface; fan-out N+1 is the real client shape
- **design**: One language, several backends — and supersede the no-IR decision
- **design**: Nothing is reachable by one path, so the path must be stated somewhere
- **design**: Write the query DSL out as code, and let real rows correct it
- **design**: Strict laziness retires Query[T]; the row kind keeps the entries apart
- **design**: 0-of-32 was measured over tables; over types it is 23 of 33
- **design**: Form B has no ambiguity; the row kind belongs to the root
- **design**: What a row kind is for, and why the new model may not need one
- **design**: Dropping RowKind's Protocol is free; dropping the parameter is not
- **design**: The path is the proof — why a bare reference cannot be checked
- **design**: The parent-level .any() failure, with rows — and one claim walked back
- **design**: Six ways to reach a grandchild through a to-many, three prototyped
- **design**: Strictness comes from naming every edge, not from .any()
- **design**: What binds the child accessor inside .any(), and what it cannot bind
- **design**: Prototype .every() and the HOAS binder; the self-join falls out
- **design**: Write up the polars-style branch as a worked alternative
- **design**: Split the evidence out of query-language.md into its own file
- **design**: Drop the spent corrections; move rejected branches to explorations
- **design**: A cookbook for the polars-style DSL, and rename scan -> query
- **design**: Rewrite the examples doc in the polars spelling
- **design**: Hostile review — the conjunction hole, and .any() returns as a binder
- **design**: Keep the escape hatch, and a thorough what-we-cannot-express pass
- **design**: Folding is a must-keep; cross-schema and cross-plane joins answered
- **design**: Specify the five remaining expression features
- **design**: No, we are not a pipeline — but two new clauses need naming
- **design**: Add qualify(); restrict unique() to full rows
- **query**: Why artefact.agency_id is a column, measured rather than asserted
- **query**: Record the Agg.__eq__ suppressions as approved
- **cookbook**: The availability capability, and two claims that were false
- **query**: The global-rank reading is reachable by nesting, not by call order
- **design**: `.every()` on nested fan-outs is not refused — the compiler solved it
- **design**: Pushdown — and the IR §4 asked for does not need building
- **design**: REST is not a narrower DuckDB — four places the plan must bend
- **design**: Fold §9's consequences back into the shapes they invalidate
- **design**: The pass — §1, §2, §5, §6 read against §9
- **design**: Materialise or query through — the cost is per artefact
- **design**: Re-measure §12 — the first numbers were measuring a defect
- **design**: The executor is a fetch planner, and the fetch must close
- Point Request.detail at #318
- Name the version-grammar divergence at both sites (#319)
- **cookbook**: The six undocumented terminals — and a bug writing them found
- **design**: The data plane needs the language it already has (#297)
- **design**: A second consumer, and two shapes re-rooting cannot reach (#297)
- **design**: The DSD already types the columns, and three questions settle (#297)
- **design**: Registry and catalog are one concept, and the names are inverted
- **design**: Provenance is the third dispatch, and it is the one nobody wrote down
- **design**: Cut the deliberation, keep the decisions and the examples
- **design**: Observations names the relation; download is REST-only
- **design**: Query names a relation, observations constructs one
- **design**: Get is the chain's read, not a query entry
- **design**: Retrieval versus computation is a property of the plan
- **design**: The wire's three planes are not the API's split
- **design**: Metadata on a series is already data; the vocabularies compose via subquery
- **design**: Audit the surface — 12 core entries by rule, 16 in the tail
- **design**: Consolidate — three ideas, the decisions, the audited surface, eleven open
- **design**: All eleven settled, and how it lands
- **design**: Fix what a clean-room review found — two decisions were wrong
- **design**: Pushing an observation query to SDMX REST
- **design**: The bare unbounded scan is deliberate, and §5.2 now needs re-deciding
- **design**: One refusal rule for both planes — visibility, not magnitude
- **cookbook**: An ordered stream is not bounded, and chunk_rows is not the knob
- **design**: Record what implementation taught, before the record is merged
- **design**: Restore the hand-formatting in registry-and-catalog examples
- **design**: §5.16 is filed as #338, and is sharper than it was written
- **design**: Record §5.13's decision; guard cassettes against outliving tests
- **local**: Repair four docstrings the LocalRegistry rename walked through
- An upgrade guide, and repair what 44 breaking changes left behind

### Features

- **sdmx-ml 2.1**: Write and read metadataflows
- **model**: Carry EnumerationFormat alongside an enumerated representation
- **model**: Model the 2.1 container artefacts StructureSet and HierarchicalCodelist
- Convert AttachmentConstraint to DataConstraint instead of refusing
- **model**: Model the 2.1 MSD reporting layer, making 2.1 MetadataStructures writable
- **sdmx-ml 2.1**: Write StructureMaps, refusing only what cannot be derived
- **model**: Carry artefact @uri through every format
- **dsl**: Add is_in — set membership, eager or lazy (#261)
- **dsl**: Ordered comparisons on depth, and a docstring that runs (#263)
- **dsl**: Hierarchy rollup as a relation, not a Python pipeline (#274)
- **dsl**: Project and aggregate structural queries into frames
- **dsl**: Query the artefact spine — catalogue discovery
- **dsl**: Query reported reference metadata
- **dsl**: Add &, | and ~ combinators to the query DSLs (#262)
- **dsl**: Add annotations[type].exists(), and fix predicate nesting (#292)
- **dsl**: Add offset(n), with a window that narrows (#264)
- **dsl**: Canonical_key() — a stable key for a query's meaning (#270)
- **session**: One execution handle per thread, with somewhere to put its state (#300)
- **session**: Value_set — register a large is_in set instead of binding it (#271)
- **query**: Declare the edge graph, with cardinality derived not declared
- **query**: Accessors that record typed paths over the declared edges
- **query**: Fan-out — dot-through for independent children, .any() for one
- **query**: Role facets, so dsd.dimensions matches the docs
- **query**: Resolve paths to hops, and hops to a deduplicated join tree
- **query**: Compile predicates to SQL, with EXISTS for every fan-out
- **query**: Query[R] — strictly lazy, refining, with terminals
- **query**: Reg.query() — the front door, resolving real artefacts
- **query**: Select() and projection, with fan-outs collected not multiplied
- **query**: The .str folding ladder, and localised labels
- **query**: Maintainable labels, via the localized_text side table
- **query**: Annotations, and the dataflow root they exposed as broken
- **query**: Dataflow.dsd reaches the DSD's own surface
- **query**: Order_by, and the tiebreak that makes paging mean anything
- **query**: Set operations and unique(), where the principle splits them
- **query**: Window functions and qualify — the latest-version query
- **query**: Keyset pagination — paging that does not skip or repeat
- **query**: Computed columns — arithmetic and concatenation
- **query**: The raw-SQL escape hatch — reg.sql() and sl.schema
- **query**: Group_by, and the third reading of an aggregate
- **query**: Q.hierarchy and q.node — the tree relation as an ordinary root
- **query**: The reference-metadata relations, and a footgun removed
- **query**: Resolvers are per root, and q.code collects real Codes
- **query**: Canonical_key for the new language, and the collisions it found
- **query**: Categories, categorisations, and the artefact type column
- **query**: A Query is a SqlRelation, so one query filters another
- **query**: Ancestry is a path, because it was never recursive
- **query**: Q.msd, q.metadataflow and q.metadata_attribute
- **query**: Q.group and q.dsd.groups, through the GroupDimension junction
- **query**: Q.representation_map and q.value_map
- **query**: Q.contact and q.metadata_provision_agreement
- **query**: Close the ArtefactQuery parity gap, and fix a leaf the compiler skipped
- **query**: None() — the third quantifier, and a home for leaves()
- **query**: Resolve hierarchy placements, and move the resolvers off Registry
- **query**: Capability and the program a plan becomes
- **query**: The refusal rule — boundedness, not residuals
- **query**: Rebase — and the correction that it was checkable all along
- **query**: Survey REST before building it — and a defect it found
- **query**: Projection is available on REST — and REST has a join
- **query**: The planner finds the rewrite — and the survey's number falls
- **query**: Scannable roots and a per-root bound — the message, not the count
- **query**: Compute what a fetch must close over (§13)
- **query**: A Push as an SDMX REST request
- **query**: Fetch, materialise, ask locally — with the differential that gates it
- **formats**: Ask what a format cannot carry, and declare a target that refuses
- **formats**: The store is a target too — item uri is lost, and now says so
- **query**: Derive detail= from what a projection reads (#318)
- **query**: Unique() — which distinct values, not how many
- **query**: Sum, mean, min and max (#327, #297 step 3)
- **query**: A dataflow's observations as a query root (#297 step 4)
- **query**: Reach observations by dataflow URN, and name columns off the query
- **query**: A component filter narrows a typed observation query (#329 step 2)
- **query**: Stream() — Arrow batches from a typed query (#329)
- **data**: Declare and write a sort order for observations (#330)
- **query**: An ordered stream at bounded memory, by partition (#331)
- **catalog**: Dsd(flow_urn) — the structure labelling needs
- **query**: Labels as an argument on the terminal (#329)
- **catalog**: Sql() — the raw escape hatch, and why the deletion waits (#329)
- **query**: A series attribute is a column, wherever it is stored
- **model**: ComponentRole — what a backend capability can be declared over
- **query**: SDMX REST data capabilities, declared over roles
- **query**: The data scan's bound, and the provider's own refusal
- **query**: Lower an observation query onto a /data URL
- **api**: Observations over HTTP — RestRegistry.observations
- **query**: Explain() says when a query fetches, and stream() scopes its promise
- **api**: Download() asks for a format, and checks it arrived
- **storage**: Record when an artefact was fetched, not only from where
- **query**: Wire detail=allstubs through, so a projection fetches stubs
- **api**: A freshness window for the `latest` pointer, from the provider
- **api**: FederatedRegistry.get takes resolve= and partial=, translated
- **query**: Having(), and a projection you can name its own items in
- **query**: Closed vocabularies are checked, and a colliding projection is refused
- **query**: Version ranges, validity, sl.union — and two refusals in our words
- **json**: Our SDMX-JSON is valid 2.1 as well as 2.0

### Miscellaneous

- **pyrefly**: Pin pyrefly, scope to implicit-any, add just recipe
- **checkers**: Ruff 0.16, pyrefly preset=all, pinned versions
- **lint**: Allow `id` to shadow the builtin in config, not 35 times inline
- **typing**: Migrate the last 22 `type: ignore` to per-checker syntax (#195)
- **lint**: Annotate alternate-constructor locals; 28 SLF001 noqas removed (#198)
- **api**: Drop the dead wire-parameter presets and fix a stale CLAUDE.md example

### Performance

- **dsl**: Drop runtime generic subscripts from the shared refs
- **query**: Register the key set when resolving, instead of binding it
- **storage**: Skip the cascade for an artefact that is not stored (#317)
- **storage**: Bulk-insert DSD groups instead of a statement per member
- **query**: An unordered stream is bounded — 441 MB to 5 MB (#329)
- **api**: DuckDB reads the fetched CSV itself — 30% faster, 2.1x lighter

### Refactoring

- **sdmx-json**: Type _maint_fields with a Protocol + TypedDict
- **model**: Narrow read-seam Protocols so registries stop being `object`
- **api**: Type the httpx pass-through with PEP 692 Unpack
- **typing**: Type the 9 Any params that already had a concrete type
- **typing**: Type the duck-typed writer/storage params (#203)
- **typing**: Type 7 of #204's "justified" Any sites; document the 1 real one
- **model**: Route Ref resolution through a package-internal seam (#208)
- Name the stages in _serialise_key and _resolve_refs (#199, partial)
- **formats**: Drop the legacy helper aliases; call helpers by name (#209)
- **formats**: WriterHelpers is a class, not a closure factory (#209)
- **formats**: ReaderHelpers is a class; deletes three workaround Protocols (#209)
- **formats**: Read with lxml prefixed paths, not tag-building helpers (#209)
- Retriage complexity suppressions, 5 -> 1
- **dsl**: Share the half of the two compilers that carries no types (#267)
- **typing**: Replace dict[str, Any] where the shape is known
- **typing**: Make Ref covariant — 55 of 56 Ref[Any] were variance, not gradual typing
- **typing**: SdmxUrn[Any] — 18 were pure consumers, 5 recover the parameter
- **typing**: List[Any] — type what can be, document what cannot
- **dsl**: Make the query compilers total via ColumnRef (#259)
- **dsl**: State the refinement principle and enforce it (#293, #296)
- **dsl**: Sort_by replaces, takes several keys, and clears (#294)
- **dsl**: Rename sort_by to order_by on the SQL query DSLs (#295)
- **api**: Export the types the query DSLs name in their signatures (#265)
- **storage**: Move the batch resolvers into their own module
- **query**: Extract Plan — what a query says, split from how it runs
- **query**: The root's schema is a property of the plan (#297 step 1)
- **query**: A join is ON an expression or USING columns (#297 step 2)
- **query**: Read a root's identity from the instance, not the class

### Testing

- Share the round-trip harness and fixture loaders
- Share the DSD builders, keeping the code choices visible
- Share the binding, URN, cursor and MSD builders
- Share the observation, metadataflow and catalog builders
- Repair the integration/live split and mark the slow tests
- Mutmut pilot — 807 mutants, 153 survive
- Hypothesis foundation — strategies, profiles, first properties
- Stop rationing Hypothesis examples for CI cost
- Generative round-trip properties across every serializer
- Schema-oracle coverage for DataStructure and Dataflow
- Check the model against constraints read out of the XSDs
- **matrix**: Cover five more classes, and stop 2.1 dropping artefacts silently
- **matrix**: Complete the spec-coverage matrix; six more conformance fixes
- **matrix**: Cover the metadata envelope; four conformance fixes
- **conformance**: Gate every artefact x format on valid-or-refused
- **xsd**: Extract required children and required choices from the schemas
- **xsd**: Extract required and prohibited attributes; three findings
- **support**: Document-level round-trip fidelity harness
- **conformance**: Assert every SDMX-ML version hop, and refuse two silent 3.1 losses
- **fuzz**: Mutate documents until only one exception escapes parse
- **fuzz**: Replace a guessed coverage figure with the measured one
- **dsl**: Oracle-backed properties for both query DSLs (#248, #249)
- **dsl**: Fix two oracle bugs the 20x Hypothesis run found
- **bench**: Query-DSL benchmarks and a SQL-equivalence corpus (#267)
- **bench**: Calibrate the harness for microsecond-scale benchmarks
- **dsl**: Misuse tests — assert the wrong call fails, and says how to fix it
- **dsl**: Hostile filter values across every string position
- **dsl**: Structural AST invariants over every emitted SQL
- **dsl**: Differential properties for the data plane, against a Polars oracle
- **model**: Triage collections.py's surviving mutants, and unbreak the gate
- **api**: Generative coverage for item(), Query[T] and the SQL seam
- **artefact-query**: A single-case vocabulary made every case assertion vacuous
- `just mutate` aborted at collection and had done so since #265 (#252)
- The 356 mutation "timeouts" were macOS fork-safety segfaults (#252)
- **query**: Hold the new compiler to the old one's oracle
- **query**: Rebuild the SQL corpus, and close five survivors in _plan.py
- **tools**: Mutate_union — light selections, unioned, because both single numbers lie
- **query**: Run §11's projection claim over REST instead of asserting it
- **storage**: A derived round-trip guard, and the four defects it found (#316)
- **mutation**: Answer #218's properties-vs-examples question, and widen the scope (#304)
- The time-role assertion holds on both key shapes
- **integration**: Re-record against ECB; no skipped integration tests left
- **docs**: Cover the ten user-facing pages that had no test
- **docs**: Run the code that is in the documentation, not a copy of it
- **docs**: Every page's own blocks run, and they found real defects
- **docs**: No block opts out; the six that did were hiding defects
- Close the gate holes a whole-codebase review turned up
- **docs**: One system — the pages run, and their printed claims are checked
- **bench**: The benchmark suite runs again, and guards #348's four shapes
- **query**: Pin the invariant the vocabulary check actually depends on
- **formats**: Compare every field against the model, not against a checklist
- **formats**: Round-trip real provider messages, not just a fixture
- **formats**: Hunt real examples for the missing fields — five were not missing

## [0.48.0] - 2026-07-31

### Features

- **metadata**: Emit native SDMX 3.0 rel="metadata" link in SDMX-ML 3.0 writer (#191)

### Miscellaneous

- **deps**: Widen uv_build pin to >=0.12.0,<0.13.0

## [0.47.0] - 2026-07-31

### Documentation

- **metadata**: Document DSD↔MSD association builders + native metadata link (#162, #191)

### Features

- **metadata**: Derive & splice DSD METADATA annotation for .Stat compat (#162)
- **metadata**: Derive DSD METADATA annotation from declared & wildcard targets (#189, #190)
- **metadata**: Emit native SDMX 3.0 rel="metadata" links in SDMX-JSON writer (#191)

## [0.46.0] - 2026-07-22

### Bug Fixes

- **hierarchy-query**: Reject bare Code in node code-field comparison (#174)
- **formats**: Make the reader ref-resolution witness load-bearing (#177)
- **typing**: Annotate 6 empty containers that inferred as Any
- **model**: Two real findings pyrefly caught that basedpyright missed

### Documentation

- **design**: Add JSON & Parsing note — the typedness spectrum + parse-vs-tree rubric
- **perf**: Record why JSON serialize is dict+orjson, not msgspec/cattrs

### Features

- **sdmx-json**: Msgspec migration foundation — shared DTO Structs + conventions (#178)
- **sdmx-json**: Structure write via Struct DTOs — item schemes (#180 part 1)
- **sdmx-json**: Structure write via Struct DTOs — DSD + dataflow (#180 part 2)
- **sdmx-json**: Structure write via Struct DTOs — orgs, categorisation, PA (#180 part 3)
- **sdmx-json**: Structure write via Struct DTOs — DataConstraint (#180 part 4)
- **sdmx-json**: Structure write via Struct DTOs — hierarchy (#180 part 5)
- **sdmx-json**: Structure write via Struct DTOs — MSD + metadataflow (#180 part 6)
- **sdmx-json**: Structure write via Struct DTOs — structure maps; closes #180
- **sdmx-json**: Structure read via typed decode + ingest — codelists (#181 part 1)
- **sdmx-json**: Structure read via typed decode — concept + category schemes (#181 part 2)
- **sdmx-json**: Structure read via typed decode — DSD + dataflow (#181 part 3)
- **sdmx-json**: Structure read via typed decode — orgs, categorisation, PA (#181 part 4)
- **sdmx-json**: Structure read via typed decode — DataConstraint (#181 part 5)
- **sdmx-json**: Structure read via typed decode — Hierarchy (#181 part 6)
- **sdmx-json**: Structure read via typed decode — MSD + Metadataflow (#181 part 7)
- **sdmx-json**: Structure read via typed decode — structure maps (#181 part 8, closes #181)
- **sdmx-json**: Metadata message read+write via typed msgspec DTOs (#182)
- **sdmx-json-1.0**: ContentConstraint writer via typed msgspec DTOs (#184)
- **sdmx-json**: Type the last codelist-extension dict island (#186)
- **metadata**: Model MetadataProvisionAgreement; constrain MetadataSet.structure; fix 3.0 metadata XSD conformance (#187)

### Miscellaneous

- Ignore .DS_Store
- **typing**: Add pyrefly.toml (fast editor pass) + Any/object conventions in CLAUDE.md
- **deps**: Swap lxml-stubs → types-lxml (dev)
- **deps**: Remove orjson — SDMX-JSON is fully msgspec (#185, closes milestone #8)

### Performance

- **serialize**: Decouple validation from serialize (validate=False default)
- **sdmx-json**: Dedup istring emit + skip the defensive map copy
- **sdmx-json**: Data-message writers/readers off orjson onto msgspec (#183)
- **sdmx-json**: Gc=False + emit_pair on wire DTOs — JSON serialize now beats pysdmx

### Refactoring

- **data-store**: Tighten SchemaInspector after the #163 quality audit
- **typing**: T1 model-core checked seams — drop convenience Any (#165 #166 #167 #168)
- **typing**: Apply object-by-default to clean consumer sites
- **typing**: Narrow artefact_urn to HasUrn (#165)
- **imports**: Hoist code_query's cargo-culted local imports to top-level
- **imports**: Sweep bare `# noqa: PLC0415` — hoist cargo-cult, document intentional
- **model**: Move artefact_urn to ref.py, breaking in_memory<->hierarchy cycle
- **storage**: Extract code_map to storage/_projections, breaking readers<->lazy cycle
- **data**: Move sink_json serialisation to the polars bridge, breaking model<->formats cycle
- **imports**: Hoist ref->base import; its # circular noqa was stale
- **typing**: Precise small Any narrowings (#172)
- **typing**: Narrow instead of cast in _component_label_map fallback
- **typing**: Replace the last cast in _component_label_map with a _HasCodeMap Protocol
- **typing**: Parameterize generic reader helpers (#171)
- **typing**: Type the existing-fit writer params (#170, partial)
- **typing**: Type the URN writers AnyRef, narrow the representation-map caller (#170)
- **typing**: Adopt Supports* convention for structural protocols
- **typing**: Narrow the reader resolution index to dict[str, object] (#169)
- **formats**: Witness-type reader ref resolution (#173)
- **duckdb**: Collapse scalar() helper to what it is — count()
- **sdmx-json**: Shared resolve_urn instead of the ingest callback (#181)
- **sdmx-json**: Snake_case DTO fields + rename="camel" (drop N815 noqas)

## [0.45.0] - 2026-07-22

### Features

- **data-store**: Public schema-introspection + query-planning seam for custom SQL (#163)

### Miscellaneous

- **lint**: Split multi-line docstring summaries in sdmx-ml21 reader/writer (D205)

## [0.44.1] - 2026-07-13

### Bug Fixes

- **sdmx-json**: Emit annotations on all artefacts and items (#157)
- **sdmx-ml**: Emit annotations on items and components (#158)
- **serializers**: Close asymmetric round-trip field drops (#159)
- **storage**: Persist facet detail, attribute relationships, contact fax/x400 (#159)
- **sdmx-ml21**: Emit concept_role on components and <str:Contact> on orgs (#159)
- **sdmx-json**: Component concept roles, hierarchy formal-levels/coding-format/validity, per-mapping validity (#159)
- **sdmx-ml30**: Persist Hierarchy Level codingFormat; mark remaining guard gaps by-design (#159)

### Miscellaneous

- **lint**: Replace RST :func: roles with plain markup in code_query docstrings

### Performance

- **sdmx-json**: Fast-path istring emit on the serialize hot path

### Testing

- **serializers**: Generic per-format round-trip property guard (#159)

## [0.44.0] - 2026-07-07

### Features

- **registry**: Reverse metadata lookup + typed section projection

## [0.43.0] - 2026-06-30

### Features

- **query**: Punctuation-insensitive name/title/text contains matching

## [0.42.0] - 2026-06-30

### Features

- **query**: Accent-insensitive name/title/text contains matching

## [0.41.3] - 2026-06-26

### Bug Fixes

- **deps**: Require duckdb>=1.5.3 for DuckLake catalog format 1.0
- **data_store**: Clear error on DuckLake catalog-format mismatch (#156)

### Documentation

- **design**: Add caching strategy decision framework

### Performance

- **storage**: Single-flight code_map cache to fix label thundering herd (#155)

## [0.41.2] - 2026-06-18

### Performance

- **sdmx_json**: Lazy per-code label lookup in ComponentTable

## [0.41.1] - 2026-06-17

### Bug Fixes

- **sdmx_json**: FREQ-driven multi-year TIME_PERIOD start/end bounds

## [0.41.0] - 2026-06-17

### Features

- **builders**: Per-component availability slices via build_component_availability

## [0.40.0] - 2026-06-17

### Features

- **builders**: Availability ContentConstraint builder + SDMX-JSON 1.0 writer

## [0.39.0] - 2026-06-17

### Features

- **sdmx_json**: Canonical per-Code/Concept value serializer

## [0.38.2] - 2026-06-17

### Bug Fixes

- **sdmx_json**: Emit dataflow display name + TIME_PERIOD concept name

## [0.38.1] - 2026-06-17

### Bug Fixes

- **sdmx_json**: Emit TIME_PERIOD start/end + only observed codes in values[]

## [0.38.0] - 2026-06-17

### Documentation

- Refresh examples for raising validate / split binding-drift APIs

### Features

- **validation**: Enforce SDMX IDType at every write boundary (#147)
- **validation**: Validate_references raises ReferenceValidationError
- **binding**: Split validate_binding into check_binding_drift + validate_binding
- **sdmx_json**: Streaming SDMX-JSON 2.0.0 data writer
- **sdmx_json**: Streaming SDMX-JSON 1.0 data writer
- **sdmx_json**: SDMX-JSON 1.0 / 2.0 data-message readers
- **dataset**: Sink_json — user-facing SDMX-JSON data sink

### Performance

- **sdmx_json**: Vectorise data-writer hot loop

### Testing

- **validation**: Close MetadataSet hole in walker coverage guard
- **sdmx_json**: Vendor 1.0 + 2.0 data schemas
- **sdmx_json**: SDMX-JSON 2.0 data writer conformance tests
- **bench**: SDMX-JSON data writer throughput benchmarks

## [0.35.2] - 2026-06-11

### Performance

- **storage**: _put_refs uses Arrow bulk insert (#146)

## [0.35.1] - 2026-06-11

### Performance

- **local**: Per-artefact + per-transaction DEBUG-level instrumentation

## [0.35.0] - 2026-06-11

### Documentation

- **api**: Drop stale validate_binding mkdocstrings entry

### Miscellaneous

- Satisfy lint+format on perf/139 branch

### Performance

- **storage**: Collapse _put_refs into a single executemany (#139)
- **local**: Wrap Registry.add_all in a single transaction (#139)
- **storage**: Collapse artefact name+description into one executemany
- **local**: Expose Registry.transaction() context manager

### Testing

- **bench**: Add ingest harness for issue #139

## [0.34.0] - 2026-06-09

### Breaking Changes

- **registry**: Replace default_hierarchy/validate_binding free functions with registry methods (#137)

## [0.33.0] - 2026-06-09

### Features

- **code_query**: Satisfy sl.sql.Predicate Protocol for foreign SQL embedding

## [0.32.2] - 2026-06-09

### Bug Fixes

- **ref**: Reject non-maintainable inputs to Ref/Ref.to

## [0.32.1] - 2026-06-08

### Bug Fixes

- **storage**: Persist HierarchyAssociation (#136)

## [0.32.0] - 2026-06-08

### Documentation

- Add llms-dsl.txt query-DSL reference for AI assistants

### Features

- **code-query**: Sl.code.descendants_of with optional hierarchy (#135)
- **hierarchy**: Default_hierarchy(registry, dataflow, dim_id) (#135)
- **hierarchy**: Hierarchy.descendants(root_code_id) pure-Python helper (#135)
- **sdmx-json**: HierarchyAssociation read/write (#135)

### Testing

- **hierarchy**: Multi-hierarchy + HA round-trip fixture (#135)

## [0.31.0] - 2026-06-01

### Features

- **model**: RepresentationMap source/target accept primitive dataType (#131)
- **model**: ConstraintAttachment.data_provider attachment kind (#130)
- **binding**: Require tz-aware materialized_at / bound_at (#92)

## [0.30.0] - 2026-06-01

### Bug Fixes

- **sdmx_json**: Conformance pass for simple artefacts; partial close #128
- **sdmx_json**: Conformance pass for DSD / DataConstraint / maps; close #129
- **sdmx_json**: Drop legacy-shape fallbacks; require conformant input
- **sdmx_json**: Emit codelistExtensions + concept coreRepresentation + Hierarchy levels; broaden fixture coverage

### Features

- **dsl**: Node/code.annotations[type][lang] targets text payload; close #127

### Miscellaneous

- **bench**: Add pytest-benchmark + pytest-memray harness (Phase 1)
- **bench**: Phase 2 — storage / LazyCodelist / local Registry
- **bench**: Phase 3 — navigation tax (elegance vs hand-built dict)
- **bench**: Add competitive parse/serialize bench vs sdmx1 + pysdmx

### Performance

- **model**: String-first dispatch in ItemList.__getitem__; close #118
- **model**: Slot-cache resolved codelist on Component; close #119
- **istring**: Intern language codes; close #116
- **urn**: Cache __str__ on the frozen SdmxUrn instance; close #117
- **sdmx_json**: Swap stdlib json → orjson; ~2.4× serialize speedup
- **sdmx_ml**: Precompute clark tags + empty singletons in hot read paths

### Testing

- **codelist**: Cover SKOS hierarchy methods; close #124
- **storage**: Round-trip 7 artefact types through DuckDB; close #125
- **hierarchy**: Cover LazyHierarchy + query execution DSL; close #122 #126
- **json-writer**: Cover untested artefact write paths; close #123
- **sdmx_ml31**: Port 7 fixtures from 3.0; close #120 #121
- **json-schema**: Vendor SDMX-JSON 2.1 schemas + validation helper

## [0.29.0] - 2026-05-31

### Documentation

- **claude.md**: Treat polars and duckdb as baseline runtime deps
- **claude.md**: SQL quote rule matches the community convention
- Document SDMX-ML XSD validation in CLAUDE.md (MR4)

### Features

- **model**: Expose concept_role on Dimension/Measure/Attribute (#82)
- Enum-ify usage + constraint_type; add PA.is_final (close #111, #112)
- 3.1-shaped Hierarchy + Level + HierarchicalCode (close #105, #106, #110)
- Add Dataflow.dimension_constraint (3.1 evolving-DSD support); close #113
- Add is_final to Dataflow, CategoryScheme, Categorisation, ConceptScheme; close #114
- Add Codelist.extensions (3.0 / 3.1 composition); close #109
- Discriminated-union ValueMap variants + per-mapping validity; close #107
- Add HierarchyAssociation; fix 3.0 Hierarchy XSD bugs (close #108)
- **xsd**: Attribute Group / Dataset attachment levels round-trip; close #98
- **xsd**: Contact multi-field + X400 + namespace fixes; close #99
- **format**: Add SDMX-ML 3.1 reader + writer; close #103, #104
- Add 2.1-only AttachmentConstraint artefact + serializers; close #115

### Miscellaneous

- **cleanup**: Phase 1 — small contract + dead-code fixes (#83)
- **cleanup**: Phase 2 — RST docstring sweep + public-API hygiene (#84)
- **cleanup**: Phase 3 — narrowing helpers + shared test conftest (#85)
- **cleanup**: Phase 4 — extract formats/sdmx_ml/_common.py (#86)
- **cleanup**: Phase 5 — dispatch consolidation + local/ rename (#87)
- **cleanup**: Followup phase 1 — high-level writer dedup + csv cast (#88)
- **cleanup**: Followup phase 4 — document the lint/typecheck disables (#91)
- **cleanup**: Followup phase 3 — more reader + writer dedup (#90)
- Include model: commits in CHANGELOG Features

### Refactoring

- **model**: Adopt 3.0-native mapping types; close #93

### Testing

- **xsd**: Vendor official SDMX-ML 2.1 + 3.0 XSDs (MR1 of XSD validation)
- **xsd**: Wire SDMX-ML 3.0 writer round-trips through XSD validation (MR2)
- **xsd**: Wire SDMX-ML 2.1 writer round-trips through XSD validation (MR3)
- **xsd**: Rewrite ml30/complete.xml to 3.0-conformant shape; un-xfail
- **xsd**: Exercise SDMX 3.0 MSD + Metadataflow; close #94
- **xsd**: Exercise SDMX 2.1 HierarchicalCodelist; close #95
- **xsd**: Vendor SDMX-ML v3.1.0 schemas + forward-compat audit; close #102
- **xsd**: Round-trip Annotations across all maintainable artefacts; close #96
- **xsd**: Exercise non-en/fr language tags incl. region-coded BCP-47; close #100
- **xsd**: Exercise ReferencePeriod + ReleaseCalendar; fix XSD order bugs; close #101
- **xsd**: Exercise role="Actual" + CubeRegion include=false; partial close #97

## [0.28.3] - 2026-05-28

### Bug Fixes

- **data-store**: SET GLOBAL azure curl transport + detect ducklake (#81)

## [0.28.2] - 2026-05-28

### Features

- **data-store**: Force curl transport when azure is needed

## [0.28.1] - 2026-05-28

### Documentation

- **concurrency**: Describe thread-local cursor model (#80)

### Performance

- **local**: Thread-local cursors to amortise lifecycle cost (#80)

## [0.28.0] - 2026-05-28

### Bug Fixes

- **local**: Per-call cursors + lock-free FIFO cache for concurrent reads

### Documentation

- Full audit pass — fix broken examples, add v0.27.2 surface
- **design**: Performance & caching architecture reference
- **design**: Concurrency model + deployment patterns (#79)

### Miscellaneous

- Stop committing uv.lock
- **lint**: Expand per-file-ignores for tests/bench

### Testing

- Reproduce concurrent-read corruption (#76)

## [0.27.2] - 2026-05-27

### Performance

- **local**: Bounded LRU resolver cache to amortise Ref-target reads (#74)

## [0.27.1] - 2026-05-27

### Performance

- **storage,local**: Batch annotation reads + memoize Ref resolution (#72, #73)

## [0.27.0] - 2026-05-11

### Bug Fixes

- **attach**: Split connection URL from trailing options
- **storage,tests**: Dedupe artefact_ref inserts; update lang= kwargs

### Features

- **bundle**: DataflowBinding.from_dsd, database_role, Azure ADLSv2

## [0.26.0] - 2026-05-10

### Features

- **sql**: Add CompileContext.next_alias() for predicate compilers

### Testing

- **sql**: Cover CompileContext.next_alias

## [0.25.0] - 2026-05-10

### Features

- **sql**: Lift SqlRelation + Predicate + CompileContext to public API

## [0.24.0] - 2026-05-09

### Features

- Path-style construction across Registry, DuckDBDataStore, FederatedCatalog

## [0.23.1] - 2026-05-06

### Miscellaneous

- Docs audit + tests for unified tree API; cleanup materialize

## [0.23.0] - 2026-05-06

### Features

- **hierarchy**: LazyHierarchy + HierarchyNodeQuery (SQL-backed tree API)

## [0.22.0] - 2026-05-06

### Features

- **model**: SKOS tree API on Hierarchy / CategoryScheme / MetadataStructure

## [0.21.0] - 2026-05-06

### Features

- **codelist**: Bulk tree projections — depths, broader/narrower/ancestors/descendants maps, inherit_along_broader (#63, #65)

### Miscellaneous

- **style**: Triple-quoted SQL, implicit-concat for prose

## [0.20.1] - 2026-05-05

### Bug Fixes

- **storage**: Drop INSERT OR REPLACE to avoid DuckDB index desync (#70)

## [0.20.0] - 2026-05-05

### Features

- **code-query**: Code.hierarchy(h).level(l) predicate (#68)

## [0.19.2] - 2026-05-05

### Bug Fixes

- **storage**: Cascade-delete hierarchy_level on Hierarchy upsert (#67)

## [0.19.1] - 2026-05-05

### Performance

- **storage**: Arrow-based bulk insert + batched annotation IDs (#66)

## [0.19.0] - 2026-05-02

### Features

- ComponentFilter accepts SqlRelation values for hierarchy filters (#62)

## [0.18.0] - 2026-05-02

### Breaking Changes

- ComponentFilter — uniform dim+attribute filtering, c[…]=… support (#56)

## [0.17.1] - 2026-05-01

### Bug Fixes

- **perf**: Write_sdmx_csv 50x+ faster via polars Rust CSV (#61)

## [0.17.0] - 2026-05-01

### Features

- REST facade kit — KeyFilter, streaming, SDMX-CSV writer (#55, #56, #57, #58, #59, #60)

## [0.16.2] - 2026-04-30

### Bug Fixes

- **perf**: Label/collect 60-180x faster on large codelists (#53, #54)

## [0.16.1] - 2026-04-30

### Documentation

- **cookbook**: Federation recipes — cache-mode, routing, binding, query lifecycle

## [0.16.0] - 2026-04-30

### Breaking Changes

- Federation foundation — Registry Protocol + DataflowBinding (#46, #47)

### Features

- Cache-mode federation — materialise-through + source tagging (#46 phase C)
- FederatedRegistry — agency-routed dispatch across sources (#46 phase D)
- FederatedCatalog — structural + bindings + data orchestration (#47 phase E)
- Drift validation + browse-across-federation (#46/#47 phase F)

## [0.15.0] - 2026-04-30

### Breaking Changes

- Codelist filter DSL + SKOS hierarchy nav + required lang (#48, #49, #50, #51)

## [0.14.1] - 2026-04-28

### Documentation

- **cookbook**: Add reference metadata recipe (#43)

### Miscellaneous

- **justfile**: Allow optional version override in release-2/3 recipes

### Testing

- Real-world reference-metadata coverage (#43, #45)

## [0.14.0] - 2026-04-28

### Breaking Changes

- **model**: Standards-compliant MetadataMessage envelope (#43, #44)

## [0.13.0] - 2026-04-28

### Features

- **formats**: SDMX-ML 3.0 read+write for MSD and Metadataflow (#43)

## [0.12.0] - 2026-04-28

### Features

- **model**: Add Metadataflow and broaden MetadataSet.structure (#43)

## [0.11.0] - 2026-04-28

### Features

- **model**: Add MetadataStructure (MSD) and MetadataSet (#43)

## [0.10.0] - 2026-04-27

### Bug Fixes

- **model**: Correct Measure/MeasureDimension docstrings and remove bogus Measure.usage
- **storage**: Persist DSD component annotations across round-trip (#42)

### Features

- **model**: Add Level to Hierarchy (#40) and rename ContentConstraint → DataConstraint (#39)
- **model**: Expose public artefact_urn() builder (#35)

### Miscellaneous

- Harmonize dev setup with pinax-suite conventions

## [0.9.0] - 2026-04-20

### Features

- **storage**: Lazy tree traversal API for codelists

## [0.8.1] - 2026-04-16

### Miscellaneous

- Add PyPI publishing support
- **lint**: Ignore S608 globally and remove noqa comments
- Update GitLab URLs to pinax-suite group

### Performance

- **storage**: Bulk INSERT for codelist codes (~60x faster)
- **storage**: Bulk INSERT for DSD components, concepts, and hierarchy nodes

### Refactoring

- Consolidate RepresentationMixin and fix version comparison bug
- **storage**: Fully relational DuckDB schema — no JSON blobs

## [0.8.0] - 2026-04-12

### Features

- **storage**: Shared DuckDB storage layer for LocalRegistry

## [0.7.1] - 2026-04-11

### Bug Fixes

- Handle list[str] fields in to_dict (Attribute.related_dimensions)

## [0.7.0] - 2026-04-10

### Features

- **local**: Resolve Refs automatically on LocalRegistry.get()

## [0.6.0] - 2026-04-10

### Bug Fixes

- **examples**: Derive UNIT_MEASURE from hasUom dimension members in transform_obs
- **examples**: Use memberUomCode not memberNameEn for UNIT_MEASURE

### Documentation

- Add Indicator Flows cookbook for measure_dim= pattern

### Features

- **examples**: Expand codr.py with full data pipeline
- Add LocalRegistry — SQLite-backed persistent artefact store

## [0.5.0] - 2026-04-09

### Documentation

- Update README for Provider shortcuts and resolution modes
- Add data cookbook and observation data tutorial
- Add missing pages to mkdocs nav (data tutorial, data cookbook, constraints, hierarchies)
- Add data layer design doc with shipped API and remaining work
- Update all docs to use sl.dim() API and reflect shipped data layer

### Features

- Add item() expression API and update docs/cookbook
- Implement REST query DSL with browse/fetch/resolve modes (closes #32)
- Add Polars-first data layer with Dataset, SDMX-CSV reader, and DataQuery
- Add MeasureDimension, Dataset.pivot() LazyFrame, and DataQuery.pivot/pivot_to
- Add sl.dim() / DataQuery.slice() / .measures() for named server-side filtering
- Add measure_dim= hint for pivot on regular indicator dimensions
- Make polars a required dependency and clean up import guards

### Refactoring

- Replace Dataset.label() with ds.code()/ds.label() expressions and collect(with_labels=True)

### Testing

- Add integration tests for .slice() with sl.dim() against live ECB endpoint

## [0.4.0] - 2026-04-03

### Documentation

- Add llms.txt AI-readable API reference and MSD design notes

### Features

- Add sl.read() and Registry local file loading API
- Migrate domain model from dataclasses to attrs

### Miscellaneous

- Restructure release workflow into 4 explicit phases and fix cliff.toml parse warnings

### Refactoring

- Rename Annotation.annotation_type → .type

## [0.3.0] - 2026-04-01

### Bug Fixes

- Semantic version ordering, narrower exception handling, O(1) ArtefactList lookup

### Documentation

- Update user-facing docs for TextFormat → Facet rename
- Update installation to git+https uv add (not yet published to PyPI)
- Ruff format Python code blocks in docs (remove custom alignment)
- Update all examples to current RestRegistry API

### Features

- Add add() and drop() methods to all scheme types
- Rename TextFormat → Facet, add DataType StrEnum
- Add pure-domain Registry and rename REST client to RestRegistry
- Wire Registry into format layer — parse(..., registry=reg)
- Wire RestRegistry to domain Registry — rest.registry property
- Add Provider — built-in SDMX endpoint shortcuts
- Add Hierarchy, complete ContentConstraint/StructureSet, valid_from/valid_to on all maintainables

### Miscellaneous

- Fix project description stub and remove stale TODO
- Refresh VCR cassettes and add IM coverage gap notes

### Refactoring

- Drop frozen from domain model, add HasUrn protocol, rename sdmx_ attrs
- Remove noqa/type-ignore suppressions via helper extraction and mixin annotations

### Testing

- Record VCR cassettes for new RestRegistry integration tests

## [0.2.9] - 2026-04-01

### Bug Fixes

- **model**: Correct ID/agency patterns per SDMX spec; add exhaustive regex tests
- Complete AgencyScheme/DataProviderScheme consistency across formats and model

### Documentation

- Add AI-generated code notice to README
- Update all documentation to reflect current API

### Features

- **formats**: Add SDMX-JSON 2.0 structure reader
- **formats**: Add SDMX-JSON 2.0 writer and integration tests
- **model**: Add Ref.to() classmethod
- **model**: Add ConceptScheme.ref_to(concept_id)
- **model**: __post_init__ coercion for plain-type construction (#14)
- **model**: Add DataStructure modification helpers (#15)
- **model**: Add from_dict/to_dict converters (#16)
- **model**: Add validate and validate_references (#17)
- Public API re-exports — to_xml, to_json, from_dict, to_dict, validate (#18)
- Parse and re-emit AgencyScheme / OrganisationSchemes (#20)
- ContentConstraint + CubeRegion round-trip fidelity (issue #21)
- StructureSet + CodelistMap round-trip fidelity (issue #22)
- Complete fixtures + round-trip acceptance tests (issue #23)
- CoreRepresentation on Concept with automatic inheritance (issue #24)
- Accept bare SdmxUrn on codelist/concept/structure fields (issue #25)

### Testing

- Add __post_init__ coercion tests for issue #14

## [0.2.8] - 2026-03-30

### Bug Fixes

- **formats**: Handle direct URN text content in SDMX 3.0 reader

### Documentation

- Add MkDocs site with cookbook, API reference, and GitLab Pages CI

### Features

- **formats**: Implement SDMX-ML 3.0 writer

### Miscellaneous

- Add LICENSE

### Testing

- **integration**: Add SDMX-ML 3.0 live integration tests

## [0.2.6] - 2026-03-30

### Features

- **formats**: Implement SDMX-ML 3.0 reader

## [0.2.5] - 2026-03-30

### Bug Fixes

- **session**: Implement resolved-tracking identity map for issue #1

### Features

- **formats**: Implement SDMX-ML 2.1 writer and serialize() entrypoint

## [0.2.4] - 2026-03-30

### Bug Fixes

- Apply all 12 code review fixes from v0.2.2 review

### Features

- **polars**: Phase 5 — Polars bridge

### Miscellaneous

- **dev**: Add polars to dev dependencies for type checking

## [0.2.2] - 2026-03-30

### Features

- **api**: Phase 4 — Session, Query, Registry, and typed URN generics

## [0.2.1] - 2026-03-30

### Features

- **formats**: SDMX-ML 2.1 reader with auto-resolved cross-references

## [0.2.0] - 2026-03-30

### Bug Fixes

- **justfile**: Replace @echo with echo in bash shebang recipe

### Features

- **model**: Implement Phase 2 domain model types
- **model**: Merge Phase 2 domain model types (#1)

## [0.1.0] - 2026-03-30

### Features

- **model**: Implement Phase 1 foundation types


