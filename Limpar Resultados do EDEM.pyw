"""Delete EDEM simulation results, keeping only the initial 0.h5 of each project."""
import ctypes
import shutil
from pathlib import Path
from tkinter import PhotoImage, Tk, Text, filedialog, messagebox, simpledialog, ttk

ICON = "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"

ctypes.windll.shcore.SetProcessDpiAwareness(1)
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EdemHelper.LimparResultados")  # own taskbar icon
root = Tk()
root.iconphoto(True, PhotoImage(data=ICON))
root.withdraw()
src = filedialog.askdirectory(title="Selecione a pasta para limpar")
if not src:
    raise SystemExit("Nenhuma pasta selecionada.")
src = Path(src)
n = simpledialog.askinteger(
    "Frames", "Manter quantos frames finais dos resultados?\n(0 = apenas o 0.h5)",
    initialvalue=0, minvalue=0,
)
if n is None:
    raise SystemExit("Cancelado.")
if n:
    try:
        import h5py
        import numpy as np
    except ImportError:
        messagebox.showerror("Limpar resultados do EDEM", "Manter frames precisa do h5py.\nInstale com:  pip install h5py")
        raise SystemExit

dems = list(src.rglob("*.dem"))
kept = f"o 0.h5 e os últimos {n} frames" if n else "o 0.h5"
if not messagebox.askyesno(
    "Limpar resultados do EDEM",
    f"{len(dems)} projetos encontrados em:\n{src}\n\n"
    f"Todos os resultados serão apagados, mantendo apenas {kept}.\nContinuar?",
):
    raise SystemExit("Cancelado.")

root.title("Limpando resultados EDEM")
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
    data = dem.parent / f"{dem.stem}_data"
    log.insert("end", f"Projeto: {dem.relative_to(src)}\n")
    log.see("end")
    root.update()

    if not data.is_dir():
        log.insert("end", f"  não encontrado: {data.name}\n")
    else:
        if not (data / "0.h5").exists():
            log.insert("end", f"  aviso: {data.name}/0.h5 não existe\n")
        frames = sorted((p for p in data.glob("*.h5") if p.stem.isdigit() and int(p.stem) > 0), key=lambda p: int(p.stem))
        last = frames[-n:] if n else []

        # Kept frames will be renumbered 1..n (EDEM needs frames without gaps). Each frame points at the
        # CreatorData stored in the frame where the setup last changed, which may be deleted below, so it is
        # moved/copied into the first kept frame using it before anything is removed.
        ci_map = {0: 0}
        for j, p in enumerate(last, 1):
            m = int(p.stem)
            with h5py.File(p, "r+") as f:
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

        keep = {"0.h5"} | {p.name for p in last}
        removed = 0
        for item in data.iterdir():
            if item.name in keep:
                continue
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
            removed += 1
        log.insert("end", f"  {removed} itens removidos\n")

        for j, p in enumerate(last, 1):
            p.rename(data / f"{j}.h5")
        if last:
            with h5py.File(dem, "r+") as f:
                f.attrs["num timesteps"] = np.int32(len(last) + 1)
            log.insert("end", f"  frames mantidos renumerados: {', '.join(p.stem for p in last)} -> 1 a {len(last)}\n")

    bar["value"] = i
    status["text"] = f"{i} / {len(dems)} projetos"
    log.see("end")
    root.update()

status["text"] = f"Concluído: {len(dems)} projetos limpos."
root.mainloop()
