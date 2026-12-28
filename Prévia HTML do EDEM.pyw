"""Export the last result frame of an EDEM project as a self-contained 3D HTML viewer."""
import base64
import ctypes
import gzip
import html
import json
import math
import os
from pathlib import Path
from tkinter import PhotoImage, Tk, filedialog, messagebox

TITLE = "Prévia HTML do EDEM"
ICON = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAABFElEQVR42u2bWw7DIAwEc/+T9RDchYr8BKFA7VR9ZHes+LuZEaYrRLaNoqhfV90fQ+hZW8PLS4jAS0tAgLOADDwSGAEEiAoohgJ26LFdNsNT+IsyNOGL8EpAgLOAT8AjgRFAgOZfoeYpUTle+BV8JCLf4wC1Ac26Aw2tjgH6/1fFCn6QoDcaEfhOgt7miABnARn4KPjtIjIjgABzAdY54FFrJglqROQGPesTUK2IvIIfJciNRgS+lyC3OSLAWUAGvrVkRGYEEGAuwDsHdGAReI2IvPqNE1CtiBwZMdnRyOwzkpsjApwFJJOmZkRmBBBgLsA+BySSYPawNHmfICrhCx9k1Xr5uDx5oyR69YZP8iiKot6sJ4AdusmdmSh7AAAAAElFTkSuQmCC"

PAGE = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>__TITLE__</title>
<style>
html,body{margin:0;height:100%;overflow:hidden;font:13px "Segoe UI",sans-serif;background:#f4f5f7;color:#222}
canvas{display:block;width:100%;height:100%;touch-action:none}
#info,#legend{position:absolute;left:12px;background:#fffc;border:1px solid #ccd;border-radius:6px;padding:8px 12px}
#info{top:12px}
#info details label{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:4px 0}
summary{cursor:pointer}
#legend{bottom:12px;display:flex;gap:8px;align-items:stretch}
#bar{width:16px;height:220px;background:linear-gradient(to top,#00f,#0ff,#0f0,#ff0,#f00)}
#ticks{display:flex;flex-direction:column;justify-content:space-between}
.viewcube{top:0;right:0}
.note{position:absolute;transform:translate(10px,-50%);background:#fff8c4;border:1px solid #333;border-radius:3px;padding:2px 6px;color:#000;font:12px monospace;white-space:pre;cursor:pointer}
.note::before{content:'';position:absolute;left:-13px;top:50%;width:6px;height:6px;margin-top:-3px;border-radius:50%;background:#333}
#menu,#noteEditor{position:absolute;z-index:6;background:#fff;border:1px solid #d9dde5;border-radius:6px;box-shadow:0 4px 14px #0006}
#menu{padding:4px}
#menu button{border:0;background:none;padding:4px 8px;font:12px "Segoe UI",sans-serif;cursor:pointer}
#menu button:hover{background:#e1e6ef}
#noteEditor{top:30%;left:50%;transform:translateX(-50%);padding:8px}
#noteEditor textarea{display:block;width:20em;margin-bottom:6px;font:inherit}
</style></head><body>
<canvas></canvas>
<div id="info"><b>__TITLE__</b><br>__SUBTITLE__<br><label><input type="checkbox" id="mesh" checked> Equipamentos</label> <button id="save">Salvar notas</button>
<details><summary>Aparência dos equipamentos</summary>
<label>Opacidade <input type="range" id="opacity" min="0" max="100" value="22"></label>
<label>Cor <input type="color" id="color" value="#999999"></label></details>
<small>Arrastar: girar · Roda: zoom · Botão direito: arrastar move, clicar no equipamento anota<br>Clique numa nota para editar (vazio apaga)</small></div>
<div id="legend"><div>Velocidade (m/s)<div style="display:flex;gap:8px;margin-top:6px"><div id="bar"></div><div id="ticks"></div></div></div></div>
<div id="menu" hidden><button id="noteAdd">Adicionar nota</button></div>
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
const bytes = text => Uint8Array.from(atob(text), letter => letter.charCodeAt(0));

for (let step = 5; step >= 0; step--)
  document.getElementById("ticks").insertAdjacentHTML("beforeend", "<span>" + (step / 5 * DATA.top).toFixed(1).replace(".", ",") + "</span>");

const HEAD = `#version 300 es
precision highp float;
`;
const CAMERA = `uniform vec3 right, up, back, target; uniform float halfHeight, aspect, depth;
vec4 project(vec3 point) {
  vec3 offset = point - target;
  return vec4(dot(offset, right) / (halfHeight * aspect), dot(offset, up) / halfHeight, -dot(offset, back) / depth, 1.0);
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

const particleProgram = program(`
layout(location = 0) in vec3 position; layout(location = 1) in vec2 speedRadius;
uniform vec3 origin, span; uniform float maxRadius, speedScale, canvasHeight;
out vec3 color;
void main() {
  gl_Position = project(origin + position * span);
  gl_PointSize = max(1.0, speedRadius.y * maxRadius * canvasHeight / halfHeight);
  float level = clamp(speedRadius.x * speedScale, 0.0, 1.0) * 4.0;
  color = clamp(vec3(level - 2.0, level < 3.0 ? level : 4.0 - level, 2.0 - level), 0.0, 1.0);
}`, `
in vec3 color; out vec4 pixel;
void main() {
  vec2 disc = gl_PointCoord * 2.0 - 1.0;
  float inside = 1.0 - dot(disc, disc);
  if (inside < 0.0) discard;
  pixel = vec4(color * (0.55 + 0.45 * sqrt(inside)), 1.0);
}`);

const meshProgram = program(`
layout(location = 0) in vec3 position; out vec3 world;
void main() { world = position; gl_Position = project(position); }`, `
in vec3 world; out vec4 pixel; uniform vec3 back, tint; uniform float opacity;
void main() {
  float light = abs(dot(normalize(cross(dFdx(world), dFdy(world))), back));
  pixel = vec4(tint * (0.6 + 0.7 * light), opacity);
}`);

function buffer(target, data) {
  gl.bindBuffer(target, gl.createBuffer());
  gl.bufferData(target, data, gl.STATIC_DRAW);
}
const particleArray = gl.createVertexArray();
gl.bindVertexArray(particleArray);
// Gzipped columns of the Morton-sorted particles: x, y, z (low and high bytes of the deltas), speed deltas, radius.
const stream = new Blob([bytes(DATA.particles)]).stream().pipeThrough(new DecompressionStream("gzip"));
const columns = new Uint8Array(await new Response(stream).arrayBuffer());
const particles = new Uint8Array(8 * DATA.count), words = new Uint16Array(particles.buffer);
for (let axis = 0; axis < 3; axis++)
  for (let index = 0, value = 0; index < DATA.count; index++) {
    value = (value + columns[2 * axis * DATA.count + index] + 256 * columns[(2 * axis + 1) * DATA.count + index]) & 65535;
    words[4 * index + axis] = value;
  }
for (let index = 0, speed = 0; index < DATA.count; index++) {
  speed = (speed + columns[6 * DATA.count + index]) & 255;
  particles[8 * index + 6] = speed;
  particles[8 * index + 7] = columns[7 * DATA.count + index];
}
buffer(gl.ARRAY_BUFFER, particles);  // 8 bytes: uint16 x, y, z, uint8 speed, uint8 radius
gl.enableVertexAttribArray(0);
gl.vertexAttribPointer(0, 3, gl.UNSIGNED_SHORT, true, 8, 0);
gl.enableVertexAttribArray(1);
gl.vertexAttribPointer(1, 2, gl.UNSIGNED_BYTE, true, 8, 6);

const meshArray = gl.createVertexArray();
gl.bindVertexArray(meshArray);
buffer(gl.ARRAY_BUFFER, new Float32Array(bytes(DATA.coords).buffer));
gl.enableVertexAttribArray(0);
gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
const triangles = new Uint32Array(bytes(DATA.triangles).buffer);
buffer(gl.ELEMENT_ARRAY_BUFFER, triangles);

const low = DATA.origin, span = DATA.span;
const center = low.map((value, axis) => value + span[axis] / 2);
const radius = Math.hypot(...span) / 2 || 1;
const dot = (first, second) => first[0] * second[0] + first[1] * second[1] + first[2] * second[2];
let right = [1, 0, 0], up = [0, 0, 1], back = [0, -1, 0], target = [...center], halfHeight = 1, cube, pending = false, fitted = false;

// Half height that fits the particle bounding box in the current view.
function fitHeight() {
  const reach = axis => span.reduce((sum, size, index) => sum + Math.abs(axis[index]) * size / 2, 0);
  return 1.1 * Math.max(reach(up), reach(right) * canvas.clientHeight / canvas.clientWidth) || 1;
}

function render() {
  pending = false;
  if (!fitted) return;
  canvas.width = canvas.clientWidth * devicePixelRatio;
  canvas.height = canvas.clientHeight * devicePixelRatio;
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
    return at;
  };
  gl.disable(gl.BLEND);
  let at = uniforms(particleProgram);
  gl.uniform3fv(at("origin"), low);
  gl.uniform3fv(at("span"), span);
  gl.uniform1f(at("maxRadius"), DATA.maxRadius);
  gl.uniform1f(at("speedScale"), DATA.maxSpeed / DATA.top);
  gl.uniform1f(at("canvasHeight"), canvas.height);
  gl.bindVertexArray(particleArray);
  gl.drawArrays(gl.POINTS, 0, DATA.count);
  if (document.getElementById("mesh").checked) {
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    const opacity = document.getElementById("opacity").value / 100, color = document.getElementById("color").value;
    gl.depthMask(opacity === 1);
    at = uniforms(meshProgram);
    gl.uniform1f(at("opacity"), opacity);
    gl.uniform3fv(at("tint"), [1, 3, 5].map(start => parseInt(color.slice(start, start + 2), 16) / 255));
    gl.bindVertexArray(meshArray);
    gl.drawElements(gl.TRIANGLES, triangles.length, gl.UNSIGNED_INT, 0);
  }
  for (const note of notes) {
    const offset = note.point.map((value, axis) => value - target[axis]);
    note.element.style.left = (dot(offset, right) / (halfHeight * canvas.width / canvas.height) + 1) / 2 * canvas.clientWidth + "px";
    note.element.style.top = (1 - dot(offset, up) / halfHeight) / 2 * canvas.clientHeight + "px";
  }
  cube.update();
}
function redraw() {
  if (!pending) { pending = true; requestAnimationFrame(render); }
}

cube = createViewCube({
  frame: () => [[1, 0, 0], [0, 0, 1], [0, -1, 0]],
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
  [right, up, back] = [right, up, back].map(vector => rotate(vector, [0, 0, 1], yaw));
  [up, back] = [up, back].map(vector => rotate(vector, right, pitch));
  redraw();
}

// Notes: {point: [x, y, z], text}, stored in the #notes script so that they travel with the file.
const notes = JSON.parse(document.getElementById("notes").textContent);
const coords = new Float32Array(bytes(DATA.coords).buffer);
let unsaved = false, confirmNote;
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
  for (let first = 0; first < triangles.length; first += 3) {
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
    if (depth > bestDepth) { best = point; bestDepth = depth; }
  }
  return best;
}
function openMenu(clientX, clientY) {
  const point = document.getElementById("mesh").checked && pick(clientX, clientY);
  if (!point) return;
  menu.hidden = false;
  menu.style.left = Math.min(clientX, innerWidth - menu.offsetWidth - 4) + "px";
  menu.style.top = Math.min(clientY, innerHeight - menu.offsetHeight - 4) + "px";
  document.getElementById("noteAdd").onclick = () => {
    menu.hidden = true;
    editNote("", text => {
      if (!text) return;
      notes.push({point, text});
      showNote(notes.at(-1));
      unsaved = true;
      redraw();
    });
  };
}
addEventListener("pointerdown", event => { if (!menu.contains(event.target)) menu.hidden = true; }, true);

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

let file = null;  // chosen on the first save, then overwritten without asking
document.getElementById("save").addEventListener("click", async () => {
  const json = JSON.stringify(notes.map(({point, text}) => ({point, text}))).replace(/</g, "\\u003c");
  const page = source.replace(/(<script type="application\/json" id="notes">)[\s\S]*?(<\/script>)/, (match, open, close) => open + json + close);
  const name = decodeURIComponent(location.pathname.split("/").pop());
  try {
    if (window.showSaveFilePicker) {
      file ??= await showSaveFilePicker({suggestedName: name, types: [{description: "Página HTML", accept: {"text/html": [".html"]}}]});
      const writer = await file.createWritable();
      await writer.write(page);
      await writer.close();
    } else {  // no file access (Firefox): download a copy
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([page], {type: "text/html"}));
      link.download = name;
      link.click();
    }
    unsaved = false;
  } catch (error) {
    if (error.name !== "AbortError") alert("Não foi possível salvar: " + error.message);
  }
});
addEventListener("beforeunload", event => { if (unsaved) event.preventDefault(); });

let last = null, pressed = null;
canvas.addEventListener("contextmenu", event => event.preventDefault());
canvas.addEventListener("pointerdown", event => { last = pressed = [event.clientX, event.clientY]; canvas.setPointerCapture(event.pointerId); });
canvas.addEventListener("pointerup", event => {
  last = null;
  if (event.button === 2 && Math.hypot(event.clientX - pressed[0], event.clientY - pressed[1]) < 5) openMenu(event.clientX, event.clientY);
});
canvas.addEventListener("pointermove", event => {
  if (!last) return;
  const moveX = event.clientX - last[0], moveY = event.clientY - last[1];
  last = [event.clientX, event.clientY];
  if (event.buttons & 1 && !event.shiftKey) orbit(-moveX * 0.008, -moveY * 0.008);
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
for (const id of ["mesh", "opacity", "color"]) document.getElementById(id).addEventListener("input", redraw);
// Embedded (Teams): no file picker nor download.
if (window.self !== window.top) document.getElementById("save").replaceWith("Para salvar as notas, abra o HTML no navegador.");

orbit(0.6, -0.4);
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
except ImportError:
    messagebox.showerror(TITLE, "Esta ferramenta precisa do h5py.\nInstale com:  pip install h5py")
    raise SystemExit

dem = filedialog.askopenfilename(title="Selecione o projeto do EDEM", filetypes=[("Projeto do EDEM", "*.dem")])
if not dem:
    raise SystemExit
dem = Path(dem)
data = dem.parent / f"{dem.stem}_data"
frames = sorted((int(p.stem) for p in data.glob("*.h5") if p.stem.isdigit()))
if not frames:
    messagebox.showerror(TITLE, f"Nenhum resultado encontrado em:\n{data}")
    raise SystemExit
output = filedialog.asksaveasfilename(title="Salvar prévia como", initialdir=dem.parent, initialfile=f"{dem.stem}.html",
                                      defaultextension=".html", filetypes=[("Página HTML", "*.html")])
if not output:
    raise SystemExit

try:
    positions, speeds, radii = [], [], []
    with h5py.File(data / f"{frames[-1]}.h5", "r") as frame:
        timestep = next(iter(frame["TimestepData"].values()))
        time = float(timestep.attrs["time"])
        setup_index = int(timestep.attrs["creatordata index"])
        for particle_type in timestep["ParticleTypes"].values():
            if "position" not in particle_type or not len(particle_type["position"]):
                continue
            spheres = particle_type["spheres"][()]
            # shortcut: one sphere per particle (bounding radius); draw every sphere if clumps must look real.
            type_radius = max(np.linalg.norm(s["pos"]) + s["physicalRadius"] for s in spheres)
            positions.append(particle_type["position"][()])
            speeds.append(np.linalg.norm(particle_type["velocity"][()], axis=1))
            radii.append(type_radius * particle_type["scale"][()])
        transforms = {name: group["global transform"][()] for name, group in timestep["GeometryGroups"].items()}
    if not positions:
        messagebox.showerror(TITLE, "O último frame não tem partículas.")
        raise SystemExit

    coords, triangles, vertex_total = [], [], 0
    with h5py.File(data / f"{setup_index}.h5", "r") as setup:
        for name, group in setup[f"CreatorData/{setup_index}/GeometryGroups"].items():
            if "coords" not in group:
                continue
            matrix = transforms.get(name, np.eye(4))
            coords.append(group["coords"][()] @ matrix[:3, :3].T + matrix[:3, 3])
            triangles.append(group["triangle nodes"][()] + vertex_total)
            vertex_total += len(coords[-1])

    position = np.concatenate(positions)
    speed = np.concatenate(speeds)
    radius = np.concatenate(radii)
    origin = position.min(0)
    span = np.maximum(position.max(0) - origin, 1e-9)
    max_speed = float(speed.max()) or 1.0
    cells = np.rint((position - origin) / span * 65535).astype("<u2")
    # Morton order puts neighbours together, so the deltas are small and compress well.
    morton = np.zeros(len(cells), np.uint64)
    for bit in range(16):
        for axis in range(3):
            morton |= (cells[:, axis].astype(np.uint64) >> np.uint64(bit) & np.uint64(1)) << np.uint64(3 * bit + axis)
    order = np.argsort(morton, kind="stable")
    steps = np.diff(cells[order], axis=0, prepend=np.zeros((1, 3), "<u2"))  # uint16 wraps around
    speed_bytes = np.rint(speed[order] / max_speed * 255).astype("u1")
    columns = [part for axis in range(3) for part in (steps[:, axis].astype("u1"), (steps[:, axis] >> 8).astype("u1"))]
    columns += [np.diff(speed_bytes, prepend=np.uint8(0)), np.rint(radius[order] / radius.max() * 255).astype("u1")]
    packed = gzip.compress(b"".join(column.tobytes() for column in columns), 9)
    mesh = np.concatenate(coords) if coords else np.zeros((0, 3))
    faces = np.concatenate(triangles) if triangles else np.zeros((0, 3))
    encode = lambda array: base64.b64encode(array.tobytes()).decode()
    payload = {
        "count": len(position), "origin": origin.tolist(), "span": span.tolist(), "maxRadius": float(radius.max()),
        "maxSpeed": max_speed, "top": max(1, min(round(max_speed), 10)),  # rounded max of this frame, capped at 10 m/s
        "depth": float(np.linalg.norm(np.ptp(np.concatenate([mesh, position]), axis=0))) * 4,
        "particles": base64.b64encode(packed).decode(), "coords": encode(mesh.astype("<f4")), "triangles": encode(faces.astype("<u4")),
    }
    count = f"{len(position):,}".replace(",", ".")
    subtitle = f"t = {time:.2f} s".replace(".", ",") + f" · {count} partículas"
    page = (PAGE.replace("__TITLE__", html.escape(dem.stem)).replace("__SUBTITLE__", subtitle)
            .replace("__DATA__", json.dumps(payload)))
    Path(output).write_text(page, encoding="utf-8")
except Exception as error:
    messagebox.showerror(TITLE, f"Não foi possível criar a prévia:\n{error}")
    raise SystemExit
os.startfile(output)
