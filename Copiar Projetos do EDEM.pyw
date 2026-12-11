"""Copy EDEM projects (input files + initial 0.h5) without the simulation results."""
import ctypes
import shutil
from pathlib import Path
from tkinter import PhotoImage, Tk, Text, filedialog, messagebox, simpledialog, ttk

SIDE_EXTS = [".dfg", ".efd", ".ess", ".ptf"]
ICON = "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"

ctypes.windll.shcore.SetProcessDpiAwareness(1)
root = Tk()
root.iconphoto(True, PhotoImage(data=ICON))
root.withdraw()
src = filedialog.askdirectory(title="Selecione a pasta de origem")
if not src:
    raise SystemExit("Nenhuma pasta de origem selecionada.")
dst = filedialog.askdirectory(title="Selecione a pasta de destino")
if not dst:
    raise SystemExit("Nenhuma pasta de destino selecionada.")
src, dst = Path(src), Path(dst)
n = simpledialog.askinteger(
    "Frames", "Copiar quantos frames finais dos resultados?\n(0 = apenas o 0.h5)",
    initialvalue=0, minvalue=0,
)
if n is None:
    raise SystemExit("Cancelado.")
if n:
    try:
        import h5py
        import numpy as np
    except ImportError:
        messagebox.showerror("Copiar projetos EDEM", "Copiar frames precisa do h5py.\nInstale com:  pip install h5py")
        raise SystemExit

dems = list(src.rglob("*.dem"))

root.title("Copiando projetos EDEM")
status = ttk.Label(root, text=f"0 / {len(dems)} projetos")
status.pack(fill="x", padx=10, pady=(10, 0))
bar = ttk.Progressbar(root, maximum=max(len(dems), 1), length=500)
bar.pack(fill="x", padx=10, pady=5)
log = Text(root, height=20, width=80)
log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
root.deiconify()
root.update()

if not dems:
    log.insert("end", "Nenhum projeto .dem encontrado.\n")

for i, dem in enumerate(dems, 1):
    out_dir = dst / dem.parent.relative_to(src)
    out_dir.mkdir(parents=True, exist_ok=True)
    log.insert("end", f"Projeto: {dem.relative_to(src)}\n")
    log.see("end")
    root.update()

    for f in [dem] + [dem.with_suffix(ext) for ext in SIDE_EXTS]:
        if f.exists():
            shutil.copy2(f, out_dir / f.name)
        else:
            log.insert("end", f"  não encontrado: {f.name}\n")

    data = dem.parent / f"{dem.stem}_data"
    frames = sorted((p for p in data.glob("*.h5") if p.stem.isdigit() and int(p.stem) > 0), key=lambda p: int(p.stem))
    if not (data / "0.h5").exists():
        log.insert("end", f"  não encontrado: {data.name}/0.h5\n")
        frames = []
    else:
        (out_dir / data.name).mkdir(exist_ok=True)
        shutil.copy2(data / "0.h5", out_dir / data.name / "0.h5")

    # Kept frames are renumbered 1..n (EDEM needs frames without gaps). Each frame points at the CreatorData
    # stored in the frame where the setup last changed, so it is moved/copied into the first kept frame using it.
    ci_map = {0: 0}
    for j, p in enumerate(frames[-n:] if n else [], 1):
        m = int(p.stem)
        new = out_dir / data.name / f"{j}.h5"
        shutil.copy2(p, new)
        with h5py.File(new, "r+") as f:
            cd = f.require_group("CreatorData")
            for ts in f["TimestepData"].values():
                ci = int(ts.attrs["creatordata index"])
                if ci not in ci_map:
                    ci_map[ci] = j
                    if ci == m and m != j:
                        cd.move(str(m), str(j))
                    elif ci != m:
                        with h5py.File(data / f"{ci}.h5", "r") as s:
                            s.copy(s[f"CreatorData/{ci}"], cd, name=str(j))
                ts.attrs["creatordata index"] = np.uint32(ci_map[ci])
    if n and frames:
        with h5py.File(out_dir / dem.name, "r+") as f:
            f.attrs["num timesteps"] = np.int32(len(frames[-n:]) + 1)

    bar["value"] = i
    status["text"] = f"{i} / {len(dems)} projetos"
    log.see("end")
    root.update()

status["text"] = f"Concluído: {len(dems)} projetos copiados."
root.mainloop()
