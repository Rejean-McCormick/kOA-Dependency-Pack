# Contributor / agent instructions

- Treat real project manifests and lockfiles as authoritative; documentary references are evidence only.
- Do not introduce global pip libraries, unreviewed installer URLs, package IDs without validation, automatic publications, credential collection, or silent service activation.
- Maintain plan-only mode, localization-independent exact identifiers, truthful per-step outcomes, and non-destructive reruns.
- Keep Windows and Linux environments separate. Do not weaken machine-wide execution policy.
- Run `python -m unittest discover -s tests -v`, PowerShell parser checks and the read-only Windows profile plan before committing. A dry run is not an end-to-end install test.
- Record clean Windows validation and supported architectures in docs/TESTING.md; do not claim qualification without evidence.

- Rebuild commands from current manifests during selection/retry; never execute commands read from reports. Keep structured audits opt-in and read-only with respect to project dependency definitions.

- Native UI: use the supplied Facet semantic appearance registry at assets/appearance.json, keep the supplied logo unchanged, and use a single workflow with opt-in advanced settings.
