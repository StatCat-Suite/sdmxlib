# sdmxlib.migration

## Overview

`sdmxlib.migration` moves a `StructureMessage` read from an SDMX 2.1 registry
to SDMX 3.x (GH-399). `plan` finds what the move takes and changes nothing.
`Plan.apply` makes the changes and the options a person chose, and returns
the migrated message. The rules are the version rules (`_versions.py`), the
structure rules (`_structure.py`), which read what the target format
cannot carry from `formats.gaps`, the hierarchy rule (`_hierarchies.py`),
and, for an FMR target, the FMR rules
(`_fmr.py`), which state what FMR 12.5.0 was recorded doing beyond the XSD.

## Interface

- `plan(msg, *, target, policy=None, annotation_refs=(), agency_names=None,
  unnamed="block", held=())` (`_plan.py`): returns a `Plan`. `policy` maps a rule id
  to an option id and answers every question of that rule. `annotation_refs`
  names annotation types whose `title` is a reference (.Stat's `METADATA`):
  such a title follows moves, and an artefact only it names gets a
  `version.external` question. `unnamed="omit"` turns each `agency.unnamed`
  block into changes leaving out what it holds back, run with the caller's
  rules so every other rule sees them left out. `held` is what an FMR
  target holds before the load, each artefact as served or its URN
  (GH-696): `fmr.version-increment` judges each run with the held stable
  versions whose content is known, which `renumber` leaves as they are,
  moving a major step above every held major and offering no
  `omit-earlier`; `fmr.lower-version` (question, `omit` or `keep`) asks
  about a version below the latest held in its major, which is then not
  judged for its step; `fmr_bumps` moves a `bump` off a version the
  registry holds or one not above the latest of its major. A held version
  with the shape of a version sent (`_fmr._Shape`, what FMR judges a step
  by) is the message's own from an earlier load (GH-719): at the number
  sent neither rule asks about it, and `renumber` and `bump` land on the
  held version an earlier answer moved that content to, so a message
  planned again against a registry that holds its own migration asks the
  same questions with the same moves;
  `fmr.held-version` (question, `replace` or `omit`, none recommended) asks
  about a version the registry does not hold of an artefact it holds at a
  stable version (GH-714). `Plan.settled` and `Plan.remediate` judge with
  the same held versions.
- `Plan` (`_plan.py`): `target`, `changes`, `questions` (policy answers set
  on `Question.answer`), `blocked`, and `open`, the questions no policy
  answered. `Plan.apply(answers=None, *, partial=False)` returns an
  `Applied`; `answers` maps a question key to an option id and overrides the
  policy. `Plan.settled(answers)` returns the keys of the questions judged
  on other answers (FMR's flow and agreement `fmr.version-increment`, then the
  stability questions) that those answers settle, which `apply` takes no
  answer for.
- `Plan.remediate(answers=None, *, partial=False)` (`_plan.py`, translation
  in `_remediate.py`, GH-644): returns a `Remediation`, the changes and
  chosen answers SDMX 2.1 can make now, keeping every URN.
  `Remediation.message` holds each artefact it changes at its source URN,
  and each sub-agency scheme it adds; `changes` says what each changes;
  `deferred` lists the keys of the findings that wait for cutover; `settled`
  lists the keys of the findings a plan of the remediated source no longer
  has, found by planning it again with the inputs `plan` was given.
- `Applied` (`_applied.py`) and `Fate` (`_types.py`): `Applied.message` is the migrated
  message and `Applied.target` the `Target` it was migrated for.
  `Applied.replaces` lists the URN in the result of each artefact whose
  `fmr.held-version` question was answered `replace`, for `submit`'s and
  `expected_for`'s `replace=`.
  `Applied.written(urn)` gives the artefact of the message as the target's
  format carries it (`_written.py`, GH-684): written alone as
  `FmrRegistry.submit` sends it (`serialized`) and read again, None when the
  format has no place for its class, and `ValueError` for a URN the message
  does not hold. Invariant: `submit` and `written` write through the one
  `serialized`, so the artefact compared with what a registry holds is the
  artefact sent (`tests/unit/migration/test_migration_written.py`).
  `Applied.fates` holds a `Fate` per source artefact, in message
  order, then per artefact sdmxlib added, by URN. A fate is `migrated` (its
  `new_urn` after every move is composed, perhaps unchanged), `omitted`
  (`rule` and `reason` from the `Change` or chosen `Option` with the `Omit`;
  an artefact that follows another out, by `Omit.referrers`, has that
  finding's rule and the reference as its reason)
  or `added`, and lists the change keys (`rule@urn`) and answered questions
  behind it: those about the artefact and those with an edit of it. An
  artefact sdmxlib would have added that references one left out with its
  referrers, such as the `HierarchyAssociation` of a data structure left
  out, is not added (GH-724): its fate comes last and is `omitted`, with
  the rule and reference a source artefact that follows another out has.
  `Applied.moves` maps each migrated source URN that changed to its new one.
  `Applied.moved(urn)` resolves any source URN, an artefact's or an item's,
  through its owner's fate: the item id under the owner's new URN, None when
  the owner was left out or the result lacks the item, and `ValueError` for
  an owner the source did not hold (GH-483).
  `Applied.expected` holds an `Expected` per URN of the result (GH-479): the
  verdict the target registry is expected to give (`accepted`, `refused`,
  `held` under another URN, or `unchanged`, which only `expected_for` gives
  under `append`), the rule and reason, the refused artefact a
  refusal `follows` by reference, and the `read_back` changes: the registry
  rules' no-edit `Change`s and the chosen options' `Option.read_back`. Each
  `Option` states its own outcome in `refuses`, `held_id` and `read_back`; an
  open question counts as its one option with no edits.
  `Expected.covers(path)` says whether a read-back change predicts a path of
  `sl.diff(sent, served, ids=True)`: a change covers its field and what is
  inside it, and a normalised path raises `ValueError` (GH-538).
  Invariant: a `Change.path` spells a member as `sl.diff(..., ids=True)` does,
  through `model.diff.member_key` (`_walk.fields` and the rules that build a
  path by hand), a nested metadata attribute through its parents
  (`attributes[VAR].children[VAR_NOTES]`, GH-684), so each change FMR made to the recorded loads is covered
  and each prediction covers one
  (`tests/integration/test_fmr_target.py`).
  Invariant: the `migrated` and `omitted` fates are exactly the source URNs
  and the added artefacts left out, and the result's URNs exactly the
  `new_urn`s of the `migrated` and `added` ones
  (`tests/unit/migration/test_migration_fates.py`).
- `combine(*applied)` and `Combined` (`_combined.py`, GH-727): the migrated
  messages of several sources as one load, for sources that hold one
  artefact at different versions, which FMR refuses in either order one
  after the other (`fmr.lower-version`). `Combined.message` holds each URN
  once, in the order of the sources; `sources` the `Applied` given, each
  with its own fates; `origins` the indexes of the sources that hold each
  URN; `replaces` every source's; `expected`, `expected_for` and `written`
  answer as `Applied`'s do, through the one `_applied.expected_for`. Two
  sources' artefacts under one URN are one when `written` gives both the
  same, by `sl.diff` and the order of items; an agency scheme of several
  sources declares the agencies of each. An agency the agency rule declared
  for a source from `agency_names` (`Applied._declared`, which `Plan.apply`
  records per scheme) is taken from a source that holds a declaration of
  it, and a scheme the rule added whole takes its own fields from a scheme
  a source holds (GH-730); two sources' own declarations that differ are a
  conflict, and so are two names from `agency_names`. `combine` raises `ValueError`
  naming every URN the sources differ on and where: other content, an
  agency two schemes declare differently, URNs that differ only in case for
  an FMR target, and for targets that differ. An artefact one source left
  out and another holds is sent. A refusal any source expects of a shared
  artefact stands, and its read-back changes are those of every source. An
  artefact whose versions no one source holds all of is judged for
  `fmr.version-increment` version by version in submission order, each
  against the highest accepted below it (`_fmr_replace.short`); one a
  single source holds every version of keeps that source's verdicts. A
  referrer follows a refused artefact of any source. Limit: each plan's
  `renumber` sees its own source, so a step short across sources is a
  refusal in `Combined.expected`.
- `Target(version, allow=frozenset(), registry=None, rules=(),
  stated_defaults=frozenset())` (`_types.py`): `version` is `"3.0"`, `"3.1"`
  or `"json"`; `allow` holds the `Deviation`s the result may carry;
  `registry` names the registry whose rules the plan adds; `rules` are the
  caller's own, run after the built-in ones; `stated_defaults` are the
  `StatedDefault`s `FmrRegistry.submit` writes with. `Target.fmr(release, *,
  rules=())` is SDMX-ML 3.0 with `non-ncname-parent`, a metadata attribute's
  `maxOccurs` stated, and FMR's rules, for a release in `FMR_RELEASES`
  (`"12.5.0"`).
- `Rule(find, catalogue=())` (`_types.py`): a caller's rule. `find(msg)`
  yields findings; `catalogue` holds a `RuleEntry` for each rule id they
  carry, and `Rule.questions` maps each one that asks to its option ids.
- `rules(target)` (`_plan.py`): the catalogue, a `RuleEntry` per rule a plan
  against `target` can produce: the built-in rules, the FMR ones only for an
  FMR target, then the caller's rules' entries, each id once (GH-477). An
  entry holds the id, a title and a one-sentence explanation for a data
  owner, the kinds of finding it makes (`FindingKind`), each option id it can
  offer with its consequence, its `RuleSource` (`im`, `format`, `registry`
  or `caller`) and, for a registry rule, where the behaviour was recorded.
  Each rule module declares its entries as `CATALOGUE`, and its `QUESTIONS`
  is derived from them by `asked`.
- `omit_agencies(*agencies)` (`_agencies.py`): a `Rule` whose
  `agency.omitted` changes leave out what the agencies maintain and,
  repeatedly, what references an artefact left out; a late-bound reference
  names every version it may resolve to.
- `omit(*urns, reason=)` (`_omit.py`): the same, for the artefacts named
  by URN, as `artefact.omitted` changes (GH-441).
- `referrers(msg, urns)` (`_omit.py`): each artefact of the message that
  references one of `urns`, directly or through another, with the URN it
  references; what a registry refuses when `urns` are missing. Both rules
  leave out by it.
- `Change`, `Question`, `Option` and `Blocked` (`_types.py`): the findings.
  A `Question.key` is `"<rule>@<urn>"`. `Question.depends_on` lists the keys of
  the questions the plan judged one on: for a stability question, those with
  an option that moves or leaves out its referrer or a target it names. `Blocked.holds` lists the source
  artefacts a block holds back beside its own URN.
- `Move`, `SetField`, `Omit` and their union `Edit` (`_types.py`): what a
  `Change` or `Option` does when applied. `Omit.by` names the same artefact
  at another version, which references to the left-out one name instead.
  `Omit.referrers` leaves out each artefact that references the left-out
  one, directly or through another (`_omit.referrers`), an artefact an
  `Add` would put in the result included; every `fmr.` option
  that leaves an artefact out sets it, as `omit`'s and `omit_agencies`'
  changes do, and `plan` still asks about those
  referrers, whose questions `Plan.settled` settles when the answers leave
  them out. On an FMR target `Applied.expected` refuses each artefact that
  references one left out without it (`_omit.unresolved`), and
  `expected_for` lifts that for an artefact `held` names.
  `Question.differences` holds the `sl.diff` paths of the two artefacts a
  question weighs.
- The version rules (`_versions.py`): `version.semantic`,
  `version.is-final-dropped` (changes); `version.semantic-clash`,
  `version.non-final`, `version.semantic-non-final`, `version.external`
  (questions); `version.semantic-clash`, `version.2.1-only`,
  `version.unit-scheme` (blocked). The module docstring
  states each.
- The structure rules (`_structure.py`): `format.dropped`,
  `format.converted`, `metadataflow.targets`, `msd.target-layer` (changes);
  `format.loss` and `structure.measure-dimension` (questions; the latter's
  options `dimension` and `measures` carry the remodelled DSD, codelist and
  constraints as `Add` edits); `metadataflow.targets` when no target can be
  derived, `format.non-ncname-parent` for a codelist whose code parents
  SDMX-ML 3.0 cannot name when the target does not allow it, and
  `structure.measure-dimension` when its concept scheme is not
  in the message or neither option can be built (blocked; one that cannot
  is left out of the question, which says why).
- The hierarchy rule (`_hierarchies.py`): `hierarchy.association` adds a
  `HierarchyAssociation` for each hierarchy an HCL carried, to the one
  dimension its codelist enumerates (change), or to each of several
  (question); unbound when there is none (change, no edit).
- The FMR rules (`_fmr.py`), for an FMR target: `fmr.actual-constraint`,
  `fmr.version-increment` and `fmr.id-case` (questions; `fmr.version-increment`
  asks once per artefact whose final version is numbered below the step
  its change needs, the next major for a removal or an incompatible change
  and the next minor for an addition or a reference moved to a new minor
  version, and `renumber` moves every such version and the versions after
  it; it is blocked when a renumbered version is one the message holds as
  non-final. `findings` judges a codelist, a category scheme and a value
  list on the message; `scheme_findings` a concept scheme, by its concepts'
  parents and core representations, and `structure_findings` a DSD or an
  MSD, each on the versions the answers before it make, so `plan` runs
  them in that order; `flow_findings` asks it of a dataflow or a
  metadataflow by its structure reference, after the DSD and MSD
  questions, and `agreement_findings` of a provision agreement by its
  dataflow reference and a metadata provision agreement by its
  metadataflow reference, after the flow questions; each of those two
  lists in `depends_on` the questions that can move what it references,
  and `Plan.settled` judges it again on the answers `apply` is given, as it
  does the stability questions, GH-525. `fmr_bumps` moves
  `version.semantic-clash`'s `bump` to the next major version the artefact
  has none at when FMR would refuse the next minor one, or the version
  after it, GH-687. A final legacy `X.Y` whose `X.Y.0` the message holds is
  the clash question's and is in no run, and neither is a major-0 version,
  which FMR does not judge. A component's representation is compared as
  FMR holds it, a bare String as none and whatever its multilinguality.
  A data attribute's and a concept's occurrences count by whether the
  minimum is 0 and whether a bounded maximum is above 1. A metadata
  attribute's bounded maximum is a ceiling (`_Shape.ceilings`): raised it
  needs the next minor, and lowered, or moved to or from unbounded, the
  next major, as `is_presentational` changing does; its minimum does not
  count, GH-700),
  `fmr.id-case-clash`
  (blocked),
  `fmr.related-dimensions`, `fmr.related-measures`, `fmr.monolingual`,
  `fmr.bare-text-format`, `fmr.min-occurs` and `fmr.unbounded-occurs` (changes, no edit: what FMR serves back changed,
  checked path for path against the recording).
- `Applied.expected_for(*, action, held=(), only=None,
  granularity="artefact", replace=())` (`_applied.py`, prediction in `_fmr_append.py`,
  GH-673, GH-674, GH-676, GH-677, GH-680, GH-681): an `Expected` for each
  artefact sent, in `submission_order`. `replace` answers as `expected`
  does for a registry that holds nothing of the message. For an FMR target
  with `held` given (`_fmr_replace.py`, GH-692), a stable version lower
  than the highest stable version held of the artefact in the same major,
  from `held` or accepted earlier in the load, is refused as
  `fmr.lower-version`. One numbered below the step its change needs from
  the highest stable version held below it, of any major, is refused as
  `fmr.version-increment` (GH-694); that takes the held artefact with its
  content, and one named by URN alone is not judged against. What
  references a refused version follows it. A draft, a major-0 or a legacy
  `X.Y` version is neither refused nor counted as held. An artefact `held`
  gives with its content at the URN sent is compared with the one sent as
  `Applied.written` gives it (`_fmr_resend.py`, GH-716), less the
  differences `Expected.read_back` predicts and counting the order of
  items: `unchanged` when it is the one sent; refused as
  `fmr.held-modified` when a stable version differs; and `accepted` with
  the rule `fmr.held-overwrite`, the reason naming the first path that
  differs, when a draft, a major-0 or a legacy version differs, which FMR
  writes over. An agency scheme and an artefact held by URN alone are not
  compared. Both rules are catalogued with no finding kind. FMR does not judge
  the versions of one message against each other: under
  `granularity="message"` a version `Applied.expected` refuses for its
  step from another version of the message is judged against the held
  versions alone, and what references it no longer follows it (GH-697;
  `Applied` keeps those verdicts beside `expected`).
  `append`, for an FMR target (`Applied.target.registry`), walks the
  artefacts sent one at a time from `held`, whose members are held artefacts
  as the registry serves them, or their URNs. An artefact held with the
  content sent is `unchanged`: between the artefact as written
  (`Applied.written`) and the held one, `sl.diff` finds no difference
  `Expected.read_back` does not predict, and every item list is in the same
  order.
  `fmr.append-held` refuses an artefact held with other content, one held
  by URN alone, and every version of an artefact held at a stable version,
  from `held` or accepted earlier in the walk. A stable version of an
  artefact an append of the walk added at a stable version is the
  exception (GH-720): `FmrRegistry.submit` sends it under `REPLACE`, so it
  is judged as a `replace` artefact is, and the walk accepts what one
  message does (`tests/unit/migration/test_migration_expected_append.py`);
  `fmr.append-agency` refuses
  an artefact whose maintainer no agency scheme sent declares when neither
  `held` (an agency scheme's content, or an Agency URN) declares the
  agency, and the agency is not `SDMX`, which FMR declares before any load;
  `fmr.append-reference` refuses an artefact that references one neither
  sent nor held; a referrer of a refused artefact, or an artefact of an
  agency a refused scheme declares, follows it. An agency scheme sent is
  expected accepted, or `unchanged` when the registry declares every agency
  it sends, as `FmrRegistry.submit` adds its agencies; for a held one,
  `read_back` holds an `fmr.append-agencies-kept` change for each path the
  registry keeps as it held it. A refusal in `expected` stands. With
  `granularity="message"`, for an FMR target and either action, one refusal
  refuses every artefact, each following the first refused
  (`as_one_message`); under `append` the agency schemes are judged first and
  apart, and the rest against what the registry held before the message.
  An artefact `replace` names is sent under `replace` in the append load
  (GH-714): it is not refused as `fmr.append-held`, and is judged against
  the stable versions held when it arrives as `_fmr_replace` judges one
  (`fmr.lower-version`, `fmr.version-increment`), and for its maintainer
  and references as the rest of the load is, and against the content held
  at its URN as `action="replace"` judges one (`_fmr_resend`). `replace` is refused with an action other than `append`, with
  `granularity="message"`, and for a URN the message does not hold
  (`check_replace`, which `FmrRegistry.submit` calls too).
  The three refusal rules are catalogued with no finding kind: they predict
  and the plan never raises them. Limit: a resend whose annotations are
  only reordered is predicted refused, and FMR takes it as unchanged.
- The FMR stability rule (`_fmr_stability.py`), for an FMR target:
  `fmr.unstable-reference` (question), one per stable artefact (major 1 or
  more, no suffix) that references a draft or a major-0 one. `plan` runs it
  last, on the versions the other findings make: a change's move, else the
  policy's answer, else the recommended option. It runs again with each
  open question that recommends nothing at an option that moves to a draft
  (`_plan._destabilised`), and asks about the referrers that leaves
  unstable too, so the answer can be given with that option (GH-702).
  `fmr.legacy-reference`
  (question), on the same versions, one per semantic artefact that
  references a two-part version held elsewhere, which `version.external`'s
  `leave` makes (GH-488): `omit` (recommended) or `keep`, and refused.
  `apply` judges both again on the changes and every other answer it is
  given (`_fmr_stability.standing`): a question that would no longer be
  asked is settled, needs no answer, makes no edit and expects no refusal
  (GH-520). Each lists in `depends_on` the questions whose answers can
  settle it (GH-523).
- The FMR held-version rule (`_fmr_held.py`), for an FMR target given
  `held`: `fmr.held-version` (question), one per artefact whose URN the
  registry does not hold while it holds another version of the artefact,
  matched by class, agency and upper-cased id, at a stable version. `plan`
  runs it after every other rule, on the versions they leave: a draft, a
  major-0 and a legacy version sent are asked about, and a stable version
  below the latest held in its major is `fmr.lower-version`'s. `replace`
  makes no edit and `omit` leaves the artefact out with its referrers.
  `Plan.settled` judges it again last, so an answer that moves the artefact
  onto a held version, or leaves it out, settles it; it lists in
  `depends_on` the questions that can. `Plan.remediate` defers a `replace`
  answer, which changes nothing in the source.
- The FMR constraint rules (`_fmr_constraints.py`), for an FMR target:
  `fmr.constraint-content` (question, one per constraint: FMR inverts an
  exclusion, drops a key set value's cascade and keeps one value of a key
  set component; `rewrite`, recommended, lists each exclusion's remaining
  codes and each cascade's codes, and gives a data key one key per value,
  in one `Add`; `omit`; `keep`; `rewrite` is left out, saying why, when a
  codelist is not held, an excluded value carries a cascade, a language or
  validity, or nothing is left), `fmr.time-range`, `fmr.key-validity` and
  `fmr.value-language` (changes, no edit). `fmr.constraint-code` (question,
  one per constraint that names a code the codelist enumerating the
  component lacks, in a cube region or a key set's key: `strip`,
  recommended, takes those values out through a transform that reads the
  message's codelists, `_plan.MESSAGE_TRANSFORMS`, and is left out when an
  included selection or the constraint would be left empty; `omit`; `keep`,
  and refused. A constraint whose structure or codelist the message lacks
  is not judged).
- The FMR metadata rules (`_fmr_metadata.py`), for an FMR target, at every
  depth of an artefact: `fmr.metadata-link` (FMR drops a link whose `rel` is
  `metadata`), `fmr.annotation-urls` (it keeps an annotation's last URL,
  without its language), `fmr.uri` (an artefact's, an MSD attribute list's
  and a metadata attribute usage's) and `fmr.external-reference` (served
  false) as changes, no edit; `fmr.external-without-url` (question: FMR
  refuses an external artefact with no structure or service URL;
  `internal`, `omit` or `keep`, none recommended).
- The FMR time-facet rules (`_fmr_time.py`), for an FMR target: FMR serves
  a period as its first second. `fmr.start-time` (change, no edit: the same
  start) and `fmr.end-time` (question, one per artefact: `instant`,
  recommended, rewrites each period end as its last second through the
  `fmr.end-time` transform; `keep`). A period is read by `period_bounds`.
- The FMR structural-detail rules (`_fmr_details.py`), for an FMR target,
  from the oracle's `3.0-maximal` load: `fmr.optional-dimensions`,
  `fmr.hierarchy-level`, `fmr.frequency-format-mapping`,
  `fmr.fixed-value-map-values` (FMR joins several values into one with
  commas), `fmr.fixed-value-map-annotation` (moved onto the structure map)
  and `fmr.attribute-list-annotations` (changes, no edit).
- `_walk.py`: `fields`, the walk over an artefact's fields at every depth
  that the metadata and time-facet rules read, items keyed by id.
- The FMR refusals (`_fmr_refusals.py`), for an FMR target: one question per
  artefact and SDMX-ML 3.0 construct FMR 12.5.0 refuses (concept roles,
  sentinel values, links in components, partial codelists, empty
  constraints, duplicate component maps and 13 more), each `strip` (where the
  artefact survives), `omit` or `keep`. A construct is found and stripped by
  the XPath the FMR oracle's ledger recorded its refusal under.
  `fmr.repeated-concept` (GH-681) is found on the model and recorded by
  `bench/fmr/registry_rules.py`: a metadata structure with two top-level
  metadata attributes whose concepts have one id, from one concept scheme or
  two; `omit` or `keep`, none recommended. Nested attributes may repeat a
  concept. `fmr.time-period-id` (GH-687), found and recorded the same way:
  a data structure with an attribute, or a dimension enumerated by a
  codelist, whose id is `TIME_PERIOD`; `omit` or `keep`, none recommended.
- `Transform(urn, name)` (`_types.py`): an edit that rebuilds an artefact with
  a rule's transform (`_plan.TRANSFORMS`, or `_plan.MESSAGE_TRANSFORMS` for
  one that reads the message as it stands when the transforms run). `Add(artefact, versioned_as=None)`: an
  edit that puts an artefact in the result, replacing one with its URN; with
  `versioned_as`, its version moves as that artefact's does.
- The agency rule (`_agencies.py`): `agency.scheme` (change) adds or extends
  the agency scheme a sub-agency maintainer (`CA1.QOL`) needs, and the one
  each agency above a maintainer needs (`CA1:AGENCIES` declaring `QOL` for
  `CA1.QOL.X`, whose scheme `CA1.QOL` maintains, GH-681), and extends
  a held `SDMX:AGENCIES` with each top-level agency (`UNICEF`) it lacks,
  named from `plan(..., agency_names=)`; `agency.unnamed` (blocked) when a
  name is missing, since the IM requires one and the plan invents none: one
  block per agency at its URN in the declaring scheme (`Agency=CA1:AGENCIES(1.0).QOL`),
  holding what it and its sub-agencies maintain, and one at a new scheme
  with no name; the scheme still declares the named agencies. With
  `unnamed="omit"`, `agency.unnamed` changes leave that out instead. On
  `Target.fmr`, the agencies the registry's own `SDMX:AGENCIES` declares
  count as declared (`declared_by_registry`): those of the `SDMX:AGENCIES`
  in `plan(..., held=)`, each agency `held` names by its own URN, and
  `SDMX`, which is all an FMR declares before a load (GH-710: the 18 others
  the `sdmxio/fmr-mysql` image serves are its demo data). With no
  `SDMX:AGENCIES` in the message the others go in a new one under FMR's
  name, which FMR adds to its own. `root_agencies_kept` gives the read-back
  changes for that: `Applied.expected` holds an `fmr.root-agencies-kept`
  change for each agency so declared that a `SDMX:AGENCIES` sent lacks, and
  `expected_for(action="replace", held=...)` for each agency of the held
  `SDMX:AGENCIES` instead (GH-688). A maintainer whose artefacts a caller's rule leaves out needs nothing.
- `conflicts(migrated, held)` (`_conflicts.py`): each final artefact the
  target holds at the same URN with other content, with `sl.diff`'s paths,
  checked after `apply` and before `submit` against holdings downloaded from
  the target. A path a registry normalises on load (`fmr.*` read-back
  changes) is its spelling, not a change.
- `QUESTIONS` (`_plan.py`): every built-in rule that asks, and its option
  ids, derived from the catalogue.

## Invariants

- `plan` reads the message and builds nothing from it; `apply` leaves the
  planned message unchanged and returns a new one.
- A question key is the rule id and the artefact's URN, so the same message
  planned twice asks the same keys, and an answer recorded once applies again.
- `apply` makes its edits in one order: omit, add, set fields, run transforms, then move
  identities with `sl.rewrite`. An `Add` of an artefact an `Omit` leaves out
  is not made, and neither is an `Add` of an artefact the source lacks that
  references one left out with its referrers (`_plan._unmade`). Equal `Add`s of one URN make one artefact, as when two DSDs
  remodelled over one concept scheme each add its codelist; two that differ
  are refused, naming both findings. Moves of one artefact compose part by part, so
  `fmr.id-case`'s rename and the version rule's `1.0.0` make one move;
  where two change the same part, a chosen option's overrides a change's,
  so `fmr.version-increment`'s `2.0.0` wins over the version rule's `1.1.0`. Through `sl.rewrite`, every reference, item reference and
  `Link.urn` follows a move. References to an artefact an `Omit` with `by`
  leaves out name `by`, after any move of `by`.
- The version rules plan no two artefacts onto one URN, whatever the answers:
  a move onto a version the message holds is a `version.semantic-clash`
  question with no recommended option, and each of its bumps takes a minor
  version no other holds or bumps to
  (`tests/unit/migration/test_properties_migration_versions.py`). It ends with `check_serialisable` for
  `target.version` and `target.allow`.
- `apply` refuses an answer to a question the plan does not hold, an option a
  question does not take, and an open question unless `partial=True`; `plan`
  refuses a policy for a rule no rule asks (`QUESTIONS` and the caller's
  rules' `questions`), and an option the rule does not take. It refuses a
  caller's rule that claims a built-in rule id, asks a question it did
  not declare with the options it declared, or makes a finding of a kind its
  entry does not list.
- Every finding a built-in rule makes has a catalogue entry that lists its
  kind and every option it offers; `plan` raises `RuntimeError` otherwise, so
  every test that plans a message checks the catalogue. A question may offer
  fewer options than its entry lists. A rule that asks nothing of one message is not refused,
  so one policy serves a whole registry.
- For an FMR target, `apply` refuses a migrated message in which a stable
  artefact references an unstable one, unless that artefact's
  `fmr.unstable-reference` question is kept or left open, and one in which a
  semantic artefact references a two-part version the source message did not
  hold, unless its `fmr.legacy-reference` question is: answers that differ
  from the ones the plan judged with raise rather than reach FMR.
- A finding about an artefact a `Change` leaves out is dropped from the plan:
  a `StructureSet` asks no version question.
- The structure rules state nothing the writer would not do: they read
  `formats.gaps.dropped`, `formats.gaps.unrepresentable` and
  `Metadataflow.with_derived_targets`, and each gap is covered by exactly one
  rule. Each refusal is a `ValueError` naming the key or rule.
- Each deviation `check_serialisable` skips by name has a rule in
  `DEVIATION_RULES` that blocks it in the plan, with `check_serialisable`'s
  own message, so `apply` refuses none the plan did not raise.
- Organisation schemes are never versioned: every format fixes four of them
  at `1.0`, and 3.x prohibits a version on all five.
- An annotation is a reference only when its type is in `annotation_refs`;
  annotation text is otherwise opaque, as in the IM.
- `version.external` recommends no option: the plan cannot see the 2.1
  `isFinal` of an artefact the message does not hold.
- `remediate` translates an edit only as `apply` makes it: a `Move` of a
  non-final `X.Y` to `X.Y.0`, when it is the move `apply` composes for that
  artefact, sets `legacy_is_final`; an `Add` of an agency scheme, other than
  a new `SDMX:AGENCIES`, adds or extends it; nothing left out by an `Omit`
  counts. A finding with any other edit is deferred whole. Every artefact of
  `Remediation.message` has a URN the source holds, but for an added
  sub-agency scheme, and the message passes `check_serialisable` for 2.1.
- `fmr.unstable-reference`'s `stabilise` moves no two versions of one
  artefact to one version: it is not offered when two would both become
  `1.0.0`.

## Side Effects

- None. Both functions are pure over the message.

## Verification

- `tests/integration/test_fmr_refusals.py`: the refusal table equal to the
  ledger's 3.0 adjustments for 12.5.0, each fixture matching exactly its
  ledger adjustments, and nothing the ledger removed left once stripped.
  `fmr.presentational-representation` asks exactly where FMR refused a
  recorded `msd-presentational-*` probe: a codelist, or a text format with
  a facet or a type other than String. FMR takes a plain String text
  format there.
- `tests/unit/migration/test_migration_fmr_constraints.py`: when
  `fmr.constraint-content` offers `rewrite`, and what it rewrites to.
- `tests/integration/test_fmr_target.py`: every change FMR made to the
  oracle's `3.0-maximal` load is predicted, asked about, or named with its
  reason.
- `tests/integration/test_fmr_target.py`: the FMR rules' predictions held
  against FMR 12.5.0's recorded answers to the same messages
  (`tests/integration/fmr/12.5.0/registry-rules/`).
- `tests/unit/migration/test_migration_rules.py`, `test_migration_hierarchies.py` and
  `test_migration_measure_dimension.py`: caller rules and `omit_agencies`,
  the hierarchy associations, an association left out with the data
  structure or hierarchy it references and kept when the data structure is
  left out without its referrers, and both MeasureDimension remodels
  written and XSD-valid.
- `tests/unit/migration/test_migration_expected.py` and
  `tests/integration/test_fmr_expected.py`: each verdict, `follows`,
  `held` and `read_back`, and the verdicts held against FMR 12.5.0's recorded
  answers to the registry-rules steps.
- `tests/unit/migration/test_migration_expected_append.py`: each append
  refusal and what refuses nothing; and
  `tests/integration/test_fmr_registry_rules.py`: the append prediction
  against FMR 12.5.0's recorded answer at each of the 19 single-artefact
  append steps, 9 of them refusals.
- `tests/unit/migration/test_migration_fmr_legacy.py`: `fmr.legacy-reference`, and
  `test_fmr_expected.py` holding it to FMR's refusal of each semantic
  referrer of a version it held at `1.0`.
- `tests/unit/migration/test_migration_fmr_answers.py`: a row answer that moves the
  reference settles each stability question at every answer, and one that
  leaves it lets the answer act.
- `tests/unit/migration/test_migration_catalogue.py`: the rule ids in the migration
  code are exactly the catalogued ones, the catalogue's counts per target,
  and `plan` refusing a finding its catalogue lacks.
- `tests/unit/migration/test_migration_omit.py`: `omit`, `referrers` and
  `outbound_refs`, late-bound references included.
- `tests/unit/migration/test_migration_versions.py` and
  `tests/unit/migration/test_migration_structure.py`: the plan of `sdmx_ml21` fixtures,
  apply's refusals, and for each rule module one message that fires every
  rule a known number of times.
- `tests/unit/migration/test_migration_remediate.py`: what each edit
  translates to, D1 and D2 of `docs/design/migration-remediation.md`, and the
  three invariants as properties over generated messages, targets and
  answers: the change set's URNs are the source's, planning the remediated
  source again loses exactly `settled` and gains only what the same answers
  settle, and migrating it gives the same 3.x message as migrating the
  source, with a sabotage case the comparison catches.
- `tests/unit/migration/test_migration_fmr_stability.py`: `stabilise` not
  offered when two versions would share `1.0.0`.
- `tests/unit/migration/test_migration_fmr_increment.py`: each step of
  `fmr.version-increment`, a concept scheme judged on the codelist answer,
  and when `bump` moves to the next major; and
  `tests/integration/test_fmr_target.py` holding the version each
  `renumber` moves to against the one FMR named at every patch and concept
  probe.
- `tests/integration/test_fmr_held_step.py`: each later version the
  recorder sent alone, judged against the earlier versions as FMR served
  them, and the `held-step-*` probes, each expected refused exactly where
  FMR refused it and at the version FMR named.
- `tests/integration/test_fmr_plan_held.py`: `plan(held=...)` asks
  `fmr.version-increment` exactly where FMR refused a later version sent
  alone, with `renumber` at the version FMR named, and `fmr.lower-version`
  exactly where FMR refused a `lower-version-*` probe;
  `tests/unit/migration/test_migration_plan_held.py` holds the renumbering
  and `bump` above held versions, and `test_migration_plan_held_own.py` a
  plan made again against a registry that holds the message's own
  migration.
- `tests/integration/test_fmr_lower_version.py`: `fmr.lower-version`
  expected exactly where FMR refused a version sent to a registry holding
  others, over the recorded `lower-version-*` steps; and
  `tests/unit/migration/test_migration_fmr_replace.py`: `expected_for`'s
  replace answer with `held`, by artefact and by message.
- `tests/unit/migration/test_migration_fmr_held_version.py`: when
  `fmr.held-version` asks, what each answer does, `Applied.replaces` and the
  append prediction with `replace=`; `tests/unit/api/test_fmr_submit_replace.py`:
  the action each POST carries; and `tests/integration/test_fmr_held_version.py`:
  the question asked exactly where FMR refused a version under `APPEND` and
  took it under `REPLACE`, over the recorded `held-version-*` steps, with
  what FMR then served.
- `tests/unit/migration/test_migration_fmr_resend.py`: each verdict on an
  artefact the registry holds, under `replace` and in an append's
  `replace=`; `tests/integration/test_fmr_held_version.py` holds each to
  FMR's recorded answer for a stable, a draft, a major-0 and a legacy
  version sent with other content, and for two sent as held.
- `tests/unit/migration/test_migration_combine.py`: two sources that load
  in neither order accepted as one load, one source combined expecting what
  the source expects, a step judged across sources, each refusal of
  `combine`, the agency scheme of two sources, and an agency declared from
  `agency_names` giving way to one a source holds, in either order and
  through a third source; and
  `tests/integration/test_fmr_combined.py`: the combined load expected as
  FMR 12.5.0 took it under each action, and the second source refused where
  FMR refused it loaded after the first, over the recorded `combined-*`
  steps.
- `tests/unit/migration/test_migration_fmr_constraint_code.py`: what `strip`
  takes out, when it is left out, and that it follows a `rewrite`.
- Run: `just test` and `just check`.
