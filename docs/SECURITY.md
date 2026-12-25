# Security, provenance and maintenance

- Review `manifests/workstation.windows.json` and `PLAN.cmd` before installation. WinGet requests exact identifiers from its official configured community source; verify publishers and license terms on the target machine with `winget show --id ID --exact --source winget`.
- Python distributions come from uv/its configured sources; npm packages from the user's configured registry. Repository locks hold project dependencies; third-party tools and metadata remain untrusted until verified. No credentials are requested, copied or committed.
- START.cmd and Launcher.pyw can remove the Internet zone mark from the five specific pack PowerShell files only after explicit review and confirmation. The GUI also checks the effective policy and refuses to run under a signed-only or restricted effective policy. The GUI and CLI request RemoteSigned for their PowerShell processes; organizational restrictions still apply.
- No elevation bypass, permanent execution-policy changes, blanket upgrades, scheduled tasks, automatic Git actions, database startup, or service configuration are performed.
- Third-party win32 installers may require elevation and may make their own system changes; some desktop apps or runtimes require restart and license review. Review Docker Desktop licensing for your use.
- Locked does not mean risk-free: reviewed repository code and installation backends can execute code. JS lifecycle scripts are off unless explicitly enabled. Unlocked Python/npm resolution is opt-in.
- GF ZIP retrieval uses fixed official release tags and requires verified archive SHA256. Informath archive staging checks the documented SHA256. The pack does not distribute the binaries.
- The scanner is designed for your trusted project directories, not unknown downloads or an entire disk. Backup/archive and nested reference folders are excluded by default. Selection and retry reports identify jobs only; never execute commands from reports. Optional structured npm/pnpm audit sends dependency package/version metadata to configured registries and never runs audit fix. Check plans, lock conflicts, custom package indexes and nested workspaces before applying.
- This version deliberately does not promise full offline reproducibility. WinGet, uv, npm and GitHub availability may change. For offline rollout, create an approved artifact mirror with hashes, version retention, and licensing review.
- Keep logs, .venv, cache, node_modules and credentials out of Git. Do not commit lockfiles produced by a bootstrap run until the project owner reviews them.
- Report security issues privately to the repository owner. Do not include secrets or private workstation logs in public issues.

Maintenance checklist: test exact package identifiers on clean Windows; validate MSVC workloads, GF assets and RGL pins; run the tests and CI; update the manifest and changelog; record versions; test each actual repo's smoke tests before release.
