# Native launcher design

## Source and scope

The owner supplied the kOA UI Design Definition snapshot (2026-12-24, Facet v0.8.0 selected; registry v0.9.4), the guide d'architecture des interfaces IA v2, and the original logo_k.svg. The copied `assets/appearance.json` is the source of semantic colors. The original SVG is preserved byte-for-byte; logo_k.png is a transparent raster rendering of that SVG for native Tk. No external asset or new companion color is introduced.

The implementation uses native ttk/Tk controls and Segoe UI/Consolas. It adapts design tokens to the native widget toolkit rather than claiming pixel-identical web Facet rendering. It uses opaque mineral canvas/surface/raised roles, semantic status colors, one accent, restrained borders, and keyboard-accessible controls. Native controls do not reproduce CSS radii, shadows, or crystal materials.

## Workflow

- Workstation: choose a profile, preview its actual manifest, verify or install and verify.
- Projects: choose a trusted source root, scan without installing, review eligibility and platform, select ready jobs, restore only selected jobs or load a failed-task report. Manual tasks remain visible but cannot be selected.
- Settings: six optional controls, off by default. Scan-affecting changes invalidate review. Preference persistence is limited to theme and last folder.
- Activity: explicit phase name, operation outcome, and exit codes. Indeterminate activity means work is in progress, not a fabricated completion percentage. Verification and restore summaries describe the latest local reports and are not live health assertions.
- Log: full output remains on disk, display updates are batched, and only the latest 2,500 lines remain in the widget. Preview opens the log automatically; errors and pending operations do too. Open logs is always available.
- The launcher cannot safely roll back external package installers; closing during work is blocked. No install or project restore starts at launch.

## Code structure

- Launcher.pyw: native entry point, fixed PowerShell invocation, command construction and script-trust preflight.
- tools/launcher_ui.py: native presentation, interaction, async coordination, and receipt streaming.
- tools/launcher_model.py: selection, operation status, report summaries, and preferences.
- tools/facet_ui.py: semantic token-to-native-style adapter.
- tools/koa_projects.py: existing project discovery, planning, apply, selection, retry and audit.

All package manifests and command-line interfaces are preserved. There are no new pip/npm runtime dependencies for the launcher.
