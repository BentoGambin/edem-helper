"""Apply a velocity color-scale template to the Analyst display options (.dfg) of an EDEM project."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from tkinter import BooleanVar, Canvas, Menu, PhotoImage, StringVar, Tk, filedialog, messagebox, simpledialog, ttk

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
TEMPLATES_FILE = Path(os.environ["LOCALAPPDATA"]) / "Edem Helper" / "velocity_templates.json"  # templates saved from open projects
user_templates = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8")) if TEMPLATES_FILE.is_file() else {}
TEMPLATES.update({n: [tuple(c) for c in cs] for n, cs in user_templates.items()})
# Legend start point (fractions of the viewport, Y measured from the top: 0.1 puts the bar at the top, 0.35 at the bottom).
POSITIONS = {"Top Left": (0.05, 0.1), "Top Right": (0.843119, 0.1), "Bottom Left": (0.05, 0.35)}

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
add_text = BooleanVar(value=True)
text_preview = StringVar()
info = StringVar(value="Selecione um projeto .dem.")
scan = {"max": None}  # replaced on every project selection; the scan thread fills "max" (or "error") when done


def fmt(v):
    return f"{v:g}".replace(".", ",")


def draw_preview(*_):
    colors = TEMPLATES[template.get()]
    n = len(colors)
    top = scan.get("top") if use_max.get() else None
    cv.delete("all")
    text_preview.set(scan.get("label") or scan.get("no_text", ""))
    text_label.state(["!disabled" if add_text.get() else "disabled"])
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
        info.set(state["error"] if "error" in state else f"Velocidade máxima do modelo: {fmt(round(state['max'], 2))} m/s, 99,5% até {fmt(round(state['usual'], 2))} m/s (escala até {state['top']}).")
        apply_btn.state(["!disabled"])
        draw_preview()
    else:
        root.after(200, poll, state)


def run_scan(state, dem):
    data = dem.parent / f"{dem.stem}_data"
    try:
        dfg = dem.with_suffix(".dfg")
        if dfg.is_file() and "\nANALYST:USER TEXT:" in dfg.read_text(encoding="utf-8"):
            state["no_text"] = "O projeto já tem um texto no Analyst: nenhum outro será adicionado."
        elif not (data / "0.h5").is_file():
            state["no_text"] = "Sem 0.h5 nos resultados: não há como montar o texto."
        else:
            # Text added when the Analyst view has none: "<material> - <throughput> T/h - <project name without them>".
            with h5py.File(data / "0.h5", "r") as f:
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
            state["label"] = " - ".join(x for x in (" / ".join(mats), f"{fmt(round(rate * 3.6, 1))} T/h" if rate else "", rest) if x)
        top = usual = 0.0  # fastest particle; highest 99.5th percentile of a frame
        for p in sorted(data.glob("*.h5")):
            with h5py.File(p, "r") as f:
                for ts in f["TimestepData"].values():
                    speeds = [np.linalg.norm(t["velocity"][:], axis=1) for t in ts["ParticleTypes"].values() if len(t["velocity"])]
                    if speeds:
                        speeds = np.concatenate(speeds)
                        top, usual = max(top, float(speeds.max())), max(usual, float(np.percentile(speeds, 99.5)))
        state["max"] = top
        state["usual"] = usual
        # Strays falling through gaps in the geometry don't set the scale: 2 m/s or more above the percentile, it is used.
        state["top"] = min(int((usual + 0.5 if top - usual >= 2 else top) + 0.5), 10)  # scale max is capped at 10 m/s
    except Exception as e:
        state["error"] = f"Erro ao ler os resultados: {e}"
    state["done"] = True


def analyst_file(dem, item, title, file):
    """Run File > <item> in the EDEM Analyst window of the project and fill its file dialog (kept invisible) with <file>.
    Returns the PowerShell process (it ends when the dialog closes), or None if the project is not open in Analyst."""
    ps = ("Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes; $A=[System.Windows.Automation.AutomationElement]; "
          f"$w=Get-Process edem | ? {{ $_.MainWindowTitle -eq 'EDEM Analyst - {dem.as_posix()}' }} | select -First 1; if (-not $w) {{ exit 1 }}; "
          "$r=$A::FromHandle($w.MainWindowHandle); $m=$r.FindFirst('Descendants',(New-Object System.Windows.Automation.PropertyCondition($A::NameProperty,'File'))); "
          "$m.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand(); "
          f"$m.FindFirst('Descendants',(New-Object System.Windows.Automation.PropertyCondition($A::NameProperty,'{item}'))).GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()")
    inv = subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000)  # Invoke blocks until the dialog closes
    user32 = ctypes.windll.user32
    for _ in range(5000):
        time.sleep(0.002)
        dlg = user32.FindWindowW("#32770", title)
        if dlg:
            user32.SetWindowLongW(dlg, -20, user32.GetWindowLongW(dlg, -20) | 0x80000)  # layered + alpha 0: invisible even when EDEM shows it
            user32.SetLayeredWindowAttributes(dlg, 0, 0, 2)
            edit = []

            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def find_edit(h, _):  # the file name box is the Edit with id 1148 (Open) or 1001 (Save); the address bar's is 41477
                cls = ctypes.create_unicode_buffer(16)
                user32.GetClassNameW(h, cls, 16)
                if cls.value == "Edit" and user32.GetDlgCtrlID(h) in (1148, 1001):
                    edit.append(h)
                return not edit

            for _ in range(500):  # the dialog's controls are created after the window
                user32.EnumChildWindows(dlg, find_edit, 0)
                if edit:
                    break
                time.sleep(0.01)
            if not edit:
                user32.SendMessageW(dlg, 0x0010, 0, 0)  # WM_CLOSE: never leave an invisible modal dialog behind
                return None
            user32.SendMessageW(edit[0], 0x000C, 0, str(file))  # WM_SETTEXT
            user32.SendMessageW(user32.GetDlgItem(dlg, 1), 0x00F5, 0, 0)  # BM_CLICK on Open/Save
            return inv
        if inv.poll() is not None:  # the project is not open in Analyst
            return None


def browse(p=None):
    global scan
    from_open = p is not None
    p = p or filedialog.askopenfilename(title="Selecione o projeto EDEM", filetypes=[("Projeto EDEM", "*.dem")])
    if not p:
        return
    path.set(str(Path(p)))
    dem = Path(p)
    scan = {"max": None}
    apply_btn.state(["disabled"])
    save_btn.state(["!disabled" if from_open else "disabled"])
    info.set("Lendo a velocidade máxima dos resultados...")
    draw_preview()
    threading.Thread(target=run_scan, args=(scan, dem), daemon=True).start()
    root.after(200, poll, scan)


def pick_open():
    # Projects open in EDEM, from the window titles: "EDEM Simulator - <project>" (solving, not selectable) or "EDEM Analyst - <project>".
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-Process edem | % MainWindowTitle"],
                         capture_output=True, encoding="utf-8", creationflags=0x08000000).stdout
    menu = Menu(root, tearoff=False)
    for mode, p in dict.fromkeys(re.findall(r"^EDEM (\w+) - (.+?\.dem)", out, re.M)):
        running = mode == "Simulator"
        menu.add_command(label=f"(RODANDO) {p}" if running else p, state="disabled" if running else "normal", command=lambda p=p: browse(p))
    if not menu.index("end") is None:
        menu.tk_popup(open_btn.winfo_rootx(), open_btn.winfo_rooty() + open_btn.winfo_height())
    else:
        messagebox.showinfo("Escala de velocidade do EDEM", "Nenhum projeto aberto no EDEM.")


def save_template():
    # The legend is read from the live Analyst (File > Export Config to a temp file), so unsaved changes in Analyst count.
    dem = Path(path.get())
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "config.dfg"
        inv = analyst_file(dem, "Export Config", "Choose a filename to save to", out)
        if inv:
            inv.wait(30)
        if not out.is_file():
            messagebox.showerror("Escala de velocidade do EDEM", "O projeto não está aberto no EDEM Analyst.")
            return
        text = out.read_text(encoding="utf-8")
    for k in re.findall(r"^ANALYST:DISPLAY OPTIONS:(\d+):ATTR NAME=QT STRING:Velocity\r?$", text, re.M):
        if re.search(rf"^ANALYST:DISPLAY OPTIONS:{k}:COLOUR:CHART:ENABLED=BOOLEAN:TRUE", text, re.M):
            break
    else:
        messagebox.showinfo("Escala de velocidade do EDEM", "O projeto aberto não tem uma legenda de Velocity ativa.")
        return
    pre = f"ANALYST:DISPLAY OPTIONS:{k}:COLOUR:"
    levels = int(re.search(rf"^{pre}CHART:LEVELS=INT:(\d+)", text, re.M)[1])
    if levels not in SLOTS:
        messagebox.showerror("Escala de velocidade do EDEM", f"A legenda tem {levels} cores; só há suporte a {' ou '.join(map(str, SLOTS))}.")
        return
    colors = [tuple(map(int, re.search(rf"^{pre}RANGE:{slot}:COLOUR=3D VECTOR:\((\d+), (\d+), (\d+)\)", text, re.M).groups())) for slot in SLOTS[levels]]
    same = next((n for n, c in TEMPLATES.items() if c == colors), None)
    if same:
        messagebox.showinfo("Escala de velocidade do EDEM", f"Essa legenda já existe como modelo:\n{same}")
        return
    name = simpledialog.askstring("Escala de velocidade do EDEM", "Nome do novo modelo:", initialvalue=dem.stem, parent=root)
    if not name:
        return
    if name in TEMPLATES:
        messagebox.showerror("Escala de velocidade do EDEM", "Já existe um modelo com esse nome.")
        return
    TEMPLATES[name] = user_templates[name] = colors
    TEMPLATES_FILE.parent.mkdir(exist_ok=True)
    TEMPLATES_FILE.write_text(json.dumps(user_templates, ensure_ascii=False), encoding="utf-8")
    x, y = map(float, re.search(rf"^{pre}CHART:START POINT=3D POINT:\(([\d.]+), ([\d.]+),", text, re.M).groups())
    for pos, (px, py) in POSITIONS.items():
        if abs(px - x) < 1e-3 and abs(py - y) < 1e-3:
            position.set(pos)
    box["values"] = list(TEMPLATES)
    template.set(name)
    draw_preview()


def apply():
    dem = Path(path.get())
    dfg = dem.with_suffix(".dfg")
    if not dfg.is_file():
        messagebox.showerror("Escala de velocidade do EDEM", f"Arquivo não encontrado:\n{dfg}")
        return
    text = dfg.read_text(encoding="utf-8", newline="")
    ids = re.findall(r"^ANALYST:DISPLAY OPTIONS:(\d+):ATTR NAME=QT STRING:Velocity\r?$", text, re.M)
    new_scale = not ids
    if new_scale:  # turn Velocity on in the "All Particles" element
        ids = re.findall(r"^ANALYST:DISPLAY OPTIONS:(\d+):NAME=QT STRING:All Particles\r?$", text, re.M)
        if not ids:
            messagebox.showerror("Escala de velocidade do EDEM", "O .dfg não tem o elemento All Particles.\nAbra o projeto no EDEM Analyst e salve.")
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
        if new_scale:
            edits.update({f"ANALYST:DISPLAY OPTIONS:{k}:ATTR NAME=QT STRING:": "Velocity", f"ANALYST:DISPLAY OPTIONS:{k}:COMP NAME=QT STRING:": "Magnitude",
                          f"ANALYST:DISPLAY OPTIONS:{k}:COLOUR BY ATTR=BOOLEAN:": "TRUE", f"ANALYST:DISPLAY OPTIONS:{k}:TAKE COLOURING FROM=QT STRING:": "All Particles"})
        for key, val in edits.items():
            text, n = re.subn(rf"^({re.escape(key)})[^\r\n]*", lambda m: m.group(1) + val, text, flags=re.M)
            if n != 1:
                messagebox.showerror("Escala de velocidade do EDEM", f"Chave não encontrada no .dfg:\n{key}")
                return
    if add_text.get() and scan.get("label") and "\nANALYST:USER TEXT:" not in text:
        block = ("ANALYST:USER TEXT:00001:COLOUR=QT COLOUR:R:0 G:0 B:0\r\n"
                 "ANALYST:USER TEXT:00001:POSITION=3D POINT:(0.05, 0.94, 0)\r\n"
                 f"ANALYST:USER TEXT:00001:TEXT=QT STRING:{scan['label']}\r\n")
        at = text.find("ANALYST:VIDEO CONFIG:")
        text = text[:at] + block + text[at:] if at >= 0 else text.rstrip("\r\n") + "\r\n" + block
    shutil.copy2(dfg, dfg.with_suffix(".dfg.bak"))
    dfg.write_text(text, encoding="utf-8", newline="")
    # If the project is open in EDEM Analyst, reload the .dfg there (File > Import Config).
    inv = analyst_file(dem, "Import Config", "Choose a filename to open", dfg)
    if not inv:
        messagebox.showinfo("Escala de velocidade do EDEM", f"Escala aplicada em:\n{dfg.name}\n\nBackup: {dfg.name}.bak\nSe o projeto estiver aberto no EDEM, feche e abra de novo.")
        return
    inv.wait(30)
    # The imported legend is only drawn after "Apply All" in the particles display panel.
    ps = ("Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes; $A=[System.Windows.Automation.AutomationElement]; "
          f"$w=Get-Process edem | ? {{ $_.MainWindowTitle -eq 'EDEM Analyst - {dem.as_posix()}' }} | select -First 1; "
          "$b=$A::FromHandle($w.MainWindowHandle).FindAll('Descendants',(New-Object System.Windows.Automation.PropertyCondition($A::NameProperty,'Apply All'))) "
          "| ? { $_.Current.AutomationId -like '*m_applyDisplayParticles' } | select -First 1; if (-not $b) { exit 1 }; "
          "$b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()")
    if subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000).returncode:
        messagebox.showinfo("Escala de velocidade do EDEM", "Escala carregada no Analyst.\nClique em Apply All no painel de partículas para atualizar a vista.")


W = 400
frm = ttk.Frame(root, padding=10)
frm.pack(fill="both", expand=True)
ttk.Label(frm, text="Projeto (.dem):").grid(row=0, column=0, sticky="w")
ttk.Entry(frm, textvariable=path, width=60, state="readonly").grid(row=1, column=0, sticky="ew", padx=(0, 5))
ttk.Button(frm, text="Procurar...", command=browse).grid(row=1, column=1)
open_btn = ttk.Button(frm, text="Projeto aberto no EDEM", command=pick_open)
open_btn.grid(row=1, column=2, padx=(5, 0))
ttk.Label(frm, textvariable=info).grid(row=2, column=0, columnspan=3, sticky="w", pady=(5, 10))
ttk.Label(frm, text="Modelo de escala:").grid(row=3, column=0, sticky="w")
box = ttk.Combobox(frm, textvariable=template, values=list(TEMPLATES), state="readonly")
box.grid(row=4, column=0, columnspan=2, sticky="ew")
save_btn = ttk.Button(frm, text="Salvar legenda aberta como modelo", command=save_template, state="disabled")
save_btn.grid(row=4, column=2, padx=(5, 0))
box.bind("<<ComboboxSelected>>", draw_preview)
ttk.Label(frm, text="Posição da legenda:").grid(row=5, column=0, sticky="w", pady=(10, 0))
ttk.Combobox(frm, textvariable=position, values=list(POSITIONS), state="readonly").grid(row=6, column=0, columnspan=3, sticky="ew")
ttk.Checkbutton(frm, text="Máximo da escala = velocidade máxima do modelo (arredondada, até 10 m/s)", variable=use_max, command=draw_preview).grid(row=7, column=0, columnspan=3, sticky="w", pady=10)
ttk.Checkbutton(frm, text="Adicionar texto no canto superior esquerdo:", variable=add_text, command=draw_preview).grid(row=8, column=0, columnspan=3, sticky="w")
text_label = ttk.Label(frm, textvariable=text_preview, wraplength=W + 20)
text_label.grid(row=9, column=0, columnspan=3, sticky="w", padx=(20, 0), pady=(0, 10))
cv = Canvas(frm, width=W + 20, height=90, highlightthickness=0)
cv.grid(row=10, column=0, columnspan=3)
apply_btn = ttk.Button(frm, text="Aplicar", command=apply, state="disabled")
apply_btn.grid(row=11, column=0, columnspan=3, pady=(10, 0))
frm.columnconfigure(0, weight=1)
draw_preview()
root.mainloop()
