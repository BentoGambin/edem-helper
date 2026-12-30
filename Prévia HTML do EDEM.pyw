"""Export the result frames of an EDEM project as a self-contained 3D HTML viewer with playback."""
import ctypes
import gzip
import html
import io
import json
import math
import os
import re
import struct
import winreg
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from tkinter import BooleanVar, Canvas, PhotoImage, Tk, Toplevel, filedialog, messagebox, ttk

TITLE = "Prévia HTML do EDEM"

# Settings (the first four are the defaults of the export window)
POSITION_STEP = 0.25  # precision of the stored positions, as a fraction of the smallest particle radius; smaller: bigger file
VELOCITY_BITS = 8  # per velocity component, the step being the top speed over the levels; more: bigger file
KEEP_BURIED = False  # also record buried particles, so that section cuts are not hollow; much bigger file
KEYFRAME_INTERVAL = 10  # frames between full position images; larger: smaller file, slower jumps in the timeline
MAX_SPEED = 15  # m/s; highest recorded (faster particles are left out) and top of the colour legend
LINEAR_DIAMETERS = 3  # initial, in the page: a particle that moves up to this many diameters between saved frames goes straight
LINEAR_ANGLE = 25  # degrees; a particle whose velocity turns more than this between saved frames goes along two straight lines
EXPLODE_FACTOR = 2  # a particle ever faster than this times the recorded maximum is deleted from when it first passes that maximum
EXPLODE_TRAVEL = 20  # ... only if it moved less than this many diameters between its last two frames (a stuck one, not one flying away)
PLAYBACK_FPS = 60  # initial, in the page: most particle updates per second while playing
EQUIPMENT_COLOR = "#999999"  # initial, per material, in the page
EQUIPMENT_OPACITY = 22  # initial, in %
WORKERS = min(8, os.cpu_count() or 1)  # frames processed at once, each one held in memory
ICON = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAABFElEQVR42u2bWw7DIAwEc/+T9RDchYr8BKFA7VR9ZHes+LuZEaYrRLaNoqhfV90fQ+hZW8PLS4jAS0tAgLOADDwSGAEEiAoohgJ26LFdNsNT+IsyNOGL8EpAgLOAT8AjgRFAgOZfoeYpUTle+BV8JCLf4wC1Ac26Aw2tjgH6/1fFCn6QoDcaEfhOgt7miABnARn4KPjtIjIjgABzAdY54FFrJglqROQGPesTUK2IvIIfJciNRgS+lyC3OSLAWUAGvrVkRGYEEGAuwDsHdGAReI2IvPqNE1CtiBwZMdnRyOwzkpsjApwFJJOmZkRmBBBgLsA+BySSYPawNHmfICrhCx9k1Xr5uDx5oyR69YZP8iiKot6sJ4AdusmdmSh7AAAAAElFTkSuQmCC"

PAGE = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>__TITLE__</title>
<style>
html,body{margin:0;height:100%;overflow:hidden;font:13px "Segoe UI",sans-serif;background:#f4f5f7;color:#222}
canvas{display:block;width:100%;height:100%;touch-action:none}
#info,#legend{position:absolute;background:#fffc;border:1px solid #ccd;border-radius:6px;padding:8px 12px}
#info{top:12px;right:12px;max-height:calc(100% - 250px);overflow:auto}
.group{display:flex;align-items:center;gap:6px;margin:4px 0}
.group span{flex:1}
.group input[type=range]{width:90px}
table{border-collapse:collapse;margin:4px 0}
td,th{border:1px solid #ccd;padding:1px 6px;text-align:right;font-weight:normal}
td:first-child,th:first-child{text-align:left}
summary{cursor:pointer}
details{margin-top:.7em}
#sensorOpacity{width:90px;vertical-align:middle}
#legend{top:12px;left:12px;display:flex;gap:8px;align-items:stretch}
#bar{width:16px;height:220px;background:linear-gradient(to top,#00f,#0ff,#0f0,#ff0,#f00)}
#ticks{display:flex;flex-direction:column;justify-content:space-between;align-items:flex-start}
#speedMax{width:4em;margin:0;padding:0;border:0;border-bottom:1px dashed #667;border-radius:0;background:none;color:inherit;font:inherit;cursor:pointer}
#speedMax:focus{background:#fff;cursor:text}
body.nonotes .note{display:none}
.viewcube{right:0;bottom:0}
.leader{position:absolute;pointer-events:none}
.leader svg{position:absolute;left:0;top:-22px;overflow:visible;stroke:#333;fill:#333}
.leader b{position:absolute;left:18px;top:-34px;min-width:16px;border:1px solid #333;border-radius:9px;background:#fff;text-align:center;font-size:11px;line-height:16px}
#sensorReadings svg{display:block;width:220px;height:40px;border-bottom:1px solid #ccd}
#save,#notesToggle,#play,#noteOk,#noteCancel,#rate,#sensorView{display:inline-flex;align-items:center;justify-content:center;gap:6px;margin:4px 0;padding:6px 14px;border:0;border-radius:999px;cursor:pointer;color:#fff;font:600 13px "Segoe UI",sans-serif;background:linear-gradient(135deg,#8b929e,#525a66);box-shadow:0 2px 6px #4b556355;transition:transform .15s,box-shadow .15s,filter .15s}
#save,#notesToggle{vertical-align:middle}
#save[hidden],#notesToggle[hidden]{display:none}
#save:hover,#notesToggle:hover,#play:hover,#noteOk:hover,#noteCancel:hover,#rate:hover,#sensorView:hover{filter:brightness(1.1);transform:translateY(-1px);box-shadow:0 4px 12px #4b556366}
#save:active,#notesToggle:active,#play:active,#noteOk:active,#noteCancel:active,#rate:active,#sensorView:active{transform:translateY(1px);box-shadow:0 1px 3px #4b556355}
#play{min-width:10em}
#rate option,#sensorView option{color:#222;background:#fff;font-weight:400}
.note{position:absolute;transform:translate(10px,-50%);background:#fff8c480;border:1px solid #333;border-radius:3px;padding:2px 6px;color:#000;font:12px monospace;white-space:pre;cursor:pointer}
.note::before{content:'';position:absolute;left:-13px;top:50%;width:6px;height:6px;margin-top:-3px;border-radius:50%;background:#333}
#menu,#noteEditor{position:absolute;z-index:6;background:#fff;border:1px solid #d9dde5;border-radius:6px;box-shadow:0 4px 14px #0006}
#menu{padding:4px;display:flex;flex-direction:column}
#menu[hidden]{display:none}
#menu button{border:0;background:none;padding:4px 8px;text-align:left;font:12px "Segoe UI",sans-serif;cursor:pointer}
#menu button:hover{background:#e1e6ef}
#arrows{position:absolute;z-index:6;transform:translate(-50%,-50%)}
#arrows g{cursor:pointer;fill:#222;stroke:#fff;stroke-width:2;paint-order:stroke}
#arrows g:hover{fill:#1d6fe0}
.planeHandle{position:absolute;width:22px;height:22px;transform:translate(-50%,-50%);border-radius:50%;background:#1d6fe0;border:2px solid #fff;box-shadow:0 1px 4px #0006;cursor:grab;touch-action:none}
.planeHandle svg{display:block;fill:#fff}
.planeHandle b{position:absolute;left:24px;top:3px;font:bold 12px "Segoe UI",sans-serif;color:#1d6fe0;text-shadow:0 0 3px #fff}
#planeList div{margin-top:4px;text-align:right}
#planeList span{float:left;margin-right:12px}
#planeList button{border:0;background:none;padding:0 2px;font:inherit;color:#1d6fe0;cursor:pointer}
#noteEditor{top:30%;left:50%;transform:translateX(-50%);padding:8px}
#noteEditor textarea{display:block;width:20em;margin-bottom:6px;font:inherit}
#player{position:absolute;left:50%;bottom:8px;transform:translateX(-50%);display:flex;gap:8px;align-items:center;background:#fffc;border:1px solid #ccd;border-radius:6px;padding:6px 10px;white-space:nowrap}
#slider{width:35vw}
#track{position:relative;display:flex}
#startMark{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:#222;pointer-events:none}
#clock{min-width:5em;text-align:right}
#gravity{position:absolute;left:12px;bottom:12px;background:#fffc;border:1px solid #ccd;border-radius:6px;fill:#222;stroke:#222;font:12px "Segoe UI",sans-serif}
#gravity[hidden]{display:none}
#gravity text{stroke:none;text-anchor:middle}
#loading{display:block;color:#1d6fe0}
#loading:empty{display:none}
</style></head><body>
<canvas></canvas>
<div id="info"><b>__TITLE__</b><br><span id="subtitle"></span><br><span id="loading"></span><label><input type="checkbox" id="mesh" checked> Equipamentos</label>
<details id="sensors"><summary>Sensores</summary><label>Exibir <select id="sensorView"><option value="volume">Volume</option><option value="mesh">Malha</option><option value="">Ocultos</option></select></label> <input type="range" id="sensorOpacity" min="0" max="100" value="30" title="Opacidade dos sensores"><div id="sensorReadings"></div></details>
<details id="planes" open hidden><summary>Planos de seção</summary><div id="planeList"></div></details>
<details><summary>Materiais dos equipamentos (cor e opacidade)</summary><div id="groups"></div></details>
<details><summary>Material das partículas</summary>__MATERIAL__</details>
<button id="save" title="Na primeira vez, selecione este mesmo arquivo"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M5 3h11l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM7 3v6h8V3M7 21v-7h10v7"/></svg>Salvar notas</button>
<button id="notesToggle" hidden>Esconder notas</button>
<label style="display:block">Atualizações por segundo <input id="fps" type="number" min="1" max="240" value="__PLAYBACK_FPS__" style="width:4em" title="Máximo de atualizações das partículas por segundo na reprodução"></label>
<label style="display:block">Movimento reto até <input id="straight" type="number" min="0" step="0.5" value="__LINEAR_DIAMETERS__" style="width:4em" title="A partícula que se move até este número de diâmetros entre dois frames salvos segue em linha reta; acima disso, em curva. Se a velocidade muda de direção em mais de __LINEAR_ANGLE__°, segue em duas retas"> diâmetros</label>
</div>
<div id="legend"><div>Velocidade (m/s)<div style="display:flex;gap:8px;margin-top:6px"><div id="bar"></div><div id="ticks"><input id="speedMax" inputmode="decimal" title="Velocidade da cor vermelha: clique para mudar"></div></div></div></div>
<div id="player"><button id="play">▶ Reproduzir</button><span id="track"><input type="range" id="slider" min="0" step="1" title="Botão direito: definir o início da reprodução"><span id="startMark" hidden></span></span><span id="clock"></span>
<select id="rate" title="Velocidade da reprodução"><option value="0.1">0,1×</option><option value="0.25">0,25×</option><option value="0.5">0,5×</option><option value="1" selected>1×</option></select></div>
<svg id="gravity" width="84" height="100" viewBox="-42 -42 84 100" hidden><title>Aceleração da gravidade</title><circle r="3"/><path id="gravityArrow" fill="none" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><text y="50"></text></svg>
<div id="menu" hidden><button id="noteAdd">Adicionar nota</button><button id="planeAdd">Criar Plano de Seção</button><button id="startSet"></button><button id="startReset">Redefinir início</button></div>
<div id="arrows" hidden><svg width="96" height="96" viewBox="-48 -48 96 96"><g id="vertical"><title>Normal para cima e para baixo</title><path d="M0-46L11-30H4V-9H-4V-30H-11ZM0 46L11 30H4V9H-4V30H-11Z"/></g><g id="horizontal"><title>Normal para os lados</title><path d="M-46 0L-30-11V-4H-9V4H-30V11ZM46 0L30-11V-4H9V4H30V11Z"/></g></svg></div>
<div id="noteEditor" hidden><textarea rows="3" placeholder="Texto da nota (vazio apaga)"></textarea><button id="noteOk">OK</button> <button id="noteCancel">Cancelar</button></div>
<script type="application/json" id="notes">[]</script>
<script>// ViewCube no estilo Inventor / Fusion, independente da biblioteca 3D: o visualizador só informa os eixos da câmera.
// Ver SKILL.md para o contrato de `options`.
function createViewCube(options) {
  const SNAP = 10 * Math.PI / 180, ANIMATION_MS = 500, DRAG_PIXELS = 3, HALF = 29;
  const text = Object.assign({ faces: ["FRONT", "BACK", "RIGHT", "LEFT", "TOP", "BOTTOM"], home: "Home", turn: "Adjacent face",
    rollLeft: "Roll counter-clockwise", rollRight: "Roll clockwise", goHome: "Go Home", ortho: "Orthographic", persp: "Perspective",
    hybrid: "Perspective with Ortho Faces", setHome: "Set current view as Home" }, options.text);
  const dot = (first, second) => first[0] * second[0] + first[1] * second[1] + first[2] * second[2];
  const cross = (first, second) => [first[1] * second[2] - first[2] * second[1], first[2] * second[0] - first[0] * second[2], first[0] * second[1] - first[1] * second[0]];
  const scale = (vector, factor) => vector.map(value => value * factor);
  const add = (first, second) => first.map((value, axis) => value + second[axis]);
  const normalize = vector => scale(vector, 1 / Math.hypot(...vector));

  // Quaternion [w,x,y,z] do cubo (mundo do cubo: X direita, Y cima, Z frente) para a vista (X direita, Y cima, Z para o olho).
  const multiply = ([firstReal, firstI, firstJ, firstK], [secondReal, secondI, secondJ, secondK]) => [firstReal*secondReal - firstI*secondI - firstJ*secondJ - firstK*secondK, firstReal*secondI + firstI*secondReal + firstJ*secondK - firstK*secondJ,
    firstReal*secondJ - firstI*secondK + firstJ*secondReal + firstK*secondI, firstReal*secondK + firstI*secondJ - firstJ*secondI + firstK*secondReal];
  const conjugate = ([real, ...imaginary]) => [real, ...imaginary.map(value => -value)];
  const rotate = (quaternion, vector) => multiply(multiply(quaternion, [0, ...vector]), conjugate(quaternion)).slice(1);
  const unrotate = (quaternion, vector) => rotate(conjugate(quaternion), vector);
  const axisAngle = (axis, angle) => [Math.cos(angle / 2), ...scale(normalize(axis), Math.sin(angle / 2))];
  const angleBetween = (first, second) => 2 * Math.acos(Math.min(1, Math.abs(first.reduce((sum, value, index) => sum + value * second[index], 0))));

  // Linhas da matriz = direita, cima e "para o olho" da câmera. Parte do maior componente, para giros de 180° saírem exatos.
  function fromRows([[m00, m01, m02], [m10, m11, m12], [m20, m21, m22]]) {
    const squares = [1 + m00 + m11 + m22, 1 + m00 - m11 - m22, 1 - m00 + m11 - m22, 1 - m00 - m11 + m22];
    const largest = squares.indexOf(Math.max(...squares));
    return normalize([[squares[0], m21 - m12, m02 - m20, m10 - m01], [m21 - m12, squares[1], m10 + m01, m02 + m20],
      [m02 - m20, m10 + m01, squares[2], m21 + m12], [m10 - m01, m02 + m20, m21 + m12, squares[3]]][largest]);
  }
  function lookFrom(direction, upHint) {
    const back = normalize(direction), up = normalize(add(upHint, scale(back, -dot(upHint, back))));
    return fromRows([cross(up, back), up, back]);
  }
  function slerp(from, to, amount) {
    let cosine = from.reduce((sum, value, index) => sum + value * to[index], 0);
    if (cosine < 0) { to = scale(to, -1); cosine = -cosine; }
    if (cosine > .9995) return normalize(add(from, scale(add(to, scale(from, -1)), amount)));
    const angle = Math.acos(cosine);
    return add(scale(from, Math.sin((1 - amount) * angle) / Math.sin(angle)), scale(to, Math.sin(amount * angle) / Math.sin(angle)));
  }

  // As 26 vistas e todas as orientações exatas. Vistas de face existem em 4 giros (só topo e base com "turntable").
  const DIRECTIONS = [];
  for (const alongX of [-1, 0, 1]) for (const alongY of [-1, 0, 1]) for (const alongZ of [-1, 0, 1]) if (alongX || alongY || alongZ) DIRECTIONS.push([alongX, alongY, alongZ]);
  const AXES = DIRECTIONS.filter(direction => Math.hypot(...direction) === 1);
  const FIXED_VIEWS = DIRECTIONS.flatMap(direction =>
    AXES.includes(direction) && (direction[1] || !options.turntable) ? AXES.filter(up => !dot(up, direction)).map(up => lookFrom(direction, up))
    : [lookFrom(direction, [0, 1, 0])]);

  // Câmera do visualizador <-> quaternion do cubo. frame() = direita, cima e frente do cubo, em coordenadas do modelo.
  function read() {
    const frame = options.frame();
    return fromRows(options.getCamera().map(vector => frame.map(axis => dot(vector, axis))));
  }
  function write(quaternion) {
    const frame = options.frame();
    options.setCamera(...[[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(viewAxis =>
      unrotate(quaternion, viewAxis).reduce((sum, value, index) => add(sum, scale(frame[index], value)), [0, 0, 0])));
  }

  // Topo e base mantêm o "cima" atual (menor giro); as demais vistas usam o cima global.
  function viewFor(direction, current) {
    if (direction[0] || direction[2]) return lookFrom(direction, [0, 1, 0]);
    const back = unrotate(current, [0, 0, 1]), axis = cross(back, direction);
    let up = unrotate(current, [0, 1, 0]);
    if (Math.hypot(...axis) > 1e-6) up = rotate(axisAngle(axis, Math.acos(Math.max(-1, Math.min(1, dot(back, normalize(direction)))))), up);
    return lookFrom(direction, AXES.filter(candidate => !candidate[1]).reduce((best, candidate) => dot(candidate, up) > dot(best, up) ? candidate : best));
  }

  document.head.insertAdjacentHTML("beforeend", `<style>
.viewcube{position:absolute;width:170px;height:170px;z-index:4;opacity:.5;transition:opacity .2s;user-select:none;pointer-events:none;font:13px "Segoe UI",sans-serif}
.viewcube.near{opacity:1}
.viewcube button{position:absolute;border:0;background:none;padding:0;color:#8994a6;font-size:17px;line-height:22px;width:22px;height:22px;cursor:pointer;visibility:hidden;pointer-events:auto}
.viewcube button:hover{background:none;color:#3b8ee0}
.viewcube.near.face-view button,.viewcube .viewcube-home{visibility:visible}
.viewcube.no-roll button[data-roll]{display:none}
.viewcube-stage{position:absolute;left:48px;top:48px;width:74px;height:74px;perspective:340px;touch-action:none}
.viewcube-cube{position:absolute;inset:0;transform-style:preserve-3d;pointer-events:none}
.viewcube-face{position:absolute;left:8px;top:8px;width:58px;height:58px;box-sizing:border-box;border:1px dashed #5b6678;display:grid;grid-template:18% 64% 18%/18% 64% 18%;backface-visibility:hidden;background:linear-gradient(#eef2f8,#b9c6d8);cursor:pointer;pointer-events:auto}
.viewcube.exact .viewcube-face{border-style:solid}
.viewcube-face div.closest{background:#8fb8e866}
.viewcube-face div.hover{background:#3b8ee0aa}
.viewcube-face span{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:9px;color:#465266;pointer-events:none}
.viewcube-menu{position:fixed;z-index:20;background:#fff;color:#222;border:1px solid #bbb;box-shadow:0 3px 10px #0003;padding:4px 0;font:13px "Segoe UI",sans-serif}
.viewcube-menu div{padding:4px 16px;cursor:pointer}
.viewcube-menu div:hover{background:#dbeafd}
.viewcube-menu div.checked::before{content:"✓ ";margin-left:-11px}
</style>`);
  const widget = document.createElement("div"), menu = document.createElement("div");
  widget.className = "viewcube";
  widget.innerHTML = `<div class="viewcube-stage"><div class="viewcube-cube"></div></div>
<button class="viewcube-home" title="${text.home}" style="left:14px;top:14px">⌂</button>
<button data-turn="up" title="${text.turn}" style="left:74px;top:18px">▼</button>
<button data-turn="down" title="${text.turn}" style="left:74px;top:130px">▲</button>
<button data-turn="left" title="${text.turn}" style="left:18px;top:74px">▶</button>
<button data-turn="right" title="${text.turn}" style="left:130px;top:74px">◀</button>
<button data-roll="1" title="${text.rollLeft}" style="left:112px;top:14px">↶</button>
<button data-roll="-1" title="${text.rollRight}" style="left:136px;top:36px">↷</button>`;
  menu.className = "viewcube-menu";
  menu.hidden = true;
  menu.innerHTML = [["home", text.goHome], ...(options.orthographic ? [["ortho", text.ortho], ["persp", text.persp], ["hybrid", text.hybrid]] : []), ["sethome", text.setHome]]
    .map(([action, label]) => `<div data-action="${action}">${label}</div>`).join("");
  (options.container || document.body).append(widget);
  document.body.append(menu);
  const cube = widget.querySelector(".viewcube-cube"), stage = widget.querySelector(".viewcube-stage");

  const FACES = [[[0, 0, 1], [1, 0, 0], [0, 1, 0]], [[0, 0, -1], [-1, 0, 0], [0, 1, 0]], [[1, 0, 0], [0, 0, -1], [0, 1, 0]],
    [[-1, 0, 0], [0, 0, 1], [0, 1, 0]], [[0, 1, 0], [1, 0, 0], [0, 0, -1]], [[0, -1, 0], [1, 0, 0], [0, 0, 1]]];
  const flip = ([alongX, alongY, alongZ]) => [alongX, -alongY, alongZ];   // no CSS o Y aponta para baixo
  FACES.forEach(([normal, right, up], faceIndex) => {
    const face = document.createElement("div");
    face.className = "viewcube-face";
    face.style.transform = `matrix3d(${[...flip(right), 0, ...flip(scale(up, -1)), 0, ...flip(normal), 0, ...flip(scale(normal, HALF)), 1]})`;
    for (const row of [-1, 0, 1]) for (const column of [-1, 0, 1]) {
      const cell = document.createElement("div");
      cell.dataset.view = add(add(normal, scale(right, column)), scale(up, -row));
      face.append(cell);
    }
    face.insertAdjacentHTML("beforeend", `<span>${text.faces[faceIndex]}</span>`);
    cube.append(face);
  });
  const cells = [...cube.querySelectorAll("[data-view]")];

  let home = lookFrom([1, 1, 1], [0, 1, 0]), projection = "";
  let animation = 0, drag = null;

  function update() {
    const current = read(), back = unrotate(current, [0, 0, 1]);
    const exact = FIXED_VIEWS.some(view => angleBetween(view, current) < .01);
    const faceView = exact && AXES.some(axis => dot(axis, back) > .9999);
    const closest = DIRECTIONS.reduce((best, direction) => dot(normalize(direction), back) > dot(normalize(best), back) ? direction : best);
    const axes = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(axis => flip(rotate(current, flip(axis))));
    cube.style.transform = `matrix3d(${[...axes[0], 0, ...axes[1], 0, ...axes[2], 0, 0, 0, 0, 1]})`;
    widget.classList.toggle("exact", exact);
    widget.classList.toggle("face-view", faceView);
    widget.classList.toggle("no-roll", !!options.turntable && Math.abs(back[1]) < .9999);
    for (const cell of cells) cell.classList.toggle("closest", cell.dataset.view === String(closest));
    if (projection === "hybrid" && options.orthographic.get() !== faceView) options.orthographic.set(faceView);
  }

  function animateTo(target, fit) {
    const from = read(), fitStep = fit && options.startFit && options.startFit(), started = performance.now();
    cancelAnimationFrame(animation);
    const step = now => {
      const progress = Math.min(1, Math.max(0, (now - started) / ANIMATION_MS)), eased = progress * progress * (3 - 2 * progress);
      if (fitStep) fitStep(eased);
      write(slerp(from, target, eased));
      update();
      if (progress < 1) animation = requestAnimationFrame(step);
    };
    animation = requestAnimationFrame(step);
  }

  // Ângulos da órbita com o cima fixo: valem também nos polos, onde o rumo vem do "cima" da câmera.
  function angles(quaternion) {
    const back = unrotate(quaternion, [0, 0, 1]), up = unrotate(quaternion, [0, 1, 0]), pole = Math.abs(back[1]) > .999;
    return { theta: pole ? Math.atan2(-back[1] * up[0], -back[1] * up[2]) : Math.atan2(back[0], back[2]), phi: Math.acos(Math.max(-1, Math.min(1, back[1]))) };
  }
  const fromAngles = ({ theta, phi }) => lookFrom([Math.sin(phi) * Math.sin(theta), Math.cos(phi), Math.sin(phi) * Math.cos(theta)],
    [-Math.cos(phi) * Math.sin(theta), Math.sin(phi), -Math.cos(phi) * Math.cos(theta)]);

  // Arrastar o cubo orbita (com encaixe a 10° das vistas fixas); apertar e soltar sem mover é o clique.
  stage.addEventListener("pointerdown", event => {
    if (event.button) return;
    cancelAnimationFrame(animation);
    stage.setPointerCapture(event.pointerId);
    const current = read();
    drag = { x: event.clientX, y: event.clientY, view: event.target.dataset.view, raw: options.turntable ? angles(current) : current, moved: false };
  });
  stage.addEventListener("pointermove", event => {
    if (!drag) return;
    const deltaX = event.clientX - drag.x, deltaY = event.clientY - drag.y;
    if (!drag.moved && Math.hypot(deltaX, deltaY) < DRAG_PIXELS) return;
    Object.assign(drag, { x: event.clientX, y: event.clientY, moved: true });
    if (!deltaX && !deltaY) return;
    if (options.turntable) drag.raw = { theta: drag.raw.theta - deltaX * .01, phi: Math.max(0, Math.min(Math.PI, drag.raw.phi - deltaY * .01)) };
    else drag.raw = normalize(multiply(axisAngle([deltaY, deltaX, 0], Math.hypot(deltaX, deltaY) * .01), drag.raw));
    const free = options.turntable ? fromAngles(drag.raw) : drag.raw;
    write(FIXED_VIEWS.find(view => angleBetween(view, free) < SNAP) || free);
    update();
  });
  stage.addEventListener("pointerup", () => {
    if (drag && !drag.moved && drag.view) animateTo(viewFor(drag.view.split(",").map(Number), read()), true);
    drag = null;
  });
  stage.addEventListener("pointercancel", () => drag = null);

  const highlight = view => cells.forEach(cell => cell.classList.toggle("hover", cell.dataset.view === view));
  cube.addEventListener("pointerover", event => highlight(event.target.dataset.view));
  cube.addEventListener("pointerout", () => highlight());
  addEventListener("pointermove", event => {
    const bounds = widget.getBoundingClientRect();
    widget.classList.toggle("near", Math.hypot(event.clientX - bounds.x - bounds.width / 2, event.clientY - bounds.y - bounds.height / 2) < 130);
  });

  widget.querySelector(".viewcube-home").onclick = () => animateTo(home, true);
  for (const button of widget.querySelectorAll("[data-turn]")) button.onclick = () => {
    const [axis, sign] = { up: [[0, 1, 0], 1], down: [[0, 1, 0], -1], left: [[1, 0, 0], -1], right: [[1, 0, 0], 1] }[button.dataset.turn];
    const current = read();
    animateTo(viewFor(unrotate(current, scale(axis, sign)).map(Math.round), current), true);
  };
  for (const button of widget.querySelectorAll("[data-roll]")) button.onclick = () =>
    animateTo(multiply(axisAngle([0, 0, 1], button.dataset.roll * Math.PI / 2), read()), false);

  widget.addEventListener("contextmenu", event => {
    event.preventDefault();
    menu.hidden = false;
    menu.style.left = Math.min(event.clientX, innerWidth - menu.offsetWidth - 4) + "px";
    menu.style.top = Math.min(event.clientY, innerHeight - menu.offsetHeight - 4) + "px";
    for (const item of menu.children) item.classList.toggle("checked", item.dataset.action === (projection === "hybrid" ? projection : options.orthographic && options.orthographic.get() ? "ortho" : "persp"));
  });
  addEventListener("pointerdown", event => { if (!menu.contains(event.target)) menu.hidden = true; }, true);
  menu.addEventListener("click", event => {
    const action = event.target.dataset.action;
    menu.hidden = true;
    if (action === "home") animateTo(home, true);
    else if (action === "sethome") home = read();
    else if (action) {
      projection = action;
      if (action !== "hybrid") options.orthographic.set(action === "ortho");
      update();
    }
  });
  update();
  return { element: widget, update, viewFor, fixedViews: FIXED_VIEWS, directions: DIRECTIONS };
}
</script>
<script>
(async () => {  // classic script: works inside the Teams sandboxed frame
const DATA = __DATA__;
const source = "<!DOCTYPE html>\n" + document.documentElement.outerHTML;  // taken before the page changes itself
const canvas = document.querySelector("canvas");
const gl = canvas.getContext("webgl2", {alpha: false});
if (!gl) document.body.textContent = "Este navegador não suporta WebGL2.";
// Base85 (5 characters = 4 bytes), in Python's b85 alphabet with "." for "<": no "<" may show up inside a <script>.
const DIGITS = new Uint8Array(128);
[..."__ALPHABET__"].forEach((letter, value) => DIGITS[letter.charCodeAt(0)] = value);
function bytes(text) {
  const decoded = new Uint8Array(Math.floor(text.length * 4 / 5));
  for (let start = 0, out = 0; start < text.length; start += 5) {
    let value = 0;
    for (let place = start; place < start + 5; place++) value = value * 85 + (place < text.length ? DIGITS[text.charCodeAt(place)] : 84);
    for (let divisor = 16777216; divisor >= 1; divisor /= 256) decoded[out++] = value / divisor;  // past the end: ignored
  }
  return decoded;
}

// One row per equipment material: color and opacity of its meshes.
const groups = DATA.groups.map(group => {
  const row = document.getElementById("groups").appendChild(document.createElement("div"));
  row.className = "group";
  row.title = group.geometries.join(", ");
  row.appendChild(document.createElement("span")).textContent = group.material;
  const color = row.appendChild(document.createElement("input")), opacity = row.appendChild(document.createElement("input"));
  color.type = "color";
  color.value = "__EQUIPMENT_COLOR__";
  opacity.type = "range";
  opacity.value = __EQUIPMENT_OPACITY__;
  opacity.title = "Opacidade";
  for (const input of [color, opacity]) input.addEventListener("input", () => redraw());
  return {...group, color, opacity};
});

const HEAD = `#version 300 es
precision highp float;
`;
const CAMERA = `uniform vec3 right, up, back, target; uniform float halfHeight, aspect, depth;
vec4 project(vec3 point) {
  vec3 offset = point - target;
  return vec4(dot(offset, right) / (halfHeight * aspect), dot(offset, up) / halfHeight, -dot(offset, back) / depth, 1.0);
}
`;
// Section planes: what is beyond any of them is not drawn.
const CUT = `uniform vec4 cuts[16]; uniform int cutCount;
bool cut(vec3 point) {
  for (int index = 0; index < cutCount; index++) if (dot(point, cuts[index].xyz) > cuts[index].w) return true;
  return false;
}
`;
function program(vertex, fragment) {
  const linked = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, HEAD + CAMERA + vertex], [gl.FRAGMENT_SHADER, HEAD + fragment]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(linked, shader);
  }
  gl.linkProgram(linked);
  return linked;
}

const particleVertex = CUT + `
layout(location = 0) in vec3 position; layout(location = 1) in vec2 marks; layout(location = 2) in vec3 travel;
layout(location = 3) in vec3 startLevel; layout(location = 4) in vec3 endLevel;
uniform float fraction, duration, straight; uniform vec3 boxLow, boxHigh;
uniform vec3 origin, span; uniform float maxRadius, speedMax, canvasHeight, grow;
out vec3 color;
void main() {
  // path from this frame to the next one, by how much the velocity turns: two lines, a straight one or a cubic
  vec3 start = origin + position * span, move = travel * 0.0005;
  vec3 startVelocity = (startLevel - 128.0) * __VELOCITY_STEP__, endVelocity = (endLevel - 128.0) * __VELOCITY_STEP__;
  vec3 line = start + move * fraction;
  float rest = 1.0 - fraction;
  vec3 point = start + move * fraction * fraction * (3.0 - 2.0 * fraction) + duration * fraction * rest * (startVelocity * rest - endVelocity * fraction);
  // Turned: along the first velocity until an impact, then along the last one. The impact time is the one that best closes
  // the gap (least squares); what is left of the gap is spread over the interval, so both saved positions are exact.
  // Below 2 levels of speed the direction is only rounding noise.
  if (dot(startVelocity, endVelocity) < cos(radians(float(__LINEAR_ANGLE__))) * length(startVelocity) * length(endVelocity)
      && max(length(startLevel - 128.0), length(endLevel - 128.0)) > 2.0) {
    vec3 before = startVelocity * duration, after = endVelocity * duration, turn = before - after;
    float impact = clamp(dot(move - after, turn) / max(dot(turn, turn), 1e-12), 0.0, 1.0);
    point = start + before * min(fraction, impact) + after * max(fraction - impact, 0.0) + (move - before * impact - after * (1.0 - impact)) * fraction;
  } else if (length(move) <= straight * 2.0 * marks.y * maxRadius) point = line;  // short moves: the curve only adds wobble
  // a velocity clipped at the last level (only in pages updated from old exports) would bend the path wrongly
  if (any(greaterThanEqual(abs(startLevel - 128.0), vec3(__VELOCITY_LIMIT__.0))) || any(greaterThanEqual(abs(endLevel - 128.0), vec3(__VELOCITY_LIMIT__.0)))) point = line;
  gl_Position = project(point);
  gl_PointSize = max(1.0, grow * marks.y * maxRadius * canvasHeight / halfHeight);
  float level = clamp(mix(length(startVelocity), length(endVelocity), fraction) / speedMax, 0.0, 1.0) * 4.0;
  // not born yet, or gone out of the simulated space (tested on the straight path: the curve can bulge past a wall)
  if (marks.x > fraction || any(lessThan(line, boxLow)) || any(greaterThan(line, boxHigh)) || cut(point)) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
  color = clamp(vec3(level - 2.0, level < 3.0 ? level : 4.0 - level, 2.0 - level), 0.0, 1.0);
}`;
const particleProgram = program(particleVertex, `
in vec3 color; out vec4 pixel;
void main() {
  vec2 disc = gl_PointCoord * 2.0 - 1.0;
  float inside = 1.0 - dot(disc, disc);
  if (inside < 0.0) discard;
  pixel = vec4(color * (0.55 + 0.45 * sqrt(inside)), 1.0);
}`);
// While moving: flat squares. Without discard the GPU can skip hidden pixels early.
const flatProgram = program(particleVertex, `
in vec3 color; out vec4 pixel;
void main() { pixel = vec4(color * 0.9, 1.0); }`);

const meshProgram = program(`
layout(location = 0) in vec3 position; out vec3 world;
void main() { world = position; gl_Position = project(position); }`, CUT + `
in vec3 world; out vec4 pixel; uniform vec3 back, tint; uniform float opacity; uniform bool wire;
void main() {
  if (cut(world)) discard;
  float light = wire ? 0.57 : abs(dot(normalize(cross(dFdx(world), dFdy(world))), back));
  pixel = vec4(tint * (0.6 + 0.7 * light), opacity);
}`);

function buffer(target, data) {
  gl.bindBuffer(target, gl.createBuffer());
  gl.bufferData(target, data, gl.STATIC_DRAW);
}
// Each frame: lossless WebPs, one pixel per particle (R, G, B = x, y, z): high and low bytes of the uint16 position, and the
// velocity (int16 steps around 128, also in two images: the high one is blank up to 127 steps). Unless the frame is a full one, the position of a particle that continues is stored as the
// difference (zigzag) from where the previous frame's position and both velocities put it. A gzipped block has, per particle, the radius and what happens in the next frame
// (0 leaves, 1 continues, 2 hidden until then, 3 stays put: not recorded next), and the moment of appearance of the next frame's new particles. The ones
// that continue come first there, in the same order.
// Turns a frame into the arrays to draw. Its source also runs in a worker, so it uses nothing but its argument and bytes().
function frameDecoder(frames) {
async function pixels(text) {  // RGBA bytes, exactly as stored
  const image = await createImageBitmap(new Blob([bytes(text)], {type: "image/webp"}), {colorSpaceConversion: "none", premultiplyAlpha: "none"});
  const surface = new OffscreenCanvas(image.width, image.height).getContext("2d", {willReadFrequently: true});
  surface.drawImage(image, 0, 0);
  return surface.getImageData(0, 0, image.width, image.height).data;
}
const unpacked = [];
const unpack = index => unpacked[index] ??= (async () => {
  const frame = frames[index], before = frames[index - 1];
  const [[high, low, velocityLow, velocityHigh, block], previous] = await Promise.all([Promise.all([
    ...["high", "low", "velocity", "velocityHigh"].map(name => pixels(frame[name])),
    new Response(new Blob([bytes(frame.block)]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer().then(data => new Uint8Array(data))
  ]), frame.delta && unpack(index - 1)]);
  const words = new Uint16Array(3 * frame.count);  // the assignments below wrap around 65536, as the export expects
  for (let particle = 0; particle < frame.count; particle++)
    for (let axis = 0; axis < 3; axis++) words[3 * particle + axis] = 256 * high[4 * particle + axis] + low[4 * particle + axis];
  const velocity = Int16Array.from(velocityLow, (value, at) => value + 256 * velocityHigh[at]);  // wraps to negative
  if (previous) {
    const duration = frame.time - before.time;
    for (let from = 0, slot = 0; from < before.count; from++) {
      if (previous.block[before.count + from] !== 1) continue;
      for (let axis = 0; axis < 3; axis++) {  // same operations, in the same order, as the export
        const guess = before.origin[axis] + previous.words[3 * from + axis] * before.span[axis] / 65535 +
          (previous.velocity[4 * from + axis] - 128 + velocity[4 * slot + axis] - 128) * __VELOCITY_STEP__ / 2 * duration;
        const zigzag = words[3 * slot + axis];
        words[3 * slot + axis] = Math.floor((guess - frame.origin[axis]) / frame.span[axis] * 65535 + 0.5) + (zigzag & 1 ? -(zigzag + 1) / 2 : zigzag / 2);
      }
      slot++;
    }
  }
  return {words, velocity, block};
})();
// The particles drawn from one frame until the next: 8 bytes (uint16 x, y, z, uint8 appearance, radius) and 12 bytes
// (int16 travel in 0.5 mm, int16 velocity here and there, 18 bytes) each.
async function decode(index) {
  const frame = frames[index], following = frames[index + 1];
  const [here, next] = await Promise.all([unpack(index), following && unpack(index + 1)]);
  delete unpacked[index];
  const own = frame.count, duration = following ? following.time - frame.time : 0;
  const kept = following ? here.block.subarray(own, 2 * own).reduce((sum, state) => sum + (state === 1), 0) : 0;
  const count = own + (following ? following.count - kept : 0);
  const maxRadius = Math.max(frame.maxRadius, following?.maxRadius ?? 0);
  const particles = new Uint8Array(8 * count), words = new Uint16Array(particles.buffer);
  const motion = new Int16Array(9 * count);
  const position = (stored, of, slot, axis) => of.origin[axis] + stored.words[3 * slot + axis] * of.span[axis] / 65535;
  for (let particle = 0, slot = 0; particle < own; particle++) {
    const state = following ? here.block[own + particle] : 0;
    for (let axis = 0; axis < 3; axis++) {
      const velocity = here.velocity[4 * particle + axis];
      words[4 * particle + axis] = here.words[3 * particle + axis];
      motion[9 * particle + axis] = Math.round((state === 1 ? position(next, following, slot, axis) - position(here, frame, particle, axis) : state === 3 ? 0 : (velocity - 128) * __VELOCITY_STEP__ * duration) / 0.0005);
      motion[9 * particle + 3 + axis] = velocity;
      motion[9 * particle + 6 + axis] = state === 1 ? next.velocity[4 * slot + axis] : velocity;
    }
    particles[8 * particle + 6] = state === 2 ? 255 : 0;
    particles[8 * particle + 7] = Math.round(here.block[particle] * frame.maxRadius / maxRadius);
    if (state === 1) slot++;
  }
  for (let particle = own, slot = kept; particle < count; particle++, slot++) {  // created in the gap: traced back from the next frame
    for (let axis = 0; axis < 3; axis++) {
      const velocity = next.velocity[4 * slot + axis], end = position(next, following, slot, axis);
      words[4 * particle + axis] = Math.max(0, Math.min(65535, Math.round((end - (velocity - 128) * __VELOCITY_STEP__ * duration - frame.origin[axis]) / frame.span[axis] * 65535)));
      motion[9 * particle + axis] = Math.round((end - frame.origin[axis] - words[4 * particle + axis] * frame.span[axis] / 65535) / 0.0005);
      motion[9 * particle + 3 + axis] = motion[9 * particle + 6 + axis] = velocity;
    }
    particles[8 * particle + 6] = here.block[2 * own + slot - kept];
    particles[8 * particle + 7] = Math.round(next.block[slot] * following.maxRadius / maxRadius);
  }
  return {count, maxRadius, particles, motion, until: following?.time};
}
return decode;
}
// Decoding is heavy: in a worker the animation stays smooth. Where the worker is blocked (some embedded viewers), here.
const waiting = new Map();  // frame index -> {resolve, reject} of the worker's answer
let worker, decodeHere;
const here = index => (decodeHere ??= frameDecoder(DATA.frames))(index);
function noWorker() {
  worker = null;
  for (const [index, {resolve, reject}] of waiting) here(index).then(resolve, reject);
  waiting.clear();
}
try {
  const code = `const DIGITS = new Uint8Array([${DIGITS}]); ${bytes}; ${frameDecoder}; let decode;
    onmessage = async ({data}) => {
      if (data.frames) { decode = frameDecoder(data.frames); return; }
      try {
        const result = await decode(data.index);
        postMessage({index: data.index, result}, [result.particles.buffer, result.motion.buffer]);
      } catch (error) { postMessage({index: data.index, error: String(error)}); }
    };`;
  worker = new Worker(URL.createObjectURL(new Blob([code], {type: "text/javascript"})));
  worker.onerror = noWorker;
  worker.onmessage = ({data}) => {
    const {resolve, reject} = waiting.get(data.index);
    waiting.delete(data.index);
    data.error ? reject(new Error(data.error)) : resolve(data.result);
  };
  worker.postMessage({frames: DATA.frames});
} catch { worker = null; }
async function decode(index) {
  const {count, maxRadius, particles, motion, until} = await (worker ? new Promise((resolve, reject) => {
    waiting.set(index, {resolve, reject});
    worker.postMessage({index});
  }) : here(index));
  const frame = DATA.frames[index];
  const particleBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, particleBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, particles, gl.STATIC_DRAW);
  const motionBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, motionBuffer);
  gl.bufferData(gl.ARRAY_BUFFER, motion, gl.STATIC_DRAW);
  gl.bindVertexArray(particleArray);  // a redraw during the await above leaves the mesh one bound
  for (let location = 0; location < 5; location++) gl.enableVertexAttribArray(location);
  return {...frame, count, maxRadius, buffer: particleBuffer, motionBuffer, until};
}
const cache = [];
const load = index => cache[index] ??= decode(index);
let current = null, wanted = DATA.frames.length - 1, elapsed = 0;  // elapsed: seconds past the shown frame
let start = 0;  // frame the playback starts from and loops back to
let shown = 0, posed = -1;  // index of the shown frame; frame + fraction the equipment is placed at
const slider = document.getElementById("slider"), playButton = document.getElementById("play");
slider.max = wanted;
async function show(index) {  // the latest request wins over late decodes
  wanted = index;
  slider.value = index;
  const frame = await load(index);
  if (wanted !== index) return;
  current = frame;
  shown = index;
  elapsed = 0;
  const time = frame.time.toFixed(2).replace(".", ",") + " s";
  document.getElementById("clock").textContent = time;
  document.getElementById("subtitle").textContent = "t = " + time + " · " + frame.total.toLocaleString("pt-BR") + " partículas";
  for (const sensor of sensors) {
    sensor.label.textContent = sensor.number + ". " + sensor.name + ": " + sensor.flow[index].toLocaleString("pt-BR", {maximumFractionDigits: 1}) + " t/h";
    for (const end of ["x1", "x2"]) sensor.cursor.setAttribute(end, sensor.across[index]);
  }
  if (!pending) { pending = true; requestAnimationFrame(render); }  // not redraw(): that draws half the particles
}
let playing = 0, clock = 0, previous = 0, due = 0;  // due: earliest time of the next drawn step
function play(now) {
  if (current?.time === DATA.frames[wanted].time) {  // hold while the wanted frame is still decoding
    clock += Math.max(0, Math.min(0.25, (now - previous) / 1000)) * document.getElementById("rate").value;
    const last = DATA.frames.length - 1, step = last ? DATA.frames[last].time - DATA.frames[last - 1].time : 1;
    if (clock >= DATA.frames[last].time + step) clock = DATA.frames[start].time;
    let index = last;
    while (index && DATA.frames[index].time > clock + 1e-6) index--;
    if (now >= due) {  // particle flow capped
      const interval = 1000 / (Number(document.getElementById("fps").value) || __PLAYBACK_FPS__);
      due = Math.max(due, now - interval) + interval;
      if (index !== wanted) show(index);
      else {  // between saved frames: move the particles toward their next position
        const next = index < last ? DATA.frames[index + 1].time - DATA.frames[index].time : step;
        const moved = Math.max(0, Math.min(next, clock - DATA.frames[index].time));
        if (moved !== elapsed) {
          elapsed = moved;
          document.getElementById("clock").textContent = (DATA.frames[index].time + elapsed).toFixed(2).replace(".", ",") + " s";
          if (!pending) { pending = true; requestAnimationFrame(render); }
        }
      }
    }
  }
  previous = now;
  playing = requestAnimationFrame(play);
}
function pause() {
  cancelAnimationFrame(playing);
  playing = 0;
  playButton.textContent = "▶ Reproduzir";
}
playButton.addEventListener("click", () => {
  if (playing) return pause();
  if (wanted === DATA.frames.length - 1 || wanted < start) show(start);
  clock = DATA.frames[wanted].time + (current?.time === DATA.frames[wanted].time ? elapsed : 0);  // resume where paused
  previous = performance.now();
  playing = requestAnimationFrame(play);
  playButton.textContent = "❚❚ Pausar";
});
slider.addEventListener("input", () => { pause(); show(+slider.value); });
const particleArray = gl.createVertexArray();

const meshArray = gl.createVertexArray();
gl.bindVertexArray(meshArray);
const meshBase = new Float32Array(bytes(DATA.coords).buffer), coords = meshBase.slice();  // coords: as shown now
const meshBuffer = gl.createBuffer();
gl.bindBuffer(gl.ARRAY_BUFFER, meshBuffer);
gl.bufferData(gl.ARRAY_BUFFER, coords, gl.DYNAMIC_DRAW);
gl.enableVertexAttribArray(0);
gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
const triangles = new Uint32Array(bytes(DATA.triangles).buffer);
buffer(gl.ELEMENT_ARRAY_BUFFER, triangles);

// EDEM's cylinder sensors: triangles for the volume, their edges for the mesh, and the mass flow of each frame.
const sensorView = document.getElementById("sensorView");
const sensors = DATA.sensors.map((sensor, order) => {
  const axis = sensor.end.map((value, index) => value - sensor.start[index]), length = Math.hypot(...axis);
  const along = axis.map(value => value / length), helper = Math.abs(along[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
  const cross = (first, second) => [first[1] * second[2] - first[2] * second[1], first[2] * second[0] - first[0] * second[2], first[0] * second[1] - first[1] * second[0]];
  let side = cross(along, helper);
  side = side.map(value => value / Math.hypot(...side));
  const other = cross(along, side), ends = [sensor.start, sensor.end], triangles = [], edges = [];
  const rim = (end, step) => ends[end].map((value, index) => value + sensor.radius[end] *
    (Math.cos(2 * Math.PI * step / sensor.segments) * side[index] + Math.sin(2 * Math.PI * step / sensor.segments) * other[index]));
  for (let step = 0; step < sensor.segments; step++)
    for (const corners of [[rim(0, step), rim(0, step + 1), rim(1, step)], [rim(1, step), rim(0, step + 1), rim(1, step + 1)],
        [ends[0], rim(0, step + 1), rim(0, step)], [ends[1], rim(1, step), rim(1, step + 1)]]) {
      triangles.push(...corners.flat());
      edges.push(...[0, 1, 1, 2, 2, 0].flatMap(corner => corners[corner]));
    }
  const [volume, mesh] = [triangles, edges].map(points => {
    const array = gl.createVertexArray();
    gl.bindVertexArray(array);
    buffer(gl.ARRAY_BUFFER, new Float32Array(points));
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    return {array, count: points.length / 3};
  });
  // reading and its history over the frames
  const box = document.getElementById("sensorReadings").appendChild(document.createElement("div"));
  const label = box.appendChild(document.createElement("div")), top = Math.max(...sensor.flow, 1e-9);
  const first = DATA.frames[0].time, duration = DATA.frames.at(-1).time - first || 1;
  const across = DATA.frames.map(frame => 220 * (frame.time - first) / duration);
  box.insertAdjacentHTML("beforeend", `<svg viewBox="0 0 220 40"><polyline fill="none" stroke="#d9730d" stroke-width="1.5" points="${
    sensor.flow.map((value, index) => across[index] + "," + (39 - 37 * value / top)).join(" ")}"/><line y1="0" y2="40" stroke="#333"/></svg>`);
  const leader = document.body.appendChild(document.createElement("div"));
  leader.className = "leader";
  leader.innerHTML = `<svg width="20" height="22"><path d="M0 22L20 4"/><circle cx="0" cy="22" r="2.5"/></svg><b>${order + 1}</b>`;
  const middle = sensor.start.map((value, axis) => (value + sensor.end[axis]) / 2);
  return {...sensor, volume, mesh, label, across, leader, middle, number: order + 1, cursor: box.querySelector("line")};
});
if (!sensors.length) document.getElementById("sensors").remove();

const low = DATA.origin, span = DATA.span;
const center = low.map((value, axis) => value + span[axis] / 2);
const radius = Math.hypot(...span) / 2 || 1;
const dot = (first, second) => first[0] * second[0] + first[1] * second[1] + first[2] * second[2];
// The ground is where gravity points (+Z up without it); the front is seen from +X, or +Y if gravity is along X.
const gravity = DATA.gravity ?? null;
const SKY = gravity ? gravity.map(value => -value / Math.hypot(...gravity)) : [0, 0, 1];
const ahead = Math.abs(SKY[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
const flat = ahead.map((value, axis) => value - SKY[axis] * dot(ahead, SKY));
const FRONT = flat.map(value => value / Math.hypot(...flat));
const SIDE = [SKY[1] * FRONT[2] - SKY[2] * FRONT[1], SKY[2] * FRONT[0] - SKY[0] * FRONT[2], SKY[0] * FRONT[1] - SKY[1] * FRONT[0]];
if (gravity) {
  document.getElementById("gravity").removeAttribute("hidden");
  document.querySelector("#gravity text").textContent = "g " + Math.hypot(...gravity).toLocaleString("pt-BR", {maximumFractionDigits: 2}) + " m/s²";
}
let right = [...SIDE], up = [...SKY], back = [...FRONT], target = [...center], halfHeight = 1, cube, pending = false, fitted = false;

// Half height that fits the particle bounding box in the current view.
function fitHeight() {
  const reach = axis => span.reduce((sum, size, index) => sum + Math.abs(axis[index]) * size / 2, 0);
  return 1.1 * Math.max(reach(up), reach(right) * canvas.clientHeight / canvas.clientWidth) || 1;
}

function render() {
  pending = false;
  if (!fitted || !current) return;
  const width = Math.round(canvas.clientWidth * devicePixelRatio), height = Math.round(canvas.clientHeight * devicePixelRatio);
  if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
  const fraction = current.until ? elapsed / (current.until - current.time) : 0;
  // Moving equipment: the shown frame's 3x4 pose, plus that fraction of the screw motion (turn about an axis and slide
  // along it) to the next one. A turn over 180° between saved frames looks like the shorter one the other way.
  if (DATA.moving.length && posed !== shown + fraction) {
    posed = shown + fraction;
    for (const part of DATA.moving) {
      const from = part.poses[shown], to = part.poses[shown + 1] ?? from;
      const turn = [0, 1, 2].map(row => [0, 1, 2].map(column => [0, 1, 2].reduce((sum, inner) => sum + to[4 * row + inner] * from[4 * column + inner], 0)));
      const shift = [0, 1, 2].map(row => to[4 * row + 3] - dot(turn[row], [from[3], from[7], from[11]]));
      const skew = [turn[2][1] - turn[1][2], turn[0][2] - turn[2][0], turn[1][0] - turn[0][1]];
      const sine = Math.hypot(...skew) / 2, cosine = (turn[0][0] + turn[1][1] + turn[2][2] - 1) / 2;
      let axis = [0, 0, 1], angle = 0, slide = shift, pivot = [0, 0, 0];
      if (sine > 1e-6) {
        axis = skew.map(value => value / (2 * sine));
        angle = Math.atan2(sine, cosine);
        slide = axis.map(value => value * dot(shift, axis));
        const [first, second, third] = shift.map((value, index) => value - slide[index]), cot = 1 / Math.tan(angle / 2);
        pivot = [(first + cot * (axis[1] * third - axis[2] * second)) / 2, (second + cot * (axis[2] * first - axis[0] * third)) / 2,
          (third + cot * (axis[0] * second - axis[1] * first)) / 2];
      } else if (cosine < 0) slide = [0, 0, 0];  // exactly half a turn: no way to know which way, hold
      const columns = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(unit => rotate(unit, axis, fraction * angle));
      const matrix = [0, 1, 2].flatMap(row => [0, 1, 2, 3].map(column => columns.reduce((sum, turned, inner) => sum + turned[row] * from[4 * inner + column], 0) +
        (column < 3 ? 0 : pivot[row] - columns.reduce((sum, turned, inner) => sum + turned[row] * pivot[inner], 0) + slide[row] * fraction)));
      for (let start = 3 * part.first; start < 3 * (part.first + part.count); start += 3)
        for (let row = 0; row < 3; row++)
          coords[start + row] = matrix[4 * row] * meshBase[start] + matrix[4 * row + 1] * meshBase[start + 1] +
            matrix[4 * row + 2] * meshBase[start + 2] + matrix[4 * row + 3];
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, meshBuffer);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, coords);
  }
  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(0.957, 0.961, 0.969, 1);
  gl.enable(gl.DEPTH_TEST);
  gl.depthMask(true);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  const uniforms = active => {
    gl.useProgram(active);
    const at = name => gl.getUniformLocation(active, name);
    for (const [name, value] of Object.entries({right, up, back, target})) gl.uniform3fv(at(name), value);
    gl.uniform1f(at("halfHeight"), halfHeight);
    gl.uniform1f(at("aspect"), canvas.width / canvas.height);
    gl.uniform1f(at("depth"), DATA.depth);
    gl.uniform1i(at("cutCount"), planes.length);
    if (planes.length) gl.uniform4fv(at("cuts"), planes.flatMap(({normal, offset, side}) => [...normal.map(value => side * value), side * offset]));
    return at;
  };
  gl.disable(gl.BLEND);
  let at = uniforms(moving ? flatProgram : particleProgram);
  gl.uniform3fv(at("origin"), current.origin);
  gl.uniform3fv(at("span"), current.span);
  gl.uniform1f(at("maxRadius"), current.maxRadius);
  gl.uniform1f(at("speedMax"), speedMax);
  gl.uniform1f(at("canvasHeight"), canvas.height);
  gl.bindVertexArray(particleArray);
  const every = moving ? 2 : 1;  // neighbours are stored together: every 2nd particle is a fairly even sample
  gl.bindBuffer(gl.ARRAY_BUFFER, current.buffer);
  gl.vertexAttribPointer(0, 3, gl.UNSIGNED_SHORT, true, 8 * every, 0);
  gl.vertexAttribPointer(1, 2, gl.UNSIGNED_BYTE, true, 8 * every, 6);
  gl.bindBuffer(gl.ARRAY_BUFFER, current.motionBuffer);
  gl.vertexAttribPointer(2, 3, gl.SHORT, false, 18 * every, 0);
  gl.vertexAttribPointer(3, 3, gl.SHORT, false, 18 * every, 6);
  gl.vertexAttribPointer(4, 3, gl.SHORT, false, 18 * every, 12);
  gl.uniform1f(at("duration"), current.until ? current.until - current.time : 0);
  gl.uniform3fv(at("boxLow"), DATA.origin.map(value => value - 0.01));  // 1 cm: the position rounding
  gl.uniform3fv(at("boxHigh"), DATA.origin.map((value, axis) => value + DATA.span[axis] + 0.01));
  gl.uniform1f(at("fraction"), fraction);
  gl.uniform1f(at("straight"), document.getElementById("straight").value);
  gl.uniform1f(at("grow"), moving ? 1.3 : 1);
  gl.drawArrays(gl.POINTS, 0, Math.floor(current.count / every));
  if (document.getElementById("mesh").checked) {
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    at = uniforms(meshProgram);
    gl.bindVertexArray(meshArray);
    for (const group of [...groups].sort((first, second) => second.opacity.value - first.opacity.value)) {  // opaque ones first
      const opacity = group.opacity.value / 100;
      if (!opacity) continue;
      gl.depthMask(opacity === 1);
      gl.uniform1f(at("opacity"), opacity);
      gl.uniform3fv(at("tint"), [1, 3, 5].map(start => parseInt(group.color.value.slice(start, start + 2), 16) / 255));
      gl.drawElements(gl.TRIANGLES, group.count, gl.UNSIGNED_INT, 4 * group.first);
    }
  }
  if (sensors.length && sensorView.value) {
    const wire = sensorView.value === "mesh";
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    at = uniforms(meshProgram);
    gl.uniform1i(at("cutCount"), 0);  // sensors are not cut
    gl.uniform1i(at("wire"), wire);
    gl.uniform1f(at("opacity"), document.getElementById("sensorOpacity").value / 100);
    gl.uniform3f(at("tint"), 0.95, 0.55, 0.05);
    for (const sensor of sensors) {
      const shape = wire ? sensor.mesh : sensor.volume;
      gl.bindVertexArray(shape.array);
      gl.drawArrays(wire ? gl.LINES : gl.TRIANGLES, 0, shape.count);
    }
    gl.uniform1i(at("wire"), false);
  }
  if (planes.length) {  // their rectangles, never cut
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    at = uniforms(meshProgram);
    gl.uniform1i(at("cutCount"), 0);
    gl.uniform1i(at("wire"), true);  // flat colour
    gl.uniform3f(at("tint"), 0.11, 0.44, 0.88);
    gl.bindVertexArray(planeArray);
    gl.bindBuffer(gl.ARRAY_BUFFER, planeBuffer);
    for (const plane of planes) {
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(corners(plane).flat()), gl.DYNAMIC_DRAW);
      for (const [shape, opacity] of [[gl.TRIANGLE_FAN, 0.07], [gl.LINE_LOOP, 0.9]]) {
        gl.uniform1f(at("opacity"), opacity);
        gl.drawArrays(shape, 0, 4);
      }
      const [x, y] = screenNormal(plane);  // the handle's arrow follows the normal, as dragged
      plane.handle.firstElementChild.style.transform = `rotate(${Math.hypot(x, y) > 0.2 ? Math.atan2(x, -y) : 0}rad)`;
    }
    gl.uniform1i(at("wire"), false);
  }
  for (const sensor of sensors) sensor.leader.hidden = !sensorView.value;
  for (const {point, element} of [...notes, ...sensors.map(sensor => ({point: sensor.middle, element: sensor.leader})),
      ...planes.map(plane => ({point: onPlane(plane, plane.anchor), element: plane.handle}))]) {
    const offset = point.map((value, axis) => value - target[axis]);
    element.style.left = (dot(offset, right) / (halfHeight * canvas.width / canvas.height) + 1) / 2 * canvas.clientWidth + "px";
    element.style.top = (1 - dot(offset, up) / halfHeight) / 2 * canvas.clientHeight + "px";
  }
  if (gravity) {  // as seen: shorter the more it points towards or away from the viewer
    const [x, y] = [dot(SKY, right), -dot(SKY, up)].map(value => -value), length = Math.hypot(x, y);
    const tip = [32 * x, 32 * y], head = side => [tip[0] - 9 * (x + side * y * 0.7) / length, tip[1] - 9 * (y - side * x * 0.7) / length];
    document.getElementById("gravityArrow").setAttribute("d", length > 0.15 ? `M0 0L${tip}M${head(1)}L${tip}L${head(-1)}` : "");
  }
  saveButton.hidden = !notes.length && !unsaved;
  document.getElementById("notesToggle").hidden = !notes.length;
  cube.update();
}
let moving = false, settle;  // "moving" lasts until 200 ms without a redraw
function redraw() {
  moving = true;
  clearTimeout(settle);
  settle = setTimeout(() => { moving = false; requestAnimationFrame(render); }, 200);
  if (!pending) { pending = true; requestAnimationFrame(render); }
}

// Section planes: {normal, offset along it, side: 1 keeps what is behind the normal, -1 what is ahead, anchor: of the handle}.
const planes = [];
let planeNumber = 0;
const planeArray = gl.createVertexArray(), planeBuffer = gl.createBuffer();
gl.bindVertexArray(planeArray);
gl.bindBuffer(gl.ARRAY_BUFFER, planeBuffer);
gl.enableVertexAttribArray(0);
gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
const boundsLow = [...low], boundsHigh = low.map((value, axis) => value + span[axis]);  // particles and equipment
for (let index = 0; index < meshBase.length; index++) {
  boundsLow[index % 3] = Math.min(boundsLow[index % 3], meshBase[index]);
  boundsHigh[index % 3] = Math.max(boundsHigh[index % 3], meshBase[index]);
}
const onPlane = (plane, point) => point.map((value, axis) => value + plane.normal[axis] * (plane.offset - dot(point, plane.normal)));
const isCut = point => planes.some(plane => plane.side * (dot(point, plane.normal) - plane.offset) > 0);
const screenNormal = plane => [dot(plane.normal, right), -dot(plane.normal, up)];
function toScreen(point) {
  const offset = point.map((value, axis) => value - target[axis]), scale = canvas.clientHeight / (2 * halfHeight);
  return [canvas.clientWidth / 2 + dot(offset, right) * scale, canvas.clientHeight / 2 - dot(offset, up) * scale];
}
function corners(plane) {  // a rectangle covering the model
  const [x, y, z] = plane.normal, helper = Math.abs(z) < 0.9 ? [0, 0, 1] : [1, 0, 0];
  let first = [y * helper[2] - z * helper[1], z * helper[0] - x * helper[2], x * helper[1] - y * helper[0]];
  first = first.map(value => value / Math.hypot(...first));
  const second = [y * first[2] - z * first[1], z * first[0] - x * first[2], x * first[1] - y * first[0]];
  const middle = onPlane(plane, boundsLow.map((value, axis) => (value + boundsHigh[axis]) / 2));
  const [a, b] = [first, second].map(tangent => 0.525 * tangent.reduce((sum, value, axis) => sum + Math.abs(value) * (boundsHigh[axis] - boundsLow[axis]), 0));
  return [[-a, -b], [a, -b], [a, b], [-a, b]].map(([across, along]) => middle.map((value, axis) => value + first[axis] * across + second[axis] * along));
}
function dragPlane(plane, moveX, moveY) {  // pixels moved by the pointer
  const [x, y] = screenNormal(plane), length = x * x + y * y;
  // normal (almost) towards the viewer: drag up and down
  const pixels = length > 0.03 ? (moveX * x + moveY * y) / length : -moveY;
  plane.offset += pixels * 2 * halfHeight / canvas.clientHeight;
  redraw();
}
function addPlane(normal, point) {
  const plane = {normal: [...normal], offset: dot(point, normal), side: 1, anchor: point};
  planes.push(plane);
  const handle = plane.handle = document.body.appendChild(document.createElement("div")), number = ++planeNumber;
  handle.className = "planeHandle";
  handle.title = "Arraste para mover o plano";
  handle.innerHTML = `<svg width="22" height="22" viewBox="-11 -11 22 22"><path d="M0-9L5-3H1.500V3H5L0 9L-5 3H-1.500V-3H-5Z"/></svg><b>${number}</b>`;
  let from = null;
  handle.addEventListener("pointerdown", event => {
    if (event.button) return;
    from = [event.clientX, event.clientY];
    handle.setPointerCapture(event.pointerId);
    event.preventDefault();
  });
  handle.addEventListener("pointermove", event => {
    if (!from) return;
    dragPlane(plane, event.clientX - from[0], event.clientY - from[1]);
    from = [event.clientX, event.clientY];
  });
  handle.addEventListener("lostpointercapture", () => from = null);
  handle.addEventListener("contextmenu", event => event.preventDefault());
  const row = document.getElementById("planeList").appendChild(document.createElement("div"));
  row.innerHTML = `<span>Plano ${number}</span><button>Deletar</button> | <button>Inverter</button>`;
  const [remove, invert] = row.querySelectorAll("button");
  remove.addEventListener("click", () => {
    planes.splice(planes.indexOf(plane), 1);
    handle.remove();
    row.remove();
    document.getElementById("planeAdd").disabled = false;
    document.getElementById("planes").hidden = !planes.length;
    redraw();
  });
  invert.addEventListener("click", () => { plane.side = -plane.side; redraw(); });
  document.getElementById("planes").hidden = false;
  document.getElementById("planeAdd").disabled = planes.length >= 16;  // the shaders' limit
  redraw();
}

cube = createViewCube({
  frame: () => [SIDE, SKY, FRONT],
  getCamera: () => [right, up, back],
  setCamera: (newRight, newUp, newBack) => { right = [...newRight]; up = [...newUp]; back = [...newBack]; redraw(); },
  startFit: () => {
    const fromTarget = [...target], fromHeight = halfHeight;
    return amount => {
      target = fromTarget.map((value, axis) => value + (center[axis] - value) * amount);
      halfHeight = fromHeight + (fitHeight() - fromHeight) * amount;
      redraw();
    };
  },
  text: {faces: ["FRENTE", "TRÁS", "DIREITA", "ESQUERDA", "TOPO", "BASE"],
         home: "Vista inicial", goHome: "Ir para a vista inicial", setHome: "Definir vista atual como inicial",
         turn: "Girar 90°", rollLeft: "Rolar para a esquerda", rollRight: "Rolar para a direita"},
});

// Rodrigues rotation of a vector around a unit axis.
function rotate(vector, axis, angle) {
  const cos = Math.cos(angle), sin = Math.sin(angle), along = dot(vector, axis) * (1 - cos);
  const cross = [axis[1] * vector[2] - axis[2] * vector[1], axis[2] * vector[0] - axis[0] * vector[2], axis[0] * vector[1] - axis[1] * vector[0]];
  return vector.map((value, index) => value * cos + cross[index] * sin + axis[index] * along);
}
function orbit(yaw, pitch) {
  [right, up, back] = [right, up, back].map(vector => rotate(vector, SKY, yaw));
  [up, back] = [up, back].map(vector => rotate(vector, right, pitch));
  redraw();
}

// Notes: {point: [x, y, z], text}, stored in the #notes script so that they travel with the file.
const notes = JSON.parse(document.getElementById("notes").textContent);
let unsaved = false, confirmNote, saveButton = document.getElementById("save");
const editor = document.getElementById("noteEditor"), area = editor.querySelector("textarea"), menu = document.getElementById("menu");
function editNote(text, confirmText) {  // in-page editor: prompt() does not work in embedded viewers (Teams)
  confirmNote = confirmText;
  area.value = text;
  editor.hidden = false;
  area.focus();
}
document.getElementById("noteOk").addEventListener("click", () => { editor.hidden = true; confirmNote(area.value.trim()); });
document.getElementById("noteCancel").addEventListener("click", () => editor.hidden = true);
area.addEventListener("keydown", event => {
  if (event.key === "Escape") editor.hidden = true;
  if (event.key === "Enter" && event.ctrlKey) document.getElementById("noteOk").click();
});
function showNote(note) {
  note.element = document.body.appendChild(document.createElement("div"));
  note.element.className = "note";
  note.element.title = "Clique para editar (texto vazio apaga)";
  note.element.textContent = note.text;
  note.element.addEventListener("click", () => editNote(note.text, text => {
    unsaved = true;
    note.text = note.element.textContent = text;
    if (!text) { note.element.remove(); notes.splice(notes.indexOf(note), 1); }
  }));
}
notes.forEach(showNote);

// Equipment point under the cursor nearest to the viewer, or null (the view is orthographic).
function pick(clientX, clientY) {
  const perPixel = 2 * halfHeight / canvas.clientHeight;
  const acrossX = (clientX - canvas.clientWidth / 2) * perPixel, acrossY = (canvas.clientHeight / 2 - clientY) * perPixel;
  let best = null, bestDepth = -Infinity;
  for (const group of groups) for (let first = group.first; group.opacity.value > 0 && first < group.first + group.count; first += 3) {
    const corners = [0, 1, 2].map(corner => Array.from(coords.subarray(3 * triangles[first + corner], 3 * triangles[first + corner] + 3)));
    const flat = corners.map(point => {
      const offset = point.map((value, axis) => value - target[axis]);
      return [dot(offset, right) - acrossX, dot(offset, up) - acrossY];
    });
    const areas = [0, 1, 2].map(corner => {
      const next = flat[(corner + 1) % 3], after = flat[(corner + 2) % 3];
      return next[0] * after[1] - next[1] * after[0];
    });
    const total = areas[0] + areas[1] + areas[2];
    if (!total || areas.some(area => area * total < 0)) continue;
    const point = [0, 1, 2].map(axis => areas.reduce((sum, area, corner) => sum + area * corners[corner][axis], 0) / total);
    const depth = dot(point, back);
    if (depth > bestDepth && !isCut(point)) { best = point; bestDepth = depth; }
  }
  return best;
}
function placeMenu(clientX, clientY, ...buttons) {  // shows the menu with only these buttons
  for (const button of menu.children) button.hidden = !buttons.includes(button.id);
  menu.hidden = false;
  menu.style.left = Math.min(clientX, innerWidth - menu.offsetWidth - 4) + "px";
  menu.style.top = Math.min(clientY, innerHeight - menu.offsetHeight - 4) + "px";
}
function setStart(index) {
  menu.hidden = true;
  start = index;
  const mark = document.getElementById("startMark");
  mark.hidden = !index;
  // 8px: half the thumb, whose centre travels that far inside the bar's ends
  mark.style.left = `calc(8px + (100% - 16px) * ${index / slider.max || 0})`;
}
slider.addEventListener("contextmenu", event => {
  event.preventDefault();
  const box = slider.getBoundingClientRect();
  const index = Math.round(Math.max(0, Math.min(1, (event.clientX - box.left - 8) / (box.width - 16))) * slider.max);
  const set = document.getElementById("startSet");
  set.textContent = "Iniciar reprodução em " + DATA.frames[index].time.toFixed(2).replace(".", ",") + " s";
  set.onclick = () => setStart(index);
  document.getElementById("startReset").onclick = () => setStart(0);
  placeMenu(event.clientX, event.clientY, "startSet", ...(start ? ["startReset"] : []));
});
function openMenu(clientX, clientY) {
  const point = document.getElementById("mesh").checked && pick(clientX, clientY);
  placeMenu(clientX, clientY, "planeAdd", ...(point ? ["noteAdd"] : []));
  document.getElementById("planeAdd").onclick = () => {
    menu.hidden = true;
    const perPixel = 2 * halfHeight / canvas.clientHeight;
    const across = (clientX - canvas.clientWidth / 2) * perPixel, above = (canvas.clientHeight / 2 - clientY) * perPixel;
    // through the equipment clicked, or else through the clicked spot at the depth of the view's centre
    const through = point || target.map((value, axis) => value + right[axis] * across + up[axis] * above);
    arrows.hidden = false;
    arrows.style.left = clientX + "px";
    arrows.style.top = clientY + "px";
    for (const [id, normal] of [["vertical", [...up]], ["horizontal", [...right]]])
      document.getElementById(id).onclick = () => { arrows.hidden = true; addPlane(normal, through); };
  };
  document.getElementById("noteAdd").onclick = () => {
    menu.hidden = true;
    editNote("", text => {
      if (!text) return;
      notes.push({point, text});
      showNotes(true);
      showNote(notes.at(-1));
      unsaved = true;
      redraw();
    });
  };
}
const arrows = document.getElementById("arrows");
addEventListener("pointerdown", event => {
  if (!menu.contains(event.target)) menu.hidden = true;
  if (!arrows.contains(event.target)) arrows.hidden = true;
}, true);

// 3Dconnexion SpaceMouse through the Gamepad API, no permission needed. Device axes: x right, y towards the user,
// z down, 3 to 5 the rotations; the model follows the cap.
let spaceMouseLastMove = -Infinity;
function pollSpaceMouse(previousTime) {
  requestAnimationFrame(frameTime => {
    const seconds = Math.max(0, Math.min(0.1, (frameTime - previousTime) / 1000));
    let gamepad;
    try { gamepad = Array.from(navigator.getGamepads()).find(pad => pad && /Vendor: 256f|Vendor: 046d Product: c6/i.test(pad.id) && pad.axes.length >= 6); }
    catch { return; }  // blocked when embedded (Teams)
    if (gamepad && gamepad.axes.some(value => value)) {
      const motion = gamepad.axes.map(value => 2 * value), turn = Math.hypot(motion[3], motion[4], motion[5]);  // 2 = sensitivity
      spaceMouseLastMove = performance.now();
      const travel = 2 * halfHeight * seconds;
      target = target.map((value, axis) => value - (right[axis] * motion[0] - up[axis] * motion[2]) * travel);
      halfHeight /= Math.exp(1.5 * motion[1] * seconds);
      if (turn) {
        const around = [0, 1, 2].map(axis => (right[axis] * motion[3] - up[axis] * motion[5] + back[axis] * motion[4]) / turn);
        [right, up, back] = [right, up, back].map(vector => rotate(vector, around, -2 * turn * seconds));
      }
      redraw();
    }
    pollSpaceMouse(frameTime);
  });
}
if (navigator.getGamepads) {
  pollSpaceMouse(performance.now());
  // the 3Dconnexion driver also sends scrolling to the browser, which would make the zoom jump
  addEventListener("wheel", event => {
    if (performance.now() - spaceMouseLastMove < 200) { event.preventDefault(); event.stopPropagation(); }
  }, {capture: true, passive: false});
}

// Overwrites this very file. A page cannot write to disk on its own: the first time, the user points at the file, and
// the browser keeps that handle (IndexedDB), so that later only its permission prompt may show up.
let file;
const settled = request => new Promise((resolve, reject) => {
  request.onsuccess = () => resolve(request.result);
  request.onerror = () => reject(request.error);
});
saveButton.addEventListener("click", async () => {
  if (!window.showOpenFilePicker) return alert("Para salvar as notas, abra o HTML no Chrome ou no Edge.");
  const json = JSON.stringify(notes.map(({point, text}) => ({point, text}))).replace(/</g, "\\u003c");
  const page = source.replace(/(<script type="application\/json" id="notes">)[\s\S]*?(<\/script>)/, (match, open, close) => open + json + close);
  const name = decodeURIComponent(location.pathname.split("/").pop());
  try {
    const opening = indexedDB.open("edem-preview");
    opening.onupgradeneeded = () => opening.result.createObjectStore("files");
    const database = await settled(opening);
    const files = () => database.transaction("files", "readwrite").objectStore("files");
    file ??= await settled(files().get(location.href));
    if (file && await file.requestPermission({mode: "readwrite"}) !== "granted") return;
    if (file) await file.getFile().catch(() => file = undefined);  // moved or deleted: pick again
    if (!file) {
      const [picked] = await showOpenFilePicker({types: [{description: "Página HTML", accept: {"text/html": [".html"]}}]});
      if (picked.name !== name) return alert("Escolha o próprio arquivo, " + name + ", para sobrescrevê-lo.");
      await settled(files().put(picked, location.href));
      file = picked;
    }
    const writer = await file.createWritable();
    await writer.write(page);
    await writer.close();
    unsaved = false;
    redraw();
    alert("Notas salvas.");
  } catch (error) {
    if (error.name !== "AbortError") alert("Não foi possível salvar: " + error.message);
  }
});
addEventListener("beforeunload", event => { if (unsaved) event.preventDefault(); });

let last = null, pressed = null, dragged = null;  // dragged: the plane under the pointer when pressed
function planeAt(x, y) {  // by the edges: inside them the drag still turns the view
  return planes.find(plane => {
    const points = corners(plane).map(toScreen);
    return points.some(([fromX, fromY], index) => {
      const [toX, toY] = points[(index + 1) % 4], alongX = toX - fromX, alongY = toY - fromY;
      const amount = Math.max(0, Math.min(1, ((x - fromX) * alongX + (y - fromY) * alongY) / (alongX * alongX + alongY * alongY || 1)));
      return Math.hypot(x - fromX - amount * alongX, y - fromY - amount * alongY) < 7;
    });
  });
}
canvas.addEventListener("contextmenu", event => event.preventDefault());
canvas.addEventListener("pointerdown", event => {
  last = pressed = [event.clientX, event.clientY];
  dragged = event.button === 0 && !event.shiftKey ? planeAt(...pressed) : null;
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointerup", event => {
  last = null;
  if (event.button === 2 && Math.hypot(event.clientX - pressed[0], event.clientY - pressed[1]) < 5) openMenu(event.clientX, event.clientY);
});
canvas.addEventListener("pointermove", event => {
  if (!last) { canvas.style.cursor = planeAt(event.clientX, event.clientY) ? "grab" : ""; return; }
  const moveX = event.clientX - last[0], moveY = event.clientY - last[1];
  last = [event.clientX, event.clientY];
  if (dragged) dragPlane(dragged, moveX, moveY);
  else if (event.buttons & 1 && !event.shiftKey) orbit(-moveX * 0.008, -moveY * 0.008);
  else {
    const perPixel = 2 * halfHeight / canvas.clientHeight;
    target = target.map((value, axis) => value - (right[axis] * moveX - up[axis] * moveY) * perPixel);
    redraw();
  }
});
canvas.addEventListener("wheel", event => {  // zoom keeping the point under the cursor still
  event.preventDefault();
  const factor = Math.exp(event.deltaY * 0.001), perPixel = 2 * halfHeight / canvas.clientHeight;
  const acrossX = (event.clientX - canvas.clientWidth / 2) * perPixel, acrossY = (canvas.clientHeight / 2 - event.clientY) * perPixel;
  target = target.map((value, axis) => value + (right[axis] * acrossX + up[axis] * acrossY) * (1 - factor));
  halfHeight *= factor;
  redraw();
}, {passive: false});
document.getElementById("mesh").addEventListener("input", redraw);
document.getElementById("straight").addEventListener("input", redraw);
sensorView.addEventListener("input", () => {  // the mesh lines need more opacity than the volume
  document.getElementById("sensorOpacity").value = sensorView.value === "mesh" ? 80 : 30;
  redraw();
});
document.getElementById("sensorOpacity")?.addEventListener("input", redraw);  // gone without sensors
// Legend: the speed painted red, DATA.top until edited.
const speedInput = document.getElementById("speedMax");
let speedMax = DATA.top;
speedInput.addEventListener("change", () => {
  const value = Number(speedInput.value.replace(",", "."));
  if (value > 0) speedMax = Math.min(value, __MAX_COLOR_SPEED__);
  const text = step => (step / 5 * speedMax).toLocaleString("pt-BR", {minimumFractionDigits: 1, maximumFractionDigits: 2});
  speedInput.value = text(5);  // the top number is the field
  for (const tick of speedInput.parentNode.querySelectorAll("span")) tick.remove();
  speedInput.insertAdjacentHTML("afterend", [4, 3, 2, 1, 0].map(step => "<span>" + text(step) + "</span>").join(""));
  redraw();
});
speedInput.dispatchEvent(new Event("change"));
speedInput.addEventListener("focus", () => speedInput.select());
const notesToggle = document.getElementById("notesToggle");
function showNotes(visible) {  // hiding is for looking only: they stay in the file
  document.body.classList.toggle("nonotes", !visible);
  notesToggle.textContent = visible ? "Esconder notas" : "Mostrar notas";
}
notesToggle.addEventListener("click", () => showNotes(document.body.classList.contains("nonotes")));
// Embedded (Teams): no file picker nor download.
if (window.self !== window.top) saveButton.replaceWith(saveButton = Object.assign(document.createElement("div"), {textContent: "Para salvar as notas, abra o HTML no navegador."}));

orbit(0.6, -0.4);
show(wanted).then(async () => {  // then all the others, so that playback does not wait
  const progress = document.getElementById("loading");
  for (let index = 0; index < DATA.frames.length; index++) {
    progress.textContent = "Carregando frames: " + index + "/" + DATA.frames.length;
    await load(index);
  }
  progress.textContent = "";
});
new ResizeObserver(() => {  // the frame may start with no size, so fit on the first real one
  if (!canvas.clientWidth || !canvas.clientHeight) return;
  if (!fitted) { halfHeight = fitHeight(); fitted = true; }
  redraw();
}).observe(canvas);
})();
</script></body></html>
"""

ctypes.windll.shcore.SetProcessDpiAwareness(1)
ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("EdemHelper.PreviaHTML")  # own taskbar icon
root = Tk()
root.withdraw()
root.iconphoto(True, PhotoImage(data=ICON))

try:
    import h5py
    import numpy as np
    from PIL import Image
except ImportError:
    messagebox.showerror(TITLE, "Esta ferramenta precisa do h5py e do Pillow.\nInstale com:  pip install h5py pillow")
    raise SystemExit

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;.=>?@^_`{|}~"  # see bytes() in PAGE

def fill_page(title: str, material: str, data_json: str) -> str:
    """The template with one export's content; title and material are HTML, data_json the DATA object."""
    return (PAGE.replace("__TITLE__", title)
            .replace("__ALPHABET__", ALPHABET).replace("__MATERIAL__", material)
            .replace("__VELOCITY_STEP__", str(VELOCITY_STEP)).replace("__MAX_COLOR_SPEED__", str(MAX_SPEED))
            .replace("__VELOCITY_LIMIT__", str(velocity_limit))
            .replace("__PLAYBACK_FPS__", str(PLAYBACK_FPS)).replace("__LINEAR_DIAMETERS__", str(LINEAR_DIAMETERS))
            .replace("__LINEAR_ANGLE__", str(LINEAR_ANGLE))
            .replace("__EQUIPMENT_COLOR__", EQUIPMENT_COLOR).replace("__EQUIPMENT_OPACITY__", str(EQUIPMENT_OPACITY))
            .replace("__DATA__", data_json))

def update_page(old: str) -> str:
    """An exported page rebuilt on the current template, keeping its frames, material table and notes."""
    global VELOCITY_STEP, MAX_SPEED, velocity_limit
    found = [re.search(pattern, old, re.DOTALL) for pattern in (
        r"<title>(.*?)</title>", r"<summary>Material das partículas</summary>(.*?)</details>", r'id="notes">(.*?)</script>',
        r"\(startLevel - 128\.0\) \* ([\d.e+-]+)", r"speedMax = Math\.min\(value, ([\d.e+-]+)\)", r"const DATA = (?=\{)")]
    if not all(found):
        raise ValueError("não é uma prévia criada por esta ferramenta, ou é de uma versão antiga demais")
    title, material, notes, step, top, data_start = found
    data_json = old[data_start.end():json.JSONDecoder().raw_decode(old, data_start.end())[1]]
    if '"velocityHigh"' not in data_json:
        raise ValueError("prévia de uma versão antiga demais: exporte o projeto de novo")
    VELOCITY_STEP, MAX_SPEED = float(step[1]), float(top[1])
    velocity_limit = round(MAX_SPEED / VELOCITY_STEP) + 1
    before, after = fill_page(title[1], material[1], data_json).split('id="notes">[]<', 1)
    return before + 'id="notes">' + notes[1] + "<" + after

last_dem_file = Path(os.environ["LOCALAPPDATA"]) / "Edem Helper" / "last_preview_dem.txt"  # the dialog starts in its folder
last_folder = Path(last_dem_file.read_text(encoding="utf-8")).parent if last_dem_file.is_file() else None
chosen = filedialog.askopenfilenames(title="Selecione o projeto do EDEM, ou uma ou mais prévias HTML para atualizar",
                                     filetypes=[("Projeto do EDEM ou prévia HTML", "*.dem *.html")],
                                     initialdir=last_folder if last_folder and last_folder.is_dir() else None)
if not chosen:
    raise SystemExit
chosen = [Path(name) for name in chosen]
dem = chosen[0]
last_dem_file.parent.mkdir(parents=True, exist_ok=True)
last_dem_file.write_text(str(dem), encoding="utf-8")
pages = [path for path in chosen if path.suffix.lower() == ".html"]
if pages:  # new interface, same data: no project needed
    if len(pages) < len(chosen):
        messagebox.showerror(TITLE, "O projeto .dem deve ser escolhido sozinho.")
        raise SystemExit
    replace = messagebox.askyesnocancel(TITLE, f"Substituir os arquivos originais ({len(pages)})?\n\n"
                                        "Não: escolher onde salvar cada prévia atualizada.", default="yes")
    if replace is None:
        raise SystemExit
    saved, failed = [], []
    for path in pages:
        try:
            page = update_page(path.read_text(encoding="utf-8"))
            output = path if replace else filedialog.asksaveasfilename(
                title="Salvar prévia atualizada como", initialdir=path.parent, initialfile=path.name,
                defaultextension=".html", filetypes=[("Página HTML", "*.html")])
            if output:  # written aside first: a failure does not destroy the page being replaced
                partial = Path(f"{output}.tmp")
                partial.write_text(page, encoding="utf-8")
                partial.replace(output)
                saved.append(output)
        except Exception as error:
            failed.append(f"{path.name}: {error}")
    if failed:
        messagebox.showerror(TITLE, f"Prévias atualizadas: {len(saved)}. Não foi possível atualizar:\n" + "\n".join(failed))
    if len(pages) == 1 and saved:
        os.startfile(saved[0])
    elif saved and not failed:
        messagebox.showinfo(TITLE, f"Prévias atualizadas: {len(saved)}.")
    raise SystemExit
data = dem.parent / f"{dem.stem}_data"
frames = sorted((int(p.stem) for p in data.glob("*.h5") if p.stem.isdigit()))
if not frames:
    messagebox.showerror(TITLE, f"Nenhum resultado encontrado em:\n{data}")
    raise SystemExit

# Mass flow sensors from EDEM Analyst's setup file (undocumented: Qt stream, checked with EDEM 2026). Cylinders only.
sensors, ignored = [], []
analyst = dem.with_suffix(".ess")
if analyst.is_file():
    utf16 = lambda words: words.encode("utf-16-be")
    for block in analyst.read_bytes().split(utf16("Primitive Mass Flow Sensor"))[1:]:
        name = block[4:4 + int.from_bytes(block[:4], "big")].decode("utf-16-be")
        shape = block.find(utf16("Cylinder"))
        after = block.find(utf16("Q1: "), shape) - 4  # the sensor's first query follows the shape
        if shape < 0 or after < 0:
            ignored.append(name)
            continue
        *values, segments = struct.unpack(">8dI", block[after - 80:after - 12])
        start, end, radius = np.array(values[:3]), np.array(values[3:6]), values[6:]
        if not (3 <= segments <= 1000 and min(radius) > 0 and np.linalg.norm(end - start) > 0):
            ignored.append(name)
            continue
        sensors.append({"name": name, "start": start.tolist(), "end": end.tolist(), "radius": radius, "segments": segments})
# by name, numbers inside it compared as numbers
sensors.sort(key=lambda sensor: [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", sensor["name"])])


def encode(data: bytes) -> str:
    """Base85 for the page, 7% smaller than base64. In numpy: base64.b85encode is slow Python."""
    padding = -len(data) % 4
    words = np.frombuffer(data + b"\0" * padding, ">u4").astype(np.uint32)
    digits = np.empty((len(words), 5), "u1")
    for place in range(4, -1, -1):
        words, digits[:, place] = np.divmod(words, 85)
    text = np.frombuffer(ALPHABET.encode(), "u1")[digits].tobytes()
    return text[:len(text) - padding].decode()

def read_frame(frame_number: int) -> dict | None:
    """One frame's particles, which of them are visible and where the equipment is."""
    positions, radii, kinds, velocities, identifiers, births = [], [], {}, [], [], []  # kinds: particle type id -> (count, sum of scale³, diameter)
    passing = [{} for _ in sensors]  # per sensor: particle type id -> sum of scale³ * speed along it / its length
    with h5py.File(data / f"{frame_number}.h5", "r") as frame:
        timestep = next(iter(frame["TimestepData"].values()))
        time = float(timestep.attrs["time"])
        setup_index = int(timestep.attrs["creatordata index"])
        for type_id, particle_type in timestep["ParticleTypes"].items():
            if "position" not in particle_type or not len(particle_type["position"]):
                continue
            spheres = particle_type["spheres"][()]
            # shortcut: one sphere per particle (bounding radius); draw every sphere if clumps must look real.
            type_radius = max(np.linalg.norm(s["pos"]) + s["physicalRadius"] for s in spheres)
            positions.append(particle_type["position"][()])
            velocities.append(particle_type["velocity"][()])
            births.append(particle_type["creation time"][()].ravel())
            identifiers.append(particle_type["ids"][()].ravel().astype(np.int64) + int(type_id) * 10**10)
            radii.append(type_radius * particle_type["scale"][()])
            scales = particle_type["scale"][()]
            kinds[type_id] = (len(scales), float((scales ** 3).sum()), 2 * type_radius)
            for sensor, sums in zip(sensors, passing):
                axis = np.subtract(sensor["end"], sensor["start"])
                length = np.linalg.norm(axis)
                axis /= length
                offset = positions[-1] - sensor["start"]
                along = offset @ axis
                limit = sensor["radius"][0] + (sensor["radius"][1] - sensor["radius"][0]) * along / length
                inside = (along >= 0) & (along <= length) & (np.linalg.norm(offset - along[:, None] * axis, axis=1) <= limit)
                sums[type_id] = float((scales.ravel()[inside] ** 3 * (velocities[-1][inside] @ axis)).sum() / length)
        transforms = {name: group["global transform"][()] for name, group in timestep["GeometryGroups"].items()}
    if not positions:  # e.g. the initial state
        return None
    position = np.concatenate(positions)
    radius = np.concatenate(radii)
    identifier, velocity, birth = np.concatenate(identifiers), np.concatenate(velocities), np.concatenate(births)
    # Drop buried particles (their grid cell has all 6 neighbour cells occupied): invisible from outside.
    grid = np.floor((position - position.min(0)) / (2.4 * np.median(radius))).astype(np.int64) + 1
    shape = grid.max(0) + 2
    keys = np.ravel_multi_index(grid.T, shape)
    by_key = np.argsort(keys)
    occupied, hidden, buried = keys[by_key], np.ones(len(keys), bool), np.empty(len(keys), bool)
    for step in (1, shape[2], shape[1] * shape[2]):
        for neighbour in (occupied + step, occupied - step):  # sorted: much faster to search
            hidden &= occupied[np.minimum(np.searchsorted(occupied, neighbour), len(occupied) - 1)] == neighbour
    buried[by_key] = hidden
    sorter = np.argsort(identifier)
    visible = np.flatnonzero(~buried)
    return {"number": frame_number, "time": time, "setup_index": setup_index, "kinds": kinds, "transforms": transforms, "position": position,
            "velocity": velocity, "radius": radius, "identifier": identifier, "birth": birth, "visible": visible, "passing": passing, "sorter": sorter, "sorted": identifier[sorter]}

def pack_frame(current: dict, following: dict | None, previous: dict | None) -> dict:
    """The page's data for one frame, its particles in their slots. Without "previous", all positions are stored whole."""
    order, origin, span, cells, levels = (current[name] for name in ("order", "origin", "span", "cells", "levels"))
    velocity, radius, identifier = (current[name][order] for name in ("velocity", "radius", "identifier"))
    if previous:
        # The continuing particles come first here: store how far each is from where the previous frame predicts it.
        continued = np.isin(previous["identifier"][previous["order"]], identifier)
        count = continued.sum()
        guess = (previous["origin"] + previous["cells"][continued] * previous["span"] / 65535
                 + (previous["levels"][continued].astype(float) - 128 + levels[:count] - 128) * VELOCITY_STEP / 2 * (current["time"] - previous["time"]))
        difference = (cells[:count] - np.floor((guess - origin) / span * 65535 + 0.5).astype(np.int64) + 32768) % 65536 - 32768
        cells = cells.copy()
        cells[:count] = np.where(difference >= 0, 2 * difference, -2 * difference - 1)  # zigzag: small numbers for both signs
    width = math.isqrt(len(order) - 1) + 1
    images = {}
    for name, values in (("high", cells >> 8), ("low", cells & 255), ("velocity", levels & 255), ("velocityHigh", levels >> 8 & 255)):
        image = np.zeros((math.ceil(len(order) / width) * width, 3), "u1")
        image[:len(order)] = values
        file = io.BytesIO()
        Image.fromarray(image.reshape(-1, width, 3)).save(file, "WEBP", lossless=True, method=2)  # default 4: slower, same size
        images[name] = encode(file.getvalue())
    block = [np.rint(radius / radius.max() * 255).astype("u1")]
    if following:
        continues = np.isin(identifier, following["identifier"][following["order"]])
        # 2: buried in both frames around the gap, so not drawn during it. 3: still in the simulation but not recorded next
        # (too fast), so it holds its place: moved by its velocity it would overshoot and jump back
        gone = np.where(np.isin(identifier, following["identifier"]), 3, 0)
        block.append(np.where(continues, 1, np.where(np.isin(order, current["visible"]), gone, 2)).astype("u1"))
        new = following["order"][continues.sum():]
        born = following["birth"][new] - current["time"]
        # never 0: a new particle stays hidden on the paused frame, where its position is only an estimate
        moment = np.clip(np.rint(born / (following["time"] - current["time"]) * 255), 1, 255)
        # 255: not drawn in the gap, as buried or already there but too fast to be recorded
        shows = np.isin(new, following["visible"]) & ~np.isin(following["identifier"][new], current["identifier"])
        block.append(np.where(shows, moment, 255).astype("u1"))
    return {"time": current["time"], "total": len(current["position"]), "count": len(order), "origin": origin.tolist(),
            "span": span.tolist(), "maxRadius": float(radius.max()),
            "maxSpeed": min(float(np.linalg.norm(velocity, axis=1).max()) or 1.0, MAX_SPEED), "delta": previous is not None, **images,
            "block": encode(gzip.compress(np.concatenate(block).tobytes(), 6))}

def order_frame(current: dict | None, following: dict, upcoming: dict | None) -> None:
    """Gives "following" its particle slots and quantized values, from the frames before and after it."""
    # A particle keeps its place in the order from frame to frame; new ones go to the end, neighbours together
    # (Morton order). Stored: visible now, in the previous frame or in the next one (the page needs where those went
    # and where these come from).
    if KEEP_BURIED:
        following["visible"] = np.arange(len(following["position"]))
    identifier, position, sorter, ids = (following[name] for name in ("identifier", "position", "sorter", "sorted"))
    wanted, kept = np.zeros(len(ids), bool), np.zeros(0, np.int64)
    wanted[following["visible"]] = True
    for other in (current, upcoming):
        if other:
            at = np.minimum(np.searchsorted(ids, other["sorted"]), len(ids) - 1)  # both sorted: fast
            row = np.empty(len(at), np.int64)  # here, of each particle of the other frame; -1: not here
            row[other["sorter"]] = np.where(ids[at] == other["sorted"], sorter[at], -1)
            seen = row[other["visible"]]
            wanted[seen[seen >= 0]] = True
            if other is current:
                kept = row[other["order"]]
    speed = np.linalg.norm(following["velocity"], axis=1)
    drop = speed > MAX_SPEED  # too fast: not recorded
    if len(deleted_ids):
        at = np.minimum(np.searchsorted(deleted_ids, following["identifier"]), len(deleted_ids) - 1)
        drop |= (deleted_ids[at] == following["identifier"]) & (deleted_from[at] <= following["number"])
    if not drop[wanted].all():  # at least one stays: an empty frame cannot be packed
        wanted[drop] = False
    kept = kept[kept >= 0]
    kept = kept[wanted[kept]]
    wanted[kept] = False
    added = sorter[wanted[sorter]]  # new ones, by id
    cells = ((position[added] - position.min(0)) / (np.ptp(position, axis=0).max() or 1) * 65535).astype(np.uint64)
    morton = np.zeros(len(added), np.uint64)
    for axis in range(3):
        spread = cells[:, axis]
        for shift, mask in ((32, 0x1F00000000FFFF), (16, 0x1F0000FF0000FF), (8, 0x100F00F00F00F00F),
                            (4, 0x10C30C30C30C30C3), (2, 0x1249249249249249)):
            spread = (spread | spread << np.uint64(shift)) & np.uint64(mask)
        morton |= spread << np.uint64(axis)
    order = following["order"] = np.concatenate([kept, added[np.argsort(morton, kind="stable")]])
    # Quantized here, as the next frame's prediction needs this frame's stored values.
    following["origin"] = position[order].min(0)
    following["span"] = np.full(3, max(65535 * following["radius"][order].min() * POSITION_STEP, np.ptp(position[order], axis=0).max()))
    following["cells"] = np.rint((position[order] - following["origin"]) / following["span"] * 65535).astype("<u2")
    following["levels"] = (np.clip(np.rint(following["velocity"][order] / VELOCITY_STEP), -velocity_limit, velocity_limit) + 128).astype("<i2")

SPEED_BIN, SPEED_BINS = 0.1, 2001  # m/s; up to 200 m/s

@cache
def peak_speed(number: int) -> tuple[float, float, np.ndarray]:
    """99.5th percentile, maximum and histogram (SPEED_BIN wide, the last one open) of a frame's particle speeds."""
    with h5py.File(data / f"{number}.h5", "r") as frame:
        types = next(iter(frame["TimestepData"].values()))["ParticleTypes"].values()
        speeds = [np.linalg.norm(t["velocity"][()], axis=1) for t in types if "velocity" in t and len(t["velocity"])]
    if not speeds:
        return 0.0, 0.0, np.zeros(SPEED_BINS, np.int64)
    speeds = np.concatenate(speeds)
    counts = np.bincount(np.minimum(speeds / SPEED_BIN, SPEED_BINS - 1).astype(np.int64), minlength=SPEED_BINS)
    return float(np.percentile(speeds, 99.5)), float(speeds.max()), counts

def recorded_top(peaks: list, ceiling: float) -> float:
    """The fastest particle of these peak_speed results; if that is 2 m/s or more above their 99.5th percentile (strays
    falling through gaps), the percentile plus 0.5 m/s. At most the ceiling."""
    usual, fastest = (max(peak[part] for peak in peaks) for part in (0, 1))
    if fastest - usual >= 2:
        fastest = usual + 0.5
    return min(ceiling, math.ceil(10 * fastest) / 10) if fastest else ceiling

# Deleted particles (see EXPLODE_FACTOR): their identifiers, sorted, and the frame each one is gone from. Set on export.
deleted_ids, deleted_from = np.zeros(0, np.int64), np.zeros(0, np.int64)

def fast_particles(number: int) -> tuple[np.ndarray, np.ndarray]:
    """Identifiers (as in read_frame) and speeds of a frame's particles faster than the recorded maximum."""
    ids, speeds = [np.zeros(0, np.int64)], [np.zeros(0)]
    with h5py.File(data / f"{number}.h5", "r") as frame:
        for type_id, particle_type in next(iter(frame["TimestepData"].values()))["ParticleTypes"].items():
            if "velocity" in particle_type and len(particle_type["velocity"]):
                speed = np.linalg.norm(particle_type["velocity"][()], axis=1)
                fast = speed > MAX_SPEED
                ids.append(particle_type["ids"][()].ravel()[fast].astype(np.int64) + int(type_id) * 10**10)
                speeds.append(speed[fast])
    return np.concatenate(ids), np.concatenate(speeds)

def stuck_particles(wanted: np.ndarray, numbers: list) -> np.ndarray:
    """Those of these identifiers that moved less than EXPLODE_TRAVEL diameters between the last two frames they are in."""
    seen = {identifier: [] for identifier in wanted.tolist()}  # (position, diameter), the last first
    for number in reversed(numbers):
        if all(len(places) == 2 for places in seen.values()):
            break
        with h5py.File(data / f"{number}.h5", "r") as frame:
            for type_id, particle_type in next(iter(frame["TimestepData"].values()))["ParticleTypes"].items():
                if "position" not in particle_type or not len(particle_type["position"]):
                    continue
                ids = particle_type["ids"][()].ravel().astype(np.int64) + int(type_id) * 10**10
                rows = np.flatnonzero(np.isin(ids, wanted))
                if len(rows):
                    diameter = 2 * max(np.linalg.norm(s["pos"]) + s["physicalRadius"] for s in particle_type["spheres"][()])
                    positions, scales = particle_type["position"][()], particle_type["scale"][()].ravel()
                    for row in rows:
                        places = seen[int(ids[row])]
                        if len(places) < 2:
                            places.append((positions[row], diameter * scales[row]))
        window.update()
    return np.array([identifier for identifier, places in seen.items()  # in a single frame: did not move
                     if len(places) < 2 or np.linalg.norm(places[0][0] - places[1][0]) < EXPLODE_TRAVEL * places[0][1]], np.int64)

def read_gravity(paths: list) -> list | None:
    """The first non-zero vector stored under a name with "gravity" in these HDF5 files."""
    for path in paths:
        if not (path.is_file() and h5py.is_hdf5(path)):
            continue
        found = []
        def look(name, item):
            values = list(item.attrs.items())
            if isinstance(item, h5py.Dataset) and "grav" in name.rsplit("/", 1)[-1].lower():
                values.append((name, item[()]))
            for key, value in values:
                if "grav" in key.rsplit("/", 1)[-1].lower():
                    try:
                        vector = np.array(np.asarray(value).tolist(), float).ravel()
                    except (TypeError, ValueError):
                        continue
                    if len(vector) == 3 and np.isfinite(vector).all() and vector.any():
                        found.append(vector.tolist())
        with h5py.File(path, "r") as file:
            look("", file)
            file.visititems(look)
        if found:
            return found[0]
    return None

def set_velocity_scale(chosen: list, bits: int, ceiling: float) -> None:
    """Lowers the top speed to the chosen frames' (see recorded_top), so that the same bits give a finer step."""
    global MAX_SPEED, VELOCITY_STEP, velocity_limit
    MAX_SPEED = recorded_top([peak_speed(number) for number in chosen], ceiling)
    velocity_limit = min(2 ** (bits - 1) - 1, 32639)  # stored + 128 in an int16
    VELOCITY_STEP = MAX_SPEED / (velocity_limit - 1)  # one level of slack for the rounding

def estimate(settings: tuple) -> str:
    """Packs a few frames as the export will and scales their size to the whole selection."""
    global POSITION_STEP, KEYFRAME_INTERVAL, KEEP_BURIED
    POSITION_STEP, bits, ceiling, KEYFRAME_INTERVAL, first, last, every, KEEP_BURIED = settings
    chosen = [number for number in frames if first <= number <= last][::every]
    if not chosen:
        return "Nenhum frame no intervalo."
    groups = [chosen[max(0, min(len(chosen) - 3, len(chosen) * part // 6 - 1)):][:3] for part in (1, 3, 5)]
    sample = [number for group in groups for number in group]
    set_velocity_scale(sample, bits, ceiling)  # the export looks at every chosen frame
    for number in set(sampled) - set(sample):
        del sampled[number]
    sizes, counts, totals, steps, setup_index = [], [], [], [], None
    with ThreadPoolExecutor(WORKERS) as pool:  # as the export: reading and packing run in parallel
        missing = [number for number in dict.fromkeys(sample) if number not in sampled]
        sampled.update(zip(missing, pool.map(read_frame, missing)))
        jobs = []
        for group in groups:
            chain = [dict(sampled[number]) for number in group if sampled[number]]
            if not chain:
                continue
            for index, frame in enumerate(chain):
                order_frame(chain[index - 1] if index else None, frame, chain[index + 1] if index + 1 < len(chain) else None)
            index = min(1, len(chain) - 1)
            current, following = chain[index], chain[index + 1] if index + 1 < len(chain) else None
            jobs.append((current, [pool.submit(pack_frame, current, following, previous) for previous in (None, chain[0] if index else None)]))
        for current, packs in jobs:
            full, delta = (len(json.dumps(job.result())) for job in packs)
            sizes.append((full + (KEYFRAME_INTERVAL - 1) * delta) / KEYFRAME_INTERVAL)
            counts.append(len(current["order"]))
            totals.append(len(current["position"]))
            steps.append(float(current["span"][0]) / 65535 * 1000)
            setup_index = current["setup_index"]
    if not sizes:
        return "Os frames amostrados não têm partículas."
    with h5py.File(data / f"{setup_index}.h5", "r") as setup:
        meshes = sum(12 * len(group[name]) for group in setup[f"CreatorData/{setup_index}/GeometryGroups"].values()
                     for name in ("coords", "triangle nodes") if name in group)
    size = len(PAGE) + meshes * 1.25 + len(chosen) * sum(sizes) / len(sizes)
    decimal = lambda value, places: f"{value:,.{places}f}".translate(str.maketrans(",.", ".,"))
    diameters = sorted({round(1000 * diameter, 2) for number in sample if sampled[number] for _, _, diameter in sampled[number]["kinds"].values()})
    return (f"Diâmetro das partículas: {' / '.join(f'{diameter:g}'.replace('.', ',') for diameter in diameters)} mm\n"
            f"Tamanho estimado do HTML: {decimal(size / 1e6, 0)} MB\n"
            f"Número de Frames: {len(chosen)}\n"
            f"Partículas por frame: {decimal(sum(totals) / len(totals), 0)} ({decimal(sum(counts) / len(counts), 0)} gravadas)\n"
            f"Passo de posição: {decimal(max(steps), 2)} mm\n"
            f"Passo de velocidade: {decimal(VELOCITY_STEP, 4)} m/s\n"
            f"Velocidade na amostra: 99,5% até {decimal(max(peak_speed(n)[0] for n in sample), 1)} m/s, máxima {decimal(max(peak_speed(n)[1] for n in sample), 1)} m/s "
            f"(registrada até {decimal(MAX_SPEED, 1)} m/s)")

window = Toplevel(root)
window.title(TITLE)
window.resizable(False, False)
window.protocol("WM_DELETE_WINDOW", lambda: os._exit(0))  # without waiting for the estimate
form = ttk.Frame(window, padding=12)
form.pack()
position_choices = {"Baixa (arquivo menor)": 1.0, "Média": 0.5, "Alta (padrão)": 0.25, "Máxima": 0.125}
velocity_choices = {"4 (arquivo menor)": 4, "6": 6, "8 (padrão)": 8, "12": 12, "16": 16}
fields = []
for row, (label, value, choices) in enumerate((
        ("Resolução da posição", next(name for name, step in position_choices.items() if step == POSITION_STEP), position_choices),
        ("Bits para velocidade", next(name for name, bits in velocity_choices.items() if bits == VELOCITY_BITS), velocity_choices),
        ("Velocidade máxima registrada (m/s)", MAX_SPEED, None), ("Quadro completo a cada (frames)", KEYFRAME_INTERVAL, None),
        ("Primeiro frame", frames[0], None), ("Último frame", frames[-1], None), ("Usar 1 a cada N frames", 1, None))):
    ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=2)
    field = ttk.Combobox(form, values=list(choices), state="readonly", width=24) if choices else ttk.Entry(form, width=27)
    field.set(value) if choices else field.insert(0, str(value))
    field.grid(row=row, column=1, pady=2)
    fields.append(field)
keep_buried = BooleanVar(value=KEEP_BURIED)
ttk.Checkbutton(form, text="Gravar partículas enterradas, para cortes (arquivo maior)", variable=keep_buried).grid(
    row=len(fields), column=0, columnspan=2, sticky="w", pady=2)
summary = ttk.Label(form, text="Coletando estimativa...", justify="left", width=52)
summary.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="w", pady=8)
summary.bind("<Configure>", lambda event: summary.configure(wraplength=event.width))  # in real pixels, whatever the DPI
export = ttk.Button(form, text="Exportar", state="disabled")
export.grid(row=len(fields) + 2, column=1, sticky="e")

estimator, sampled, job, submitted, chosen_settings, ticks = ThreadPoolExecutor(1), {}, None, None, None, 0

# Speed distribution of every chosen frame, beside the form: bars per speed range and the cumulative line (Pareto).
scale = window.winfo_fpixels("1i") / 96
plot = Canvas(form, width=round(460 * scale), height=round(300 * scale), background="white", highlightthickness=0)
plot.grid(row=0, column=2, rowspan=len(fields) + 3, padx=(16, 0), sticky="n")
reader, reading, drawn, shown_speeds = ThreadPoolExecutor(1), {}, None, None  # shown_speeds: for the mouse readout
percent = lambda share: np.format_float_positional(100 * share, 3, fractional=False, trim="-").replace(".", ",") + "%"  # never 1e-05
metres = lambda speed: f"{speed:.1f}".replace(".", ",")

def draw_speeds(peaks: list, ceiling: float, total: int) -> None:
    global shown_speeds
    plot.delete("all")
    shown_speeds = None
    width, height = int(plot["width"]), int(plot["height"])
    left, right, top, bottom = 52 * scale, width - 40 * scale, 46 * scale, height - 36 * scale
    status = "" if len(peaks) == total else f" (lendo {len(peaks)} de {total} frames...)"
    plot.create_text(width / 2, 10 * scale, text="Velocidades das partículas" + status)
    counts = sum((peak[2] for peak in peaks), np.zeros(SPEED_BINS, np.int64))
    particles = int(counts.sum())
    if not particles:
        return
    used = int(np.flatnonzero(counts)[-1]) + 1
    per_bar = math.ceil(used / 60)  # bins in each bar
    bars = np.add.reduceat(counts[:used], np.arange(0, used, per_bar)) / particles
    across = lambda speed: left + (right - left) * speed / (len(bars) * per_bar * SPEED_BIN)
    lowest = math.floor(math.log10(bars[bars > 0].min()))  # bars on a log scale: the strays are a tiny share
    for power in range(lowest, 1):
        y = bottom - (bottom - top) * (power - lowest) / -lowest if lowest else bottom
        plot.create_line(left, y, right, y, fill="#e4e4e4")
        plot.create_text(left - 4 * scale, y, text=percent(10.0 ** power), anchor="e", font=("Segoe UI", 8))
    for index, share in enumerate(bars):
        if share:
            tall = (bottom - top) * (math.log10(share) - lowest) / -lowest if lowest else bottom - top
            plot.create_rectangle(across(index * per_bar * SPEED_BIN), bottom - max(tall, 2), across((index + 1) * per_bar * SPEED_BIN),
                                  bottom, fill="#7aa7e0", outline="")
    total_line = [point for index, share in enumerate(np.cumsum(bars))
                  for point in (across((index + 1) * per_bar * SPEED_BIN), bottom - (bottom - top) * share)]
    plot.create_line(left, bottom, *total_line, fill="#d9730d", width=2)
    for share in (0, 0.5, 1):
        plot.create_text(right + 4 * scale, bottom - (bottom - top) * share, text=percent(share), anchor="w", fill="#d9730d", font=("Segoe UI", 8))
    for part in range(6):
        speed = len(bars) * per_bar * SPEED_BIN * part / 5
        plot.create_text(across(speed), bottom + 10 * scale, text=metres(speed), font=("Segoe UI", 8))
    plot.create_text((left + right) / 2, height - 10 * scale, text="m/s   (barras: % por faixa, escala log; linha: % acumulada)", font=("Segoe UI", 8))
    limit = recorded_top(peaks, ceiling)
    above = counts[math.ceil(limit / SPEED_BIN - 1e-6):].sum() / particles
    fastest = max(peak[1] for peak in peaks)
    plot.create_text(width / 2, 27 * scale, fill="#c00", font=("Segoe UI", 8),
                     text=f"Limite {metres(limit)} m/s: {percent(above)} acima, não gravadas (máxima {metres(fastest)} m/s)")
    if across(limit) <= right:
        plot.create_line(across(limit), top, across(limit), bottom, fill="#c00", dash=(4, 3))
    shown_speeds = counts, particles, left, right, top, bottom, len(bars) * per_bar * SPEED_BIN

def read_out(event) -> None:
    """Under the mouse: the speed and how many particles are faster than it."""
    plot.delete("cursor")
    if not shown_speeds:
        return
    counts, particles, left, right, top, bottom, end = shown_speeds
    if not left <= event.x <= right:
        return
    speed = round((event.x - left) / (right - left) * end / SPEED_BIN) * SPEED_BIN
    above = counts[round(speed / SPEED_BIN):].sum() / particles
    plot.create_line(event.x, top, event.x, bottom, fill="#333", tags="cursor")
    label = plot.create_text(event.x + (-6 if event.x > (left + right) / 2 else 6), top + 8 * scale, tags="cursor", font=("Segoe UI", 9, "bold"),
                             anchor="e" if event.x > (left + right) / 2 else "w", text=f"acima de {metres(speed)} m/s: {percent(above)}")
    plot.tag_lower(plot.create_rectangle(plot.bbox(label), fill="white", outline="", tags="cursor"), label)

plot.bind("<Motion>", read_out)
plot.bind("<Leave>", lambda event: plot.delete("cursor"))

def watch_speeds(settings: tuple) -> None:
    """Reads the chosen frames in the background, one at a time, and redraws as they arrive."""
    global drawn
    ceiling, first, last, every = settings[2], *settings[4:7]
    chosen = [number for number in frames if first <= number <= last][::every]
    for number in list(reading):
        if number not in chosen and reading[number].cancel():
            del reading[number]
    for number in chosen:
        if number not in reading:
            reading[number] = reader.submit(peak_speed, number)
    ready = [number for number in chosen if reading[number].done() and not reading[number].exception()]
    state = ready, ceiling, len(chosen)
    if state != drawn:
        drawn = state
        draw_speeds([reading[number].result() for number in ready], ceiling, len(chosen))

def watch() -> None:
    """Every 300 ms: shows the finished estimate and starts another if the fields changed."""
    global job, submitted, chosen_settings, ticks
    ticks += 1
    try:
        position, velocity, speed, interval, first, last, every = (field.get().strip() for field in fields)
        settings = (position_choices[position], velocity_choices[velocity], float(speed.replace(",", ".")),
                    int(interval), int(first), int(last), int(every), keep_buried.get())
        if not (0 < settings[2] <= 500 and settings[3] > 0 and settings[6] > 0 and any(settings[4] <= n <= settings[5] for n in frames)):
            settings = None
    except ValueError:
        settings = None
    export["state"] = "normal" if settings else "disabled"
    chosen_settings = settings
    if not settings:
        summary["text"], submitted = "Valores inválidos.", None
    else:
        watch_speeds(settings)
        if settings != submitted and (job is None or job.done()):
            job, submitted = estimator.submit(estimate, settings), settings
        if settings != submitted or not job.done():
            summary["text"] = "Coletando estimativa" + "." * (ticks % 3 + 1)
        else:
            summary["text"] = f"Não foi possível estimar:\n{job.exception()}" if job.exception() else job.result()
    window.after(300, watch)

def confirm() -> None:
    global confirmed
    confirmed = chosen_settings
    window.destroy()

confirmed = None
export["command"] = confirm
watch()
window.wait_window()
output = filedialog.asksaveasfilename(title="Salvar prévia como", initialdir=dem.parent, initialfile=f"{dem.stem}.html",
                                      defaultextension=".html", filetypes=[("Página HTML", "*.html")])
if not output:
    os._exit(0)  # without waiting for the estimate
reader.shutdown(cancel_futures=True)
estimator.shutdown(cancel_futures=True)  # it writes the same settings: wait before setting them
POSITION_STEP, bits, ceiling, KEYFRAME_INTERVAL, first, last, every, KEEP_BURIED = confirmed
every_frame, frames = frames, [number for number in frames if first <= number <= last][::every]
set_velocity_scale(frames, bits, ceiling)

window = Toplevel(root)  # exporting all frames takes a while
window.title(TITLE)
window.resizable(False, False)
progress = ttk.Progressbar(window, length=320, maximum=len(frames))
progress.pack(padx=20, pady=20)
window.protocol("WM_DELETE_WINDOW", lambda: os._exit(0))  # closing the window cancels

try:
    # Exploded particles (see EXPLODE_FACTOR), looked for in all the results, chosen or not.
    progress["maximum"], found = len(every_frame), []
    for number in every_frame:
        found.append((*fast_particles(number), number))
        progress["value"] = len(found)
        window.update()
    ids = np.concatenate([frame_ids for frame_ids, speeds, number in found])
    speeds = np.concatenate([speeds for frame_ids, speeds, number in found])
    numbers = np.concatenate([np.full(len(frame_ids), number) for frame_ids, speeds, number in found])
    exploded = np.isin(ids, stuck_particles(np.unique(ids[speeds > EXPLODE_FACTOR * MAX_SPEED]), every_frame))
    deleted_ids, first_fast = np.unique(ids[exploded], return_index=True)  # the frames are in order
    deleted_from = numbers[exploded][first_fast]
    progress["maximum"], progress["value"] = len(frames), 0

    packed_frames, low, high, motions, passings = [], np.full(3, np.inf), np.full(3, -np.inf), [], []
    pool = ThreadPoolExecutor(WORKERS)  # numpy, gzip and WebP run outside Python's lock
    waiting, reads, jobs, current = deque(frames), deque(), [], None
    previous = upcoming = None  # upcoming: read, waiting for the one after it
    while waiting or reads or upcoming:
        while waiting and len(reads) < WORKERS:
            reads.append(pool.submit(read_frame, waiting.popleft()))
        arrived = reads.popleft().result() if reads else None
        if arrived or not (waiting or reads):  # frames without particles are skipped
            following, upcoming = upcoming, arrived
        else:
            following = None
        if following:
            order_frame(current, following, upcoming)
            if current:
                jobs.append(pool.submit(pack_frame, current, following, previous if len(jobs) % KEYFRAME_INTERVAL else None))
            if len(jobs) > WORKERS:
                jobs[-WORKERS - 1].result()  # packing must not fall behind reading
            previous, current = current, following
            motions.append(current["transforms"])
            passings.append(current["passing"])
            low = np.minimum(low, current["position"][current["order"]].min(0))  # recorded ones: strays don't stretch the box
            high = np.maximum(high, current["position"][current["order"]].max(0))
        progress["value"] = len(frames) - len(waiting) - len(reads)
        window.update()
    if current:
        jobs.append(pool.submit(pack_frame, current, None, previous if len(jobs) % KEYFRAME_INTERVAL else None))
    packed_frames = [job.result() for job in jobs]
    pool.shutdown()
    if not packed_frames:
        messagebox.showerror(TITLE, "Nenhum frame tem partículas.")
        raise SystemExit
    # Equipment shapes and material table: as in the last frame with particles.
    setup_index, transforms, kinds = current["setup_index"], motions[-1], current["kinds"]
    top_speed = max(frame["maxSpeed"] for frame in packed_frames)

    coords, faces_by_material, vertex_total = [], {}, 0
    moving, reached = [], []  # equipment that moves, and the extremes of where it goes
    with h5py.File(data / f"{setup_index}.h5", "r") as setup:
        creator = setup[f"CreatorData/{setup_index}"]
        flow = 0.0  # kg/s of the enabled mass generation factories
        for name, group in creator["GeometryGroups"].items():
            flow += sum(factory.attrs["creation rate"] for factory in group.get("Factories", {}).values()
                        if factory.attrs["enabled"] and factory.attrs["is mass generation"])
            if "coords" not in group:
                continue
            matrix = transforms.get(name, np.eye(4))
            vertices = group["coords"][()]
            poses = [other.get(name, matrix) for other in motions]
            if all(np.allclose(pose, matrix) for pose in poses):
                coords.append(vertices @ matrix[:3, :3].T + matrix[:3, 3])
            else:  # the page places it in each frame
                coords.append(vertices)
                moving.append({"first": vertex_total, "count": len(vertices), "poses": [pose[:3].ravel().tolist() for pose in poses]})
                for pose in poses:
                    placed = vertices @ pose[:3, :3].T + pose[:3, 3]
                    reached += [placed.min(0), placed.max(0)]
            material = group.attrs.get("material name", b"").decode() or "Sem material (virtual)"
            faces, names = faces_by_material.setdefault(material, ([], []))
            faces.append(group["triangle nodes"][()] + vertex_total)
            names.append(group.attrs["name"].decode())
            vertex_total += len(coords[-1])

        # Table with the particle materials of the frame and their contacts.
        properties = {row["name"].decode(): row for row in creator["Materials"][()]}
        number = lambda value: f"{value:g}".replace(".", ",")
        particle_info = ""
        for material in sorted({creator[f"ParticleTypes/{type_id}"].attrs["material name"].decode() for type_id in kinds}):
            ids = [type_id for type_id in kinds if creator[f"ParticleTypes/{type_id}"].attrs["material name"].decode() == material]
            total = sum(kinds[type_id][0] for type_id in ids)
            mass = sum(creator[f"ParticleTypes/{type_id}"].attrs["raw mass"] * kinds[type_id][1] for type_id in ids)
            diameters = " / ".join(number(round(1000 * kinds[type_id][2], 2)) for type_id in ids)
            row = properties[material]
            contacts = ""
            for contact in creator["Interactions"][()]:
                pair = contact["key"].decode().split("~")
                if material in pair:
                    other = pair[1] if pair[0] == material else pair[0]
                    contacts += (f"<tr><td>{html.escape(other)}</td><td>{number(contact['restitution'])}</td>"
                                 f"<td>{number(contact['staticFriction'])}</td><td>{number(contact['rollingFriction'])}</td></tr>")
            particle_info += (f"<p><b>{html.escape(material)}</b><br>Diâmetro: {diameters} mm<br>"
                              f"Densidade dos sólidos: {number(row['density'])} kg/m³<br>Poisson: {number(row['poisson'])}<br>"
                              f"Módulo de cisalhamento: {number(round(row['shearMod'] / 1e6, 2))} MPa<br>"
                              f"Massa no frame: {number(round(mass / 1000, 2))} t ({f'{total:,}'.replace(',', '.')} partículas)</p>"
                              f"<table><tr><th>Contato com</th><th>Restituição</th><th>Atrito estático</th><th>Atrito de rolamento</th></tr>{contacts}</table>")
        particle_info += f"<p>Vazão das fábricas: {number(round(flow * 3.6, 1))} t/h</p>"

        for number_of, sensor in enumerate(sensors):  # t/h
            sensor["flow"] = [abs(sum(total * creator[f"ParticleTypes/{type_id}"].attrs["raw mass"]
                                      for type_id, total in passing[number_of].items())) * 3.6 for passing in passings]

    triangles, groups, first = [], [], 0
    for material, (faces, names) in sorted(faces_by_material.items()):
        triangles += faces
        groups.append({"material": material, "geometries": names, "first": first, "count": 3 * sum(map(len, faces))})
        first += groups[-1]["count"]

    mesh = np.concatenate(coords) if coords else np.zeros((0, 3))
    faces = np.concatenate(triangles) if triangles else np.zeros((0, 3))
    gravity = read_gravity([data / f"{setup_index}.h5", dem, data / "0.h5"])
    payload = {
        "gravity": gravity, "groups": groups, "sensors": sensors, "moving": moving, "frames": packed_frames, "origin": low.tolist(), "span": np.maximum(high - low, 1e-9).tolist(),
        "top": max(1, round(top_speed)),  # rounded max of all frames, at most MAX_SPEED
        "depth": float(np.linalg.norm(np.ptp(np.concatenate([mesh, [low, high, *reached]]), axis=0))) * 4,
        "coords": encode(mesh.astype("<f4").tobytes()), "triangles": encode(faces.astype("<u4").tobytes()),
    }
    page = fill_page(html.escape(dem.stem), particle_info, json.dumps(payload).replace("<", "\\u003c"))
    Path(output).write_text(page, encoding="utf-8")
except Exception as error:
    messagebox.showerror(TITLE, f"Não foi possível criar a prévia:\n{error}")
    raise SystemExit
window.destroy()
if not gravity:
    messagebox.showwarning(TITLE, "Gravidade não encontrada no projeto: a prévia usa Z para cima, sem a seta.")
if ignored:
    messagebox.showwarning(TITLE, "Sensores ignorados (só os cilíndricos são suportados):\n" + "\n".join(ignored))

# With two graphics cards, browsers use the integrated one, far slower for this page: offer the Windows setting.
cards = 0
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}") as adapters:
    for index in range(winreg.QueryInfoKey(adapters)[0]):
        try:
            with winreg.OpenKey(adapters, winreg.EnumKey(adapters, index)) as adapter:
                cards += winreg.QueryValueEx(adapter, "MatchingDeviceId")[0].lower().startswith("pci\\")
        except OSError:
            pass  # not an adapter entry
browser, size = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
if cards > 1 and ctypes.windll.shlwapi.AssocQueryStringW(0, 2, ".html", "open", browser, ctypes.byref(size)) == 0:  # 2: executable
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\DirectX\UserGpuPreferences") as preferences:
        try:
            current = winreg.QueryValueEx(preferences, browser.value)[0]
        except FileNotFoundError:
            current = ""
        if "GpuPreference=2" not in current and messagebox.askyesno(TITLE,
                f"Este computador tem duas placas de vídeo, e o navegador ({Path(browser.value).name}) não está configurado "
                "para usar a mais rápida.\n\nConfigurar o Windows para usá-la (Alto desempenho)? Vale para tudo o que o "
                "navegador abrir, gasta mais bateria e exige fechar e abrir o navegador."):
            winreg.SetValueEx(preferences, browser.value, 0, winreg.REG_SZ, re.sub(r"GpuPreference=\d;", "", current) + "GpuPreference=2;")
os.startfile(output)
