# Edem Helper

Small standalone tools for working with EDEM (DEM simulation software). No build, no dependencies, no tests.

- `Edem Helper.html` — single-file kinematics calculator (MRU, MCU, MRUV, MCUV). Each calculator is an entry in the `calcs` array (`inputs`, `outputs` as `[label, fn]`, optional `modes`, inline `svg`). Open directly in a browser.
- `Copiar Projetos do EDEM.pyw` — copies `.dem` projects (input files + `0.h5` + optional last N frames) to another folder.
- `Nova Analise do EDEM.pyw` — tkinter form: copies a `.dem` under a new name/folder, optionally swapping bulk materials from the user's EDEM library (`~/Documents/Altair/EDEM/materialsDB.h5`) and/or copying a time range of result frames. Edits HDF5 with `h5py`.
- `Limpar Resultados do EDEM.pyw` — deletes results in each `<project>_data` folder, keeping `0.h5` + optional last N frames. Deletion is permanent (no recycle bin): treat changes here with care.

## Conventions

- All user-facing text (UI, dialogs, log messages, README) is in Portuguese (pt-BR). Numbers in the HTML are shown with a decimal comma and accept `,` or `.` as input.
- Python scripts are `.pyw` (no console window) and use only the standard library, so users can double-click them on Windows with plain Python installed. Exception: `Nova Analise do EDEM.pyw` needs `h5py` (shows an install hint if missing).
- Both scripts share the same structure: DPI awareness via `ctypes`, hidden Tk root with a base64 `ICON`, folder picker, `askinteger` for N frames, then a progress bar + `Text` log while looping over `rglob("*.dem")` and `<stem>_data`. Follow it for new tools.
- Result frames are `<n>.h5` files in `<stem>_data`; `0.h5` is the initial state and is always kept.

## EDEM file format (HDF5, verified with EDEM 2026 / edempy)

- `.dem` attr `num timesteps` = number of frames; readers expect every `0.h5 .. (num-1).h5` with no gaps.
- Each frame's `TimestepData/<time>` has attr `creatordata index` (uint32) pointing at `CreatorData/<i>`, stored only in frame `i.h5` (where the setup last changed). Copying a subset of frames requires renumbering and moving/copying the referenced `CreatorData`.
- Setup (`CreatorData/<i>`): `Materials` (`type` 1 = bulk, 0 = equipment), `Interactions` (key `A~B`, names sorted), `ParticleTypes/<id>` (attr `material name`), `SizeDistributions/<particle name>`, factories at `GeometryGroups/*/Factories/*` (`FactType/type names`, `FactSize/<particle name>`). Names are UTF-8 bytes.
- Library `materialsDB.h5`: `MaterialDatabase/BulkMaterial/<name>` (material + one particle + size distribution), `EquipmentMaterial/<name>`, `Interaction/<A>~<B>` (self: `<A>~~<A>`), same dtypes as the deck.
- Verify generated projects by opening them with `edempy.Deck(path)` (installed in the user site-packages).
- When a tool's behaviour changes or a tool is added, update its section in `README.md`.
- Scripts are flat top-level code; no functions or modules unless needed.
