# Edem Helper

Small standalone tools for working with EDEM (DEM simulation software). No build, no dependencies, no tests.

- `Edem Helper.html` — single-file kinematics calculator (MRU, MCU, MRUV, MCUV). Each calculator is an entry in the `calcs` array (`inputs`, `outputs` as `[label, fn]`, optional `modes`, inline `svg`). Open directly in a browser.
- `Copiar Projetos do EDEM.pyw` — copies `.dem` projects (input files + `0.h5` + optional last N frames) to another folder.
- `Limpar Resultados do EDEM.pyw` — deletes results in each `<project>_data` folder, keeping `0.h5` + optional last N frames. Deletion is permanent (no recycle bin): treat changes here with care.

## Conventions

- All user-facing text (UI, dialogs, log messages, README) is in Portuguese (pt-BR). Numbers in the HTML are shown with a decimal comma and accept `,` or `.` as input.
- Python scripts are `.pyw` (no console window) and use only the standard library, so users can double-click them on Windows with plain Python installed.
- Both scripts share the same structure: DPI awareness via `ctypes`, hidden Tk root with a base64 `ICON`, folder picker, `askinteger` for N frames, then a progress bar + `Text` log while looping over `rglob("*.dem")` and `<stem>_data`. Follow it for new tools.
- Result frames are `<n>.h5` files in `<stem>_data`; `0.h5` is the initial state and is always kept.
- When a tool's behaviour changes or a tool is added, update its section in `README.md`.
- Scripts are flat top-level code; no functions or modules unless needed.
