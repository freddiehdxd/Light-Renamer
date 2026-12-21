# Light Renamer — Batch file renamer for Windows

Light Renamer is a free Windows app for renaming multiple files and folders at once. See image thumbnails beside the original filenames, compare changes side by side and spot duplicate names before you rename a batch. No account or subscription is needed.

**[Download the Windows x64 installer](https://github.com/freddiehdxd/Light-Renamer/releases/latest/download/LightRenamer-Setup-x64.exe)** · **[Portable ZIP](https://github.com/freddiehdxd/Light-Renamer/releases/latest/download/LightRenamer-Windows-x64.zip)** · [Release notes and checksums](https://github.com/freddiehdxd/Light-Renamer/releases/latest)

![Light Renamer in light mode replacing IMG_ with Iceland_ on seven photos and leaving Vik.jpg unchanged](docs/images/batch-rename-windows.png)

## How to batch rename files on Windows

1. **Run the installer** or extract the portable ZIP and open `LightRenamer.exe`. The portable app needs WebView2 on the computer.
2. **Drag files or folders** from File Explorer into the preview. Use the arrow beside **Add folder** to control subfolder scanning and whether folders themselves should be renamed.
3. **Set up your rules.** Open a rule to edit it or turn it off with its switch. Drag the six-dot handle to change the order or click it to move, duplicate or delete a rule. Rules run from top to bottom.
4. **Check the preview.** Blue marks changed text in the proposed name. Select a row to inspect full paths or a conflict. Search, filter and sort affect only the display. Click a heading three times to return to import order. Numbering always follows import order.
5. **Click Rename** to apply the changes. The result appears beside **Undo**.

> [!IMPORTANT]
> Rename immediately applies **every ready row**, including hidden results, without a confirmation dialog. Selecting rows only controls inspection and removal. Press **Delete** to take selected items out of the list while leaving them on disk. Undo covers the most recent batch only.

## Preview photos before renaming

Drop a folder of images into Light Renamer. Thumbnails appear beside each filename in **Original name**. Select a row to see a larger image with its path and proposed name. Use the up and down arrows to browse the photos.

- Images are decoded locally. Light Renamer never uploads your photos or writes thumbnail files to disk.
- JPEG, PNG, WebP, GIF, BMP, TIFF, AVIF and ICO files are supported. Animated files show their first frame.
- The app loads visible rows in the background and keeps a limited cache in memory. Press **F5** to reload images that changed on disk.
- Files over 100 MiB or 50 megapixels, unsupported formats and unreadable images keep the standard file icon. They can still be renamed.
- Turn off **Settings → Image thumbnails** to hide both image previews. The app remembers this setting.

## Bulk rename examples

| Task | Rule settings | Before → After |
| --- | --- | --- |
| Replace a camera prefix | **Find & replace** `IMG_` with `Kyoto-` on the name | `IMG_1042.JPG` → `Kyoto-1042.JPG` |
| Make extensions lowercase | **Change case** → Lower → Extension | `Kyoto-1042.JPG` → `Kyoto-1042.jpg` |
| Add a project prefix | **Add text** → Prefix → `Client-` | `Brief.pdf` → `Client-Brief.pdf` |
| Number tracks | **Numbering** → Suffix, separator `-`, padding 2 | `Intro.wav` → `Intro-01.wav` |
| Remove a draft suffix | **Find & replace** with regular expression `_draft[0-9]+$` and an empty replacement on the name | `report_draft12.docx` → `report.docx` |

Open **Presets → Load preset** and choose [kyoto-photos.lrpreset](examples/kyoto-photos.lrpreset) from the ZIP. It combines the first two rules. Change `Kyoto-` to any label you like.

### Number photos using the folder name

For photos inside a folder called `Kyoto`, use **New name** with the pattern `<parent>-<num>`. Set **Start** and **Step** to 1, **Padding** to 3 and leave **Keep extension** on. Add a **Change case** rule for lowercase extensions. The first three names become `Kyoto-001.jpg`, `Kyoto-002.jpg` and `Kyoto-003.jpg`.

![Light Renamer in dark mode numbering eight photos using their Kyoto folder name and a three-digit counter](docs/images/number-photos-dark.png)

[Screenshot photo credits](docs/images/README.md)

### Reuse filename patterns

**New name** and **Add text** understand these tags. They read the filename as it stands after earlier rules.

| Tag | Value |
| --- | --- |
| `<name>` | Name without the extension |
| `<filename>` | Name including the extension |
| `<ext>` | Extension without the dot |
| `<num>` | Counter controlled by Start, Step and Padding |
| `<parent>` | Parent folder name |
| `<date:%Y-%m-%d>` | File modification date, formatted as year-month-day |

Use **Remove text** to delete a fixed number of characters from either end. **Trim** removes unwanted characters at the edges or collapses repeated spaces.

## What happens when two files have the same name?

Under **If name exists**, choose **Flag conflict** to highlight the affected rows, **Append counter** to try a name such as `photo (2).jpg`, or **Skip** to mark conflicts as skipped. Invalid Windows filenames and unresolved conflicts stay out of the rename operation.

## Presets and preferences

Save reusable rule lists as `.lrpreset` files. Light Renamer can also import supported rules from Advanced Renamer `.aren` backups in JSON and older 3.x text formats. Common increment tags such as `<IncNr>` become `<num>`. Check the preview after importing because unsupported metadata tags remain literal and some rules may be omitted.

The **Settings** menu controls light, dark and system appearance, compact rows and change highlighting. The app stores the current rules, view preferences and last undo log in `%LOCALAPPDATA%\LightRenamer`.

| Shortcut | Action |
| --- | --- |
| Ctrl+O / Ctrl+S | Add files / save a preset |
| Ctrl+B | Hide or show the Rules sidebar |
| F5 | Refresh the preview |
| Ctrl+click / Shift+click | Toggle individual rows / select a range |
| Ctrl+A / Delete | Select all preview rows / remove selected rows from the preview |

## Run from source

The desktop build uses the Rust MSVC toolchain, Visual Studio C++ Build Tools with a Windows SDK, Node.js with npm and WebView2. Run these commands from the repository root in PowerShell.

```powershell
.\run.ps1
```

The development script installs missing dependencies and launches Tauri. To run native tests and build the x64 installer and portable ZIP, close any running build and use the release script. The optional desktop check runs the built app with temporary copies of Windows sample images and an isolated profile.

```powershell
.\build.ps1
node tests/desktop.mjs
```

Find the output in `dist\v0.3.0\`. The build excludes private backup presets. The previous Python version remains in `light_renamer/` for comparison. Python is only needed for the legacy tests and the optional cross-engine check.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tests/parity.py
```

See [Migration and verification](docs/migration.md) for the implementation inventory and test coverage.
