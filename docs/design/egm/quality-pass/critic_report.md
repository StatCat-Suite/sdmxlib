# Stage 7: critic review (design, structural, style)

**Target:** `docs/design/quality-pass.md`, lines 1-504, commit efe22a6d. The
design content sits in the workstreams after line 101, so the critic stage
read the whole file and did not stop at FeatureRange (1-101).

**Reviewer lenses:**

- `egm-design` and `egm-structural`, against the feature-spec standard;
- `egm-style`, against CLAUDE.md's "Writing style" section.

The style pass covered both ranges in one run. Its findings on lines 102-504
(S-D1 to S-D33) are also listed in `implementation_readiness_report.md`.

**Date:** 2026-12-17

| Lens | Blocker | Major | Nit |
|---|---:|---:|---:|
| design | 2 | 19 | 13 |
| structural | 1 | 8 | 4 |
| style | 0 | 20 | 36 |

**Verdict:** not ready. Two problems block the design:

- It has no Alternatives section, although the evidence already names
  alternatives that it drops without giving a reason.
- The guards it names as cover for the round-trip deletions do not assert
  what the deleted tests assert.

Most of the design majors are claims about the code that the code
contradicts.

## Orchestrator check

The Method section's correction (lines 91-96) is itself wrong.

- `test_ml3_writer_parity.py` has 8 test functions: vocabulary comparisons,
  an annotation-marker sweep and a richness check at
  `len(elements) > 25` (line 455). None of them compares function by
  function.
- The check that "each shared class carries the implementation" is
  `test_the_shared_module_is_where_the_work_is` in
  `tests/unit/test_ml3_fork_drift.py:146-158`.
- The per-flag test is `test_the_two_generations_differ_in_every_flag`, in
  the same file at line 164.

The conclusion to keep the discrimination check holds. The file it names,
and the "per-function comparisons" it proposes to cut, do not exist as
described. See D-M2.

## Design lens

### Blockers

**D-B1. The design has no Alternatives section (lines 102-379).** The
feature-spec standard fails a spec that proposes one path without recording
what it rejected. The evidence already names these alternatives, and the
design drops each one without a reason:

- pyrefly's `--baseline` with `--error-stale-baseline` in place of a custom
  ratchet (`suppressions.md:253-255`);
- an injected `FacetChecker` in place of moving `_facets` into `model/`
  (`layout.md:133-136`);
- a facade factory in place of moving `storage/lazy.py`
  (`layout.md:146-151`);
- moving `build_component_availability` into `local/` in place of a
  protocol (`suppressions.md:81-86`);
- one whole-message JSON test in place of deleting the JSON round trips
  (`tests.md:70-80`);
- a sibling `tests/tools/` directory in place of `tests/unit/repo/`.

**Change:** add an "Alternatives considered" section that gives each rejected
option and the reason it was rejected.

**D-B2. The named guards do not cover the round-trip deletions, and the
safety check is empty (lines 245-248, 470-475).**

- **JSON has no cover.**
  - `test_document_fidelity` reads SDMX-ML only
    (`test_document_fidelity.py:42, 68-75`).
  - The JSON tests to be deleted assert groups, attribute usage and
    attachment, the time dimension, nested categories and categorisations
    (`test_sdmx_json_writer.py:162-251`).
  - `test_roundtrip_property_guard` has no case for any of these
    (`STRUCTURE_CASES`, lines 367-374).
  - The `data_structures` strategy never generates groups, a time dimension
    or usage (`tests/support/strategies.py:580-634`).
  - `test_data_structure_round_trips` compares ids only
    (`test_properties_roundtrip.py:286-292`).
  - The evidence recommended collapsing the JSON tests, not deleting them
    (`tests.md:70-80`).
- **Reader binding has no cover.** These tests assert `.resolved`, and none
  of the named guards does:
  - `test_roundtrip_dataflow_structure_resolved` and
    `test_roundtrip_enumerated_dimension_resolved`
    (`test_sdmx_json_writer.py:213-219, 262-268`);
  - `test_provision_agreement_dataflow_resolved`
    (`test_roundtrip_complete.py:251`).
- **The property guard has no 3.1 driver.**
  - `STRUCTURE_FORMATS` covers json, ml21 and ml30
    (`test_roundtrip_property_guard.py:65-69`).
  - Three `KNOWN_GAPS` entries (lines 396, 401, 405) generate no test. That
    is the failure the file's own comment describes at lines 451-457.
- **The properties run 10 examples each**
  (`test_properties_roundtrip.py:108`, `max(5, 100 // 10)`).
- **`fidelity.compare` misses three kinds of change.**
  - It ignores `Header` (`fidelity.py:51`).
  - It ignores anything the writer adds (223-239).
  - It keys elements by id, so a writer that reorders codes passes (63-67,
    193-216).
- **The Risks check is empty.** `_KNOWN_LOSSY` is `{}`
  (`test_document_fidelity.py:59-65`). The tables that exempt fields are
  `compare`'s normalisations, `KNOWN_GAPS`, and `KNOWN_LOSSES` in
  `test_field_coverage.py:580-712`.
- **The strongest per-field guard is not named.** `test_field_coverage.py:764`,
  a census of the maximal message over all four formats, does not appear in
  the design.
- **Output validation is lost.** Every ML round trip validates the writer's
  output against the XSD (`tests/support/roundtrip.py:124`). The design keeps
  only the validation of the input fixtures. This was found in Stage 9 and
  confirmed by the orchestrator.
- **The mutation check is aimed at the wrong modules.** The ml30 and ml31
  writer modules are short bindings onto `V3Writer`. The design also gives no
  pass/fail criterion.

**Change:**

- Require each deletion PR to carry a table that maps every deleted
  assertion to a covering assertion, by file and line.
- Collapse the JSON tests into a whole-message test; do not delete them.
- Keep the `.resolved` tests.
- Add an ml31 driver to the property guard, and fix the three orphan
  `KNOWN_GAPS` entries.
- Name `test_field_coverage` as a cover.
- Check deletions against `compare`'s normalisations and `KNOWN_LOSSES`.
- Run mutation over `sdmx_ml/_v3_writer.py`, `_v3_reader.py`, `_common.py`,
  the 2.1 reader and writer, and the JSON reader and writer, with "no new
  surviving mutants" as the criterion.

### Majors

- **D-M1. `test_storage_readers_round_trip.py` (lines 249-251).** The
  sentinel guard sets every field to a non-default value, so it cannot
  express `context_object=None` surviving (lines 216-242 of the file). It also
  reads through `LocalRegistry.get` plus `materialize`, while the file reads
  through `get_artefact`. Keep the cases for `None` and for nested
  categories, or add a variant of the guard that checks defaults survive.
- **D-M2. The parity correction names the wrong file (lines 91-96,
  252-253).** See the orchestrator check above. The richness check
  `len(elements) > 25` breaks guard rule 1. There are 7 generation flags
  (`test_ml3_fork_drift.py:76-88`). The 3.0 half of the marker sweep (line
  496) is the only check that every annotation site in the shared writer
  emits; if the sweep goes, `test_every_annotation_site_is_reached` becomes
  a proxy. Correct Method and list the exact tests to delete.
- **D-M3. Deleting "protocol and export trivia" (lines 256-257).**
  `test_public_surface.py` pins no set of names. The type checker proves
  conformance only where a typed assignment exists
  (`test_registry_protocol.py:53, 64`). Each deletion should cite the static
  assignment that replaces it. Add an exact snapshot test of `sl.__all__`.
- **D-M4. Moving test files breaks fixture paths (lines 275-277).** 26 files
  use `Path(__file__).parent.parent / "fixtures"`. One directory deeper, an
  `rglob` finds nothing, and the empty parameter set skips the tests where
  they should fail. Convert the paths to `tests.support.repo.ROOT` first, and
  require the same collected count before and after each move.
- **D-M5. The vulture guard cannot fail on its subject (lines 156-159, 427,
  444).** Vulture rates unused functions, classes, attributes and variables
  at 60 % confidence. At 80 % it reports only unused imports, unused
  arguments and unreachable code. It never reports a module that nothing
  imports, such as `formats/_index.py`. Run it at 60 % over `src`, `tests`,
  `tools` and `bench` with a whitelist file, add a check that every module
  is reachable by import, and add a sabotage case.
- **D-M6. Ratchets and metric guards (lines 115-127, 412-466, 491-492).**
  - Rows marked "falling" (lines 434 and 452) have no end target, so the
    closing rule at line 502 is undefined for them.
  - The ratchet on comment references runs in `just quality`, which is
    outside the gate.
  - The TEMPORARY-rule ratchet reads checker output. `uv.lock` is gitignored
    and `check.yml` resolves fresh, so a pyrefly release inside the bound can
    fail `just check` with no code change. Fail only on a rise, pin pyrefly
    exactly, or use `--baseline`.
  - A count that reaches its fixed target should become an exact assertion
    (rule 1) with a sabotage test (rule 3).
  - The count of `sl.__all__` is a proxy (rule 4): swapping one name for
    another keeps it green. Snapshot the names.
  - Four "reported" rows could be guards: hand-quoted SQL (the security
    row), caches missing from `caching.md`, runtime skips, and bool
    parameters callable by position.
  - The "test" guards that start at zero (rows 432, 441, 442, 448, 449, 463
    and 465) also need sabotage tests.
  - Row 465 loses its subject if D6 drops the protocol.
- **D-M7. Issue references (lines 303-324, 278-279, 486-490).**
  - Workstreams 5 and 6 contradict each other on test docstrings.
  - `check_docstrings` reads only `src` and `cli/src`, and its arms are line
    greps, so a fourth arm built the same way would flag comments, which the
    rule still allows.
  - The rule conflicts with CLAUDE.md in three places:
    - the "Issue references" section, which keeps references for open
      limitations and regression tests;
    - oracle rule 2 (`CLAUDE.md:393-399`; `tests/support/oracle.py:172-208`;
      `hierarchy_oracle.py:22, 164-192`);
    - the #380 measurement in the docstring of `istring_sql`
      (`storage/resolve.py:49-56`), which the evidence calls correctly kept.
  - References keep accruing until the arm lands last.
  - Many references name a later fix, and reflowed lines point `git blame`
    at a different commit.
  - Land the CLAUDE.md rewrite first, oracle rule 2 included. Say where each
    kind of reference moves. Make the arm AST-based. Ratchet every docstring
    reference in the meantime.
- **D-M8. Moving caches onto `SingleFlight` (lines 296-299).**
  `SingleFlight` discards return values and cannot invalidate one key.
  `_settled` is a value cache invalidated with `pop`
  (`api/registry.py:302-309, 620, 638-646`). `_refused` backs the public
  `RestRegistry.refused` property and `_raise_if_refused`, so evicting from
  it changes behaviour. Drop `_refused` from the item, and give the other two
  a primitive that holds values.
- **D-M9. Moving `storage/lazy.py` (lines 205-207, 479-483).** It has four
  consumers: `storage/readers.py:145`, `local/__init__.py:6`,
  `local/registry.py:125` and `query/accessors.py:106`. The move creates a
  `storage` → `local` cycle. `docs/api.md` renders `sdmxlib.storage.lazy`
  (928, 970), `model.convert` (1644-1648) and `model.validation`
  (1446-1560), so the Risks bullet's "only private modules" is false.
- **D-M10. Splitting `validation.py` conflicts with
  `validate(version=)` (lines 220, 344).**
  - With serialisability in `formats/`, `model`'s `validate` would import
    `formats`, which CLAUDE.md forbids.
  - Wire checks stay in region A: `_check_cascade_in_2_1` (line 1276) and
    `_check_empty_keys_in_ml` (line 1300).
  - Region A uses two helpers from region E: `_check_duplicate_maintainables`
    (line 1585) and `_no_sentinels`.
  - Decide where `validate(version=)` lives.
- **D-M11. Moving `_facets` into `model/` (line 204).** The move puts lxml
  and an XSD into the model package, against CLAUDE.md's rule that domain
  types carry no XML awareness. Record the injection alternative with its
  reason, or amend CLAUDE.md.
- **D-M12. The re-export at the old `validation.py` path (lines 479-483).**
  `docs/upgrading.md:6-9` says the library "ships no deprecation shims". Move
  the names in the Workstream 7 release, or break cleanly with an upgrading
  entry.
- **D-M13. The Workstream 7 demotions conflict with an existing guard (lines
  367-370).** `test_public_surface.py:173-248` fails on any type in a public
  signature that is missing from `sl.__all__` or from an exported submodule's
  `__all__`. `CompiledQuery`, `Page` and `Session` appear in public
  signatures and were exported on purpose in #265. Add `query` to the public
  module set, or keep those names in `sl.*`.
- **D-M14. D6 (line 393).**
  - "One implementation" contradicts item 1.1, which names two.
  - `WriteSource` is used in `edition/_build.py:36`, `local/registry.py:52`,
    `local/data_store.py:32` and statcatlib.
  - `docs/cookbook/federation.md:424-428` promises `DataStore` as the
    extension point for Iceberg and Spark.

  Address that promise and say where `WriteSource` goes.
- **D-M15. D7 (lines 394, 225-227).** `docs/building_tutorial.md:477-538,
  861-863` presents `from_dict` as the way to load a DSD from JSON or YAML.
  The two evidence reports disagree: `layout.md:73-82` keeps the re-exports
  and `api.md:131` drops them. Justify removing a documented workflow, or keep
  the functions public at their new path.
- **D-M16. D9 conflicts with CLAUDE.md.** CLAUDE.md:820-823 leaves module
  privacy out of the public/private rule. The declared set excludes
  `sdmxlib.model`, which statcatlib imports about 90 times. Amend CLAUDE.md,
  and size or stage the sibling work.
- **D-M17. D1 does not list every protected change (lines 186-197, 388).**
  It omits these:
  - the `tools/` include in `pyrefly.toml` (item 1.9);
  - the new S608 line suppression;
  - the two `bad-override` ignores that move, which pyrefly reports
    correctly (`suppressions.md:99-102`), so they fail CLAUDE.md's standard
    for a tool bug;
  - the 23 `type: ignore` conversions;
  - the configuration the TEMPORARY-rule ratchet needs.
- **D-M18. A gap in SQL quoting (lines 137, 455).**
  `local/data_store.py:326-332` interpolates a caller-supplied `ATTACH` URL
  and a raw options clause, and `_split_attach_spec` (lines 954-971) quotes
  nothing (`consistency.md:311-312`). Add it to item 1.2 or document it as a
  raw-SQL API, and make metric 455 a guard.
- **D-M19. The audit's findings on weak guards are left out.**
  `tests.md:222-248` lists about 50 bounds that break rule 1, including
  `test_document_fidelity.py:128` (`> 15`) and the parity check (`> 25`).
  `tests.md:351-360` shows that the divisor on Hypothesis examples
  contradicts CLAUDE.md's "full width". Include both in the pass, or record
  them as turned down.

### Nits

- The hoists do not depend on Workstream 4 (`suppressions.md:76`), so the
  reason Order step 3 gives does not hold. The target for function-level
  imports is 1, not 2.
- The `Operators[P]` mixin goes in `model/` partly for `ItemExpr`, which
  Workstream 7 removes. Put it in `query/`.
- The `$name` conversion's scope contradicts itself. Dynamic lists of
  placeholders (`rest.py:183`) need generated names.
- Builtin raises remain (`consistency.md:190-197`), so
  `except SdmxlibError` will not catch everything the library raises.
- The design says both 26 and 32 RST sites. It gives 969 references in
  `src/` docstrings, and `consistency.md` gives 820. The 10 s target misses
  two tests that take about 10.1-10.3 s.
- A pattern cannot tell "used to" as narration from "used to build".
- Deleting `_UNWRITABLE` needs edits in `test_field_coverage.py:57, 734`,
  `test_properties_roundtrip.py` (64, 547, 701-828, 1034) and
  `test_closed_world.py:41, 283`.
- For D2, `DataflowBinding.agency_id` is a stored field, and `to_dict` emits
  an `"agency_id"` key.
- `RegistryReader` lacks `connection`, `binding_for` and `dsd`.
- Removing `sl.item` and `sl.parse` needs edits to CLAUDE.md's Common
  patterns and its fuzz text.
- Text-only PRs listed in `.git-blame-ignore-revs` must not carry the edits
  to runtime messages (line 301).

## Structural lens

### Blocker

**S-B1. The design has no "Alternatives considered" section.** This is the
same finding as D-B1. The comparison design has one
(`language-tags.md:279`). Choices made with no rejected option recorded
include:

- one breaking release in place of shims;
- falling ratchets in place of reaching zero in one pass;
- the issue-reference ban;
- vulture;
- test directories that mirror `src/`;
- `$name` placeholders;
- folding small test files;
- splitting only four modules.

### Majors

- **S-M1. Workstream 7 is not the only workstream that changes the public
  API (lines 104-106, 401-402).** Item 1.1 (D6 "drop") and the
  `convert.py` move (D7) break the API before Workstream 7. Line 329 names D6
  and D7 for Workstream 7, though their work is elsewhere, and omits D9,
  which Workstream 7 uses.
- **S-M2. "Order and releases" disagrees with the stated dependencies.**
  - Workstream 3 runs in any order but waits on Workstream 4.
  - Workstream 6's `TYPE_CHECKING` item waits on Workstream 4.
  - Workstream 5's mirrored layout follows Workstream 4's module moves.
  - D6 gates step 1.
  - Lines 383-384 claim each decision gates only its own workstream.
  - No workstream owns removing the `validation.py` re-export.

  Split Workstream 3 into 3a and 3b, add a "Blocks" column to the Decisions
  table, and give the re-export an owner.
- **S-M3. Two workstreams own the same work.**
  - Path quoting appears in item 1.2 and in Workstream 6.
  - Test-docstring references appear in Workstreams 5 and 6, with different
    rules.
  - The `caching.md` table appears in item 1.8 and in Workstream 6.
  - Items 1.5-1.7 overlap Workstream 5.

  Give each item one owner, and turn the other mention into a "see
  Workstream N" reference.
- **S-M4. The workstreams do not share one shape.** Some state a guard, a
  done-criterion or a dependency, and others do not. End each workstream with
  **Depends on**, **Guard**, **Done when** and **Ships in**.
- **S-M5. The Metrics rows cannot be traced to workstreams.**
  - No workstream lowers the radon row, and no workstream item unifies the
    `get` signatures (row 462).
  - The targets ≤ 11 and ≤ 8 do not follow from the work listed.
  - The Problem section says 726 duplicated lines, and Workstream 4 says 850.
  - The `?` conversion, the `getattr` ratchet and the issue references in
    runtime messages have no rows.
  - The ratchet list in Workstream 0 differs from the rows marked
    "ratchet".

  Add a Workstream column to the table.
- **S-M6. Goal 3 conflicts with the Guard column (lines 53-54).** 19 rows are
  "reported" only. Narrow the goal, or list the unguarded kinds with a
  reason.
- **S-M7. The Risks section is incomplete.** It omits these risks:
  - merge conflicts while Workstream 4 splits files that other workstreams
    edit;
  - a decision the maintainer declines;
  - drift of the long-lived Workstream 7 branch.

  The design also has no "Breaking changes" section (`language-tags.md:323`
  has one) and no section on the contract with the siblings.
- **S-M8. Four open choices have no decision attached.** They are at lines
  140, 142, 208 and 294-295. Resolve each in the text, or add it to the
  Decisions table.

### Nits

- The Problem section and the Metrics groups follow a different order from
  the workstreams. Workstreams 1 and 2 have no Problem bullet.
- The sub-structure of the workstreams is uneven: bold lead-ins, bold
  bullets, a table and nested bullets.
- The cycle count at lines 169-170 contradicts itself, giving both 2 and 1.
- Decision IDs carry no anchors, and "%4" is unexplained.

## Style lens

The design's bare `#425`, `#320` and `%4` follow CLAUDE.md, which allows bare
GitLab references in `docs/design/`. `%4` is still opaque to the reader (see
S-F7).

### FeatureRange (lines 1-101)

**Majors**

- **S-F1 (lines 12-15).** "The gate checks each change … It does not check
  the tree as a whole …" contrasts by negation. "Exceptions" here means
  suppressions, and line 34 uses the word for exception classes. Rewrite:
  "`just ci` checks each change against CLAUDE.md's rules, one change at a
  time. Duplication, surfaces that answer the same question twice, and
  suppressions whose written reason has expired build up across changes, and
  only a whole-tree audit measures them."
- **S-F2 (lines 18-21, 242, 422).** "Cases", "tests" and "test functions"
  are used interchangeably. Give the 440 in one unit.
- **S-F3 (lines 19-20, 272-273, 420).** The design gives "10 workers" in one
  place and `-n auto` in another, and leaves "reference machine" undefined.
  Name the machine once.
- **S-F4 (lines 22-23, 427).** Eight uncalled helpers against 9. Name the
  ninth (`leaf_of`).
- **S-F5 (line 29).** "No module-level import cycle" is a fragment framed by
  absence, and it is also wrong (see Stage 9). Rewrite as a positive
  statement of the measured graph.
- **S-F6 (lines 62-63).** "Library performance is not." ends on a
  punchline. Rewrite: "Library performance is out of scope. Test-suite run
  time is in scope (Workstream 5), because every change waits on it."
- **S-F7 (lines 68-69).** The heading frames the item by what is missing,
  "cruft" is informal, and `%4` is opaque. Rewrite the heading as "New test
  coverage" and name the milestone.
- **S-F8 (lines 39-40, 81-82, 139, 454).** The design gives both 26 and 32.
  Use 32 throughout.
- **S-F9 (lines 44-45, 393).** The design says both "both of its
  implementations" and "one implementation". "Has drifted" narrates history;
  state the mismatch, as lines 87-89 do.
- **S-F10 (lines 98-100, 414).** The design says "before its issue starts"
  in one place and "before the milestone opens" in another. Pick one.

**Nits**

- **S-F11 (lines 32, 229).** The design says 726 lines in one place and 850
  in another. "About 726" is false precision.
- **S-F12 (lines 24-25, 198).** The two counts of 19 read as the same set.
- **S-F13 (line 21).** "Stronger, later guards" is subjective; name the
  guards.
- **S-F14 (line 21).** "Has lost" narrates history; name the file that lacks
  the test.
- **S-F15.** The design uses both "subtractions" and "rules" for the
  TEMPORARY pyrefly entries.
- **S-F16 (line 36).** The parts of 2,601 shown on that line sum to 2,471,
  because `tools/` and `bench/` are missing there.
- **S-F17 (lines 42, 389).** The design says 3 spellings in one place and
  "four existing spellings" in another.
- **S-F18.** "The siblings" and "the six registries" are undefined at first
  use.
- **S-F19 (line 49).** "Every finding below" points the wrong way; the
  findings are above, in Problem.
- **S-F20 (lines 64-67).** "Cohesive" is unmeasured. Give full paths for
  `_structure_dto.py` and `gaps.py`.
- **S-F21 (lines 70-72).** "Each break this pass makes" is informal.
- **S-F22 (line 91).** "One recommendation was corrected." is a hook opener.
- **S-F23 (whole file).** Number style is mixed, and several sentences start
  with a numeral (lines 24, 31, 32, 33, 34, 245, 255, 362).

### DetailedRange (lines 102-504)

**Majors**

- **S-D1.** The ratchet set and where it runs contradict each other (lines
  115-125, 319, 415, 426, 433, 452). Keep the table as the one list, and run
  every ratchet in `just check`.
- **S-D2.** Goal 3 says "guard", and the Guard column holds "reported" and
  "sibling issue". Rename the column "Enforced by", or narrow the goal.
- **S-D3 (lines 319-320).** "…in `just quality`: no tool can tell…" is a
  colon reveal combined with a negation. Rewrite: "Comment references get a
  ratchet that only falls, because a person has to judge whether a reference
  explains a decision." Define "falling ratchet" once.
- **S-D4 (lines 277-279, 303-314).** Workstreams 5 and 6 contradict each
  other. "Gives way to" is figurative.
- **S-D5 (lines 303-311).** The rule drops CLAUDE.md's "open limitation or
  follow-up" without saying so. "Carries the `(GH-N)`" is untrue of
  GitLab-era commits.
- **S-D6 (lines 168-170).** The cycle count contradicts itself. Also say
  whether `model/urn.py:245` is the `model`/`_facets` cycle.
- **S-D7 (line 140).** Item 1.5's two branches carry no condition.
- **S-D8 (lines 112-113).** "The milestone" is never named. Write "at
  40ded75e" in place of "at the start".
- **S-D9 (lines 338, 460).** The enumeration row lists seven of nine
  members, and leaves out `.codes`, which CLAUDE.md's own example uses.
- **S-D10 (lines 356-357).** "A `str` is not identity" is quoted without a
  source. Link the `docs/upgrading.md` section.

**Nits**

- **S-D11.** The splits give 12 against the target of 11 or fewer.
- **S-D12.** About 25 names removed gives about 237 against a target of
  about 220.
- **S-D13.** No workstream lowers the radon row.
- **S-D14 (lines 104-106).** The restrictive framing delays the point and
  repeats the Order section.
- **S-D15.** The workstream headings should name the work, for example
  "Workstream 0: add the metrics script and ratchets".
- **S-D16 (lines 127-128).** Test counts do not vary by machine.
- **S-D17 (line 132).** Write "each fits in one PR" in place of "each is
  small".
- **S-D18 (lines 142, 143).** Name the dependency group. State the lock
  `_settled` takes in place of "which it no longer is".
- **S-D19 (lines 168-169).** "In a copy" is vague.
- **S-D20 (lines 175-176).** "…`preset = "all"`: no errors…" is a colon
  reveal.
- **S-D21 (lines 186-187).** The point is made twice.
- **S-D22 (line 192).** "…comments: 7 are stale." is a colon reveal.
- **S-D23.** The arrows are inconsistent: `->` in one place, `→` in another.
- **S-D24 (lines 216, 220).** "Low-cohesion" is vague, and "IM rules" is
  never expanded.
- **S-D25 (lines 225-227).** "Close to true" is vague, and the quotation of
  CLAUDE.md is inexact.
- **S-D26 (lines 231-233).** The referent of "which exists" is unclear.
- **S-D27 (lines 255-257).** "Trivia" is subjective. Folding into a
  parametrize is a merge filed under "Remove".
- **S-D28 (lines 261-270).** The unit of "under 10 s" is unclear, line 267
  is a fragment, and "the noise" is vague.
- **S-D29 (lines 284-286, 392).** The design lists three exception families
  in one place and five in another.
- **S-D30 (line 293).** "The up to 43 unannotated" is awkward.
- **S-D31 (lines 360-374).** "Stop being API" and "goes" are informal. "Does
  not suggest the REST client" should state the name instead.
- **S-D32 (lines 470, 486-490).** The risk headings are vague. "Touch no
  code" should read "change only docstrings and comments". The design cites
  `git log -S` in one place and `git log -L` in another.
- **S-D33 (lines 440, 458).** The table gives no units, and the "about", "≤"
  and "falling" forms are mixed.
