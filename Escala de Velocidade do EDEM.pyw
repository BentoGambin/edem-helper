"""Apply a velocity color-scale template to the Analyst display options (.dfg) of an EDEM project."""
import ctypes
import re
import shutil
import threading
import unicodedata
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
SLOTS = {5: ["MIN", "LOW1", "MID", "HIGH1", "MAX"], 7: ["MIN", "LOW2", "LOW1", "MID", "HIGH1", "HIGH2", "MAX"]}
TEMPLATES = {
    "Arco-Íris, 5 cores": [(0, 0, 255), (0, 255, 255), (0, 255, 0), (255, 255, 0), (255, 0, 0)],
    "Arco-Íris com preto, 7 cores": [(0, 0, 255), (0, 255, 255), (0, 255, 0), (255, 255, 0), (255, 0, 0), (128, 0, 0), (0, 0, 0)],
}
# Legend start point (lower-left corner of the bar, fractions of the viewport; EDEM's default is bottom left).
POSITIONS = {"Top Left": (0.05, 0.35), "Top Right": (0.843119, 0.35), "Bottom Left": (0.05, 0.1)}

ctypes.windll.shcore.SetProcessDpiAwareness(1)
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EdemHelper.EscalaVelocidade")  # own taskbar icon
root = Tk()
root.iconphoto(True, PhotoImage(data=ICON))
root.title("Escala de velocidade do EDEM")
root.resizable(False, False)

path = StringVar()
template = StringVar(value=next(iter(TEMPLATES)))
position = StringVar(value=next(iter(POSITIONS)))
use_max = BooleanVar(value=True)
info = StringVar(value="Selecione um projeto .dem.")
scan = {"max": None}  # replaced on every project selection; the scan thread fills "max" (or "error") when done


def fmt(v):
    return f"{v:g}".replace(".", ",")


def draw_preview(*_):
    colors = TEMPLATES[template.get()]
    n = len(colors)
    top = scan.get("top") if use_max.get() else None
    cv.delete("all")
    for x in range(W):
        t = x / (W - 1) * (n - 1)
        i = min(int(t), n - 2)
        c = [round(colors[i][k] + (colors[i + 1][k] - colors[i][k]) * (t - i)) for k in range(3)]
        cv.create_line(x + 10, 10, x + 10, 50, fill="#%02x%02x%02x" % tuple(c))
    for i in range(6):  # EDEM's legend has 5 intervals
        x = 10 + round(i / 5 * (W - 1))
        cv.create_line(x, 50, x, 56)
        if top:
            cv.create_text(x, 58, text=fmt(round(i / 5 * top, 1)), anchor="n")


def poll(state):
    if state is not scan:
        return
    if "done" in state:
        info.set(state["error"] if "error" in state else f"Velocidade máxima do modelo: {fmt(round(state['max'], 2))} m/s (escala até {state['top']}).")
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
        state["top"] = min(int(top + 0.5), 10)  # scale max is capped at 10 m/s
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
    top = scan["top"] if use_max.get() else 0
    if use_max.get() and not top:
        messagebox.showerror("Escala de velocidade do EDEM", "Os resultados não têm partículas em movimento: a velocidade máxima é 0.\nDesmarque a opção para aplicar só as cores.")
        return
    for k in ids:
        pre = f"ANALYST:DISPLAY OPTIONS:{k}:COLOUR:"
        edits = {f"{pre}CHART:LEVELS=INT:": str(len(colors))}
        for slot, (r, g, b) in zip(SLOTS[len(colors)], colors):
            edits[f"{pre}RANGE:{slot}:COLOUR=3D VECTOR:"] = f"({r}, {g}, {b})"
        x, y = POSITIONS[position.get()]
        edits.update({f"{pre}CHART:ENABLED=BOOLEAN:": "TRUE", f"{pre}CHART:NUMBER FORMAT:COUNT=UNSIGNED INT:": "2",
                      f"{pre}CHART:NUMBER FORMAT:USE DECIMAL=BOOLEAN:": "TRUE", f"{pre}CHART:ALIGNMENT=INT:": "1",
                      f"{pre}CHART:WIDTH=DOUBLE:": "0.03", f"{pre}CHART:HEIGHT=DOUBLE:": "0.5", f"{pre}CHART:INTERVALS=UNSIGNED INT:": "5",
                      f"{pre}CHART:START POINT=3D POINT:": f"({x}, {y}, 0)"})
        if use_max.get():
            edits.update({f"{pre}RANGE:MAX:AUTO=BOOLEAN:": "FALSE", f"{pre}RANGE:MAX:VALUE=DOUBLE:": str(top),
                          f"{pre}RANGE:MIN:AUTO=BOOLEAN:": "FALSE", f"{pre}RANGE:MIN:VALUE=DOUBLE:": "0"})
        for key, val in edits.items():
            text, n = re.subn(rf"^({re.escape(key)})[^\r\n]*", lambda m: m.group(1) + val, text, flags=re.M)
            if n != 1:
                messagebox.showerror("Escala de velocidade do EDEM", f"Chave não encontrada no .dfg:\n{key}")
                return
    if "\nANALYST:USER TEXT:" not in text:
        # No text element in the Analyst view: add "<material> - <throughput> T/h - <project name without them>" at the top left.
        with h5py.File(dem.parent / f"{dem.stem}_data" / "0.h5", "r") as f:
            setup = f["CreatorData/0"]
            mats = sorted({t.attrs["material name"].decode() for t in setup["ParticleTypes"].values()})
            rate = sum(fa.attrs["creation rate"] for g in setup["GeometryGroups"].values() for fa in g["Factories"].values()
                       if fa.attrs["enabled"] and fa.attrs["is mass generation"])  # kg/s
        rest = dem.stem
        for m in mats:
            ascii_name = unicodedata.normalize("NFKD", m).encode("ascii", "ignore").decode()
            cut = re.sub(re.escape(ascii_name), "", rest, flags=re.I)
            rest = cut if cut != rest else re.sub(re.escape(ascii_name.split()[0]), "", rest, flags=re.I)  # e.g. "Acucar D10" -> "ACUCAR"
        rest = re.sub(r"\d+(?:[.,]\d+)?\s*t\s*/?\s*p?h\b", "", rest, flags=re.I)
        rest = re.sub(r"(\s*-\s*){2,}", " - ", rest).strip(" -")
        label = " - ".join(x for x in (" / ".join(mats), f"{fmt(round(rate * 3.6, 1))} T/h" if rate else "", rest) if x)
        block = ("ANALYST:USER TEXT:00001:COLOUR=QT COLOUR:R:0 G:0 B:0\r\n"
                 "ANALYST:USER TEXT:00001:POSITION=3D POINT:(0.05, 0.94, 0)\r\n"
                 f"ANALYST:USER TEXT:00001:TEXT=QT STRING:{label}\r\n")
        at = text.find("ANALYST:VIDEO CONFIG:")
        text = text[:at] + block + text[at:] if at >= 0 else text.rstrip("\r\n") + "\r\n" + block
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
ttk.Label(frm, text="Posição da legenda:").grid(row=5, column=0, sticky="w", pady=(10, 0))
ttk.Combobox(frm, textvariable=position, values=list(POSITIONS), state="readonly").grid(row=6, column=0, columnspan=2, sticky="ew")
ttk.Checkbutton(frm, text="Máximo da escala = velocidade máxima do modelo (arredondada, até 10 m/s)", variable=use_max, command=draw_preview).grid(row=7, column=0, columnspan=2, sticky="w", pady=10)
cv = Canvas(frm, width=W + 20, height=90, highlightthickness=0)
cv.grid(row=8, column=0, columnspan=2)
apply_btn = ttk.Button(frm, text="Aplicar", command=apply, state="disabled")
apply_btn.grid(row=9, column=0, columnspan=2, pady=(10, 0))
frm.columnconfigure(0, weight=1)
draw_preview()
root.mainloop()
