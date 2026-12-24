# Specialized dependencies and services

## GF / RGL

The Windows convenience installer targets GF 3.12 (x64), with binary RGL release 20260403 as a **fallback baseline**. A project's GF/RGL commit or library path takes precedence.

```powershell
.\tools\Install-GF.ps1
```

The script queries only the fixed official GitHub release tags, selects a single matching ZIP, requires the GitHub release asset's SHA256 digest, verifies bytes before extraction and checks archive paths. If the release does not expose a digest, or the naming/layout does not match, it deliberately stops. Download the official release archives and independently establish their SHA256, then supply the full paths/hashes:

```powershell
.\tools\Install-GF.ps1 -GFZip C:\Downloads\gf.zip -GFSha256 <verified-sha256> -RGLZip C:\Downloads\rgl.zip -RGLSha256 <verified-sha256>
```

Replace the placeholder digests; do not use an unverified hash or arbitrary archive. The script preserves existing user GF_LIB_PATH and does not overwrite existing tool directories. Reopen a terminal and run `gf --version`. Confirm the new RGL paths and actual project grammar compilation explicitly. The Python `pgf` bindings are a project dependency, not guaranteed by the GF binary.

- [GF official installation](https://www.grammaticalframework.org/download/)
- [GF 3.12 release](https://github.com/GrammaticalFramework/gf-core/releases/tag/release-3.12)
- [GF-RGL releases](https://github.com/GrammaticalFramework/gf-rgl/releases)

On Linux use the matching official binary for your distribution (GF's Ubuntu package targets Ubuntu 24.04), or the project's pinned Haskell/GHC/Cabal tooling. Do not compile GF or RGL from an unspecified branch.

## Informath 0.4

The kOA corpus documents Informath 0.4 with separate official Linux x86-64 executable and grammar archives on Debian WSL. The following stages those exact assets using the SHA256 digests recorded in the supplied corpus:

```bash
bash tools/stage-informath.sh
```

This preserves and verifies archives; it does **not** unpack, execute, admit or activate a runtime. Inspect each archive (`tar -tzf FILE`), follow upstream extraction/setup instructions in a new directory, and verify the final files. The documented target layout is `~/.local/opt/informath-0.4/bin/RunInformath` plus `informath/share/InformathEng.pgf` and `InformathFull.pgf`. Configure the project-specific bindings and perform SemantiK qualification separately.

[Informath 0.4 release](https://github.com/GrammaticalFramework/informath/releases/tag/informath-0.4)

## PostgreSQL, Redis, SQLite, Docker

SQLite is embedded in Python; a standalone CLI is included in the Infrastructure profile. PostgreSQL and Redis server versions and credentials must be selected from the actual repository's Compose files or release manifests. Install Docker Desktop via Full/Infrastructure, review its license and WSL integration, then start it manually.

```powershell
docker version
docker compose version
```

Use `docker compose config` in the trusted project to review configuration before starting services. No ports, database users, passwords, service autostarts, containers or volumes are provisioned by the pack. Never expose databases without project-reviewed access controls.

## Browser, GUI and media tooling

For repositories declaring Playwright, use the project's documented browser-install command **after** its dependency sync (e.g. `uv run playwright install` or `pnpm exec playwright install`). Browser downloads and Linux system dependencies are not automatically installed. Use trusted repositories only.

PySide6/Qt, ReportLab, pgf, FastAPI and other Python distributions are resolved locally by project manifests. FFmpeg and Graphviz are installed by Media/Full. SPEK publication fonts, TeX tooling if needed, graphics drivers, GPU toolchains and native Qt libraries beyond the baseline remain project/platform-specific.

## Other native builds

Rustup, CMake, Ninja, JDK 17 and MSVC Build Tools are included in Build/Full. The Visual Studio workload verification checks for the x64/x86 C++ tool component; if absent, use Visual Studio Installer to modify the installed Build Tools. Rust toolchain selection belongs to `rust-toolchain.toml`; install Haskell through [GHCup](https://www.haskell.org/ghcup/) where required. Select other JDK versions only if a real project requests them.
