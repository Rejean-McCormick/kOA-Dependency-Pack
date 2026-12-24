# Validation status (0.1.0)

## Executed in the build workspace

- Python standard-library unit tests: **9 passed**. Coverage includes profile/description manifest assertions, locked restore planning, skipped directories, conservative workspace roots, conflicting managers, unlocked opt-in, plan without subprocess execution, mocked apply exit statuses, and non-overwriting JSON reports.
- Python source compilation: passed.
- Bash syntax checks on both specialist/Linux helper scripts: passed.
- Linux APT baseline plan (no installation): passed.
- ZIP CRC and content listing: checked at packaging.

## Not executed in this workspace

The build workspace is Linux and does not provide PowerShell, WinGet, Windows installers, a fresh Windows VM or the actual kOA source repositories. No real Windows installation, GF/RGL binary download, Informath download, WSL installation or actual project dependency execution was performed. WinGet IDs must resolve on the target, package versions can change, and specialist download digest/asset matching may fail closed.

The GitHub workflow provides PowerShell parser/profile/dry-run checks for Windows PowerShell 5.1 and PowerShell 7, not a full installation test. It has not run yet; it runs after publishing.

## Clean-machine acceptance checklist

1. Preview Full, Core, and requested profiles without mutations.
2. Install under a normal Windows 11 x64 account and complete any publisher/UAC prompts.
3. Restart as requested; rerun installer without duplicate tools.
4. Run VERIFY_ALL.cmd; verify exact native Python launcher, managed runtimes, Node/pnpm and MSVC workload.
5. Confirm GF/RGL binary digest provenance and compile a representative grammar.
6. Set up Debian WSL separately; validate Informath release archives and project-specific runtime qualification.
7. Restore a trusted sample repository with uv.lock, pnpm-lock.yaml, npm lock and Cargo.lock; manually check diagnostics, tests, and no undesired global dependencies.
8. Review service setup and project doctor checks; never equate installed tools with production readiness.
