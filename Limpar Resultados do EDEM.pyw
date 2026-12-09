"""Delete EDEM simulation results, keeping only the initial 0.h5 of each project."""
import ctypes
import shutil
from pathlib import Path
from tkinter import Tk, Text, filedialog, messagebox, simpledialog, ttk

ctypes.windll.shcore.SetProcessDpiAwareness(1)
root = Tk()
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
        keep = {"0.h5"} | {p.name for p in (frames[-n:] if n else [])}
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

    bar["value"] = i
    status["text"] = f"{i} / {len(dems)} projetos"
    log.see("end")
    root.update()

status["text"] = f"Concluído: {len(dems)} projetos limpos."
root.mainloop()
