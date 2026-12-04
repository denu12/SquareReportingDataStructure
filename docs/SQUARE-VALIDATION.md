# External correctness checks for new square/cube measurements

`run_benchmark.py --execute` keeps each backend's native timing JSON byte for
byte. It records additional checks in the input instance's `runs/<label>/protocol.json`.
It does not rewrite a successful native payload to manufacture a correctness
status, and a mismatch does not discard its measured construction/query times.

Before the first use of each algorithm and dimension, the controller runs a tiny
deterministic adversarial workload in the native exhaustive-oracle mode, outside
the measured workload intervals. It covers duplicate points, closed boundaries,
zero-width boxes, empty answers and the unsigned 32-bit coordinate limits. The
fixture's SHA, selected executable SHA, command, native result and independently
computed integer answer count are recorded. An admission failure flags the
algorithm; all requested measurements still proceed.

After the timed attempts, the controller compares their dimension, input size,
query count and total reported-point count with the workload header and the
already scheduled exact `scan` results. The native field `m` is the **total
number of returned points**, while `queries` is the number of queries. All
successful Scan repetitions must agree, and Scan must pass admission, before it
can establish the count reference. Missing/failed references are explicitly
unchecked and cause an overall nonzero exit; they never become passing checks.
Include `scan` when selecting a subset with `--algorithms`.

Every requested repetition is attempted, including after a timeout, mismatch or
admission failure. Missing/corrupt input instances receive `unavailable.json`
without invented timings, and later instances continue. Existing run directories
are retained without executing their admission or timing commands again. The
aggregate exit is nonzero if any input, attempt or external check failed.

The current entry point times every explicitly selected candidate. Archived
campaigns also contain historical screening and admission records; this entry
point does not infer a candidate-selection rule from those records. Historical
results and skipped-repetition records are preserved as originally measured.

These batch-count checks are distinct from the original-input partial-startup
audit. Tiny fixtures validate the controller/oracle protocol; they cannot prove
startup on a scheduled original workload or completion of a paper measurement.
