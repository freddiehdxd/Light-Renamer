# Light Renamer — Batch file renamer for Windows

Light Renamer is a free Windows app for renaming multiple files and folders at once. See image thumbnails beside the original filenames, compare changes side by side and spot duplicate names before you rename a batch. No account or subscription is needed.

**[Download for Windows x64 (ZIP)](https://github.com/freddiehdxd/Light-Renamer/releases/latest/download/LightRenamer-Windows-x64.zip)** · [Release notes](https://github.com/freddiehdxd/Light-Renamer/releases/latest) · [Example preset](examples/kyoto-photos.lrpreset)

![Photo thumbnails in the Original name column beside a live batch rename preview, with eight photos ready and one name conflict](docs/images/batch-rename-windows.png)

## How to batch rename files on Windows

1. **Extract the entire ZIP** and open `LightRenamer.exe`. Keep the `_internal` folder beside it. The download includes the Python runtime.
2. **Drag files or folders** from File Explorer into the preview. Use the arrow beside **Add folder** to control subfolder scanning and whether folders themselves should be renamed.
3. **Set up your rules.** Open a rule to edit it, use the arrows to change its order, or turn it off with the switch. Rules run from top to bottom.
4. **Check the preview.** Red marks removed text and blue marks new text. Select a row to inspect the full path or read a conflict message.
5. **Click Rename** to apply the changes. The result appears beside **Undo**.

> [!IMPORTANT]
> Rename immediately applies **every ready row** without a confirmation dialog. Selecting rows only controls inspection and removal. Press **Delete** to take selected items out of the list while leaving them on disk. Undo covers the most recent batch only.

## Preview photos before renaming

Drop a folder of images into Light Renamer. Thumbnails appear beside each filename in **Original name**. Select a row to see a larger image with its path and proposed name. Use the up and down arrows to browse the photos.

- Images are decoded locally. Light Renamer never uploads your photos or writes thumbnail files to disk.
- JPEG, PNG, WebP, GIF, BMP, TIFF, AVIF and ICO files are supported. Animated files show their first frame.
- The app loads visible rows in the background and keeps a limited cache in memory. Press **F5** to reload images that changed on disk.
- Files over 100 MiB or 50 megapixels, unsupported formats and unreadable images keep the standard file icon. They can still be renamed.
- Turn off **View → Image thumbnails** to hide both image previews. The app remembers this setting.

## Bulk rename examples

| Task | Rule settings | Before → After |
| --- | --- | --- |
| Replace a camera prefix | **Replace** `IMG_` with `Kyoto-` on the name | `IMG_1042.JPG` → `Kyoto-1042.JPG` |
| Make extensions lowercase | **Change case** → Lower → Extension | `Kyoto-1042.JPG` → `Kyoto-1042.jpg` |
| Add a project prefix | **Add text** → Prefix → `Client-` | `Brief.pdf` → `Client-Brief.pdf` |
| Number tracks | **Renumber** → Suffix, separator `-`, padding 2 | `Intro.wav` → `Intro-01.wav` |
| Remove a draft suffix | **Replace** with regular expression `_draft[0-9]+$` and an empty replacement on the name | `report_draft12.docx` → `report.docx` |

To reproduce the first screenshot, open **Presets → Load preset** and choose `kyoto-photos.lrpreset` from the ZIP’s `examples` folder. It combines the first two rules. Change `Kyoto-` to any label you like.

### Number photos using the folder name

For photos inside a folder called `Kyoto`, use **New name** with the pattern `<parent>-<num>`. Set **Start** and **Step** to 1, **Padding** to 3 and leave **Keep extension** on. Add a **Change case** rule for lowercase extensions. The first three names become `Kyoto-001.jpg`, `Kyoto-002.jpg` and `Kyoto-003.jpg`.

![Light Renamer dark mode showing a parent folder and three-digit counter for sequential photo filenames](docs/images/number-photos-dark.png)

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

The **View** menu controls light, dark and system appearance, compact rows and change highlighting. The app stores the current rules, view preferences and last undo log in `%LOCALAPPDATA%\LightRenamer`.

| Shortcut | Action |
| --- | --- |
| Ctrl+O / Ctrl+S | Add files / save a preset |
| Ctrl+B | Hide or show the Rules sidebar |
| F5 | Refresh the preview |
| Ctrl+click / Shift+click | Toggle individual rows / select a range |
| Ctrl+A / Delete | Select all preview rows / remove selected rows from the preview |

## Run from source

The Windows app uses Python, CustomTkinter and tkinterdnd2. The release was built with 64-bit Python 3.11. From the project directory, run the following in PowerShell.

```powershell
.\run.ps1
```

The script creates a local virtual environment and installs the dependencies. To run the tests and build the Windows executable, close any local copy running from the output folder and run these commands.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\build.ps1
```

PyInstaller writes the app to `dist\LightRenamer\`. Keep that folder together when distributing the build. A local `backup.lrpreset` in the project root is bundled by the build script as a first-run default. Leave it out of public builds.
