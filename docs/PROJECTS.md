# Project dependency management

## Selection and retry

The graphical launcher separates workstation provisioning from restoring project dependencies.

- **Scan** performs a read-only scan. Filter by path, manager, platform, status or reason. Check ready tasks in the first column (or press Space on the focused row), or **Select all ready**. Filters never discard chosen IDs. The selection count is always visible. Manual tasks cannot be installed through selection. A selection is invalidated when the root, unlocked mode, lifecycle-script mode or reference inclusion changes.
- **Install & verify** installs the selected workstation profile and restores reviewed project tasks, then verifies the workstation. With no selected tasks, the explicit confirmation describes workstation-only provisioning, even if a folder is filled.
- **Restore selected** runs only the project restoration, not WinGet, runtime installation or GF provisioning; use it on a previously provisioned machine.
- **Retry failed…** reads a previous `logs/install-*/projects.json` report (schema 1 or 2). It requires the same project root; only rows with status `failed` contribute candidate job IDs. Commands are rebuilt from current manifests and policy, never replayed from a report. Missing, excluded or incompatible tasks are reported without forced execution. Fix a project's underlying manifest, lock, permission or platform issue before retrying.
- `projects.json` schema 2 contains task IDs, host/platform, each status, exit codes, optional audit results, and unmatched retry records. Logs stay local; they may contain private paths and registry metadata.

Windows console examples (trusted repositories only):

```powershell
# Previous installation report, no system provisioning
.\Install.ps1 -ProjectOnly -ProjectRoot C:\mycode -RetryReport "logs\install-EXAMPLE\projects.json"
# After changing project settings, rescan and review before applying.
.\SYNC_PROJECTS.cmd C:\mycode
```

The existing console `SYNC_PROJECTS.cmd C:\mycode --apply` still restores every eligible task in the selected root; it is an explicit bulk action. To retry in plan mode first or select IDs from a plan, use the native Python entry point:

```powershell
py -3.12 tools\koa_projects.py C:\mycode --retry-report "logs\install-EXAMPLE\projects.json"
py -3.12 tools\koa_projects.py C:\mycode --apply --retry-report "logs\install-EXAMPLE\projects.json" --report retry-result.json
```

The selection file is JSON with `schema_version: 1`, the resolved `root` path, and an `ids` array of job IDs from a scan/report. Use `--selection FILE` instead of `--retry-report FILE`; the flags are mutually exclusive.

## Exclusions and workspaces

Hidden folders, node_modules, venvs, generated artifacts, docs, examples and test directories remain excluded. Nested reference folders (`_references`, `references`) and names containing backup/archive tokens such as `Khorus-backup-20261208-155127` are excluded by default.

Only enable **Include reference folders** under **Settings** (or `--include-references`) if you intentionally want to restore reference projects. Backup/archive names remain excluded during parent-folder scanning; choosing one directly as the root is a deliberate override.

Cargo workspaces are restored at their root for explicitly declared members/exclusions and explicit member pointers. TOML parsing catches invalid member manifests before running Cargo. Dynamic or implicit workspace membership, out-of-tree members, and complicated workspaces still require review with Cargo itself; do not treat the scanner as a full Cargo metadata implementation.

## Windows / Linux / macOS

Each scan uses the actual host (WSL runs as Linux). npm's manifest `os` restrictions, simple explicit uv target environments (e.g. `sys_platform == 'linux'`), and an optional per-project policy are checked. A declaration can be placed in the project directory as `.koa-dependency-pack.json`:

```json
{"platform": "linux"}
```

Supported values: `any`, `windows`, `linux`, `macos`. A declared restriction is inherited by nested projects; incompatible or conflicting declarations are reported as manual. Invalid declarations fail closed. Complex uv markers are left to uv. Requirements with conditional markers and Rust native source compatibility are not inferred from filenames, nor can a scanner guarantee native compilation. Run Linux-only work in a correctly provisioned WSL/Linux environment:

```bash
python3 tools/koa_projects.py /home/user/trusted-projects
```

The scanner needs Python 3.11+ (tomllib). Review the plan before `--apply`. The Windows launcher does not launch WSL or copy repositories into it.

## npm/pnpm vulnerability audit

**Audit npm / pnpm** under **Settings** is an opt-in structured query for successfully restored npm/pnpm tasks. It sends dependency metadata to the configured package registry. Reports include severity counts and available package/advisory details, or an explicit unavailable status. Findings/clear/unavailable counts summarize project tasks, not globally unique vulnerabilities. This does not change the success status of the installation. The pack never runs `npm audit fix`, `--force`, or any automatic vulnerability repair. Standard npm installation commands may also have their own built-in audit behavior.

Review the results in `projects.json` and address vulnerabilities in the owning repository. An audit with no reported findings is not a security certification. No Python/Rust vulnerability scanner or external tool is silently installed.
