# Recreate the paper's results from archived measurements

Run from the disk repository root. This command reads published archives and
draws new plots; it does not compile or launch a benchmark and does not need the
private original inputs. Install the pinned analysis environment separately from
the benchmark build environment:

```sh
python3 -m venv .venv-analysis
.venv-analysis/bin/python -m pip install -r config/requirements-analysis.txt
.venv-analysis/bin/python tools/paper_results.py --output /tmp/paper-results --companion ../square
# Explicit historical selection, kept separate from current-native evidence:
.venv-analysis/bin/python tools/paper_results.py --selection-contract historical --output /tmp/paper-results-historical --companion ../square
```

The output directory must be absent or empty. The companion argument is optional
and must name a square repository checkout containing its published archives.
From the square repository alone, `python3 tools/paper_results.py --no-plots
--output /tmp/square-results` exports its complete selected archived dataset.
`--no-plots` needs only the Python standard library. The generator never reads
existing manuscript PDFs and refuses to reuse an output directory containing an
old figure. Its plotting layout is a new presentation of the archived values;
byte-identical PDF typography is not claimed.

## Source-version eligibility

Combined analysis from the disk root defaults to `current_native`: measurements
must match reviewed native-reporting adapter versions. The disk archive currently
has 1,454 algorithm-instance pairs without complete eligible repetitions, so the
combined default export remains partial and exits 2. These are explicit disk
version gaps, not additional Square algorithm failures.

`--selection-contract historical` reproduces the older as-written archive
selection in a separate empty directory with labeled outputs. Historical
completion is not current-native completion. Old numeric observations never
fill current-version gaps; partial imported-3D ranks are not full-field ranks.

For disk comparisons, `current_native` certifies reporting-output eligibility,
not zero wrapper overhead or that every check is outside timing. The companion
disk source `src/runner/dimensional/python_check.py` retains `np.asarray` and
two `np.any` ID-bounds scans inside per-query and batch timers, while geometric/
full-set validation remains outside. Their cost and rank effect have not been
isolated; see `disk/docs/REPORTING.md` in the sibling artifact.

## Outputs and traceability

`disk/figure-manifest.json` maps every named experimental figure to its newly
drawn PDF, PNG, CSV, cohort and reduction. The synthetic distribution illustration
is redrawn from the published generation definitions with a declared fixed seed;
it is not a measurement. The flowchart and Morton interval diagram are explicitly
listed as explanatory vector assets rather than results regenerated from timings.

- `selected-runs.jsonl`: each selected final repetition, its exact native record,
  record hash, source run, and published bundle/path reference. Hashes of the
  indexed compressed bundles and multipart members are verified before reading.
- `instance-summary.jsonl`: the median of three final repetitions per input
  instance, reporting correctness flags, selected source and coverage separately.
- `configuration-summary.csv`: median query time across the five instance
  medians, mean construction time where declared, and the complete local ranking
  population. Imported one-instance configurations retain that one instance.
- `competitor-table-order.csv` and `.tex`: the appendix's IDs, computed on the 295 added
  planar input instances. Complete implementations are ordered by geometric mean
  query ratio to Morton; incomplete implementations follow by coverage, then
  declared roster order. The octree and Rust SNN get the two explicitly labelled
  outside-planar IDs. This cohort differs from all 345 planar instances.
- `headline-results.json`: all 345 planar and all 210 three-dimensional instances,
  with common-complete global rankings and per-instance MortonPlus wins/top-two
  counts. Exact ties receive average ranks; no rounded display value is ranked.
- `claim-checks.json`: manuscript values and independently recomputed archive
  values remain separate, with matches, rounded matches, discrepancies or a
  precise reason why a claim has not been established.
- `disk-square-comparison.csv` when a companion is supplied: paired case/version
  identities and measured disk-to-box query ratios. The two geometries can report
  different numbers of points; this ratio alone does not isolate adapter cost.
- `coverage-gaps.json`: each selected pair without a complete numeric timing,
  including the exact declared source and missing-repetition/timeout/error status.
- `reproduction-report.json`, `unresolved-selection.json`, and `products.json`:
  policy/coverage, exact unresolved case keys, and hashes of generated products.

## Source selection and failures

The executable policy is in `config/paper-results-policy.json`, release
3 December 2026. Its newly explicit baseline curation is not a claim that the
undocumented historical manuscript calculation used every one of those sources.
It freezes the primary full dimensional campaign for unchanged implementations
and the completed generic Morton export; the reason is source/campaign identity,
not which observed timing is fastest. Differences from manuscript values remain
visible in `claim-checks.json`.

It chooses a
source before reading its times: explicit current case profiles override the
reviewed planar and higher-dimensional selections; exact archived replacement-queue plans override
declared archived baselines; an otherwise unambiguous single retained source
can be selected. The 15 October static 3D baseline is justified by the implementation
lineage and independently checked against the manuscript's numerical bars.
New Boost and Indexicon profiles override that baseline on all 210 3D instances.
The Chan/STANN measured-name aliases are explicit, with reporting-adaptation
provenance, rather than duplicate competitors.

The published `higherdim-indexicon.jsonl.gz` and `higherdim-snn.jsonl.gz` selections
are checked against their compressed and uncompressed hashes and imported as
explicit selected final records. Their rows do not embed an original queue run
label. The reader therefore names the published selection artifact itself as the
source and retains that fact, rather than inventing the missing queue provenance.
Current newer adapter profiles still override these selections. The selection and
an overlapping capture are not two independent repetitions.

Unsuperseded primary observations can be in either `current` or `historical`
indexed captures. Shared square replacements are in `disk-followup`. Tuning,
validation, duplicate earlier-export sources and retired MortonSIMD variants are
not candidate paper observations. This scope does not delete or rewrite any raw
archive. Multiple captures of the same source/repetition are deduplicated; they
are not additional measurements. A selected newer timeout or missing result is
never replaced by an older successful timing, and unlike sources are never
pooled to make three repetitions.

Three numeric final repetitions are required for a timing. Incorrect but timed
results retain the paper's correctness flags and remain explicitly identifiable;
they do not become correct because they are plotted. Timeouts, errors, unsupported
dimensions and missing repetitions have no numeric score and are never zeros.
An unresolved multi-source choice or missing archival pair is listed explicitly.
The default command returns exit2 when such selection gaps remain, after writing
the diagnostic outputs. `--allow-unresolved` explicitly requests a partial export
with success exit status; it does not certify that the paper was fully reproduced.

Reported `answers/queries` is the mean output size per query. It cannot establish
the median output size of individual queries. Likewise, the final-record wall-time
sum is a lower bound that omits screening, correctness admission and other work;
it does not on its own establish the manuscript's 31-day combined accounting.

## Verify the reader and selector

```sh
python3 -m unittest discover -s tests -p test_paper_results.py -v
python3 tools/rebuild_run_index.py
```

The reader follows each snapshot index, including multipart bundles and the shared
square replacements; geometry filtering and aliases remain explicit. Regression
tests cover newer failures without historical fallback, ambiguous-source rejection,
shared multipart square rows, retired/irrelevant source filtering, source hash
validation, ties, and rejection of an old output directory.
