# Paper hierarchy and central runner

Use [campaigns/](../campaigns/README.md) to navigate campaigns, suites, parameter configurations, input instances and their recorded runs. A run builds one implementation and answers the original query list; final timing uses three repetitions. The new hierarchy retains original instance IDs, data checksums, native output formats and archived timings.

```sh
python run_benchmark.py --campaign static --suite normal-normal --configuration k100 --instance seed-1
python run_benchmark.py --campaign static --suite normal-normal --configuration k100 --instance seed-1 --run fresh-label --execute
python run_benchmark.py --startup-check --dimension 2 --report build/startup-2d.json
python run_benchmark.py --startup-check --dimension 3 --report build/startup-3d.json
```

The first command previews. Execution reads existing `data/<campaign>/campaign.json` inputs and verifies their hashes; it never regenerates instances implicitly. Production uses one worker, one pinned CPU, three-minute limits and native systemd memory limits. `--backend process` is for local validation. Startup checks use tiny inputs and are not paper measurements. New native result JSON is saved byte-for-byte under `results/by-instance/<campaign>/suites/.../input-instances/.../runs/<label>/<algorithm>/`. Failures and timeouts remain explicit; subsequent algorithms continue. Older entry points remain available.

Prepare the original campaign inputs with `python3 tools/prepare_campaigns.py --disk-root /path/to/disk`. For external prepared roots use `python3 tools/prepare_campaigns.py --disk-data-root /absolute/path/to/DISK_INPUTS --data-root /absolute/path/to/SQUARE_INPUTS`. This uses the recorded equal-volume conversion and verifies each available published input hash. Keep complete source manifests; a missing campaign is an error, not a skipped successful conversion. `make_case.py` is for independent examples, not regeneration of the paper campaigns. See [the reproduction guide](../docs/REPRODUCING.md).

# Square workload tools

[make_case.py](make_case.py) writes a deterministic `SQUARE1` workload. Select
2D squares or 3D cubes, point count, query count, seed and point distribution.
`--target-m` sets the approximate output size under uniform density; the
reported `m` in results is the actual total across all queries.

```sh
mkdir -p data
python3 tools/make_case.py data/squares.bin --n 10000 --queries 100 --target-m 100
python3 run_theater.py data/squares.bin --algorithms morton boost_rstar
```

[prepare_pgm.py](prepare_pgm.py) is invoked by CMake to prepare the inherited
PGM iterator fixes in the build directory. It leaves the submodule untouched.
See the [root README](../README.md) for build, correctness and timing commands.

[prepare_pargeo.py](prepare_pargeo.py) makes a build-only header copy that
qualifies the legacy prefix-scan call through Parlay's public compatibility API.
The captured dependency headers remain unchanged. It does not change the tree's
partitioning, search predicates or reporting traversal.

The paper-facing timing entry point preserves native final-run output. It does not turn successful process exit into a correctness certificate: its run metadata says `not_checked_by_this_timing_entrypoint`. Keep the original correctness/screening controllers and recorded admission flags when reproducing the full validation protocol.
