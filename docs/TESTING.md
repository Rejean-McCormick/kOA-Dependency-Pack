# Validation status (0.1.4)

## Executed in the build workspace

- Python standard-library unit tests: **45 passed** (including workspace, exclusion, platform, selection, legacy retry, audit, and project-only dispatch tests). Coverage includes profile/description manifest assertions, locked restore planning, skipped directories, conservative workspace roots, conflicting managers, unlocked opt-in, plan without subprocess execution, mocked apply exit statuses, and non-overwriting JSON reports.
- Python source compilation: passed.
- Bash syntax checks on both specialist/Linux helper scripts: passed.
- Linux APT baseline plan (no installation): passed.
- ZIP CRC and content listing: checked at packaging.

## v0.1.4 validation and remaining acceptance

- Native-launcher selection/model, semantic theme tokens, historical report parsing, preference safety, and mocked worker tests pass. Tests check that declined preflight never spawns a command, and that a failure in one phase is not concealed by a later successful phase.
- Source compilation and package integrity checks are run in the Linux build workspace. A graphical display could not be initialized under the workspace restrictions, so native visual/layout validation is still pending on Windows. PowerShell parser and actual Windows installations have not been run here.
- On Windows open Launcher.pyw, change theme, resize the main workspace, scan a synthetic folder, filter the selected tasks, confirm that sensitive Settings reset on reopening, and preview each profile. Validate the activity/log panel during long operations, actual decoded output, phase exit codes, and pending/manual messages. Test the scoped unblocking confirmation, both decline and accept after source review.
- The new visual layer does not change package definitions or restore commands. Do not interpret a passing headless regression suite as clean-machine qualification or a full Facet visual compliance audit.

## First real Windows deployment (0.1.0, with fixes)

On Windows 11 x64 the user reported successful package installs, corrected the GF archive name to `gf-3.12-windows.zip`, installed GF 3.12/RGL, and manually registered Graphviz's bin directory in the user PATH. Their final `VERIFY_ALL.cmd` reported **zero failed probes and exit code 0**. This validates the reported workstation tool detection, not a clean-machine test of 0.1.1 or every project.

## Second Windows report (0.1.1)

Direct Launcher.pyw opened successfully on the user's machine. Installation and verification were both blocked before script execution by Windows' unsigned-script restriction after the ZIP update. v0.1.2 added a scoped, confirmation-based preflight to the GUI. The subsequent real workstation log confirmed successful script unblocking, zero failed system probes, 54 completed project tasks, 5 failed project tasks, and 310 manual tasks. This is evidence of the reported workstation, not a clean-machine installation qualification. Test a newly downloaded ZIP (with Internet zone markers) by opening Launcher.pyw directly, first declining unblocking and then accepting after source review; verify it does not change persistent policy. Also test an enforced signed-only policy and the already-unblocked case.

## v0.1.3 changes to test on Windows

- Open a newly extracted ZIP directly via Launcher.pyw; confirm the established preflight.
- Scan a trusted sample folder containing active projects, dated backups, references, a Cargo workspace with optional exclusions and a Linux-only declaration.
- Review and filter the selection table. Restore one ready task only, then verify no WinGet installation commands run. Change a setting and ensure the prior selection is invalidated.
- Load a v0.1.2 apply report in Retry failed; confirm completed and newly excluded tasks do not execute. Check the unmatched list and pending result.
- On trusted npm/pnpm projects, opt in to audits and confirm counts/details or an explicit unavailable status; never run audit fix.
- Repeat Preview and full verification separately.

The v0.1.3 GUI/wrapper and native audit requests have not been exercised in real Windows here; regression tests use synthetic projects and mocked subprocess results. Complex Cargo membership and platform-specific native compilation still require upstream tools/project tests.

## v0.1.1 changes to test

Run `START.cmd` on an x64 Windows 11 machine with no Python, then run Preview, Install everything and Verify. Test downloaded ZIP file unblocking, a path containing spaces, exit statuses, Graphviz PATH after reopening the terminal, preservation of existing tools and repeated runs. Check the GUI is responsive during lengthy installers. The Windows GitHub Actions workflow parses PowerShell and runs the plan; it does not install the full workstation.

## Not executed in this workspace

The build workspace is Linux and does not provide PowerShell, WinGet, Windows installers, a fresh Windows VM or the actual kOA source repositories. No real Windows installation of v0.1.1, fresh GUI launch, GF/RGL binary download, Informath download, WSL installation or actual project dependency execution was performed in the build workspace. WinGet IDs must resolve on the target, package versions can change, and specialist download digest/asset matching may fail closed.

The GitHub workflow provides PowerShell parser/profile/dry-run checks for Windows PowerShell 5.1 and PowerShell 7, not a full installation test. The updated workflow has not been executed in this workspace; it runs after publishing.

## Clean-machine acceptance checklist

1. Preview Full, Core, and requested profiles without mutations.
2. Install under a normal Windows 11 x64 account and complete any publisher/UAC prompts.
3. Restart as requested; rerun installer without duplicate tools.
4. Run VERIFY_ALL.cmd; verify exact native Python launcher, managed runtimes, Node/pnpm and MSVC workload.
5. Confirm GF/RGL binary digest provenance and compile a representative grammar.
6. Set up Debian WSL separately; validate Informath release archives and project-specific runtime qualification.
7. Restore a trusted sample repository with uv.lock, pnpm-lock.yaml, npm lock and Cargo.lock; manually check diagnostics, tests, and no undesired global dependencies.
8. Review service setup and project doctor checks; never equate installed tools with production readiness.
