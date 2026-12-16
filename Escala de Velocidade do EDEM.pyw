"""Apply a velocity color-scale template to the Analyst display options (.dfg) of an EDEM project."""
import ctypes
import re
import shutil
import threading
from pathlib import Path
from tkinter import BooleanVar, Canvas, PhotoImage, StringVar, Tk, filedialog, messagebox, ttk

try:
    import h5py
    import numpy as np
except ImportError:
    messagebox.showerror("Escala de velocidade do EDEM", "Esta ferramenta precisa do h5py.\nInstale com:  pip install h5py")
    raise SystemExit

ICON = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAAx0lEQVR42u3QLQ+CYBhG4TebyWYymWwmk8lmMplsJpPJZjKZbCZbHg/zjf4Cd252Nja+xpWSc84592MRqaCSamqoo55GmmihlXY6KN70oo2eNNODBrpTSzeq6EoXju9Zla+0+c4hPznnN235zecX4qCdVlpoopF66qihmkoqzh9JIYAAAggggAACCCCAAAIIIIAAAggggAACCCCAAAIIIIAAAggggAACCCCAAAIIIIAAAggggAACCCCAAAIIIIAAAjjnnPv7fQAIgjS3x6O7XAAAAABJRU5ErkJggg=="

# Color slots used by EDEM's Velocity scale, by number of levels (LEVELS in the .dfg).
SLOTS = {5: ["MIN", "LOW1", "MID", "HIGH1", "MAX"], 3: ["MIN", "MID", "MAX"]}
TEMPLATES = {
    "Azul, ciano, verde, amarelo, vermelho": [(0, 0, 255), (0, 255, 255), (0, 255, 0), (255, 255, 0), (255, 0, 0)],
    "Vermelho, amarelo, verde, ciano, azul (invertida)": [(255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255)],
    "Azul, verde, vermelho (3 níveis)": [(0, 0, 255), (0, 255, 0), (255, 0, 0)],
    "Azul, amarelo, vermelho (3 níveis)": [(0, 0, 255), (255, 255, 0), (255, 0, 0)],
    "Roxo, azul, verde-água, verde, amarelo (viridis)": [(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (253, 231, 37)],
}

ctypes.windll.shcore.SetProcessDpiAwareness(1)
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EdemHelper.EscalaVelocidade")  # own taskbar icon
root = Tk()
root.iconphoto(True, PhotoImage(data=ICON))
root.title("Escala de velocidade do EDEM")
root.resizable(False, False)

path = StringVar()
template = StringVar(value=next(iter(TEMPLATES)))
use_max = BooleanVar(value=True)
info = StringVar(value="Selecione um projeto .dem.")
scan = {"max": None}  # replaced on every project selection; the scan thread fills "max" (or "error") when done


def fmt(v):
    return f"{v:g}".replace(".", ",")


def draw_preview(*_):
    colors = TEMPLATES[template.get()]
    n = len(colors)
    top = scan["max"] if use_max.get() and scan.get("max") else None
    cv.delete("all")
    for x in range(W):
        t = x / (W - 1) * (n - 1)
        i = min(int(t), n - 2)
        c = [round(colors[i][k] + (colors[i + 1][k] - colors[i][k]) * (t - i)) for k in range(3)]
        cv.create_line(x + 10, 10, x + 10, 50, fill="#%02x%02x%02x" % tuple(c))
    for i in range(n):
        x = 10 + round(i / (n - 1) * (W - 1))
        cv.create_line(x, 50, x, 56)
        if top:
            cv.create_text(x, 68, text=fmt(round(i / (n - 1) * top, 2)), anchor="n")


def poll(state):
    if state is not scan:
        return
    if "done" in state:
        info.set(state["error"] if "error" in state else f"Velocidade máxima do modelo: {fmt(round(state['max'], 2))} m/s (escala até {int(state['max'] + 0.5)}).")
        apply_btn.state(["!disabled"])
        draw_preview()
    else:
        root.after(200, poll, state)


def run_scan(state, data):
    try:
        top = 0.0
        for p in sorted(data.glob("*.h5")):
            with h5py.File(p, "r") as f:
                for ts in f["TimestepData"].values():
                    for t in ts["ParticleTypes"].values():
                        v = t["velocity"][:]
                        if len(v):
                            top = max(top, float(np.linalg.norm(v, axis=1).max()))
        state["max"] = top
    except Exception as e:
        state["error"] = f"Erro ao ler os resultados: {e}"
    state["done"] = True


def browse():
    global scan
    p = filedialog.askopenfilename(title="Selecione o projeto EDEM", filetypes=[("Projeto EDEM", "*.dem")])
    if not p:
        return
    path.set(str(Path(p)))
    dem = Path(p)
    scan = {"max": None}
    apply_btn.state(["disabled"])
    info.set("Lendo a velocidade máxima dos resultados...")
    draw_preview()
    threading.Thread(target=run_scan, args=(scan, dem.parent / f"{dem.stem}_data"), daemon=True).start()
    root.after(200, poll, scan)


def apply():
    dem = Path(path.get())
    dfg = dem.with_suffix(".dfg")
    if not dfg.is_file():
        messagebox.showerror("Escala de velocidade do EDEM", f"Arquivo não encontrado:\n{dfg}")
        return
    text = dfg.read_text(encoding="utf-8", newline="")
    ids = re.findall(r"^ANALYST:DISPLAY OPTIONS:(\d+):ATTR NAME=QT STRING:Velocity\r?$", text, re.M)
    if not ids:
        messagebox.showerror("Escala de velocidade do EDEM", "O projeto não tem uma escala de Velocity no .dfg.\nAbra-o no EDEM Analyst, mostre a velocidade das partículas e salve.")
        return
    colors = TEMPLATES[template.get()]
    top = int(scan["max"] + 0.5) if use_max.get() else 0
    if use_max.get() and not top:
        messagebox.showerror("Escala de velocidade do EDEM", "Os resultados não têm partículas em movimento: a velocidade máxima é 0.\nDesmarque a opção para aplicar só as cores.")
        return
    for k in ids:
        pre = f"ANALYST:DISPLAY OPTIONS:{k}:COLOUR:"
        edits = {f"{pre}CHART:LEVELS=INT:": str(len(colors))}
        for slot, (r, g, b) in zip(SLOTS[len(colors)], colors):
            edits[f"{pre}RANGE:{slot}:COLOUR=3D VECTOR:"] = f"({r}, {g}, {b})"
        if use_max.get():
            edits.update({f"{pre}RANGE:MAX:AUTO=BOOLEAN:": "FALSE", f"{pre}RANGE:MAX:VALUE=DOUBLE:": str(top),
                          f"{pre}RANGE:MIN:AUTO=BOOLEAN:": "FALSE", f"{pre}RANGE:MIN:VALUE=DOUBLE:": "0"})
        for key, val in edits.items():
            text, n = re.subn(rf"^({re.escape(key)})[^\r\n]*", lambda m: m.group(1) + val, text, flags=re.M)
            if n != 1:
                messagebox.showerror("Escala de velocidade do EDEM", f"Chave não encontrada no .dfg:\n{key}")
                return
    shutil.copy2(dfg, dfg.with_suffix(".dfg.bak"))
    dfg.write_text(text, encoding="utf-8", newline="")
    messagebox.showinfo("Escala de velocidade do EDEM", f"Escala aplicada em:\n{dfg.name}\n\nBackup: {dfg.name}.bak\nSe o projeto estiver aberto no EDEM, feche e abra de novo.")


W = 400
frm = ttk.Frame(root, padding=10)
frm.pack(fill="both", expand=True)
ttk.Label(frm, text="Projeto (.dem):").grid(row=0, column=0, sticky="w")
ttk.Entry(frm, textvariable=path, width=60, state="readonly").grid(row=1, column=0, sticky="ew", padx=(0, 5))
ttk.Button(frm, text="Procurar...", command=browse).grid(row=1, column=1)
ttk.Label(frm, textvariable=info).grid(row=2, column=0, columnspan=2, sticky="w", pady=(5, 10))
ttk.Label(frm, text="Modelo de escala:").grid(row=3, column=0, sticky="w")
box = ttk.Combobox(frm, textvariable=template, values=list(TEMPLATES), state="readonly")
box.grid(row=4, column=0, columnspan=2, sticky="ew")
box.bind("<<ComboboxSelected>>", draw_preview)
ttk.Checkbutton(frm, text="Máximo da escala = velocidade máxima do modelo (arredondada)", variable=use_max, command=draw_preview).grid(row=5, column=0, columnspan=2, sticky="w", pady=10)
cv = Canvas(frm, width=W + 20, height=90, highlightthickness=0)
cv.grid(row=6, column=0, columnspan=2)
apply_btn = ttk.Button(frm, text="Aplicar", command=apply, state="disabled")
apply_btn.grid(row=7, column=0, columnspan=2, pady=(10, 0))
frm.columnconfigure(0, weight=1)
draw_preview()
root.mainloop()
