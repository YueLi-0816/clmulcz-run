# CTSM 5.1-compatible SourceMods

These are full source overrides based on the model source bundled in `uceslim/clmulcz-image:ctsm5.1.dev166-lcz-1.0`, with only the legacy behaviors listed below ported onto that source. They are not copies of the CLM 5.0 SourceMods from the retired `clmulcz-python` repository.

- `src.clm/clm_varpar.F90`: sets `nlevurb=10`, matching the legacy `c170724` urban profiles.
- `src.clm/SurfaceAlbedoMod.F90`: preserves the legacy lower bound `coszen=0.01` when the calculated cosine is zero or negative. CTSM 5.1 already contains the albedo history fields that the old file added explicitly, so the old-version output assignments and APIs are not copied.

`run_single_point.sh` bind-mounts this directory, installs the files into the CIME case's `SourceMods/src.clm` before setup/build, and cleanly rebuilds an existing case if these source files change.

Because the model now uses ten urban levels, `prepare_point_inputs.py` expands the CTSM 5.1 schema to ten `nlevurb` entries and copies the `c170724` thermal profiles without collapsing layers.

These modifications were freshly built and run successfully on both `linux/amd64` and `linux/arm64` on 2026-11-27. The ten-layer validation details and artifact paths are recorded in `work/TEN_LAYER_VALIDATION.md`. The earlier five-level AMD64 run remains historical evidence only.
