# Stage 5: initial zoom out

**Target:** `docs/design/quality-pass.md` (lines 1-504, full file), commit efe22a6d
**Reviewer lens:** `egm-zoom-out`, against the zoom-out standard
**Date:** 2026-12-17

**Verdict:** revise. No blockers, 9 majors, 6 nits. The objective is clear and
the evidence supports it. The problems are the scope, the order of the
workstreams, and an issue-reference rule that contradicts itself and the
current project rules.

The reviewer read the target, CLAUDE.md, the evidence README and the relevant
sections of `api.md`, `suppressions.md`, `layout.md`, `consistency.md` and
`tests.md`. It also read `tools/`, `mkdocs.yml`, `pyproject.toml` and
`src/sdmxlib/storage/resolve.py`, and grepped the sibling checkouts for deep
imports of the modules the design moves.

## Majors

### M1. Split Workstream 7 into its own design and milestone

**Scope:** lines 47-56, 104-106, 326-379, 408-410.

- Workstream 7 is a breaking release. It needs five maintainer decisions,
  its own `docs/upgrading.md` sections and work on the siblings' trackers.
  The siblings' costs (`api.md:312-330`) are about 90 statcatlib imports and
  about 20 sdmxlib-rest imports for D9 alone, plus 35 lines for D4.
- Some rows are design work in their own right.
  - "`validate*` raises; `check*` returns findings" redefines validation.
  - "the SQL fast path inside `LazyCodelist`" (line 342) is new
    implementation work, and the Non-goals exclude performance work (lines
    62-63).
  - Refusing `str` in the local lookups (lines 356-357) changes behaviour.
- The other workstreams share none of this. They are non-breaking cleanup
  plus guards.
- Goal 4 (lines 55-56) needs the siblings to move "in one release". The
  Non-goal at lines 70-72 says the siblings belong to other maintainers, so
  this milestone cannot close on its own.

**Change:** keep this design to Workstreams 0-6 plus the non-breaking
groundwork Workstream 7 needs. Move Workstream 7, D2-D4, D6, D7 and D9 into a
separate public-API design with its own milestone. Rewrite Goal 4 to say that
this milestone leaves the API unchanged and the API pass has its own design.

### M2. Workstreams 1 and 4 break the public API before Workstream 7's release

**Scope:** lines 104-106, 136, 225-227, 329, 383-384, 479-483.

- Lines 104-106 say only Workstream 7 changes the public API. Two earlier
  workstreams contradict that.
  - Workstream 1.1 resolves D6, and the recommended answer is "Drop".
    `DataStore` and `WriteSource` are in `sl.*` (`api.md:123, 258`), so
    dropping them is a break, and it lands in the first workstream.
  - Workstream 4 moves `model/convert.py` to `formats/` (line 225), and D7
    makes `to_dict`/`from_dict` internal. Both names are in `sl.*`
    (`api.md:258`).
- Line 329 lists D6 and D7 as Workstream 7's decisions, yet their work sits
  in Workstreams 1 and 4.
- The Risks bullet at lines 481-483 says Workstream 4 moves only private
  modules apart from `model/validation.py`. The modules that move include
  `storage/lazy.py`, `model/convert.py` and `query/query.py`, and none of
  them has an underscore. `api.md:278` counts every non-underscore path as
  de facto API (117 modules).
  - The sibling checkouts import none of the moved modules. The only hit is
    a message string naming `sdmxlib.storage.lazy.LazyHierarchy` at
    `sdmxlib-rest/tests/test_stub_never_materialises.py:306`. External users
    of those paths still break.

**Change:** do one of the following.

- Make 1.1 "realign the protocol and add a conformance test" now, and leave
  dropping it to the API release. Hold the `convert.py` move until D7 is
  answered.
- State that Workstream 1.1 and Workstream 4's `convert.py` move ship inside
  the API release.

Also correct the Risks bullet so that it names the non-underscore modules
that move.

### M3. The dependency of Workstream 3 on Workstream 4 is misstated

**Scope:** lines 166-170, 198, 400-404, 430-431.

- The design says 14 of the 16 `PLC0415` imports hoist "once Workstream 4
  breaks the `storage`/`query` cycle".
- The evidence says they hoist today. `suppressions.md:76` reads "With all 14
  hoisted together, every one of the 214 modules still imports first without
  error", and `suppressions.md:61-74` marks each as FIX with no prerequisite.
- Only the import from `local/registry.py:1754` into `builders` waits on
  Workstream 4 (`suppressions.md:63, 81-86`). Once Workstream 4 makes that
  move, the evidence gives a target of 1 (`suppressions.md:92`). The design
  gives 2 at lines 166, 198 and 431.
- The Order section contradicts itself. Line 401 lets Workstream 3 run "in
  any order", and lines 403-404 make Workstream 4's cycles come first
  "because Workstream 3's function-level imports depend on them".

**Change:**

- State that the 14 hoists do not depend on Workstream 4, and name the one
  import that waits for the `builders` move.
- Set the target to 1. If hoisting before Workstream 4 would make the new
  acyclicity guard (lines 213-214) fail when it lands, give that as the
  reason for the order.
- List each real dependency in the Order section:
  - Workstream 3's `builders` import comes after Workstream 4's cycles.
  - Workstream 6's `TYPE_CHECKING` bullet (lines 294-295) comes after
    Workstream 4.
  - Workstream 6's SQL path helper comes after Workstream 1.2.
  - Workstream 6's exceptions come after D5.

### M4. Workstreams 5 and 6 give two rules for issue references in test docstrings

**Scope:** lines 277-279 and 303-314.

- Workstream 5 says the history in test docstrings "gives way to one line
  naming the issue where the test pins a regression".
- Workstream 6 says no docstring in `tests/` carries an issue reference, and
  a regression test's issue "moves to a comment only when the issue holds
  the reproduction".
- The two workstreams run in parallel (lines 401-407), and both rewrite the
  same 1,502 test docstrings while Workstream 5 moves and folds the files.

**Change:** delete the Workstream 5 sentence or make it match Workstream 6.
Do the cleanup of references in test docstrings inside Workstream 5's
content PRs, after the files move, so that each file is touched once.

### M5. The blanket docstring ban conflicts with CLAUDE.md's rule

**Scope:** lines 303-324; `CLAUDE.md:159-168`.

- CLAUDE.md keeps a reference wherever the reader needs the issue: an open
  limitation or follow-up, a measurement or decision recorded in the issue,
  or a regression test. In a public docstring the reference must be a full
  link.
- Workstream 6 bans references in docstrings outright. It keeps them in
  comments only when they explain a decision or a measurement, so the
  comment rule loses "open limitation or follow-up".
- The audit's own example of a reference kept for a good reason is a
  docstring. `consistency.md:285-288` cites `storage/resolve.py:49-60`, and
  `src/sdmxlib/storage/resolve.py:50-58` is the docstring of `istring_sql`,
  which cites the #380 measurement. The new rule deletes that reference or
  pushes the reasoning out of the docstring into a comment, although the
  rule's own exception says such reasoning keeps its reference.
- Public docstrings that cite an open limitation, such as `formats/gaps.py`
  citing open issues (`consistency.md:288`), lose their link. A user
  reading an installed wheel cannot run `git blame`.
- The replacement at lines 321-323 drops the clause that also governs the
  user docs (`docs/` outside `docs/design/`). The design does not say
  whether the user docs keep the rule to link in full or leave out.
- The argument for the trail (lines 305-307, 486-490) assumes "the commit
  that introduced it carries the `(GH-N)`". Most of the 2,601 references are
  GitLab-era `#N` (`CLAUDE.md:145-148`), and the `(GH-N)` commit convention
  postdates the move. The design neither checks that those commits carry an
  issue nor offers another route to the issue.
- `consistency.md:230-236` finds that most references are provenance tags,
  which GH-85 already forbids. Enforcing the current rule removes most of
  the count with no change of policy.

**Change:** choose one of the following, and make the CLAUDE.md change a
maintainer decision (see M8).

- (a) Enforce the current rule, which removes the provenance tags. Add a
  guard for bare `#N` in public docstrings, as an extension of
  `tools/mkdocs_issue_links.py` (`mkdocs.yml:146-147`) or as a new arm of
  the docstring check, and keep the exceptions for what the reader needs.
- (b) Keep the ban, and do the following:
  - add "open limitation" to the comment exception;
  - say where the reasoning behind a measurement goes when it sits in a
    docstring today;
  - state the rule for the user docs;
  - check the blame trail on a sample of GitLab-era references.

### M6. The issue-reference figures are not in the evidence and do not add up

**Scope:** lines 35-36, 303-305, 310-311, 451-452.

- 969 + 1,502 + 41 + 49 = 2,561, which is 40 short of the 2,601 the design
  states.
- None of 2,601, 969, 1,502, 1,588 or 918 appears in the evidence directory.
  `consistency.md:216-224` reports 820 `#N` in `src/` docstrings, counting
  bare `#N` only.
- Lines 5-7 promise file:line evidence for every claim.

**Change:** add the measurement and its method to `consistency.md` §4,
including whether `GH-N`, `!N` and `%N` are counted, and correct the sum.

### M7. The design's own guards do not meet Goal 3

**Scope:** lines 53-54 and 412-466.

- Goal 3 gives each kind of finding a guard that fails when the finding
  comes back. About 25 metric rows are only "reported", among them:
  - modules over 1,500 lines;
  - clone clusters;
  - functions at radon grade D;
  - duplicate test groups;
  - hand-quoted SQL;
  - identifier-quoting helpers;
  - caches missing from `caching.md`;
  - bool parameters callable by position.
- No workstream lowers the radon grade D count (line 445, from 7 to 3 or
  fewer).
- The design gives two places for its ratchets to run.
  - Line 319 puts the comment-reference ratchet in `just quality`.
  - Line 415 defines a "Ratchet" as a guard in `just check`.
- Line 124 ratchets "bare `#N` references in public docstrings". Workstream
  6's `check_docstrings` arm, at a target of zero over every docstring,
  makes that ratchet redundant.

**Change:**

- Narrow Goal 3 to the rows that have a real guard, or add guards for the
  reported rows.
- Drop the radon row or give it a workstream.
- Remove the ratchet at line 124.
- Say which command runs the ratchet on comment references.

### M8. Several of D1-D9 cannot be answered as framed

**Scope:** lines 381-396.

- **D1** bundles separate approvals into one yes or no. Its reason ("each
  removes a subtraction that measures 0 or adds a ratchet") does not cover
  all of them:
  - `builders/**` S608 becomes a new line suppression (lines 190-191);
  - the 23 `# type: ignore` conversions in `tests/` are suppression
    changes, which `CLAUDE.md:769-770` says need approval like any other;
  - the `Operators[P]` mixin moves 2 `bad-override` suppressions (lines
    171-176);
  - the 19 written reasons edit suppression lines.

  List each configuration or suppression change as its own item.
- **D3** rests on a count nobody has taken ("size the test-suite call sites
  first"). Measure the call sites before asking.
- **D6** gives "it has one implementation" as its reason. Lines 44-45 and
  136 name two implementations, and dropping the protocol is a break (M2).
- **D8** is an engineering measurement, as its recommendation says ("measure
  the threshold"). Take it off the maintainer's list.
- **D9** leaves out two facts:
  - its cost, about 90 statcatlib and 20 sdmxlib-rest imports
    (`api.md:280`);
  - the proposed module set excludes `sdmxlib.model.*`, which the siblings
    import (`api.md:278`).

  Line 329 does not list D9 among Workstream 7's decisions, though the Risks
  bullet at lines 479-480 depends on it.
- The rewrite of CLAUDE.md's "Issue references" section (lines 321-324)
  changes a project rule and has no decision. Add a D10.
- Lines 383-384 say each decision blocks only its own workstream. That is
  false for three of them:
  - D6 blocks Workstream 1;
  - D7 blocks Workstream 4;
  - D5 blocks Workstream 6, and line 286 lists three families where D5
    lists five.

  Give each decision the workstreams it gates.

### M9. A smaller shape that delivers the guards first

**Scope:** lines 9-16, 102-106.

- The Problem section gives the root cause at lines 12-15: the gate never
  checks the tree as a whole. Workstream 0 and the guards for each finding
  fix that cause, and the cleanup lowers the counts once.
- One milestone holds eight workstreams, 47 metric rows and nine decisions.
  It cannot close until every reported target is met or waived (lines
  502-503).

**Change:** make the first milestone Workstreams 0 and 1 plus guards that
ratchet from today's counts. Run Workstreams 2-6 as smaller milestones, each
of which lowers a ratchet, and give the API its own design (M1). Each
milestone then closes on its own guards.

## Nits

- **N1. Reuse the existing ratchet (lines 110-127).** `tools/count_any.py`
  with `tools/any_baseline.txt` is already a two-way ratchet with `--write`
  (`CLAUDE.md:747-751`). Say that Workstream 0 generalises it.
- **N2. List the new tools as dependencies (lines 156-159, 445).** `vulture`
  and `radon` are not in `pyproject.toml`. Add them as dev dependencies with
  upper bounds (`CLAUDE.md:634-639`).
- **N3. Name one action in 1.1 (line 136).** "D6 settles drop or realign"
  leaves the work open. Once M2 is settled, name the action.
- **N4. List only mechanical PRs in `.git-blame-ignore-revs` (lines
  486-490).** Workstream 6 renames regression tests and judges comments one
  by one, so its PRs carry real changes that `--ignore-rev` would hide.
- **N5. Name the milestone in place of "%4" (line 69).** A new reader cannot
  resolve the bare reference.
- **N6. Check that the cache move adds no behaviour (lines 296-299).**
  Moving the unbounded `RestRegistry._refused` onto `SingleFlight` bounds it.
  Confirm this stays inside the "no new behaviour" Non-goal, or file it
  separately.
