"""Create Windows Start Menu shortcuts (with their own icons) for the Edem Helper tools."""
import base64
import os
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from tkinter import messagebox

here = Path(__file__).resolve().parent
menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Edem Helper"
icons = Path(os.environ["LOCALAPPDATA"]) / "Edem Helper"
pythonw = Path(sys.executable).with_name("pythonw.exe")
menu.mkdir(parents=True, exist_ok=True)
icons.mkdir(parents=True, exist_ok=True)
for old in [*menu.glob("*.lnk"), *icons.glob("*.ico")]:  # drop shortcuts of renamed/removed tools
    old.unlink()

# Each tool: (shortcut name, target, arguments, PNG icon). Scripts carry their icon as a base64 PNG in ICON.
tools = []
for script in sorted(here.glob("*.pyw")):
    m = re.search(r'^ICON = "([A-Za-z0-9+/=]+)"', script.read_text(encoding="utf-8"), re.M)
    if m:
        tools.append((script.stem, pythonw, f'"{script}"', base64.b64decode(m.group(1))))

# The calculator's icon is its SVG favicon (grey ring + blue dot on a 32x32 view box), drawn here as a
# 64x64 PNG with 4x4 supersampling.
size, ss, rows = 64, 4, b""
for y in range(size):
    rows += b"\0"
    for x in range(size):
        ring = dot = 0
        for sy in range(ss):
            for sx in range(ss):
                px, py = (x + (sx + 0.5) / ss) / 2, (y + (sy + 0.5) / ss) / 2
                if (px - 24) ** 2 + (py - 8) ** 2 <= 36:
                    dot += 1
                elif abs(((px - 16) ** 2 + (py - 16) ** 2) ** 0.5 - 11) <= 1.5:
                    ring += 1
        a = (ring + dot) / ss ** 2
        r, g, b = ((0x88 * ring + 0x2A * dot) / (ring + dot), (0x88 * ring + 0x6F * dot) / (ring + dot),
                   (0x88 * ring + 0xDB * dot) / (ring + dot)) if a else (0, 0, 0)
        rows += bytes((round(r), round(g), round(b), round(a * 255)))
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
html = here / "Edem Helper.html"
tools.append((html.stem, html, "", png))

# An .ico may hold a PNG as is (Windows Vista+): 6-byte header + one 16-byte directory entry + the PNG.
ps = "$sh = New-Object -ComObject WScript.Shell\n"
q = lambda s: "'" + str(s).replace("'", "''") + "'"
for name, target, args, png in tools:
    w, h = struct.unpack(">II", png[16:24])
    ico = icons / f"{name}.ico"
    ico.write_bytes(struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(png), 22)
                    + png)
    ps += (f"$s = $sh.CreateShortcut({q(menu / (name + '.lnk'))}); $s.TargetPath = {q(target)}; "
           f"$s.Arguments = {q(args)}; $s.WorkingDirectory = {q(here)}; $s.IconLocation = {q(ico)}; $s.Save()\n")

r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                   capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
if r.returncode:
    messagebox.showerror("Criar atalhos", f"Falha ao criar os atalhos:\n\n{r.stderr}")
else:
    messagebox.showinfo("Criar atalhos", f"Atalhos criados no Menu Iniciar, pasta \"Edem Helper\":\n\n"
                        + "\n".join(name for name, *_ in tools)
                        + "\n\nSe a pasta do Edem Helper for movida, execute este programa novamente.")
