# Validation status (0.1.1)

## Executed in the build workspace

- Python standard-library unit tests: **15 passed** (9 base tests and 6 launcher command-builder tests). Coverage includes profile/description manifest assertions, locked restore planning, skipped directories, conservative workspace roots, conflicting managers, unlocked opt-in, plan without subprocess execution, mocked apply exit statuses, and non-overwriting JSON reports.
- Python source compilation: passed.
- Bash syntax checks on both specialist/Linux helper scripts: passed.
- Linux APT baseline plan (no installation): passed.
- ZIP CRC and content listing: checked at packaging.

## First real Windows deployment (0.1.0, with fixes)

On Windows 11 x64 the user reported successful package installs, corrected the GF archive name to `gf-3.12-windows.zip`, installed GF 3.12/RGL, and manually registered Graphviz's bin directory in the user PATH. Their final `VERIFY_ALL.cmd` reported **zero failed probes and exit code 0**. This validates the reported workstation tool detection, not a clean-machine test of 0.1.1 or every project.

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
