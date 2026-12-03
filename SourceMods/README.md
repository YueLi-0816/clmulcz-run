# CTSM 5.1 SourceMods for both point modes

The files in `src.clm/` are full source overrides based on the CTSM 5.1 source bundled in the model image. They are shared by the non-LCZ and LCZ single-point workflows; they are not copied from the retired CLM 5.0 Python package.

- `clm_varpar.F90` sets `nlevurb=10`. The non-LCZ `c170724` surface data and the LCZ surface data both contain ten urban material layers, so both model modes use this override to read all ten layers.
- `SurfaceAlbedoMod.F90` preserves the legacy lower bound `coszen=0.01` when the calculated cosine is zero or negative. Both run scripts include this override in the case build, so the albedo behavior applies in both modes.

`run_single_point.sh` and `run_lcz_single_point.sh` each mount this `SourceMods/` directory into the container, copy every `src.clm/*.F90` file into the CIME case before building, and cleanly rebuild an existing case if a source file changes.

