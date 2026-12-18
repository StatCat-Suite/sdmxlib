"""The drift check behind every registry's `validate_binding`."""

from sdmxlib.model.binding import DataflowBinding, DriftIssue
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.ref import Ref
from sdmxlib.model.registry import SupportsGet


def validate_binding(binding: DataflowBinding, registry: SupportsGet) -> list[DriftIssue]:
    """Check a binding against a registry for structural drift.

    Called by the public `validate_binding` method on registries
    (e.g. `InMemoryRegistry.validate_binding`). ``registry`` needs only
    ``get(urn) -> artefact | None``, so it is typed to `SupportsGet` rather
    than the wider `RegistryReader`.
    """
    binding_urn = str(
        DataflowBinding.urn_for(
            agency=binding.agency_id,
            id=binding.id,
            version=binding.version,
        ),
    )
    issues: list[DriftIssue] = []

    flow = registry.get(binding.dataflow.urn)
    if flow is None:
        issues.append(
            DriftIssue(
                kind="dataflow_missing",
                binding_urn=binding_urn,
                description=(
                    f"Dataflow {binding.dataflow.urn} not found in the registry. "
                    "The bound dataflow may have been retired or routed to a different source."
                ),
            ),
        )
        return issues

    if not isinstance(flow, Dataflow) or flow.structure is None:
        issues.append(
            DriftIssue(
                kind="dsd_unresolvable",
                binding_urn=binding_urn,
                description=(
                    f"Dataflow {binding.dataflow.urn} has no resolvable DSD reference; cannot validate structural pin."
                ),
            ),
        )
        return issues

    structure_ref = flow.structure
    if not isinstance(structure_ref, Ref):
        issues.append(
            DriftIssue(
                kind="dsd_unresolvable",
                binding_urn=binding_urn,
                description=(
                    f"Dataflow {binding.dataflow.urn} structure is not a Ref; cannot determine the current DSD URN."
                ),
            ),
        )
        return issues

    current_dsd_urn = structure_ref.urn
    current_version = f"{current_dsd_urn.agency}:{current_dsd_urn.id}({current_dsd_urn.version})"

    if current_version != binding.structural_version:
        issues.append(
            DriftIssue(
                kind="structural_version_drift",
                binding_urn=binding_urn,
                description=(
                    f"Binding pinned to {binding.structural_version}, "
                    f"current DSD URN is {current_version}. "
                    "Re-bind against the current DSD or accept stale labels."
                ),
            ),
        )

    return issues
