# Campaigns, suites, configurations, instances and runs

This benchmark has **10 campaigns and 540 input instances**. Browse the
[campaign index](index.json) or [instance catalogue](instances.json).

```text
campaigns/<campaign>/
  campaign.json
  disk-definition.json                  unchanged source workload definition
  suites/<suite>/
    suite.json
    parameter-configurations/<configuration>/
      configuration.json
      input-instances/<instance>/
        instance.json
        runs/index.json                 native timings, status and source version
```

A campaign collects suites; a suite collects parameter configurations. Each
synthetic configuration retains its five seeded input instances. An instance
fixes the point set and query list. One run builds one implementation and answers
all queries; final measurements use three repetitions with a 180-second limit.
Imported artifact instances retain their original exports and seed policies.

The static campaigns have five distribution-pair suites. Scaling campaigns have
one suite each; geographic suites fix the input size. Original case IDs remain
unchanged even when their legacy prefixes differ from the paper's suite names.

These are the original **equal-volume** square/cube queries, shifted into the
uint32 domain. They are not newly sampled workloads or enclosing boxes. The
point coordinates, query conversion, output representations and native search
code remain unchanged.

`runs/index.json` links retained final records to the unchanged raw measurement
archives. Keep their versions, failures and correctness flags when comparing
results; a missing timing is not zero and captures are not independent runs.
The paper's query count `m` is stored as `queries` in instance metadata. The
native result field `m` continues to mean the total reported points; that
existing output schema is intentionally retained.

`python run_benchmark.py --campaign static` previews the hierarchy. Select a
suite, configuration and instance, then add `--execute --run FRESH_LABEL` to
write native result bytes into the matching `results/by-instance/` hierarchy.
Prepared manifests belong in `data/<campaign>/campaign.json`. See the
[root instructions](../README.md) and [workload tools](../tools/README.md).

Refresh the derived run view after importing archives with `python tools/rebuild_run_index.py`; raw result files remain unchanged.

The [30 November capture](../measurements/2026-11-30/README.md) updates the run views. Where present, `current_profiles` selects only the declared implementation and labels incomplete or unsupported cases explicitly. Captures of the same repetition are not additional runs.
