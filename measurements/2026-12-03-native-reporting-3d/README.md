# Completed3D native-reporting repair — 3 December2026

This snapshot contains267 successful final runs: three repetitions for89 implementation–instance pairs on15 imported3D graph-embedding instances. It repairs all89 previously reported3D current-native provenance gaps. The remaining1,454 gaps are higher-dimensional; that queue continues separately.

Current native reporting returns library-provided IDs, hits or points directly. No implementation/adapter was changed for this rerun. The published source snapshots, per-run commands/input/program hashes, build receipts, runtime versions and original stdout establish the adapter used for every repetition. The89 explicit Disk current profiles select this source; historical results remain stored, and failed/older sources never fill these profiles.

The six implementations are ANN, nanoflann, CGAL k-d tree, SNN, scikit-learn KDTree and BallTree. Each has45 runs except ANN, which has42; its other3D case already had eligible current-version measurements. Native stdout and its controller log are the same run and must not be counted twice.

This is a disk-results snapshot. The companion Square repository carries the identical shared artifact for traceability; it does not turn these measurements into square experiments. Only3D final measurements are included. Validation/build/source metadata is separate from final timings. Capture used a different CPU at nice19/idle I/O and did not read experiment inputs.

These repair profiles apply only to current_native selection. Explicit historical mode retains the earlier measurements.
