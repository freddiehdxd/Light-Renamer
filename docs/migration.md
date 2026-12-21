# Light Renamer 0.3.0 for Windows x64

The Windows app now uses a native Rust engine, Tauri 2, React and TypeScript. The original Python implementation and its tests are unchanged. The release contains no Python environment. Rules, photos and history stay local. The installer may need to retrieve WebView2 on machines without that runtime.

## Implementation inventory

| Area | Files | Responsibilities |
| --- | --- | --- |
| Desktop integration | `src-tauri/src/main.rs`, `src-tauri/tauri.conf.json`, `src-tauri/capabilities/default.json` | Native pickers and drops, session entries, background tasks, window controls and a revision check before committing a preview |
| Name generation | `src-tauri/src/rules.rs`, `src/defaults.json` | Find and replace, new name, add text, remove text, numbering, change case and trim. Supports ordered, disabled and repeated rules, scope, tags, counters and occurrence controls |
| Files and folders | `src-tauri/src/engine.rs` | Scanning, duplicate detection, Windows validation, three conflict policies, folder moves, case-only renames, no-overwrite moves and reverse-order undo |
| Persistence | `src-tauri/src/storage.rs` | Local settings, atomic writes, version 1 presets, supported Advanced Renamer JSON and legacy formats, last batch log |
| Thumbnails | `src-tauri/src/thumbnails.rs`, `src/Thumbnail.tsx` | Limited concurrent decoding, visible-row cache, large selection preview and file type icons. AVIF uses WebView2 |
| Application shell | `src/main.tsx`, `src/common.tsx`, `src/style.css`, `src/logo.svg` | Toolbar, footer, keyboard shortcuts, local icon, themes and reusable IconButton, Popup, Option, Select and Dialog components |
| Rule editing | `src/Rules.tsx` | Rule cards, conditional forms, drag handles, keyboard-accessible actions, rule descriptions and pattern tags |
| Preview | `src/Preview.tsx`, `src/Difference.tsx` | Virtual rows, grapheme-aware highlighting, multi-selection, status details, summary, search, filtering and display sorting |
| Tooling | `build.ps1`, `run.ps1`, `index.html`, `package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `src/env.d.ts`, `src-tauri/Cargo.toml`, `src-tauri/Cargo.lock`, `src-tauri/build.rs`, `src-tauri/icons/`, `.gitignore` | Windows development, native tests, release build, NSIS installer and portable ZIP |
| Verification | `src-tauri/src/tests.rs`, `tests/parity.py`, `tests/desktop.mjs` | Native tests, differential comparisons and desktop automation with a temporary profile |
| Documentation | `README.md`, `docs/migration.md`, `docs/images/desktop-preview.png` | Updated user instructions, build details and actual WebView2 capture |

## Behavior and compatibility

- On a fresh profile, Find & replace is active and empty. Change case, Numbering and Add prefix are disabled. A saved rules file takes precedence, including an intentionally empty list. The release excludes private backup presets.
- The new design retains the folder options arrow, occurrence selector, active and total rule counts and configuration summaries. The six-dot handle opens the rule menu. A clean launch has no sample files.
- Sorting and filtering are for inspection. They never change numbering or the set of ready files. Rename applies the reviewed plan to all ready entries without confirmation. Undo asks first. Failed undo entries can be retried.
- Settings, methods and undo history share the previous location under `%LOCALAPPDATA%\LightRenamer`. Avoid running both generations against the same files at once.
- Windows device names with multiple extensions and components longer than 255 UTF-16 units are flagged before a move. A destination created after preview causes the affected move to fail safely. Refresh to calculate a new counter.
- The Rust regex and date-format libraries have different edge cases from Python. Test specialized expressions and locale-specific date patterns before using them on a large batch.

## Verification performed

- The locked Windows release build completed, including TypeScript checking, Vite, Rust and NSIS. Rust formatting and Clippy passed with warnings treated as errors.
- All 21 original tests passed. Nine native tests passed, including 10,000 duplicate proposals, folder remapping, no-overwrite behavior, case-only moves, retry after an undo conflict and preset decoding.
- The separate parity test matched 936 filenames and statuses across 78 configurations and 12 source names. The comparison includes Unicode, long names, scopes, numeric padding, regex captures, date and parent tags, duplicate targets and invalid characters.
- The built executable opened a temporary folder of copied photos. The test verified live editing, thumbnails, filtering, search, rule toggling, dragging, moving, deletion, adding all seven rule types, keyboard navigation, removal from the list, clearing, theme changes, rename and undo on disk, preference persistence and a clean launch.
- WebView2 layout checks covered 970×570, 1280×720, 1366×768, 1440×900, 1536×864, 1920×1080, 2560×1440 and 3840×2160. The test used representative emulated scale factors between 100% and 200%. Screenshots are in `build/desktop-checks/`.
- The portable ZIP contains `LightRenamer.exe` and `kyoto-photos.lrpreset`. The standalone executable matches the tested release binary.

## Remaining manual checks

The binaries are unsigned. The installer was built but was not installed or uninstalled. Check a clean Windows machine, actual Explorer drops into an open window, native picker dialogs, window snapping and mixed-DPI monitors before publishing. The automated tests do not cover every image codec, custom regex, filesystem permission or network share. No release was uploaded.
