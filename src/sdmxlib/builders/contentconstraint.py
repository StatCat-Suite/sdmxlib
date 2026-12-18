"""Synthesise a dataflow's availability ContentConstraint from the lake.

`build_dataflow_constraint` scans the observation table bound to a
dataflow and emits a `DataConstraint` (the SDMX-3 spelling of the 2.1
ContentConstraint) whose single inclusive `CubeRegion` lists each
dimension's distinct lake values, and gives the time dimension as the
`TimeRange` those values cover. This is the framework-free core of the
SDMX REST ``/availability`` response for ``context=dataflow``,
``componentID=all`` — no HTTP layer, no async.

The producer side (an edition builder) calls this at bundle-build time to
pre-bake availability caches; the consumer side (a downstream SDMX REST
service) calls the same function to serve ``/availability`` live. Both then
serialise with the same writer (`sl.to_json` or `sl.to_xml`), so the two
processes emit byte-identical payloads.

Determinism: the assembled constraint sorts key values by dimension id, so
repeated builds over identical data give equal constraints.

Example:
    import sdmxlib as sl
    from sdmxlib.builders.contentconstraint import build_dataflow_constraint

    with sl.LocalRegistry.edition(bundle_uri) as reg:
        cc = build_dataflow_constraint(reg, dataflow_urn, name={"en": "Availability"})
        cache_bytes = sl.to_json(sl.StructureMessage(constraints=[cc]))
"""

from sdmxlib.local._availability import build_component_availability, build_dataflow_constraint

__all__ = ["build_component_availability", "build_dataflow_constraint"]
