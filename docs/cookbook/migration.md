# Migrating a 2.1 registry to SDMX 3.0 and FMR

Moving a registry's structures from SDMX 2.1 (a .Stat NSI, say) to SDMX 3.0
(a Fusion Metadata Registry) is a set of changes to its artefacts. Some are
mechanical, such as `1.0` becoming `1.0.0`. Some need a person to choose,
such as whether a non-final `1.0` becomes a draft or a final version. Some
cannot be made at all. `sl.migration` finds all three before anything is
sent, makes the changes and the choices, and checks the result.

The steps, in order:

1. Copy the source registry, byte for byte.
2. Plan the migration: what changes, what needs a decision, what cannot move.
3. Decide, by policy and by answer.
4. Apply the plan.
5. Check the result against what the target already holds.
6. Submit it to the target, and read every accepted artefact back.

## 1. Copy the source

Every later step reads the copy, so it re-runs offline from the same input.
`download_all_structures` asks for every structure resource the API names,
every version of each, and writes the registry's bytes unparsed. Each
resource is recorded as `written`, `none-held` (a 404) or `refused`, in the
returned records and in `downloads.json` beside the files:

```python
nsi = "https://nsi.example.org/rest"
with sl.RestRegistry(nsi, api="2.1") as source:
    records = source.download_all_structures("copy/", fmt=sl.StructureFormat.SDMX_ML_2_1)
print([r.resource for r in records if r.status == "written"])   # ['codelist']
```

A registry reads a bare query as `latest`, which misses every older version
it holds, so the copy asks for `version=all`.

Read the copy back as one message:

```python
msg = sl.read_all_structures("copy/")
print(len(msg.all_artefacts()))   # 13
```

## 2. Plan

A plan reads the message and changes nothing. `Target.fmr("12.5.0")` is
SDMX-ML 3.0, plus the deviation FMR shares with .Stat NSI (code parents
like `1` or `_T`, which the 3.0.0 XSD cannot name), plus the rules FMR
12.5.0 was recorded enforcing beyond the XSD:

```python
target = sl.migration.Target.fmr("12.5.0")
plan = sl.migration.plan(msg, target=target)
print(len(plan.questions))   # 11
```

- `plan.changes` are made with no input: a final `1.0` becomes `1.0.0`, a
  `StructureSet` (which 3.0 removed) is left out, its maps kept.
- `plan.questions` need a person. Each has a stable `key`, its `options`, and
  usually a `recommended` option. A non-final `1.0` asks whether it becomes
  `1.0.0-draft`, `1.0.0`, or is left out.
- `plan.blocked` cannot move, and each says what would let it.

`sl.migration.rules(target)` lists every rule a plan against the target can
produce, with a title and a one-sentence explanation for a data owner, the
kinds of finding it makes, what each of its options does, and whether the
SDMX 3.0 information model, the target format or the target registry drives
it:

```python
for entry in sl.migration.rules(target):
    print(entry.id, entry.title, entry.produces, list(entry.options))
```

## 3. Decide

A policy answers every question of one rule at once. One policy serves a
whole registry, since a rule that asks nothing of one message is not an
error:

```python
plan = sl.migration.plan(
    msg,
    target=target,
    policy={
        "version.non-final": "draft",
        "format.loss": "accept",
        "fmr.actual-constraint": "omit",
        "fmr.unstable-reference": "draft-referrer",
    },
)
print([q.rule for q in plan.open])   # ['fmr.release-calendar']
```

The last two policy entries are FMR's. It refuses every Actual data
constraint, so this policy leaves them out of the load. It also refuses a
final artefact that references a draft or a `0.x` version, which the
`draft` answer makes of a final DSD over a non-final codelist, so this
policy drafts the DSD too, with every final artefact that references it.
`fmr.unstable-reference` judges the versions the other answers make, and
`apply` judges it again on the answers it is given: once one of them makes
the reference stable, the question is settled and its answer changes
nothing. A question that recommends nothing, such as `version.semantic-clash`,
makes no move until it is answered, so the plan also asks about each referrer
an option of it would leave on a draft, and settles that question under any
other answer. If answers given to `apply` make a reference it did not ask about,
`apply` raises and asks for a new plan. FMR also refuses an artefact at a three-part
version that references a two-part one, which `version.external` answered
`leave` makes; `fmr.legacy-reference` asks about each such referrer, and
is settled the same way when `apply` is given `final` or `draft` for that
`version.external` question.

FMR judges each final version of an artefact against the final version
numbered before it, and refuses one numbered below the step its change
needs. A version that removes an item or a component, or changes one
incompatibly, needs the next major. A version that adds one, or references
something at a new minor version, needs the next minor, so `1.0.3` cannot
add a code to `1.0.0`. A patch version may change names, descriptions,
annotations and the order of items. Occurrences count too
([GH-700](https://github.com/StatCat-Suite/sdmxlib/issues/700)): a metadata
attribute whose bounded `max_occurs` rises needs the next minor, and one
whose maximum falls, or moves to or from unbounded, needs the next major, as
does one made presentational. A data attribute or a concept needs the next
major when its `min_occurs` moves to or from 0, or its `max_occurs` moves
between 1 and a higher bound. `fmr.version-increment` asks once per
artefact: `renumber` (recommended) moves each such version to the step it
needs, with the versions after it and every reference following,
`omit-earlier` leaves out the versions before the last such change, with
what references them, and `keep` sends them to be refused
([GH-687](https://github.com/StatCat-Suite/sdmxlib/issues/687)). A dataflow's
`fmr.version-increment` question,
asked because its structure moves to a new major, is settled the same way
when `apply` is given `keep` for the structure's question, a provision
agreement's by its dataflow's, and a metadata provision agreement's by its
metadataflow's. Each of these questions lists in
`depends_on` the keys of the questions whose answers can settle it, and
`plan.settled(answers)` names those the answers settle, so a workbook can
show a settled row as answered.

A 2.1 registry can hold one artefact at `1.0` and at `1.0.0`, two versions,
and 3.x numbers `1.0` as `1.0.0`. The plan asks a `version.semantic-clash`
question for each such `1.0` and recommends no answer, so a person or a
policy chooses: `keep-legacy` keeps `1.0`, `bump` moves it to the next free
minor version, `keep-semantic` leaves it out with its references naming
`1.0.0`, and `omit` leaves it out. On `Target.fmr`, `bump` moves to the next
free major version instead when FMR would refuse the minor one, as it
refuses `2.2.0` holding fewer codes than `2.1.0`, and its consequence says
so. `question.differences` lists where the
two versions disagree, empty when they are equal
([GH-649](https://github.com/StatCat-Suite/sdmxlib/issues/649)). FMR holds
the two side by side, and refuses an artefact at a three-part version that
references a two-part one, so whatever references a kept `1.0` stays at a
two-part version too.

One question is left: FMR refuses a
constraint with both a release calendar and cube regions, and the rule
recommends nothing, since stripping the calendar loses it. Answer it, and
override the policy for one artefact:

```python
answers = {q.key: "strip" for q in plan.open}
first = plan.questions[0]
answers[first.key] = "final"
```

A question key is the rule and the artefact's URN, so the same message
planned again asks the same keys, and answers recorded in a workbook apply
to the next run.

Two kinds of input come as arguments rather than answers:

- `annotation_refs={"METADATA"}` treats the titles of those annotation types
  as references, which .Stat uses to link a DSD to its MSD. They then follow
  every move.
- `agency_names={"CA1.QOL": {...}, "CA1:AGENCIES": {...}}` names the
  sub-agencies a maintainer such as `CA1.QOL` needs declared, and their
  parent's scheme if the message lacks it. When the message holds
  `SDMX:AGENCIES`, as a .Stat NSI space does, it also names each top-level
  agency that scheme lacks, as `{"UNICEF": {...}}`. On `Target.fmr`, every
  top-level agency the registry does not declare needs a name, as
  `{"STC": {...}}`, whether the message holds `SDMX:AGENCIES` or not; FMR
  adds the agencies sent to its own. The plan reads what the registry
  declares from `held=`: pass the registry's `SDMX:AGENCIES`, as
  `plan(msg, target=target, held=[fmr.get(scheme_urn)])`. Without it the
  plan counts `SDMX` alone, which is all a new FMR declares. The
  `sdmxio/fmr-mysql` image loads 18 more agencies, `ESTAT` and `ECB` among
  them, as demo data unless it starts with `FMR_LOAD_DEMO_DATA=false`
  ([GH-710](https://github.com/StatCat-Suite/sdmxlib/issues/710)). The IM
  requires every name, and the plan invents none.

An agency with no name is an `agency.unnamed` block at that agency, such as
`Agency=CA1:AGENCIES(1.0).QOL`, and a new scheme with no name is one at the
scheme. Each block's `holds` lists the artefacts it holds back: what the
agency and its sub-agencies maintain. The scheme still declares the agencies
that have names. A plan made only to test or preview a load can leave those
artefacts out instead, with what references them:

```python
preview = sl.migration.plan(msg, target=target, agency_names={"CA1.QOL": {"en": "Quality of Life"}}, unnamed="omit")
```

A registry's own conventions go in rules of the caller's own, which the
target hands to `plan` after the built-in ones. `omit_agencies` is one:
it leaves out every artefact a test or training agency maintains, and every
artefact that references one left out, so the load never names an artefact
it does not hold:

```python
target = sl.migration.Target.fmr("12.5.0", rules=[sl.migration.omit_agencies("TEST", "TRAINING")])
```

`omit` does the same for artefacts named by URN, such as ones a person held
back or the plan blocked. `referrers` answers what leaving some out takes
with it, each referrer with the URN it references, for example the DSDs an
FMR `keep` answer brings down with a refused codelist:

```python
blocked = [urn for b in plan.blocked for urn in (b.urn, *b.holds)]
target = sl.migration.Target.fmr("12.5.0", rules=[sl.migration.omit(*blocked, reason="blocked")])
taken = sl.migration.referrers(msg, blocked)
```

A `Rule` of your own yields `Change`, `Question` and `Blocked` findings with
the same edits, and declares the options its questions take, so a policy
answers them as it answers the built-in rules.

Three more FMR questions each concern one artefact FMR refuses:

- `fmr.constraint-code` asks about a constraint that names a code the
  codelist of its dimension or attribute lacks. FMR resolves every value of
  a cube region and of a key set's key. `strip` (recommended) takes those
  values out, which selects the same data, and is left out when it would
  empty an included selection; `omit` and `keep` are the others.
- `fmr.time-period-id` asks about a data structure with an attribute, or a
  dimension enumerated by a codelist, whose id is `TIME_PERIOD`, which FMR
  reserves for the time dimension: `omit`, or `keep` and be refused.
- `fmr.repeated-concept` asks about a metadata structure with two top-level
  metadata attributes whose concepts have one id: `omit`, or `keep`.

An option of an `fmr.` rule that leaves an artefact out also leaves out each
artefact that references it, directly or through another, as `omit` and
`omit_agencies` do: FMR refuses a reference to an artefact it does not hold.
A dataflow of a data structure left out goes with it, and so does a
categorisation of that dataflow; each one's fate gives the reference as its
reason. A `HierarchyAssociation` sdmxlib would add for that data structure
is not added, and its fate is `omitted` with the same reason. The `omit` of `format.loss` and of the `version.` rules leaves
references naming the artefact, for a target that holds it already. On an FMR
target `expected` gives each such referrer as refused, naming the artefact in
`follows`, and `expected_for(held=...)` lifts that when the registry holds it
([GH-699](https://github.com/StatCat-Suite/sdmxlib/issues/699)).

Three rules remodel what 3.0 has no place for:

- `fmr.id-case` asks to rename a maintainable whose id has lower-case
  letters: FMR stores `CL_low` as `CL_LOW`, and a reference to `CL_low`
  stops resolving. Two ids that differ only by case are blocked
  (`fmr.id-case-clash`), since FMR stores the second under the first one's
  URN.
- `hierarchy.association` binds each hierarchy a 2.1
  `HierarchicalCodelist` carried to the dimension its codelist enumerates,
  with a `HierarchyAssociation`, or asks when the codelist enumerates
  several.
- `structure.measure-dimension` asks whether a 2.1 MeasureDimension becomes
  a dimension enumerated by a codelist of its concepts, or one measure per
  concept. It leaves out an option it cannot build, such as measures whose
  ids a dimension already has, and says why.

## 4. Apply

`apply` makes the changes and the chosen answers. It moves each artefact's
identity with `sl.rewrite`, so every reference follows, and it checks that
the result is writable for the target:

```python
applied = plan.apply(answers)
migrated = applied.message
print(sorted({a.version for a in migrated.all_artefacts()}))   # ['1.0', '1.0.0', '1.0.0-draft']
```

The `1.0` left is the agency scheme's: SDMX-ML 3.x writes organisation
schemes with no version. An open question refuses to apply unless
`partial=True` says so.

`applied.fates` says what happened to each artefact, by URN. A source
artefact is `migrated`, with its URN in the result after every move, or
`omitted`, with the rule and the reason. An artefact sdmxlib added, such as
an agency scheme, is `added`; one it left out with an artefact it references
is `omitted`. Each fate lists the changes and the answered
questions behind it.

`applied.moves` maps each source URN that changed to its new one. A data
platform that keeps its data when the structures move, as a .Stat data
space does on the way to FMR, re-links each dataflow and DSD through it,
and consumers re-point their URLs and queries:

```python
for old, new in applied.moves.items():
    print(old, "->", new)
```

An item moves with the artefact that holds it. A column mapping or a stored
query can name a code, a concept or a dimension, and `applied.moved` resolves
any source URN, an artefact's or an item's, to its URN in the result, or
None when nothing in the result carries it:

```python
codelist = msg.codelists[0]
code = codelist.ref_to(codelist.codes[0].id)
new_code_urn = applied.moved(str(code.urn))
```

`applied.expected` says what the target registry is expected to do with
each artefact of the result, by its URN there: accept it, refuse it, or hold
it under another URN. A refusal names the rule and the answer behind it,
such as `keep` on an `fmr.*` question, or the refused artefact it references
(`follows`). An accepted artefact lists in `read_back` the changes the
target makes to it, each a `Change` with its rule and the path of the field
it changes, so a load can be scored artefact by artefact before cutover:

```python
refused = [urn for urn, e in applied.expected.items() if e.verdict == "refused"]
```

An open question counts as its artefact sent as it is, so with
`partial=True` an open `fmr.*` refusal is expected refused.

### Changes the 2.1 source can take now

A source registry can stay live on SDMX 2.1 for months before cutover.
`plan.remediate` returns the changes and chosen answers that keep every
artefact's URN, as an SDMX 2.1 message to load into the live source now:

```python
remediation = plan.remediate(answers)
fixes = sl.to_xml(remediation.message, version="2.1")
for change in remediation.changes:
    print(change.rule, change.urn, change.path, change.before, "->", change.after)
```

Two kinds of edit keep a URN. An artefact answered `final` (or made stable
by `stabilise`) moves from `1.0` to `1.0.0`, which 3.x reads as final, so in
2.1 it stays at `1.0` with `isFinal="true"`. An agency scheme the plan
extends declares its agencies at its own URN, and a sub-agency scheme the
source lacks, such as `CA1:AGENCIES`, is added. A new `SDMX:AGENCIES` waits:
the source registry serves its own. Every other edit waits for cutover:
another version move, a rename, a deletion, and what only 3.x can express.
A change or an answer is made whole or waits whole, and `remediation.deferred`
lists the keys of those that wait.

Once the change set is loaded, plan the source again. That plan no longer
has the findings in `remediation.settled`, so leave their answers out:

```python
answers_after = {k: v for k, v in answers.items() if k not in remediation.settled}
```

The plan of the remediated source, applied with `answers_after`, migrates
to the same 3.x message as this plan applied with `answers`. Where an
answer chose `stabilise` for a reference another answer leaves out, the
second plan can offer no `stabilise` for it, and that answer changed
nothing.

## 5. Check against the target

A final version cannot change, and FMR refuses to replace one with other
content. Copy what the target already holds, the same way the source was
copied, and compare:

```python
fmr_url = "https://fmr.example.org/ws/public/sdmxapi/rest"
with sl.FmrRegistry(fmr_url, auth=("user", "password")) as fmr:
    fmr.download_all_structures("fmr-copy/", fmt=sl.StructureFormat.SDMX_ML_3_0)
held = sl.read_all_structures("fmr-copy/")
print(sl.migration.conflicts(migrated, held))   # ()
```

Each conflict names the artefact and `sl.diff`'s paths. A path FMR
normalises on load is its spelling: the plan reports those as
`fmr.related-dimensions`, `fmr.related-measures`, `fmr.monolingual`,
`fmr.bare-text-format`, `fmr.min-occurs`, `fmr.unbounded-occurs`,
`fmr.time-range`, `fmr.key-validity`, `fmr.metadata-link`,
`fmr.annotation-urls`, `fmr.uri`, `fmr.external-reference`,
`fmr.start-time`, `fmr.value-language` and the structural details
`fmr.optional-dimensions`, `fmr.hierarchy-level`,
`fmr.frequency-format-mapping`, `fmr.fixed-value-map-values`,
`fmr.fixed-value-map-annotation` and `fmr.attribute-list-annotations`. `SDMX:AGENCIES` conflicts on the agencies FMR holds
of its own, which it keeps beside the ones sent. `Applied.expected` covers
those of the `SDMX:AGENCIES` the plan was given in `held=` as
`fmr.root-agencies-kept`, or `SDMX` alone without one, and
`applied.expected_for(action="replace", held=[scheme])` those of the
`SDMX:AGENCIES` the registry held before the load
([GH-688](https://github.com/StatCat-Suite/sdmxlib/issues/688)).

## 6. Submit and verify

`submit` checks the message again, then sends each artefact alone, in an
order each can load in, so FMR's verdict names every artefact rather than
the first problem in an atomic message. `verify` reads every accepted
artefact back, and raises naming any FMR does not serve:

```python
with sl.FmrRegistry(fmr_url, auth=("user", "password")) as fmr:
    report = fmr.submit(migrated, target=target)
    report.verify(fmr)
print(len(report.accepted), len(report.refused))   # 12 0
```

`verify` is there because a 200 is not proof: FMR 12.4.2 reported success
on a submission it had truncated.

To add a migration to an FMR that already holds part of it, send only the
new artefacts with `only=`, and `action="append"` so nothing it holds is
replaced. The whole message is still checked as writable, so a new artefact
may reference one FMR already holds, and the new ones go in the whole
message's order
([GH-625](https://github.com/StatCat-Suite/sdmxlib/issues/625)):

```python
held = [found for a in migrated.all_artefacts() if (found := fmr.get(sl.artefact_urn(a))) is not None]
holds = {sl.artefact_urn(found) for found in held}
new = [
    sl.artefact_urn(a)
    for a in migrated.all_artefacts()
    if isinstance(a, sl.AgencyScheme) or sl.artefact_urn(a) not in holds
]
expected = applied.expected_for(action="append", held=held, only=new)
report = fmr.submit(migrated, target=target, only=new, action="append")
```

`submit` drops everything the registry had read, so a `get` after it asks
FMR again and a read-back on the same `FmrRegistry` sees what the load left
([GH-679](https://github.com/StatCat-Suite/sdmxlib/issues/679)).

Send each agency scheme with the new artefacts, as `new` does above. FMR
refuses an agency scheme it holds under `append`, so `submit` reads the held
scheme and sends the agencies it lacks under `replace`: the new agencies
alone for `SDMX:AGENCIES`, which FMR adds to its own, and the held agencies
with the new ones for a sub-agency scheme such as `OECD:AGENCIES`, which FMR
replaces whole. Every agency the registry declares stays as it holds it. An
artefact whose agency scheme is held back is refused when FMR does not
declare its agency
([GH-674](https://github.com/StatCat-Suite/sdmxlib/issues/674)).

Under `append` FMR 12.5.0 refuses an artefact it holds with other content,
and every version of an artefact it holds at a stable version, such as
`1.0.0`: a later one, an earlier one or a draft. A draft, a `0.x` or a
two-part version held refuses nothing. Such a refusal names the artefact
FMR holds in `replaces`
([GH-673](https://github.com/StatCat-Suite/sdmxlib/issues/673)):

```python
for result in report.refused:
    if result.replaces is not None:
        print(result.urn, "would replace", result.replaces)
```

Sent one at a time, FMR holds the first stable version of an artefact when
the next arrives, and would refuse it under `APPEND`. So `submit` sends a
stable version under `REPLACE` when an append of the same load added the
artefact at a stable version: FMR adds it and changes nothing it held
before the load, and the load takes what one message takes
([GH-720](https://github.com/StatCat-Suite/sdmxlib/issues/720)). A later
version that is not stable still goes under `APPEND` and is refused, since
`REPLACE` overwrites a draft the registry holds; one message takes it. An
artefact the registry held before the load is another matter: each new
version of it is refused unless `replace=` names it (below).

`applied.expected_for(action="append", held=..., only=...)` predicts the
load from what the registry holds. `held` takes each held artefact as the
registry serves it, or its URN:

- An artefact FMR holds as it is sent is `unchanged`, which is also what
  `SubmissionResult.status` says. The artefact sent is the one
  `applied.written(urn)` gives: SDMX 3.0 has no place for a 2.1 metadata
  structure's targets, so the message's own artefact carries them and the
  one written does not
  ([GH-684](https://github.com/StatCat-Suite/sdmxlib/issues/684)). FMR counts every difference as other
  content: a name, a description, an annotation, an item or the order of
  items. An artefact held with other content is refused as
  `fmr.append-held`, and the reason names the first field that differs. So
  is one `held` names by URN alone, since there is nothing to compare
  ([GH-676](https://github.com/StatCat-Suite/sdmxlib/issues/676)).
- Another version of an artefact held at a stable version is refused as
  `fmr.append-held`, unless the load sends it under `replace` (below).
- An artefact whose maintainer no agency scheme sent declares is refused as
  `fmr.append-agency` when the registry does not declare the agency. A held
  agency scheme in `held` names the agencies the registry declares. Without
  the scheme, an agency goes in `held` under its own URN, such as
  `urn:sdmx:org.sdmx.infomodel.base.Agency=OECD:AGENCIES(1.0).SDD`. With
  neither, the registry declares `SDMX` alone, so pass its `SDMX:AGENCIES`
  ([GH-710](https://github.com/StatCat-Suite/sdmxlib/issues/710)).
- An artefact that references one neither sent nor held is refused as
  `fmr.append-reference`
  ([GH-681](https://github.com/StatCat-Suite/sdmxlib/issues/681)).
- A held agency scheme sent is `accepted` when it adds an agency and
  `unchanged` when the registry declares them all. Its `read_back` covers
  what the registry keeps, as rule `fmr.append-agencies-kept`: the scheme's
  own fields, and each agency the registry declared
  ([GH-680](https://github.com/StatCat-Suite/sdmxlib/issues/680)).

FMR takes a resend whose annotations are only reordered. The prediction
compares annotations in order, so it expects that resend refused.

A `replace` into a registry that holds versions meets one refusal an
empty registry does not. FMR refuses a stable version lower than the
highest stable version it holds of the artefact in the same major: `1.0.1`
sent to a registry holding `1.1.0`, as a load resumed after a later version
went in. `applied.expected_for(action="replace", held=held)` expects it
refused as `fmr.lower-version`, with what references it. A draft, a `0.x`
or a two-part version is taken, and so is a version of an earlier major
([GH-692](https://github.com/StatCat-Suite/sdmxlib/issues/692)).

FMR also judges a version's step against the versions it holds. With
`1.0.0` held, `1.0.1` cannot add a code, as it could not in one message
with `1.0.0`. Give `held` the artefacts as the registry serves them, and
`expected_for` expects such a version refused as `fmr.version-increment`,
judged against the highest stable version held below it. A held version
named by its URN alone has no content to compare and is not judged against
([GH-694](https://github.com/StatCat-Suite/sdmxlib/issues/694)).

Give `plan` the same `held` and it asks about those versions before the load
([GH-696](https://github.com/StatCat-Suite/sdmxlib/issues/696)):

```python
plan = sl.migration.plan(msg, target=target, held=held)
```

`fmr.version-increment` then asks about a version short of its step from a
held one, and `renumber` moves it to a version the registry does not hold: the
next minor, or a major above every major held. `version.semantic-clash`'s
`bump` lands above the held versions too. `fmr.lower-version` asks about a
version below the latest held in its major, with `omit` or `keep`: moving
that version alone does not place it, since a version above the latest held
is judged against it. `held` lists every version the registry holds of the
artefacts the message carries, at the registry's own version numbers.

A registry that already holds an earlier migration of the same message
holds the versions the plan would send
([GH-719](https://github.com/StatCat-Suite/sdmxlib/issues/719)). The plan
reads a held version as the message's own when it has the items,
components and references FMR judges a version's step by. Neither rule asks
about such a version sent at the number the registry holds it at, and
`renumber` and `bump` move a version to the held version an earlier answer
gave its content. Planned again, the message asks the questions it asked
the first time, with the same moves, so the first plan's answers still
apply. This needs the held artefact itself: a version named by its URN
alone is read as another party's.

`fmr.held-version` asks about each version the registry does not hold of an
artefact it holds at a stable version: next month's release of a codelist,
or a second source's version of one. An append refuses it. Under `replace`
FMR adds it beside the versions it holds, each of which keeps its content,
as does every artefact that references one of them. The question takes
`replace` or `omit`, and the plan recommends neither, since adding a version
to a registry is its owner's decision; the policy
`{"fmr.held-version": "replace"}` answers every one. `applied.replaces`
lists the artefacts answered `replace`. Pass it to `submit` and `expected_for` as
`replace=`, and each goes under `replace` in its place in the load's order,
so a new artefact appended after it can reference it
([GH-714](https://github.com/StatCat-Suite/sdmxlib/issues/714)):

```python
expected = applied.expected_for(action="append", held=held, replace=applied.replaces)
report = fmr.submit(applied.message, target=target, action="append", replace=applied.replaces)
```

A version sent this way is judged as a `replace` judges it: one below the
latest held in its major is `fmr.lower-version`'s question instead, and one
short of its step from a held version is `fmr.version-increment`'s. A
version the registry holds is not asked about. `replace=` takes
`action="append"` and one artefact per POST.

Under `replace`, FMR compares an artefact it holds with the one sent. Give
`held` the artefacts as the registry serves them, and `expected_for`
compares each with the one `applied.written(urn)` gives, for
`action="replace"` and for each artefact in `replace=`
([GH-716](https://github.com/StatCat-Suite/sdmxlib/issues/716)):

- Held as it is sent, it is `unchanged`.
- A stable version held with other content is refused as
  `fmr.held-modified`: FMR does not modify one.
- A draft, a `0.x` or a two-part version held with other content is
  `accepted` with the rule `fmr.held-overwrite`: FMR writes the one sent
  over the one it holds, and reports success. The reason names the first
  field that differs.

So list what a load would write over before sending it:

```python
expected = applied.expected_for(action="replace", held=held)
for urn, found in expected.items():
    if found.rule == "fmr.held-overwrite":
        print(urn, found.reason)
```

A held artefact named by its URN alone has no content to compare, and an
agency scheme is not compared.

Each prediction above is for one artefact per POST, `submit`'s default.
With `granularity="message"` FMR takes the message whole or refuses it
whole, under either action. Pass the same argument to `expected_for`: the
versions of one artefact sent together do not refuse each other, and one
refusal refuses every artefact of the message, each naming the first
refused in `follows`. Under `replace` that covers the version step: FMR
judges each version against what it held before the message, so `1.0.0` and
a `1.0.1` that removes a code go in together, where one POST each refuses
`1.0.1`
([GH-697](https://github.com/StatCat-Suite/sdmxlib/issues/697)). Under `append` the agency schemes still go first, one
POST each
([GH-677](https://github.com/StatCat-Suite/sdmxlib/issues/677)):

```python
expected = applied.expected_for(action="append", held=held, granularity="message")
report = fmr.submit(migrated, target=target, action="append", granularity="message")
```

FMR refuses an artefact that references one it refused earlier in the same
load: a dataflow whose DSD it refused, or a DSD using a concept of a refused
scheme. Such a refusal names the one it follows in `follows`, so the refusals
to act on are the ones with no `follows`:

```python
own = [result for result in report.refused if result.follows is None]
print(f"{len(own)} refused, and {len(report.refused) - len(own)} more because of them")
```

An artefact sent with a lower-case id and answered `accept` to
`fmr.id-case` is held, and served, under the upper-cased id. Its result
names that URN in `held`, and `verify` reads it back from there.

To score the load, compare each result with `applied.expected` at its URN,
or with `expected_for`'s answer for an `append`: a refused result against an
expected refusal, `follows` included, and a held one against the expected
`held` URN.

To compare what FMR serves with what was sent, read it back through FMR's
SDMX REST 3.0 endpoint, `/sdmx/v2`. Through 2.1 every final artefact comes
back with `legacy_is_final`, which the 3.0 artefact sent did not carry:

```python
fmr_v2_url = "https://fmr.example.org/sdmx/v2"
urn = str(sl.artefact_urn(migrated.codelists[0]))
sent = applied.written(urn)
with sl.FmrRegistry(fmr_v2_url, api="3.0", auth=("user", "password")) as fmr:
    served = fmr.get(sl.SdmxUrn.parse(urn))
changed = sl.diff(sent, served, ids=True)
unexpected = [path for path in changed if not applied.expected[urn].covers(path)]
```

With `ids=True` each path names the item it is on, as
`DataStructure.attributes[DGUID].local_representation (type)`. `Expected.covers`
says whether one of the plan's read-back changes predicts it, so
`unexpected` holds each change FMR made that no rule predicts.

## 7. Load several sources as one

Two sources that share artefacts at different versions can fail to load
into one FMR in either order. FMR refuses a stable version lower than the
highest it holds in the same major, under `append` and under `replace`.
With source A holding codelist `X` at `1.0.0` and `Y` at `1.7.0`, and source
B holding `X` at `1.1.0` and `Y` at `1.6.0`, A has to go first for `X` and B
first for `Y`
([GH-727](https://github.com/StatCat-Suite/sdmxlib/issues/727)).

One load sends the versions of an artefact in ascending order, so plan and
apply each source on its own, with its own answers, and combine the results.
Here the second source is one codelist:

```python
second = sl.StructureMessage(
    codelists=[sl.Codelist(id="CL_SECOND", maintainer="SDMX", version="1.0.0", name={"en": "Second"})]
)
applied_second = sl.migration.plan(second, target=applied.target).apply()
together = sl.migration.combine(applied, applied_second)
print(together.origins[str(second.codelists[0].urn)])   # (1,)
with sl.FmrRegistry(fmr_url, auth=("user", "password")) as fmr:
    expected = together.expected_for(action="append", held=held, replace=together.replaces)
    report = fmr.submit(together.message, target=together.target, action="append", replace=together.replaces)
```

`together.message` holds each artefact once. `together.expected` and
`expected_for` answer as an `Applied`'s do, over the whole load: a reference
resolves to an artefact of any source, and a version is judged against the
versions of every source accepted before it. `together.sources` holds each
`Applied`, with its own `fates` and `moves`, and `together.origins[urn]`
gives the indexes of the sources an artefact came from, for a report per
source.

`combine` raises `ValueError` when the sources cannot be one load, and
names every artefact concerned:

- Two sources hold one URN with other content, as `Applied.written` gives
  it. The message lists the first paths of `sl.diff`. FMR counts the order
  of items as content, and so does `combine`.
- Two sources hold agency schemes that declare one agency differently, or
  differ in the scheme's own fields. Schemes that agree are joined: the
  combined scheme declares the agencies of each source. An agency the plan
  declared for a source from `agency_names`, because the source held no
  declaration of it, is taken from a source that holds one, and so are the
  fields of a scheme the plan added whole
  ([GH-730](https://github.com/StatCat-Suite/sdmxlib/issues/730)). Two
  names given in `agency_names` for one agency are a conflict.
- For an FMR target, two sources hold URNs that differ only in case, which
  FMR holds as one artefact.
- The sources were migrated for different targets.

An artefact one source left out and another holds is sent from the other.

Each plan's `renumber` sees the versions of its own source. A version short
of its step from another source's version is expected refused as
`fmr.version-increment` in `together.expected`, and its owner answers for it
in that source's plan.
