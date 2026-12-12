"""Duplicate an EDEM analysis, optionally replacing bulk materials from the EDEM library."""
import ctypes
import shutil
from pathlib import Path
from tkinter import BooleanVar, PhotoImage, StringVar, Tk, Text, filedialog, messagebox, ttk

try:
    import h5py
    import numpy as np
except ImportError:
    messagebox.showerror("Duplicar análise EDEM", "Este programa precisa do h5py.\nInstale com:  pip install h5py")
    raise SystemExit

SIDE_EXTS = [".dfg", ".efd", ".ess", ".ptf"]
LIBRARY = Path.home() / "Documents" / "Altair" / "EDEM" / "materialsDB.h5"
KEEP = "(manter)"
ICON = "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"

ctypes.windll.shcore.SetProcessDpiAwareness(1)
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EdemHelper.DuplicarAnalise")  # own taskbar icon
root = Tk()
root.iconphoto(True, PhotoImage(data=ICON))
root.title("Duplicar análise EDEM")

lib = h5py.File(LIBRARY, "r")["MaterialDatabase"] if LIBRARY.exists() else None
lib_bulk = sorted(lib["BulkMaterial"]) if lib else []
dem_var, name_var, dst_var = StringVar(), StringVar(), StringVar()
frames_var, t0_var, t1_var, skip_var = BooleanVar(), StringVar(), StringVar(), StringVar(value="0")
full_var = BooleanVar()
swaps = {}  # bulk material in the analysis -> StringVar with the replacement
frames = []  # (time, path) of result frames 1.h5, 2.h5, ...
full = set()  # paths of the frames EDEM saved with all data ("full timestep")


def pick_dem():
    p = filedialog.askopenfilename(title="Selecione a análise", filetypes=[("Análise EDEM", "*.dem")])
    if not p:
        return
    dem = Path(p)
    data = dem.parent / f"{dem.stem}_data"
    dem_var.set(str(dem))
    name_var.set(f"{dem.stem} - copia")
    dst_var.set(str(dem.parent))
    with h5py.File(data / "0.h5", "r") as f:
        mats = [r["name"].decode() for r in f["CreatorData/0/Materials"][()]]
        bulk = [r["name"].decode() for r in f["CreatorData/0/Materials"][()] if r["type"] == 1]

    for w in mat_frame.winfo_children():
        w.destroy()
    swaps.clear()
    for i, m in enumerate(bulk):
        ttk.Label(mat_frame, text=m).grid(row=i, column=0, sticky="w", padx=(0, 10))
        swaps[m] = StringVar(value=KEEP)
        cb = ttk.Combobox(mat_frame, textvariable=swaps[m], values=[KEEP] + [x for x in lib_bulk if x not in mats],
                          state="readonly", width=35)
        cb.grid(row=i, column=1, pady=2)
        cb.bind("<<ComboboxSelected>>", on_swap)

    frames.clear()
    full.clear()
    n = 1
    while (data / f"{n}.h5").exists():
        with h5py.File(data / f"{n}.h5", "r") as f:
            a = next(iter(f["TimestepData"].values())).attrs
            frames.append((a["time"].round(3), data / f"{n}.h5"))
            if a.get("full timestep", 0):
                full.add(data / f"{n}.h5")
        n += 1
    on_swap()  # first, so the checkbox is off before the times are cleared for an analysis without results
    times = [f"{t:.3f}".replace(".", ",") for t, _ in frames]
    t0_cb["values"] = t1_cb["values"] = times
    skip_cb["values"] = [str(i) for i in range(max(len(frames) - 1, 1))]
    skip_var.set("0")
    t0_var.set(times[0] if times else "")
    t1_var.set(times[-1] if times else "")


def on_swap(_=None):
    # Result frames hold particles of the original material, so they can't be kept when a material is replaced.
    swapping = any(v.get() != KEEP for v in swaps.values())
    if swapping or not frames:
        frames_var.set(False)
    frames_cb["state"] = "disabled" if swapping or not frames else "normal"
    if swapping:
        avail["text"] = "indisponível ao substituir materiais"
    elif frames:
        steps = sorted({round(b - a, 3) for (a, _), (b, _) in zip(frames, frames[1:])})
        step = (f", passo {steps[0]:g}" + (f" a {steps[-1]:g}" if len(steps) > 1 else "") + " s") if steps else ""
        avail["text"] = (f"disponível: {frames[0][0]:.3f} a {frames[-1][0]:.3f} s ({len(frames)} frames{step}, "
                         f"{len(full)} full saves)").replace(".", ",")
    else:
        avail["text"] = "sem resultados"


def on_range(*_):
    if not frames_var.get():
        preview["text"] = ""
        return
    t0, t1 = float(t0_var.get().replace(",", ".")), float(t1_var.get().replace(",", "."))
    rng = [f for f in frames if t0 <= f[0] <= t1]
    kept = rng[:-1][::int(skip_var.get()) + 1] + rng[-1:]  # skip N between kept frames, always keep first and last
    ts = [f"{t:.3f}" for t, p in rng if (t, p) in kept or full_var.get() and p in full]
    n = len(ts)
    if n > 12:
        ts = ts[:6] + ["…"] + ts[-6:]
    preview["text"] = (f"{n} frames: " + "; ".join(ts) + " s").replace(".", ",") if n else "Nenhum frame no intervalo."


def confirm():
    if not dem_var.get() or not name_var.get().strip() or not dst_var.get():
        messagebox.showerror("Duplicar análise EDEM", "Selecione a análise, o nome e a pasta de destino.")
        return
    dem, name, dst = Path(dem_var.get()), name_var.get().strip(), Path(dst_var.get())
    src_data, out = dem.parent / f"{dem.stem}_data", dst / f"{name}_data"
    swap = {old: v.get() for old, v in swaps.items() if v.get() != KEEP}

    sel = []
    if frames_var.get():
        t0, t1 = float(t0_var.get().replace(",", ".")), float(t1_var.get().replace(",", "."))
        rng = [f for f in frames if t0 <= f[0] <= t1]
        kept = rng[:-1][::int(skip_var.get()) + 1] + rng[-1:]  # skip N between kept frames, always keep first and last
        sel = [p for t, p in rng if (t, p) in kept or full_var.get() and p in full]
        if not sel:
            messagebox.showerror("Duplicar análise EDEM", "Nenhum frame no intervalo de tempo informado.")
            return

    if (dst / f"{name}.dem").exists() or out.exists():
        messagebox.showerror("Duplicar análise EDEM", f"Já existe uma análise \"{name}\" em:\n{dst}")
        return

    # Check every interaction the new materials need exists in the library before writing anything.
    with h5py.File(src_data / "0.h5", "r") as f:
        ints = f["CreatorData/0/Interactions"][()]
        final = [swap.get(r["name"].decode(), r["name"].decode()) for r in f["CreatorData/0/Materials"][()]]
    new_ints = [r for r in ints if not set(r["key"].decode().split("~")) & swap.keys()]
    missing = []
    for a, b in {tuple(sorted((n, m))) for n in swap.values() for m in final}:
        keys = [f"{a}~~{a}"] if a == b else [f"{a}~{b}", f"{b}~{a}"]
        k = next((k for k in keys if k in lib["Interaction"]), None)
        if k:
            new_ints.append(lib["Interaction"][k]["Interactions"][0])
        else:
            missing.append(f"{a} ~ {b}")
    if missing:
        messagebox.showerror("Duplicar análise EDEM", "Interações não encontradas na biblioteca de materiais:\n\n"
                             + "\n".join(sorted(missing)))
        return

    log.delete("1.0", "end")
    log.insert("end", f"Criando {dst / name}.dem\n")
    root.update()
    out.mkdir(parents=True)
    for ext in [".dem"] + SIDE_EXTS:
        if dem.with_suffix(ext).exists():
            shutil.copy2(dem.with_suffix(ext), dst / f"{name}{ext}")
    shutil.copy2(src_data / "0.h5", out / "0.h5")

    # Frames are renumbered 1..k; each one points at the CreatorData stored in the frame where it last changed,
    # so that CreatorData is moved/copied into the first selected frame that uses it.
    ci_map = {0: 0}
    for j, p in enumerate(sel, 1):
        log.insert("end", f"  frame {p.name} -> {j}.h5\n")
        log.see("end")
        root.update()
        shutil.copy2(p, out / f"{j}.h5")
        n = int(p.stem)
        with h5py.File(out / f"{j}.h5", "r+") as f:
            cd = f.require_group("CreatorData")
            for ts in f["TimestepData"].values():
                ci = int(ts.attrs["creatordata index"])
                if ci not in ci_map:
                    ci_map[ci] = j
                    if ci == n and n != j:
                        cd.move(str(n), str(j))
                    elif ci != n:
                        with h5py.File(src_data / f"{ci}.h5", "r") as s:
                            s.copy(s[f"CreatorData/{ci}"], cd, name=str(j))
                ts.attrs["creatordata index"] = np.uint32(ci_map[ci])
    with h5py.File(dst / f"{name}.dem", "r+") as f:
        f.attrs["num timesteps"] = np.int32(len(sel) + 1)

    if swap:
        with h5py.File(out / "0.h5", "r+") as f:
            c = f["CreatorData/0"]
            mats = c["Materials"][()]
            for i, r in enumerate(mats):
                if r["name"].decode() in swap:
                    mats[i] = lib["BulkMaterial"][swap[r["name"].decode()]]["Materials"][0]
            # EDEM keeps materials sorted by name and interaction keys as "A~B" with the names sorted.
            c["Materials"][...] = np.array(sorted(mats, key=lambda r: r["name"]), dtype=mats.dtype)
            for r in new_ints:
                r["key"] = b"~".join(sorted(r["key"].split(b"~")))
            del c["Interactions"]
            c.create_dataset("Interactions", data=np.array(sorted(new_ints, key=lambda r: r["key"]), dtype=ints.dtype))

            for old, new in swap.items():
                log.insert("end", f"  material {old} -> {new}\n")
                lb = lib["BulkMaterial"][new]
                lp = next(iter(lb["ParticleTypes"].values()))
                new_p = lp.attrs["name"].decode()
                olds = [k for k, p in c["ParticleTypes"].items() if p.attrs["material name"].decode() == old]
                for k in olds[:1]:
                    old_p = c["ParticleTypes"][k].attrs["name"].decode()
                    orig = dict(c["ParticleTypes"][k].attrs)
                    del c["ParticleTypes"][k]
                    lib.file.copy(lp, c["ParticleTypes"], name=k)
                    p = c["ParticleTypes"][k]
                    p.attrs["particle type"] = orig["particle type"]
                    # Library entries saved by older EDEM versions lack some attributes, keep the inertia
                    # as "raw inertia" and have an older mask; EDEM 2026 refuses to open them, so bring them
                    # to the current layout.
                    for a in orig.keys() - p.attrs.keys() - {"raw inertia"}:
                        p.attrs[a] = orig[a]
                    if "raw inertia" in p.attrs:
                        p.create_dataset("moment of inertia", data=np.r_[p.attrs["raw inertia"], 0.0, 0.0, 0.0])
                        del p.attrs["raw inertia"]
                        p.attrs["mask"] = orig["mask"]
                    old_sd = c["SizeDistributions"][old_p]
                    shape = dict(old_sd["shape"].attrs) if "shape" in old_sd else None
                    del c["SizeDistributions"][old_p]
                    lib.file.copy(lb["SizeDistributions"][new_p], c["SizeDistributions"], name=new_p)
                    if shape is not None and "shape" not in c["SizeDistributions"][new_p]:
                        c["SizeDistributions"][new_p].create_group("shape").attrs.update(shape)
                    # Factories are stored in the setup and again in the initial timestep (FactSize only there).
                    for gg in (c["GeometryGroups"], next(iter(f["TimestepData"].values()))["GeometryGroups"]):
                        for g in gg.values():
                            for fac in g.get("Factories", {}).values():
                                tn = fac.get("FactType/type names")
                                if tn is not None and tn[()] == old_p.encode():
                                    tn[()] = new_p.encode()
                                if old_p in fac.get("FactSize", {}):
                                    fac["FactSize"].move(old_p, new_p)
                    log.insert("end", f"  partícula {old_p} -> {new_p}\n")
                for k in olds[1:]:
                    log.insert("end", f"  aviso: partícula {c['ParticleTypes'][k].attrs['name'].decode()} "
                                      f"de {old} mantida (a biblioteca tem só uma partícula por material)\n")

    log.insert("end", "Concluído.\n")
    log.see("end")


form = ttk.Frame(root, padding=10)
form.pack(fill="both", expand=True)
form.columnconfigure(1, weight=1)
form.rowconfigure(6, weight=1)

ttk.Label(form, text="Análise (.dem)").grid(row=0, column=0, sticky="w")
ttk.Entry(form, textvariable=dem_var, width=70, state="readonly").grid(row=0, column=1, sticky="ew", pady=2)
ttk.Button(form, text="Procurar...", command=pick_dem).grid(row=0, column=2, padx=(5, 0))
ttk.Label(form, text="Nome da nova análise").grid(row=1, column=0, sticky="w", padx=(0, 10))
ttk.Entry(form, textvariable=name_var).grid(row=1, column=1, sticky="ew", pady=2)
ttk.Label(form, text="Salvar em").grid(row=2, column=0, sticky="w")
ttk.Entry(form, textvariable=dst_var).grid(row=2, column=1, sticky="ew", pady=2)
ttk.Button(form, text="Procurar...", command=lambda: dst_var.set(
    filedialog.askdirectory(title="Salvar em") or dst_var.get())).grid(row=2, column=2, padx=(5, 0))

mat_frame = ttk.LabelFrame(form, text="Substituir materiais (opcional)", padding=5)
mat_frame.grid(row=3, column=0, columnspan=3, sticky="ew", pady=5)
ttk.Label(mat_frame, text="Selecione uma análise." if lib else f"Biblioteca não encontrada: {LIBRARY}").grid()

fr = ttk.Frame(form)
fr.grid(row=4, column=0, columnspan=3, sticky="w")
frames_cb = ttk.Checkbutton(fr, text="Copiar resultados de", variable=frames_var, state="disabled")
frames_cb.pack(side="left")
t0_cb = ttk.Combobox(fr, textvariable=t0_var, width=9, state="readonly")
t0_cb.pack(side="left")
ttk.Label(fr, text="até").pack(side="left", padx=5)
t1_cb = ttk.Combobox(fr, textvariable=t1_var, width=9, state="readonly")
t1_cb.pack(side="left")
ttk.Label(fr, text="s, pulando").pack(side="left", padx=5)
skip_cb = ttk.Combobox(fr, textvariable=skip_var, values=["0"], width=5, state="readonly")
skip_cb.pack(side="left")
ttk.Label(fr, text="frames").pack(side="left", padx=5)
ttk.Checkbutton(fr, text="mantendo todos os full saves", variable=full_var).pack(side="left", padx=(0, 15))
avail = ttk.Label(fr)
avail.pack(side="left")

preview = ttk.Label(form, wraplength=600)
preview.grid(row=5, column=0, columnspan=2, sticky="w")
for v in (frames_var, t0_var, t1_var, skip_var, full_var):
    v.trace_add("write", on_range)
ttk.Button(form, text="Confirmar", command=confirm).grid(row=5, column=2, sticky="e", pady=5)
log = Text(form, height=12)
log.grid(row=6, column=0, columnspan=3, sticky="nsew")

root.mainloop()
