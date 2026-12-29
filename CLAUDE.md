# Edem Helper

Small standalone tools for working with EDEM (DEM simulation software). No build, no dependencies, no tests.

- `Edem Helper.html` — single-file kinematics calculator (MRU, MCU, MRUV, MCUV). Each calculator is an entry in the `calcs` array (`inputs`, `outputs` as `[label, fn]`, optional `modes`, inline `svg`). Open directly in a browser.
- `Duplicar Análise do EDEM.pyw` — tkinter form: copies a `.dem` under a new name/folder, optionally swapping bulk materials from the user's EDEM library (`~/Documents/Altair/EDEM/materialsDB.h5`) and/or copying a time range of result frames. Edits HDF5 with `h5py`.
- `Criar Atalhos.pyw` — creates Start Menu shortcuts (`%APPDATA%\...\Start Menu\Programs\Edem Helper`) for every `.pyw` that has an `ICON` (target: `pythonw.exe` next to `sys.executable`) and for the calculator; icons are written as PNG-in-ICO to `%LOCALAPPDATA%\Edem Helper`, the calculator's drawn from its SVG favicon. Shortcuts via PowerShell `WScript.Shell`. A new tool gets a shortcut automatically if it has an `ICON`.
- `Limpar Resultados do EDEM.pyw` — deletes results in each `<project>_data` folder, keeping `0.h5` + optional last N frames. Deletion is permanent (no recycle bin): treat changes here with care.

- `Prévia HTML do EDEM.pyw` — exports all result frames with particles (equipment shapes and material table from the last one; geometries whose `global transform` varies are moved in JS, screw-interpolated between frames; cylinder mass flow sensors parsed from the Analyst's `<stem>.ess`, a Qt big-endian stream with UTF-16BE strings) as a self-contained WebGL2 HTML viewer with playback (particles follow a cubic path from position + velocity at both saved frames; per frame, lossless WebPs of position (hi/lo bytes) and velocity, one pixel per particle, which keeps its relative slot in the next frame (matched by EDEM `ids` at export); every `KEYFRAME_INTERVAL`th frame stores full positions, the others the zigzag residual from a prediction (previous position + average velocity) computed identically in Python and JS; tunables in the `Settings` block; frames are processed in a thread pool; particles as point spheres colored by speed; geometry = `CreatorData` `coords`/`triangle nodes` moved by the frame's `global transform`). The template contains a verbatim copy of the `viewcube` skill's `viewcube.js`: change it in the skill and paste again.

## Conventions

- All user-facing text (UI, dialogs, log messages, README) is in Portuguese (pt-BR). Numbers in the HTML are shown with a decimal comma and accept `,` or `.` as input.
- Python scripts are `.pyw` (no console window) and use only the standard library, so users can double-click them on Windows with plain Python installed. Exceptions: `Duplicar Análise do EDEM.pyw`, `Escala de Velocidade` and `Prévia HTML` need `h5py` (`Prévia HTML` also `Pillow`), and `Limpar` imports it only when keeping N > 0 frames (both show an install hint if missing). The frame renumbering/CreatorData relinking code is intentionally duplicated in both scripts.
- Scripts start with DPI awareness via `ctypes`, their own AppUserModelID (`EdemHelper.<Tool>`, so the taskbar shows the tool's icon instead of Python's) and a Tk root with a base64 `ICON` (also used for the Start Menu shortcut). `Limpar` is a dialog chain (folder picker, `askinteger`, then progress bar + `Text` log over `rglob("*.dem")`); `Duplicar Análise` is a single form window. Follow these for new tools.
- Result frames are `<n>.h5` files in `<stem>_data`; `0.h5` is the initial state and is always kept.

## EDEM file format (HDF5, verified with EDEM 2026 / edempy)

- `.dem` attr `num timesteps` = number of frames; readers expect every `0.h5 .. (num-1).h5` with no gaps.
- Each frame's `TimestepData/<time>` has attr `creatordata index` (uint32) pointing at `CreatorData/<i>`, stored only in frame `i.h5` (where the setup last changed). Copying a subset of frames requires renumbering and moving/copying the referenced `CreatorData`.
- Setup (`CreatorData/<i>`): `Materials` (`type` 1 = bulk, 0 = equipment), `Interactions` (key `A~B`, names sorted), `ParticleTypes/<id>` (attr `material name`), `SizeDistributions/<particle name>`, factories at `GeometryGroups/*/Factories/*` (`FactType/type names`, `FactSize/<particle name>`). Names are UTF-8 bytes.
- EDEM writes `Materials` sorted by name and `Interactions` keys with the two names sorted. Factories also exist in `TimestepData/<t0>/GeometryGroups/*/Factories/*` (only `FactSize/<particle name>` there).
- Library `materialsDB.h5`: `MaterialDatabase/BulkMaterial/<name>` (material + one particle + size distribution), `EquipmentMaterial/<name>`, `Interaction/<A>~<B>` (self: `<A>~~<A>`), same dtypes as the deck.
- Library entries saved by older EDEM (`svn path` `releases/2025.1.1`, e.g. Farelo D10, Soja D10) use an old layout EDEM 2026 refuses in a deck: particle has `raw inertia` attr instead of `moment of inertia` dataset, no `auto rotate particle`/`properties transform`, mask 123391 (new: 254463); size distribution lacks the `shape` subgroup; interaction keys not sorted. EDEM converts them on import; the script does the same.
- Reference for checks: EDEM's own Save As + material swap (`SEM REDUCAO - FARELO - 1000Tph - REF.dem` in TCSE-42) matches the script's `.dem` and `0.h5` exactly.
- Verify generated projects by opening them with `edempy.Deck(path)` (installed in the user site-packages).
- When a tool's behaviour changes or a tool is added, update its section in `README.md`.
- Scripts are flat top-level code; no functions or modules unless needed.
