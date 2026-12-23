# Migration: a 2.1 change set of the plan's identity-keeping fixes

Status: implemented ([GH-644](https://github.com/StatCat-Suite/sdmxlib/issues/644)).

A .Stat data space stays live on SDMX 2.1 (NSI) for months before it moves
to FMR. `Plan.remediate(answers)` returns the plan's changes that keep every
artefact's identity, as an SDMX 2.1 message to load into the live space now.
Each change made early is one less decision at cutover, and one less
difference between the live space and its 3.0 copy. sdmxlib-migrate asked
for it (its #7).

## API

```python
remediation = plan.remediate(answers)   # the answers Plan.apply takes
remediation.message    # StructureMessage: only the artefacts it changes, at their source URNs
remediation.changes    # tuple[Change]: rule, urn, path, before and after, per change
remediation.deferred   # tuple[str]: keys of the changes and answers that wait for cutover
remediation.settled    # tuple[str]: keys of the findings a plan of the remediated source lacks
```

`remediate` takes `answers` and `partial` as `apply` does, and raises in the
same cases. `remediation.message` passes `check_serialisable(version="2.1")`.
`Target` keeps refusing `"2.1"`: the plan is still a plan for the 3.x
target, and only the change set is written in 2.1.

## Which edits keep identity

`remediate` reads each edit of the plan's changes and chosen options, and
translates it into 2.1 or defers it. The translation is a function of the
edit, the source artefact, and what `apply` does with all the edits; it
needs no list of rules.

| Edit | In 2.1 | Why |
|---|---|---|
| `Move(X.Y → X.Y.0)` of a non-final `X.Y` | `isFinal="true"` on `X.Y` | 3.x reads `X.Y.0` as final `X.Y`; 2.1 says it with the flag |
| any other `Move`: to `X.Y.0-draft`, `version.semantic`'s final `X.Y → X.Y.0`, a rename, `fmr.version-increment`, a bump, `0.x → 1.0.0` | deferred | changes a URN |
| `Add` of an agency scheme the source holds, with more agencies | the scheme, extended | keeps its URN |
| `Add` of a sub-agency scheme the source lacks | the scheme (D1) | declares what FMR needs; no existing identity changes |
| `Add` of an `SDMX:AGENCIES` the source lacks | deferred | the live registry serves its own; loading one would replace it |
| `Omit` | deferred | a deletion |
| `SetField`, `Transform`, any other `Add` | deferred | 3.x-only content, or a remodel |

An edit counts only as `apply` makes it. `apply` drops every edit to an
artefact an `Omit` leaves out, and composes the moves of one artefact, a
chosen option's overriding a change's. So a `Move` translates only when it
is the composed move for its artefact, and nothing left out translates. A
`stabilise` answer for a referrer whose reference another answer omits is
deferred.

A finding is in `changes` when all its edits translate, and in `deferred`
when any is deferred, so a finding is never half made (D2). Each artefact
appears once in `message`.

With the issue's 11 spaces this covers `version.non-final` answered
`final` (4,240), `fmr.unstable-reference` answered `stabilise` when what it
stabilises is a non-final `X.Y` (18), and `agency.scheme` (7).

## `settled`

`remediate` plans the remediated source again, with the policy, agency names
and `unnamed` the plan was made with, and `settled` is the plan's findings
that the second plan lacks. A prediction from the rules would restate the
rules; the second plan is the thing a caller will run.

The second plan can also gain findings, of two kinds:

- each artefact made final now gets the no-input changes a final `X.Y`
  gets, `version.semantic` and `version.is-final-dropped`;
- an FMR plan judges stability as its policy stands, so the first plan
  counted a non-final referrer as a draft and asked nothing about its
  references. Made final in the source, it gets an `fmr.unstable-reference`
  question, which the same answers settle (`Plan.settled`).

## Invariants and their tests

`tests/unit/migration/test_migration_remediate.py` holds each as a property
over generated messages (codelists at `0.2`, `1.0`, `1.0.0`, `1.1`, `2.0` with
every 2.1 flag, and a concept scheme over some of them), both targets, and
an answer to every question:

1. Every artefact in `message` has a URN the source holds, but for an added
   sub-agency scheme (D1).
2. Planning the remediated source again loses exactly `settled`, gains only
   the findings listed above, and settles each answer the change set made.
3. Applying the remediated source with the same answers, less `settled`,
   gives the same 3.x message as applying the original: each URN on both
   sides, and `sl.diff` empty for each artefact. One case drops an answer:
   a `stabilise` whose move to `1.0.0` collides with an artefact made final,
   which the second plan cannot offer. The test asserts every edit of that
   answer targets an artefact another answer omits, so it changed nothing.

Invariant 3 compares the translation with the migration itself, so a
translated edit that means something else in 2.1 fails it. It found the
`Omit` precedence above, and a defect in the stability rule: `stabilise`
offered to move two versions of one artefact, `1.0.0-draft` and `0.2`, both
to `1.0.0`. The rule now records each version it hands out
(`test_migration_fmr_stability.py`). A sabotage case asserts the comparison
sees a change set that finalises an artefact answered `draft`.

## Decisions

**D1. A new sub-agency scheme is included.** `agency.scheme` adds
`CA1:AGENCIES(1.0)` when the source lacks it, as .Stat NSI serves
sub-agencies whose scheme it does not serve. Adding it changes no existing
artefact's identity, and the live space gains the declarations FMR needs. A
new `SDMX:AGENCIES` is deferred.

**D2. A partly translatable finding is deferred whole.** A `stabilise`
answer can move a non-final `X.Y` (translatable) and a final `0.2` to `1.0.0`
(a rename). Making the translatable part would leave the source in a state
no plan asked for.

## Left out

`version.semantic-non-final` answered `final` keeps an `X.Y.Z` at its
version, and 2.1 could say so by clearing `isFinal="false"`. Its option has
no edit, since 3.x reads `X.Y.Z` as final, so the edit-by-edit translation
leaves it out. The issue's 11 spaces hold none.
