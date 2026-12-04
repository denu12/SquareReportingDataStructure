# Square Reporting Data Structure

This is the square and cube reporting benchmark for **Disk Reporting by Sorting Along a Space-Filling Curve**.
It uses the input point sets from the companion [disk reporting benchmark](docs/COMPANION.md).
Given a static set of integer points and a closed, axis-aligned square, report
every point in the square. The same runner supports closed cubes in 3D.

## Result tables

[Read the complete results (PDF)](results.pdf) or use the [editable LaTeX source](results.tex).
The report uses complete historical results when current results are partial. Historical-protocol values are marked V and kept separate from current-native comparisons. Partial results are shown only when no complete historical result is available. The compiler-only SPRK variant is excluded.

Regenerate from the published archives without launching experiments:

```sh
python3 tools/results_report.py --output results.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error results.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error results.tex
```

LaTeX requires the standard geometry, booktabs, caption, hyperref and Latin Modern packages. The report's data snapshot time and source manifest are recorded in `docs/results-report-manifest.json`.
## Reproduce the paper

Start with [the reproduction guide](docs/REPRODUCING.md). Use sibling checkouts
named `disk` and `square`, obtained from the two submission artifact links.
From the **disk** root, the common entry points are:

```sh
audit_dir="$PWD/reproduction-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$audit_dir"
python3 -m venv .venv-analysis
.venv-analysis/bin/python -m pip install -r config/requirements-analysis.txt
.venv-analysis/bin/python tools/paper_results.py --output "$audit_dir/paper" --companion ../square
.venv-analysis/bin/python tools/paper_results.py --selection-contract historical --output "$audit_dir/paper-historical" --companion ../square
python3 reproduce.py build --square ../square --report-dir "$audit_dir/build"
python3 tools/bind_disk_operations.py --disk . --square ../square --build-report "$audit_dir/build" --include-square --output "$audit_dir/reviewed-operations.json"
challenge=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
python3 reproduce.py startup --square ../square --data-root "$PWD/data" --square-data-root "$PWD/../square/data" --operation-specs "$audit_dir/reviewed-operations.json" --report-dir "$audit_dir/startup" --challenge "$challenge" --cpu 1
python3 tools/audit_startup_coverage.py --disk . --square ../square --plan "$audit_dir/independent-plan.jsonl" --receipts "$audit_dir/startup/receipts.jsonl" --certificates "$audit_dir/startup/certificates.json" --operation-specs "$audit_dir/reviewed-operations.json" --challenge "$challenge" --report "$audit_dir/startup-verification.json"
```

These are separate offline analysis, build and partial real-input startup
operations. Provision dependencies first; inspect failures and missing input
scope. They do not launch the long production run. That explicit command is
`python3 reproduce.py run --square ../square --run "paper-$(date -u +%Y%m%dT%H%M%SZ)" --cpu 1 --execute`;
read the guide's systemd, input-location and runtime requirements first.
The combined default analysis requires current native-reporting adapter versions
and completes with zero disk version gaps. Explicit historical mode
reproduces the older as-written archive selection with labeled outputs; it does
not certify those timings as current-adapter measurements.

An answer can be a coordinate tuple or the original input ID. Each input record
counts, including duplicates. Native box reporters receive the query bounds and
write their usual output without timed conversion between points and IDs.
Radius-only and local-traversal routes have the explicit filtering/traversal
adaptations described below. Correctness mode checks the entire returned ID set or
point multiset against an exhaustive scan outside the query timer.

## Campaigns and experimental setup

The experiment hierarchy follows the paper: **campaign → suite → parameter configuration → input instance → run**. Browse [campaigns/](campaigns/README.md), including the original instance IDs and retained run timings. Native search code, prepared input identities and raw measurement files are unchanged.

```sh
python3 run_benchmark.py --campaign static
python3 run_benchmark.py --campaign static --suite normal-normal --configuration k100 --instance seed-1
python3 run_benchmark.py --campaign static --suite normal-normal --configuration k100 --instance seed-1 --run paper-check --execute
python3 run_benchmark.py --startup-check --dimension 2 --report build/startup-2d.json
```

The first two commands preview the selection. Execution requires the original prepared inputs and built backends. `--startup-check` uses a tiny local fixture and never produces paper measurements. The same campaign options are available through `run_theater.py`; its older CLI remains compatible.

## Build and run

Use Linux or WSL, Python 3, CMake, and a C++20 GCC or Clang compiler on an x86-64
CPU with BMI2. Boost, CGAL and libspatialindex development packages enable their
respective backends. On Debian/Ubuntu these are `libboost-dev`, `libcgal-dev`, and
`libspatialindex-dev`.

```sh
if test -e .git; then
  git submodule update --init --recursive
else
  python3 tools/bootstrap_archive_dependencies.py
fi
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build build -j2
ctest --test-dir build --output-on-failure

mkdir -p data
python3 tools/make_case.py data/example.bin --n 10000 --queries 100 --target-m 100
python3 run_theater.py --list
python3 run_theater.py data/example.bin --algorithms morton morton_plus boost_rstar indexicon_rtree_point
```

Use `--dimension 3` in `make_case.py` for cubes. After correctness checks,
`python3 run_theater.py data/example.bin --bench --repetitions 3 --cpu 1`
runs the built backends serially on CPU 1 without the exhaustive oracle.
Each JSON line records
`n` input records, `queries`, `m` total reported records, build and query times
in seconds, and the native output type. The actual average result size is
`m / queries`; `--target-m` only controls the generated side length.

## Competitors and query paths

The runner includes Morton and MortonPlus in 2D and 3D, Boost R-tree variants,
CGAL, THST, PH-tree, SpaceTreeLib, libspatialindex, Indexicon, PGM, nanoflann,
and an exhaustive scan control. `--list` shows dimensions and built backends.
PAM, ParGeo and PKD are also available for 2D squares, with captured dependency
headers included under `src/third_party/rectangle`.
Indexicon uses all nine applicable 2D variants and all six applicable 3D
variants.

- **Native box:** Morton and MortonPlus search their Morton intervals against
  the square or cube. The rectangle-capable competitors use their own box API.
  SpaceTreeLib's native output buffer is consumed directly. THST uses distinct
  input IDs so coincident coordinates are not collapsed.
- **Coarse box then exact box filter:** PGM retains the inherited coordinate
  mapping and iterator fixes. Points on a coarse boundary are checked against
  the original integer bounds so the full-width query stays exact.
- **Enclosing radius then box filter:** The pinned nanoflann header exposes a
  radius query. Its adapter queries a conservative enclosing radius, then
  checks the square or cube; the extra work is included in its timing.
- **Local rectangle traversal:** The ParGeo follow-up traverses native tree nodes
  with a local box reporter. New output identifies this as `local_box_traversal`;
  it is not an upstream rectangle-reporting API. Historical `native_box` labels
  remain unchanged in the published raw records.

The disk project's radius-only competitors and dynamic experiments are not
automatically carried over. Its source snapshot is retained for provenance;
the top-level CMake build and `run_theater.py` are the square benchmark. This
repository does not include the old disk measurements, prepared inputs, private
research files, or recovered source with unresolved redistribution permission.

## Input format and provenance

`SQUARE1` is little endian: eight bytes `SQUARE1\0`, a `uint32` dimension,
`uint64 n`, `uint64 q`, followed by `n × dimension` unsigned 32-bit coordinates.
Each query is a lower corner then an upper corner in the same format. Bounds
are inclusive and side lengths must match across axes. Zero-width and
full-width queries are valid. The runner rejects the old disk case format.

Based on DiskReportingDataStructure commit `aac46efa2c4b58a6439aaaa5c0767546529d8402`.
The Indexicon headers are pinned at `69da8a364f3437a1110d89b9ebeb99473dc25807`;
THST headers are pinned at `4ff6aa575f87dce4321754981314a923b0b4bbb6`.
Submodule pins and bundled license files identify the other source versions.

See the [source map](src/README.md), [square benchmark internals](src/square/README.md),
and [workload tools](tools/README.md) for details.

Recorded observations from benchmark-host are published in [dated measurement snapshots](measurements/README.md),
including the [27 November 2026 capture](measurements/2026-11-27/README.md) with
the corrected square/cube follow-ups from shared controllers.
They retain correctness checks, unsuccessful runs, timeouts and reporting contracts.

The PAM/ParGeo/PKD follow-up adapters and captured dependency headers are integrated.
Their upstream revisions, inherited dependency patches and file hashes are described
in the [rectangle dependency record](src/third_party/rectangle/README.md).
The campaign `run_benchmark.py` route attempts every selected repetition even
after a timeout, backend error or admission/count mismatch. Native JSON remains
unchanged; external flags are stored in per-instance `protocol.json`, and the
aggregate exit is nonzero for failures. The standalone single-case
`run_theater.py` diagnostic has its own repetition policy, including explicit
skipped outcomes after a timeout. Incorrect answers remain flagged and can
still be timed.
See the [repository audit](docs/REPOSITORY-AUDIT-2026-11-22.md) for the repair record
and validation scope.

MortonSIMD and its variants were removed from source, campaign rosters and stored
results on 29 November 2026. Morton and MortonPlus remain available.

## Anonymous review

Use the clean-history `anonymous-review` branch when preparing a blind review link. See [review snapshot and audit scope](docs/ANONYMOUS-REVIEW.md).

Latest recorded results: [1 December 2026](measurements/2026-12-01/README.md).

## Shared disk measurements

The [final disk reporting repair](measurements/2026-12-04-native-reporting-final/README.md) contains 4,629 single-core attempts across 1,543 implementation–instance pairs. All 4,605 successful runs have timings. The 24 timeouts come from the brute-force control on eight instances. The capture closes all 1,454 remaining higher-dimensional version gaps. The shared archive contains disk measurements only.
