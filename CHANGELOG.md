# Changelog

## 0.1.4 — 2026-12-24

- Rebuild the native launcher as a single Facet workspace using the supplied appearance registry and kOA logo; add light and dark themes.
- Integrate a persistent selection table, filters, visible readiness, and row reasons. Separate system installation from project restoration without a competing dialog.
- Move optional security-sensitive controls into Settings; only appearance and last folder persist locally.
- Run script preflight and local discovery off the GUI thread; request scoped unblocking on the UI thread after explicit approval.
- Batch live output updates, bound the displayed log, retain the full on-disk operation log, and display real phase outcomes and historical verification/restoration summaries.
- Retain root Launcher.pyw, START.cmd, scoped execution policy, manifests, project retry and audit functionality.
- Extend model/worker regression tests.

## 0.1.3 — 2026-12-24

- Select ready dependency tasks in the root graphical launcher, filter the scan, and restore only the selection without provisioning system packages.
- Retry failed tasks from legacy/current JSON apply reports by stable job identity and current manifests; report jobs no longer discoverable.
- Skip named backup/archive directories and nested reference trees by default.
- Parse explicit Cargo workspace members/exclusions and package workspace references; detect invalid member manifests before fetch.
- Respect explicit inherited platform policies, npm OS restrictions, and simple uv target environment declarations.
- Optional structured npm/pnpm vulnerability audit by task, separate from restoration result; never runs audit fix.
- Extend regression tests and Windows CI plan checks.

## 0.1.2 — 2026-12-24

- Direct `Launcher.pyw` launches now perform an execution-policy preflight before any plan, install or verify action.
- With explicit source-review confirmation, remove Internet zone markers only from the five fixed pack scripts; recheck before executing. No persistent policy change and no override of a signed-only or restricted effective policy.
- Fall back to Windows console decoding for early PowerShell errors that occur before the scripts configure UTF-8.
- Add consent, policy, scope and error-path regression tests.

## 0.1.1 — 2026-12-24

- Root `Launcher.pyw`: no third-party GUI libraries, Full profile by default, preview, install/restore, verification and streamed logs.
- Root `START.cmd` bootstraps Python 3.12/Tkinter when missing; review-based unblocking limited to pack PowerShell files.
- Correct GF 3.12 Windows archive name confirmed by the first real workstation deployment.
- Repair Graphviz's user PATH from a single installed standard Graphviz bin folder; otherwise report pending.
- Prefer UTF-8 for native output; report duplicate uv/PowerShell executables without removing them.
- Verify Rust compiler/Cargo versions and detect compiled RGL grammars; optional Docker engine probe remains opt-in.
- Skip project restoration after failed system installation, and refuse drive-root project scans.
- Added launcher command-builder tests and updated first-run documentation.

## 0.1.0 — 2026-12-24

- Initial Windows-oriented manifest and profile-based bootstrap.
- uv CPython management and repository-pinned pnpm restoration.
- Local project plan/restore for uv, requirements, npm, pnpm and locked Cargo.
- Verification and local machine receipts.
- Optional verified GF/RGL installer, Informath archive staging and Debian/Ubuntu APT baseline.
- Documentary inventory and initial dry-run tests; full installation validation pending.
