# sdmxlib-cli

[sdmxlib](https://github.com/StatCat-Suite/sdmxlib) from the command line. A
separate install, so the library itself carries no CLI dependency:

```sh
uv tool install sdmxlib-cli
# or: pip install sdmxlib-cli
sdmxlib edition check path/to/edition --at publish
```

`sdmxlib edition check` runs `sdmxlib.edition.check_edition` at the profile
`--at` names. `publish` checks the manifest, every file's checksum, the
DuckLake catalog, the bindings' observation counts, the structural closure
and the fingerprints. `receive` checks data files by size and leaves the
fingerprints out; `open` checks file sizes only. It prints each finding and
exits 1 if there are any. `--expect EARLIER` also reports each fingerprint
that differs from an earlier edition, to guard a republish that is to change
no content.

The other `edition` commands:

- `sdmxlib edition fetch SOURCE FLOW PATH` fetches one dataflow from a
  provider or REST endpoint into a new sealed edition under `PATH`, narrowed
  by `--key`, `--start` and `--end`, or structures alone with
  `--structures-only`.
- `sdmxlib edition copy SOURCE DESTINATION` copies an edition's listed files,
  verifies them and writes the manifest last. `--tiers` picks the placement
  tiers to copy.
- `sdmxlib edition files EDITION` prints the files a copy needs, one path per
  line, for rclone or azcopy. `--manifest` prints the manifest's path alone,
  for the copy's second step.

Released with sdmxlib, at the same version.
