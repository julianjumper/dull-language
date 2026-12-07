Raw per-iteration results of the unguided tiling search in Koehler's repository, copied as published.

- repository: https://github.com/Bastacyclop/egg-sketches, commit a9338e695b909222f850a72b09c48c16686a2f93
- file: bench/tiling/results.csv, produced by bench/tiling.sh and examples/bench_tiling.rs
- rows tile_1d, tile_2d, tile_3d: unguided search (Tile mode) with o-assoc1/2, map-fission,
  transpose-maps and split-map, the same five rules as benches/cases/rules/tiling_unguided.rules
- stop criterion: the root e-class satisfies the sketch "contains the tiled map nest", not an exact
  goal term; the loop order of the expected 3d program differs from elevate's
- egg git rev 1458b82 (its Cargo.toml has egg 0.9.5 commented out; dull-lang uses egg 0.11.0), 10 GB memory limit through systemd-run;
  tile_3d was killed after iteration 8 (284,754 e-nodes, 3.9 GB), there is no 4d row
