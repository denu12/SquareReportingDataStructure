# Anonymous review snapshot

Use the `anonymous-review` branch as the source for the anonymous repository link. That branch has a single root commit with anonymous author and committer metadata; it does not inherit the development history. The development branch is not an anonymous Git-history artifact.

The content audit includes source, documentation, JSON configuration, frozen controller copies, per-instance run views and decompressed measurement bundles. Local author identities, account links and machine labels are replaced with neutral labels. Third-party authorship, licenses, dependency URLs and dependency revision pins remain credited.

Only identifying metadata is redacted. Numeric measurement values, outcomes, input identities, seeds and workload parameters are preserved. Bundle checksums describe the redacted bytes. Original-content hashes remain provenance hashes, rather than hashes of the redacted content. Where an exported envelope changes, its `content_sha256` records the published content.

The earlier reorganisation preservation report describes that operation before this subsequent metadata cleanup. It is not a claim that compressed archive bytes remain identical after anonymisation.

Anonymous links must expose this content snapshot, without GitHub contributor/profile links or development history. Share the anonymised service link, not the hosting account URL. Downloaded review archives must exclude `.git`. This cleanup does not remove information already published elsewhere or guarantee protection against deliberate external identification.

The companion artifact is supplied through its separate anonymous submission link; see [companion benchmark](COMPANION.md).

To repeat the content check, keep a JSON array of private identifying terms outside the checkout, then run `python tools/check_anonymity.py --terms-file /outside-checkout/private-terms.json`. The checker includes gzip contents and lists paths requiring review without echoing private terms.
