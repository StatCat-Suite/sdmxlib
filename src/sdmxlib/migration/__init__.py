"""Migrate a message from SDMX 2.1 to 3.x: plan, decide, apply (GH-399).

`plan` finds what a migration takes without changing anything: the changes it
makes on its own, the questions a person has to answer, and what cannot move.
`Plan.apply` makes the changes and the chosen answers, moving each artefact's
identity with `sl.rewrite` so every reference follows, and checks that the
result is writable in the target format.

    plan = sl.migration.plan(msg, target=sl.migration.Target(version="3.0"),
                             policy={"version.non-final": "draft"})
    for question in plan.open:
        print(question.key, [option.id for option in question.options])
    migrated = plan.apply({"version.external@urn:...": "final"})

The rules are listed in `migration._versions` (versions),
`migration._structure` (what the target format cannot carry),
`migration._hierarchies` (the associations a 2.1 hierarchy needs) and
`migration._fmr`, `migration._fmr_refusals` and `migration._fmr_stability`
(what FMR does beyond the XSD, the 3.0 constructs it refuses, and the
references from a final artefact it refuses, for `Target.fmr("12.5.0")`). A caller adds
rules of their own with `Target(rules=...)`, such as `omit` and
`omit_agencies`; `referrers` finds what leaving an artefact out takes with it.
"""

from sdmxlib.migration._agencies import omit_agencies
from sdmxlib.migration._conflicts import Conflict, conflicts
from sdmxlib.migration._omit import omit, referrers
from sdmxlib.migration._plan import Plan, plan
from sdmxlib.migration._types import (
    Add,
    Blocked,
    Change,
    Edit,
    Move,
    Omit,
    Option,
    Question,
    Rule,
    SetField,
    Target,
    Transform,
)

__all__ = [
    "Add",
    "Blocked",
    "Change",
    "Conflict",
    "Edit",
    "Move",
    "Omit",
    "Option",
    "Plan",
    "Question",
    "Rule",
    "SetField",
    "Target",
    "Transform",
    "conflicts",
    "omit",
    "omit_agencies",
    "plan",
    "referrers",
]
