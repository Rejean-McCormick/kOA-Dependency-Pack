# WSL / Debian / Ubuntu

Windows and Linux environments are separate. Do not reuse a Windows .venv inside WSL.

1. On a supported Windows version, open an administrator PowerShell and explicitly install WSL if it is not present:

   ```powershell
   wsl --list --online
   wsl --install -d Debian
   ```

   Restart if requested and complete Debian's first-run user setup. If you already have WSL, use the installed distribution or deliberately add Debian. Docker Desktop may need WSL integration enabled in its settings.

2. From a Linux shell in the repository, preview then install the APT baseline:

   ```bash
   bash tools/install-linux-baseline.sh
   bash tools/install-linux-baseline.sh --apply
   ```

3. Install Linux-native uv using the [official instructions](https://docs.astral.sh/uv/getting-started/installation/). For review before execution:

   ```bash
   curl -fLsS https://astral.sh/uv/install.sh -o /tmp/koa-uv-install.sh
   less /tmp/koa-uv-install.sh
   sh /tmp/koa-uv-install.sh
   rm /tmp/koa-uv-install.sh
   ```

   Open a new shell. Then:

   ```bash
   uv python install 3.11 3.12 3.14
   uv run --no-project --python 3.12 python tools/koa_projects.py ~/mycode
   ```

4. For Node, use the [official Node installation guidance](https://nodejs.org/en/download) or a version manager and select the exact compatible version from each repository. Do not assume the distro's Node is new enough. After installing Node/npm, use the documented pnpm baseline where appropriate:

   ```bash
   npm install --global pnpm@10.20.0
   ```

5. See [SPECIALIZED.md](SPECIALIZED.md) for GF, RGL and verified Informath archives. Build-specific Rust and Haskell runtimes are selected from repository pins; install through the official tooling.

The helper does not install WSL itself, start Docker, automatically add PPAs, change security policies, or run project code.
