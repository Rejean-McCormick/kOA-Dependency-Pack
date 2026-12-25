# kOA Dependency Pack

**A reproducible workstation bootstrap for the kOA digital ecosystem.**

Version 0.1.4 · Windows-first · Debian/Ubuntu/WSL companion · Online installer

One repository for provisioning a new development workstation, then resolving dependencies from real project manifests. Python does not need to be installed beforehand. This is a bootstrapper and a manifest catalogue, not a bundled redistribution of third-party installers.

## Quick start on a new Windows 11 PC

1. Install Windows updates and make sure **App Installer / WinGet** is available (`winget --version`). Use x64 Windows for the Full profile (GF binary).
2. Download the repository ZIP, review the scripts and the manifest, and extract it into a writable directory. You can also clone it after installing Git.
3. On a new PC, double-click **`START.cmd`**. It offers to unblock the pack's own downloaded PowerShell scripts after you review the trusted source, installs native Python 3.12 with WinGet if the GUI runtime is missing, and opens the root **`Launcher.pyw`**. If Python 3.12+ with Tkinter is already available, you can open `Launcher.pyw` directly. Before running a plan, verification or install, it checks PowerShell policy and offers to unblock only the pack scripts marked as Internet downloads, after explicit source review.
4. The graphical launcher defaults to **Full**. Click **Preview plan** for the package plan. Optional: choose a folder containing trusted source repositories, click **Scan**, and review the list. Check individual ready tasks in the integrated table (first column or Space), or use **Select all ready**; manual and incompatible projects are not installed.
5. Click **Install & verify** and confirm. It provisions workstation tools, optionally restores the reviewed project selection, then runs verification automatically. For an already provisioned workstation, use **Restore selected** to skip all system installations. Confirm any Windows publisher/UAC prompts. A restart, manual license decision, or service setup may still be required.
6. Review the status and open the logs. To resume failed project restorations, click **Retry failed…** and choose the previous `projects.json` report (v0.1.x legacy reports are accepted). The scanner rebuilds commands from present manifests; it does not replay saved commands. Existing WinGet tools and managed Python runtimes are preserved where possible.
7. The activity area shows actual phase outcomes and exit codes; **Show log** reveals the streamed output, and **Open logs** opens the full receipts. Optional advanced behavior is under **Settings** and defaults off; theme and last folder are remembered locally. No task runs automatically. See [UI design](docs/UI_DESIGN.md).

**Console fallback (works before Python is installed):** use `PLAN.cmd`, `INSTALL_ALL.cmd` and `VERIFY_ALL.cmd`. After restoring your source repositories, you can use `SYNC_PROJECTS.cmd C:\mycode` for a plan and `SYNC_PROJECTS.cmd C:\mycode --apply` to restore their locked dependencies. Use `--allow-unlocked` and `--allow-scripts` only after review. The equivalent GUI options default to off.

If downloaded files are blocked, review the ZIP first and use its Windows Properties > Unblock before extraction, or accept the narrowly scoped unblock prompt in START or Launcher.pyw. Organizational Group Policy still applies; no permanent execution-policy change is made.

Only use this on trusted source trees: Python builds can execute build backends even when the JavaScript script policy is restrictive.

## Installation profiles

| Profile | Included |
|---|---|
| Core | Git, GitHub CLI, PowerShell 7, VS Code, uv, native Python 3.12, managed Python 3.11/3.12/3.14, Node LTS/npm, pnpm 10.20.0, 7-Zip |
| Build | Core + MSVC/Windows SDK, CMake, Ninja, Rustup, JDK 17, fnm |
| Infrastructure | Core + Docker Desktop and SQLite CLI |
| Media | Core + FFmpeg and Graphviz |
| Full | All of the above; the Full CMD launcher also attempts GF 3.12 / RGL 20260403 |

```powershell
.\Install.ps1 -Profile Full -InstallGF -Plan
.\Install.ps1 -Profile Core
.\Install.ps1 -Profile Full -InstallGF -ProjectRoot "C:\mycode"
.\Verify.ps1 -Profile Core
```

- `-Yes` skips the installation confirmation for reviewed unattended use; third-party licenses apply. It does not bypass normal UAC or organizational restrictions.
- `-LegacyPython` adds Python 3.10 only for necessary historical projects; do not use it for new development.
- `-ProjectRoot` explicitly enables project restoration after system provisioning. It is not inferred from the machine.
- `-AllowUnlocked` permits fresh dependency resolution/lock creation; `-AllowProjectScripts` permits JS package lifecycle scripts. Both require trusted source.
- `-Update` allows upgrades of only pack-listed tools; does not update project lockfiles. `UPDATE_TOOLS.cmd` is a convenience launcher. Review project compatibility first.

## Project restore policy

| Project evidence | Operation |
|---|---|
| `pyproject.toml` + `uv.lock` | `uv sync --locked` |
| `requirements.txt` / requirements-dev.txt | isolated .venv + `uv pip install`, only with --allow-unlocked |
| Python project without lock | uv resolution only with --allow-unlocked; otherwise report manual |
| `package-lock.json` / npm-shrinkwrap.json | `npm ci --ignore-scripts` by default |
| `pnpm-lock.yaml` | pinned declared pnpm when available; `pnpm install --frozen-lockfile --ignore-scripts` |
| `Cargo.toml` + `Cargo.lock` | `cargo fetch --locked` (no build) |
| Other locks/managers or conflicting manifests | manual review |
| No executable manifests | report that there is no source project to restore |

The scanner recursively finds supported manifests, skips common docs, examples, caches, generated directories, named backups/archives and reference folders, avoids directory links and treats workspace roots conservatively. Explicit Cargo workspace members and excludes are recognized; simple uv environments, npm OS restrictions and inherited platform policies prevent unsupported host restores. See [project selection, retry and audits](docs/PROJECTS.md). Review its plan: nonstandard layout, nested independent workspaces, and special lock managers may require supplying the individual project directory. The scanner never clones, pushes, publishes, runs application tests or starts services. It may create/modify .venv, node_modules, caches and, with unlocked resolution, lockfiles. npm ci replaces an existing node_modules. Default JS script suppression can leave native modules unbuilt; enable reviewed scripts when necessary.

Each project's manifests own versions and optional dependency groups. It is inappropriate to install all Python packages into one global environment. uv shares download caches but each project retains its isolated environment. Native Python 3.12 is retained separately for historical `py -3.12` launchers, while uv manages project runtimes.

## Verification and logs

The launcher also writes a timestamped console-output log. Installation and verification write separate timestamped JSON receipts and transcripts under `logs/` (ignored by Git). These are machine-local and may contain paths. Inspect them before sharing. Return codes: 0 = requested executable steps completed, 1 = at least one failure, 2 = manual/pending project or version review (including skipped unmatched retry tasks). Optional structured npm/pnpm vulnerability audit results are reported separately; findings do not turn a successful restore into an installation error. A command-presence/version and compiled-file detection check does not establish functional qualification or exact repository compatibility. Run the project's own doctor/test commands after restoration.

Re-run after errors or reboots. Existing WinGet packages are normally skipped; package installation uses exact IDs and the winget source. Latest available tool versions are not byte-for-byte pinned by this first release. Tool patch versions may vary; project lockfiles, exact declared pnpm and specialist release tags are the stronger version authorities.

## Other platforms and specialist tools

- [WSL / Debian / Ubuntu instructions](docs/WSL.md) and APT baseline helper.
- [GF, GF-RGL, Informath, Docker, PostgreSQL, Redis, Playwright and specialized tool instructions](docs/SPECIALIZED.md).
- [Documentary dependency inventory](docs/DEPENDENCY_INVENTORY.md).
- [Security and maintenance](docs/SECURITY.md).
- [Test status](docs/TESTING.md).
- [French quick start](docs/DEMARRAGE_FR.md).

## Repository boundaries

Initial inventory derived from the kOA documentation export dated 2026-12-24: 95 project indexes, not the source checkouts or their complete lockfiles. The pack therefore cannot certify all project dependencies. Add real manifests and test on a clean Windows machine to expand coverage. No credentials, personal paths, source documents, bundled third-party installers, or private repository URLs are included.

**Publishing:** the ZIP can be extracted into a new repository or reviewed as an update to an existing checkout. Preserve and review local changes before committing; use `git diff` and run the tests. Copy the description from `GITHUB_DESCRIPTION.txt` if needed. No upstream repository is created or modified automatically.
