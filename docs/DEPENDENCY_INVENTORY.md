# Dependency evidence inventory

Source: kOA documentation corpus export dated 2026-12-24 (95 project indexes; documentation only, not complete source checkouts). The table contains documentary mentions, not an authoritative package lock. Historical and optional references may occur. No private paths or source content are included.

| Technology | Projects mentioning it | Example project identifiers (up to 5) |
|---|---:|---|
| Python 3.10 | 16 | akor, arketype, ekole, ekole-pastorale, ekole-quebec |
| Python 3.11 | 14 | editorial-figure-engine, encyk-publication-orchestrator, gf_wordbench, grammatical-framework-audit, katalyse |
| Python 3.12 | 8 | kompiler, konfid, konnaxion, kontainer, levelupdiag-koa-linux |
| Python 3.14 | 4 | koa-digital-ecosystem, kor, kordiag, skope |
| Node.js | 17 | akor, ekole-kalendar, keyflow, keyflow-diag, klinik-pathos-diag |
| pnpm | 5 | khorus, koa-linux-koali, koali-control-panel, koali-spaces, konnaxion |
| Rust | 1 | koali-control-panel |
| Cargo | 1 | koali-control-panel |
| Java 17 | 1 | sentient |
| JDK | 1 | kor |
| Docker | 13 | katalyse, klinik, klinik-pathos-diag, koa-digital-ecosystem, koa-doc-server |
| Podman | 1 | koa-linux-koali |
| WSL2 | 1 | koali-control-panel |
| GitHub CLI | 1 | kristal-github-bootstrap |
| PowerShell 7 | 8 | gf_observatory, khorus, klinik, koadiag, konnaxion-worlds |
| PySide6 | 1 | gf_wordbench |
| FastAPI | 3 | klinik, kompiler, levelupdiag_semantik-architect |
| jsonschema | 8 | dik, ekole-pastorale, kin-city, koadiag, konstellation |
| pytest | 21 | bokristal, daat, dik, gf_wordbench, katalyse |
| Ruff | 4 | gf_wordbench, kompiler, konnaxion, kontainer |
| mypy | 1 | gf_wordbench |
| numpy | 1 | khorus |
| Playwright | 9 | karacter, keyflow, khorus, koa-digital-ecosystem, koa-wormhole |
| Electron | 1 | koa-linux-koali |
| FFmpeg | 1 | khorus |
| Graphviz | 1 | gf_wordbench |
| Haskell | 1 | gf_wordbench |
| Cabal | 1 | gf_wordbench |
| Grammatical Framework | 4 | ars-magna-defluens, gf_rgl_ai_compendium, gf_wordbench, grammatical-framework-albanian |
| SQLite | 21 | bokristal, dik, encyk-publication-orchestrator, gf_observatory, inkuisite |
| PostgreSQL | 9 | katalyse, keyflow, klinik, klinik-pathos-diag, koa-linux-koali |
| Redis | 3 | konnaxion, konnaxion-worlds, sentient |
| Informath | 2 | levelupdiag_semantik-architect, semantik-architect |
| ReportLab | 1 | spek |
| pypdf | 2 | daat, spek |
| beautifulsoup4 | 1 | spek |
| markdown-it-py | 1 | koa-ui_design-definition |
| mdurl | 1 | koa-ui_design-definition |
| Vite | 2 | khorus, sentient |
| TypeScript | 9 | interaction-kernel, katalyse, khorus, koa-digital-ecosystem, koa-linux-koali |
| React | 7 | katalyse, koa-linux-koali, koa-ui_design-definition, koali-spaces, konductor |
| Qt | 1 | gf_wordbench |
| ONNX | 1 | khorus |

## Version and ownership decisions

- CPython 3.11, 3.12 and 3.14 are available through uv; Python 3.10 legacy installation is opt-in. A native CPython 3.12 is included for existing Windows launcher compatibility. Exact versions are selected by project manifests.
- Koali Spaces and Konnaxion document pnpm 10.20.0; Konnaxion documentation also references Node 20 (historical). Khorus documents Node 22+. A supported LTS is the workstation baseline; check each project engine constraint before using it.
- GF 3.12 is documented for Wordbench and publication orchestration. RGL is a separate release and project-specific RGL sources or revisions may override the optional binary baseline.
- Informath 0.4 is documented as a Linux x86-64 binary with separately supplied official grammars. No runtime admission or qualification is performed.
- Python libraries (PySide6, FastAPI, pytest, jsonschema, ReportLab, etc.) and JS libraries (React, Electron, TypeScript, etc.) are restored from each source repository. The pack does not create a false global lock from document mentions.
- PostgreSQL, Redis, Docker services and Playwright browser binaries are installed/pulled from the project-specific version or documented runbook; no servers are started or arbitrary containers run automatically.
