# Reproducing square/cube and companion paper results

Obtain both anonymous artifacts linked by the submission and place their roots
in sibling directories named `disk/` and `square/`. The common front door lives
in disk. Read `disk/docs/REPRODUCING.md` and `disk/docs/INPUT-REPRODUCTION.md`
in that checkout for the full build graph, source access/licences, environment,
startup receipt protocol, and production limits. This guide gives the commands
without assuming a repository-host link to the companion.

Use Linux or provisioned WSL, Python 3, CMake and an x86-64 C++20 compiler with
BMI2; install Boost, CGAL/GMP/MPFR and libspatialindex development headers.
The combined graph also needs Rust/rustup, Cargo, Bazel/Bazelisk and the scientific
Python dependencies from disk. Activate a Python environment first. From disk:

```sh
python3 -m pip install -r tools/esa/requirements.txt
python3 -m venv .venv-analysis
.venv-analysis/bin/python -m pip install -r config/requirements-analysis.txt
audit_dir="$PWD/reproduction-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$audit_dir"
```

The disk build includes ISA-specific kernels. A host that starts one operation
does not thereby support their full AVX512 query paths. Record source versions,
host, toolchains and any declared dependency caches; do not reuse old binaries
as new build evidence.

For anonymous ZIPs, the build restores the omitted nested Parlay/libmorton
sources from checksum-verified archives at the pinned commits. No Git metadata
is required. For a standalone square build, run
`python3 tools/bootstrap_archive_dependencies.py` before CMake when using a ZIP.

## Archived-result regeneration

Combined analysis defaults to current native-reporting adapter versions and
currently exits 2 with 1,454 explicit disk version gaps. Use a separate output
directory and `--selection-contract historical` to reproduce the older
as-written archive selection. Historical outputs are labeled and do not certify
current-adapter timings. See `disk/docs/PAPER-RESULTS.md` for eligibility evidence.

From the disk root, use a new empty/absent output directory:

```sh
.venv-analysis/bin/python tools/paper_results.py --output "$audit_dir/paper" --companion ../square
```

This draws figures from selected archived measurements and emits provenance,
summary data and selection reports; no native benchmark or point-set download
is needed. Inspect unresolved selection and reproduction reports. Exit 2 and
`--allow-unresolved` outputs remain partial. Read disk's `docs/PAPER-RESULTS.md`
for exact products. Old checked-in figure PDFs are not regenerated evidence.

## Build and prepare

From disk, after provisioning the native and scientific Python environment:

```sh
python3 reproduce.py build --square ../square --report-dir "$audit_dir/build"
python3 tools/bind_disk_operations.py --disk . --square ../square --build-report "$audit_dir/build" --include-square --output "$audit_dir/reviewed-operations.json"
```

Inspect every step of `build.json` and its logs. Missing and unsupported backends
remain explicit; success of an available subset is not complete roster coverage.
The standalone CMake instructions in the root README build this square project
only, rather than the complete companion graph.

The public binder uses shipped source/constructor reviews and the captured fresh
build, rather than controller candidates or manually written binary approvals.
Read its `.missing.json` ledger and nonzero exit. Non-CMake flags are derived
declarations from pinned successful recipes and environment, not an individual
compiler-execution trace; compiler/build honesty is a stated trust boundary.

Prepare original disk inputs following disk's input guide. From square, convert
those actual prepared campaigns into the recorded equal-volume box geometry:

```sh
python3 tools/prepare_campaigns.py --disk-data-root "$PWD/../disk/data" --data-root "$PWD/data"
```

The alternative `--disk-root ../disk` reads `../disk/data`. Keep manifests,
source/conversion records and published input SHA256 checks. `make_case.py`
generates examples, not paper inputs. The exact GeographyLarge source URL was
unavailable during the December 2026 review; missing checksum-identical sources
must remain missing rather than being replaced with a current extract.

## Real-input startup and long production run

From disk, run the real-input audit with the complete prepared roots:

```sh
challenge=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
python3 reproduce.py startup --square ../square --data-root "$PWD/data" --square-data-root "$PWD/../square/data" --operation-specs "$audit_dir/reviewed-operations.json" --report-dir "$audit_dir/startup" --challenge "$challenge" --cpu 1
python3 tools/audit_startup_coverage.py --disk . --square ../square --plan "$audit_dir/independent-plan.jsonl" --receipts "$audit_dir/startup/receipts.jsonl" --certificates "$audit_dir/startup/certificates.json" --operation-specs "$audit_dir/reviewed-operations.json" --challenge "$challenge" --report "$audit_dir/startup-verification.json"
```

To inspect the expected universe without downloads or builds, use
`python3 reproduce.py plan --square ../square --report-dir "$audit_dir/plan"`.
This is a plan, not execution evidence.

The full declared three-repetition target is 51,231 pairs/153,693 slots across
both artifacts, including 16,065 square/cube pairs/48,195 slots. The independent
`disk/tools/audit_startup_coverage.py` plan retains unsupported and missing keys.
Certificates, challenge-bound native receipts and an independently reviewed
operation registry are required for signoff; controller candidates are not
reviewed operation specifications. A partial first-record startup proves neither
full construction, query correctness, ISA support nor performance. The root
README's `--startup-check` deliberately uses a tiny fixture and is separate.

Only when the full production run is intended, from disk:

```sh
python3 reproduce.py run --square ../square --run "paper-$(date -u +%Y%m%dT%H%M%SZ)" --cpu 1 --execute
```

This starts the disk production theaters followed by companion campaigns,
serially in the foreground. Use an ordinary user with user systemd enabled.
Production defaults to `disk/data/` and `square/data/`. Its `--data-root` and
`--square-data-root` options bind complete external campaign directories without
replacing different existing data, and retain manifest SHA256 receipts. Use the
same certified roots for startup and production. Disk final policy includes
three repetitions, 180-second limits and 64GiB/job without
swap. Approximately 31 days is a historical observation, not a local runtime
guarantee. No complete new production run is claimed by this documentation.

The current companion route performs external adversarial native-oracle admission,
then attempts all selected candidates and all three timed repetitions, retaining
failure and mismatch outcomes. After timing, batch answer totals are compared
against the scheduled Scan control. Per-instance `protocol.json` carries flags
separately from unchanged native JSON. Aggregate failure does not suppress later
instances. This route does not reconstruct historical screening exclusions;
a standalone subset without Scan is explicitly unchecked for count agreement.
