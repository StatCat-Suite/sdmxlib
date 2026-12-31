"""Migrate a message from SDMX 2.1 to 3.x: plan, decide, apply.

`plan` finds what a migration takes without changing anything: the changes it
makes on its own, the questions a person has to answer, and what cannot move.
`Plan.apply` makes the changes and the chosen answers, moving each artefact's
identity with `sl.rewrite` so every reference follows, and checks that the
result is writable in the target format. It returns the message with a
`Fate` for each artefact (migrated to its new URN, omitted, or added), the
old to new URN map, `Applied.moves`, and what the target registry is
expected to do with each artefact of the result, `Applied.expected`.

    plan = sl.migration.plan(msg, target=sl.migration.Target(version="3.0"),
                             policy={"version.non-final": "draft"})
    for question in plan.open:
        print(question.key, [option.id for option in question.options])
    applied = plan.apply({"version.external@urn:...": "final"})
    migrated, renamed = applied.message, applied.moves

`rules(target)` lists the rules a plan against a target can produce, each
with a title and an explanation for a data owner, the kinds of finding it
makes and, for a rule that asks, what each option does. Their code is in
`migration._versions` (versions),
`migration._structure` (what the target format cannot carry),
`migration._hierarchies` (the associations a 2.1 hierarchy needs) and
`migration._fmr`, `migration._fmr_refusals`, `migration._fmr_stability` and
`migration._fmr_held` (what FMR does beyond the XSD, the 3.0 constructs it
refuses, the references from a final artefact it refuses, and the new
versions of what it holds, for `Target.fmr("12.5.0")`). A caller adds
rules of their own with `Target(rules=...)`, such as `omit` and
`omit_agencies`; `referrers` finds what leaving an artefact out takes with it.

`combine` makes one load of several sources' `Applied`, so the versions of an
artefact the sources share load in ascending order (`migration._combined`).
"""

from sdmxlib.migration._agencies import omit_agencies
from sdmxlib.migration._conflicts import Conflict, conflicts
from sdmxlib.migration._omit import omit, referrers
from sdmxlib.migration._plan import Plan, plan, rules
from sdmxlib.migration._applied import Applied
from sdmxlib.migration._combined import Combined, combine
from sdmxlib.migration._types import (
    Add,
    Blocked,
    Change,
    Edit,
    Expected,
    Fate,
    FateKind,
    FindingKind,
    Move,
    Omit,
    Option,
    Question,
    Remediation,
    Rule,
    RuleEntry,
    RuleSource,
    SetField,
    Target,
    Transform,
    Verdict,
)

__all__ = [
    "Add",
    "Applied",
    "Blocked",
    "Change",
    "Combined",
    "Conflict",
    "Edit",
    "Expected",
    "Fate",
    "FateKind",
    "FindingKind",
    "Move",
    "Omit",
    "Option",
    "Plan",
    "Question",
    "Remediation",
    "Rule",
    "RuleEntry",
    "RuleSource",
    "SetField",
    "Target",
    "Transform",
    "Verdict",
    "combine",
    "conflicts",
    "omit",
    "omit_agencies",
    "plan",
    "referrers",
    "rules",
]
