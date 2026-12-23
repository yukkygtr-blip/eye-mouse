import * as THREE from 'three';
import { makePerson } from './person.js';
import { WORDS } from './words.js';

const $ = id => document.getElementById(id);
const lang = new URLSearchParams(location.search).get('lang') ?? 'ja', W = WORDS[lang];
const { marks, frames } = await (await fetch(`timeline.${lang}.json`)).json();
const { times: T } = await (await fetch(`scenes.${lang}.json`)).json();
document.documentElement.lang = lang;
document.title = W.page;
for (const [id, html] of Object.entries({ cardlabel: W.camera, legendtext: W.legend, name: W.name, lead: W.lead, tips: W.tips, note: W.note,
  tiplist: W.tip.map(([head, body]) => `<li><b>${head}</b><span>${body}</span></li>`).join('') })) $(id).innerHTML = html;
const LENGTH = T.length, END = T.end;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, k) => a + (b - a) * k;
const ease = k => { k = clamp(k); return k * k * (3 - 2 * k); };
const ramp = (t, a, b) => ease((t - a) / (b - a));
const during = (t, a, b, f = 0.35) => Math.min(ramp(t, a, a + f), 1 - ramp(t, b - f, b));

// ---- 場面 ----
const STEPS = W.steps.map(x => ({ ...x, at: T[x.at], lines: x.lines.map(([at, ...text]) => [T[at], ...text]) }));
const POINTS = [[.08, .08], [.5, .08], [.92, .08], [.92, .5], [.5, .5], [.08, .5], [.08, .92], [.5, .92], [.92, .92]].map(([x, y]) => [x * 1920, y * 1080]);
const CAL = T.calibrate + 0.7, DOT = 0.55;

const COLORS = { gaze: '#12a071', fine: '#12a071', nod: '#c98a00', blink: '#56716e', reset: '#12a071', paused: '#d9480f', clicked: '#e5383b' };

/** 時刻 t の、人物とカーソルの様子。カーソルは実際の制御プログラムの計算結果。 */
function situation(t) {
  const i = Math.round((t - marks.start) * marks.fps);
  if (t >= T.live && i < frames.length) {
    const f = frames[i], from = frames[Math.max(0, i - 3)].look;
    const k = [1, 2, 3].filter(d => frames[Math.max(0, i - d)].look[0] === f.look[0] && frames[Math.max(0, i - d)].look[1] === f.look[1]).length / 3;
    return { ...f, look: [mix(from[0], f.look[0], ease(k)), mix(from[1], f.look[1], ease(k))] };
  }
  let look = [960, 560];
  const u = t - T.setup;
  if (u >= 0 && t < T.calibrate) look = [mix(1500, 420, ramp(u, 0.7, 1.0)), mix(800, 400, ramp(u, 0.7, 1.0))];
  if (t >= CAL && t < T.live) {
    const n = clamp((t - CAL) / DOT, 0, POINTS.length - 0.001), j = Math.floor(n), prev = POINTS[Math.max(0, j - 1)], k = ease((n - j) / 0.25);
    look = [mix(prev[0], POINTS[j][0], k), mix(prev[1], POINTS[j][1], k)];
  }
  return { look, yaw: 0, pitch: 0, closed: [2.2, T.setup + 2.9].some(b => t >= b && t < b + 0.16), cursor: null, mode: null, click: false };
}

// ---- 3D ----
const renderer = new THREE.WebGLRenderer({ canvas: $('three'), antialias: true, preserveDrawingBuffer: true });
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xbfdad7);
scene.add(new THREE.HemisphereLight(0xffffff, 0xb79f8c, 1.9));
const sun = new THREE.DirectionalLight(0xfff1dd, 2.5);
sun.position.set(-3.5, 4.5, 6);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
Object.assign(sun.shadow.camera, { left: -5, right: 5, top: 4, bottom: -5, near: 1, far: 20 });
sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03;
scene.add(sun);
const person = makePerson();
scene.add(person.group);

const room = new THREE.Group();
const box = (w, h, d, color, x, y, z, parent = room) => {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({ color, roughness: 0.8 }));
  m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; parent.add(m); return m;
};
box(9, 0.22, 3.6, 0xd8a978, 0, -3.35, 2.4);
box(0.25, 5, 0.25, 0xb98a5c, -4.1, -5.9, 3.7); box(0.25, 5, 0.25, 0xb98a5c, 4.1, -5.9, 3.7);
const laptop = new THREE.Group();
box(2.5, 0.1, 1.6, 0x3d4a4f, 0, 0, 0, laptop);
const lid = new THREE.Group(); lid.position.set(0, 0.04, 0.8); lid.rotation.x = 0.28; laptop.add(lid);
box(2.5, 1.62, 0.08, 0x3d4a4f, 0, 0.82, 0, lid);
const glass = new THREE.Mesh(new THREE.PlaneGeometry(2.3, 1.38), new THREE.MeshBasicMaterial({ color: 0xd9f3ee }));
glass.position.set(0, 0.8, -0.045); glass.rotation.y = Math.PI; lid.add(glass);
const lens = new THREE.Mesh(new THREE.SphereGeometry(0.035, 16, 12), new THREE.MeshBasicMaterial({ color: 0x24e08f }));
lens.position.set(0, 1.56, -0.05); lid.add(lens);
laptop.position.set(0, -3.18, 2.7);
room.add(laptop);
const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.2, 0.5, 40), new THREE.MeshStandardMaterial({ color: 0xffb703, roughness: 0.6 }));
cup.position.set(2.3, -2.98, 2.2); cup.castShadow = true; room.add(cup);
const beam = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 1, 12), new THREE.MeshBasicMaterial({ color: 0xffb703, transparent: true, opacity: 0.85 }));
room.add(beam);
scene.add(room);
const front = new THREE.PerspectiveCamera(24, 640 / 690, 0.1, 60);
front.position.set(0, -0.2, 9.6); front.lookAt(0, -0.5, 0);
const wide = new THREE.PerspectiveCamera(30, 1920 / 1080, 0.1, 80);

function drawPerson(t, s) {
  const intro = t < T.setup;
  room.visible = intro;
  if (intro) {
    renderer.setSize(1920, 1080, false);
    Object.assign($('three').style, { left: 0, top: 0, width: '1920px', height: '1080px', borderRadius: 0 });
    const sway = Math.sin(t * 0.9);
    person.pose({ yaw: 3 * sway, pitch: 13, eyeRight: 5 * sway, eyeDown: 9, closed: s.closed ? 1 : 0, joy: 0.5 });
    const a = mix(0.98, 0.72, t / T.setup);
    wide.position.set(Math.sin(a) * 13.5, 1.6, Math.cos(a) * 13.5 + 0.6);
    wide.lookAt(-2.3, -1.25, 0.9);
    scene.updateMatrixWorld(true);
    const from = new THREE.Vector3().addVectors(person.markers[8].getWorldPosition(new THREE.Vector3()), person.markers[9].getWorldPosition(new THREE.Vector3())).multiplyScalar(0.5);
    const to = glass.localToWorld(new THREE.Vector3(-0.5 * sway, 0.1, 0));
    beam.position.addVectors(from, to).multiplyScalar(0.5);
    beam.scale.y = from.distanceTo(to) * ramp(t, 0.6, 1.4) + 0.001;
    beam.position.lerpVectors(from, to, 0.5 * ramp(t, 0.6, 1.4));
    beam.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.clone().sub(from).normalize());
    renderer.render(scene, wide);
    return;
  }
  renderer.setSize(640, 690, false);
  Object.assign($('three').style, { left: '60px', top: '150px', width: '640px', height: '690px', borderRadius: '28px' });
  // 画面までの角度。見やすいよう、目は 1.5 倍、顔の微調整は 1.6 倍にして描く
  const right = Math.atan((s.look[0] / 1920 - 0.5) * 34.4 / 60) * 57.3, down = Math.atan((1 + s.look[1] / 1080 * 19.4) / 60) * 57.3 - 9;
  const nodding = s.mode === 'nod' || s.pitch > 1.5, turn = nodding ? 1.3 : 1.6;
  const yaw = right * 0.25 + s.yaw * 1.6, pitch = down * 0.25 + s.pitch * turn;
  const joy = during(t, T.nod + 0.6, T.nod + 3);
  person.pose({ yaw, pitch, eyeRight: right * 1.5 - s.yaw * 1.4, eyeDown: down * 1.5 - s.pitch * 0.7, closed: s.closed ? 1 : 0, joy });
  renderer.render(scene, front);

  let svg = '';
  if (!s.closed) for (const m of person.markers) {
    const q = m.getWorldPosition(new THREE.Vector3()).project(front);
    svg += `<circle cx="${(q.x + 1) * 320}" cy="${(1 - q.y) * 345}" r="5" fill="#19e08c" stroke="#0b5" stroke-width="1.5"/>`;
  }
  const arrow = (x, y, angle, k) => `<g transform="translate(${x} ${y}) rotate(${angle})" opacity="${k}"><path d="M-46 -13H10V-36L58 0L10 36V13H-46Z" fill="#ffb703" stroke="#12312f" stroke-width="6" stroke-linejoin="round"/></g>`;
  const push = during(t, marks.turn - 0.1, marks.turn + 2.6), slide = 14 * Math.sin(t * 6);
  if (push > 0) svg += arrow(548 + slide * 0.9, 190 - slide * 0.45, -27, push);
  const nodHint = during(t, T.nod - 1, T.nod + 1.2);
  if (nodHint > 0) svg += arrow(560, 330 + 26 * Math.sin(clamp((t - T.nod) / 0.55, 0, 1) * Math.PI), 90, nodHint);
  $('marks').innerHTML = svg;
}

// ---- 画面の中 ----
const c = $('desk').getContext('2d');
const rounded = (x, y, w, h, r, fill) => { c.beginPath(); c.roundRect(x, y, w, h, r); c.fillStyle = fill; c.fill(); };
const text = (s, x, y, size, fill, align = 'left', weight = 700) => { c.font = `${weight} ${size}px ZenL, Zen`; c.textAlign = align; c.textBaseline = 'middle'; c.fillStyle = fill; c.fillText(s, x, y); };
const heartPath = (x, y, r) => { c.beginPath(); c.moveTo(x, y + r * 0.85); c.bezierCurveTo(x - r * 1.5, y - r * 0.1, x - r * 0.75, y - r * 1.15, x, y - r * 0.35); c.bezierCurveTo(x + r * 0.75, y - r * 1.15, x + r * 1.5, y - r * 0.1, x, y + r * 0.85); };
const VIEWS = [['#ffd9a0', '#f28f5b', '#7a4b6b', '#4c3557'], ['#bfe6ff', '#8cc7ee', '#3f8f6d', '#2c6b52'], ['#ffe9c4', '#ffc7b5', '#5aa9b8', '#2f7f92'], ['#1d2d50', '#3b4f80', '#141f38', '#0c1426'], ['#d8f0d0', '#a9dcb0', '#4f9a5c', '#2f6e42'], ['#ffd3dc', '#ffb0bf', '#c56a86', '#8e4560']];

function photo(x, y, w, h, i) {
  const [a, b, far, near] = VIEWS[i], sky = c.createLinearGradient(0, y, 0, y + h);
  sky.addColorStop(0, b); sky.addColorStop(1, a);
  c.save(); c.beginPath(); c.roundRect(x, y, w, h, 18); c.clip();
  c.fillStyle = sky; c.fillRect(x, y, w, h);
  c.fillStyle = i === 3 ? '#fff6cf' : '#fffbe8'; c.beginPath(); c.arc(x + w * (0.25 + 0.1 * (i % 4)), y + h * 0.3, 30, 0, 7); c.fill();
  c.fillStyle = far; c.beginPath(); c.moveTo(x, y + h * 0.7);
  for (let k = 0; k <= 40; k++) c.lineTo(x + w * k / 40, y + h * (0.6 + 0.13 * Math.sin(k / 40 * 7 + i * 2)));
  c.lineTo(x + w, y + h); c.lineTo(x, y + h); c.fill();
  c.fillStyle = near; c.beginPath(); c.moveTo(x, y + h);
  for (let k = 0; k <= 40; k++) c.lineTo(x + w * k / 40, y + h * (0.8 + 0.07 * Math.sin(k / 40 * 9 + i * 3 + 1)));
  c.lineTo(x + w, y + h); c.fill();
  c.restore();
}

function wallpaper() {
  const g = c.createLinearGradient(0, 0, 1920, 1080);
  g.addColorStop(0, '#2b6f77'); g.addColorStop(1, '#173f4d');
  c.fillStyle = g; c.fillRect(0, 0, 1920, 1080);
}

function pointer(x, y, k = 1.7) {
  c.save(); c.translate(x, y); c.scale(k, k);
  c.beginPath(); [[0, 0], [0, 34], [8.5, 26.5], [14, 39.5], [20, 37], [14.5, 24.5], [25, 24.5]].forEach(([a, b], i) => i ? c.lineTo(a, b) : c.moveTo(a, b)); c.closePath();
  c.shadowColor = 'rgba(0,0,0,.4)'; c.shadowBlur = 8; c.shadowOffsetY = 3;
  c.fillStyle = '#fff'; c.fill(); c.shadowColor = 'transparent';
  c.lineWidth = 2.6; c.strokeStyle = '#12312f'; c.lineJoin = 'round'; c.stroke(); c.restore();
}

function lookMark([x, y], k = 1) {
  c.globalAlpha = k;
  c.beginPath(); c.arc(x, y, 46, 0, 7); c.fillStyle = 'rgba(255,183,3,.35)'; c.fill();
  c.lineWidth = 6; c.strokeStyle = '#ffb703'; c.stroke(); c.globalAlpha = 1;
}

function drawScreen(t, s) {
  c.setTransform(1, 0, 0, 1, 0, 0);
  if (t < T.calibrate) {
    const u = t - T.setup, hot = u > 1.5;
    wallpaper();
    [['start.bat', 420, 400], ...W.folders.map((name, k) => [name, 160, 160 + 240 * k])].forEach(([name, x, y], i) => {
      if (i === 0 && hot) rounded(x - 120, y - 110, 240, 250, 20, 'rgba(255,255,255,.25)');
      if (i === 0) { rounded(x - 62, y - 80, 124, 140, 14, '#f7fbfa'); text('BAT', x, y - 30, 34, '#12312f', 'center'); rounded(x - 38, y + 4, 76, 9, 4, '#8fb0ac'); rounded(x - 38, y + 24, 54, 9, 4, '#8fb0ac'); }
      else { rounded(x - 66, y - 60, 60, 30, 8, '#ffd166'); rounded(x - 66, y - 46, 132, 96, 12, '#ffc233'); }
      text(name, x, y + 98, 34, '#fff', 'center');
    });
    const k = ramp(u, 0.7, 1.5), x = mix(1500, 432, k), y = mix(800, 396, k);
    for (const b of [1.9, 2.15]) { const r = (u - b) / 0.45; if (r > 0 && r < 1) { c.beginPath(); c.arc(x, y, 20 + 80 * r, 0, 7); c.lineWidth = 8; c.strokeStyle = `rgba(255,255,255,${1 - r})`; c.stroke(); } }
    pointer(x, y, 2.1);
    const open = ramp(u, 2.6, 3.1);
    if (open > 0) { c.globalAlpha = open; rounded(620, 300, 1000, 460, 24, '#0d1f1e'); text(W.preparing, 680, 390, 46, '#dfeceb'); text(W.download, 680, 480, 38, '#8fb0ac', 'left', 500); rounded(680, 580, 880, 28, 14, '#23413f'); rounded(680, 580, 880 * ramp(u, 2.9, 4.0) + 28, 28, 14, '#ffb703'); c.globalAlpha = 1; }
    return;
  }
  if (t < T.live) {
    c.fillStyle = '#1b2322'; c.fillRect(0, 0, 1920, 1080);
    const n = (t - CAL) / DOT, j = Math.floor(clamp(n, 0, 8.999));
    POINTS.forEach(([x, y], i) => { if (i < j || n >= 9) { c.beginPath(); c.arc(x, y, 12, 0, 7); c.fillStyle = '#2f5a50'; c.fill(); } });
    if (n < 9) {
      const [x, y] = POINTS[j], k = clamp(n - j);
      c.beginPath(); c.arc(x, y, mix(58, 26, k), 0, 7); c.lineWidth = 8; c.strokeStyle = k < 0.35 ? '#fad250' : '#78dc78'; c.stroke();
      c.beginPath(); c.arc(x, y, 13, 0, 7); c.fillStyle = '#fff'; c.fill();
      lookMark(s.look, 0.9);
      text(W.fast, 1770, 1010 - (j === 8 ? 130 : 0), 40, '#8fb0ac', 'center', 500);
    } else { text(W.done, 960, 540, 84, '#fff', 'center'); }
    return;
  }
  wallpaper();
  rounded(200, 80, 1520, 900, 26, '#f7fbfa');
  text(W.album, 250, 132, 44, '#12312f');
  ['#8fb0ac', '#8fb0ac', '#8fb0ac'].forEach((f, i) => { c.beginPath(); c.arc(1560 + i * 50, 132, 13, 0, 7); c.fillStyle = f; c.fill(); });
  const liked = t >= T.nod + 0.43;
  for (let i = 0; i < 6; i++) {
    const x = 235 + (i % 3) * 485, y = 190 + Math.floor(i / 3) * 385;
    photo(x, y, 450, 340, i);
    const hx = x + 405, hy = y + 295, on = i === 2 && liked, pop = i === 2 ? 1 + 0.5 * during(t, T.nod + 0.43, T.nod + 0.95, 0.2) : 1;
    c.beginPath(); c.arc(hx, hy, 34, 0, 7); c.fillStyle = '#fff'; c.fill();
    heartPath(hx, hy + 1, 17 * pop); c.fillStyle = on ? '#e5383b' : '#fff'; c.fill(); c.lineWidth = 5; c.strokeStyle = on ? '#e5383b' : '#56716e'; c.stroke();
  }
  lookMark(s.look);
  const r = (t - T.nod - 0.43) / 0.7;
  if (r > 0 && r < 1) { c.beginPath(); c.arc(...marks.heart, 34 + 90 * r, 0, 7); c.lineWidth = 10 * (1 - r) + 1; c.strokeStyle = `rgba(229,56,59,${1 - r})`; c.stroke(); }
  const q = (t - T.reset) / 0.8;
  if (q > 0 && q < 1) { c.beginPath(); c.arc(960, 540, 160 * (1 - q) + 20, 0, 7); c.lineWidth = 10; c.strokeStyle = `rgba(18,160,113,${1 - q * 0.6})`; c.stroke(); }
  pointer(...s.cursor, mix(1.9, 1.35, zoom(t)));
}
const zoom = t => ramp(t, T.head + 2.2, T.head + 3.2) * (1 - ramp(t, T.lost - 1.1, T.lost - 0.2));

function drawKeys(t) {
  const show = Math.max(during(t, T.keys + 0.4, T.reset + 1.9), during(t, T.pause - 1.1, T.pause + 1.3), during(t, T.resume - 0.9, T.resume + 1.4));
  $('keys').style.opacity = show;
  if (!show) return;
  const down = (a, b) => t >= a && t < b;
  const key = (label, pressed) => `<div class="key" style="transform:translateY(${pressed ? 9 : 0}px);background:${pressed ? '#ffb703' : '#fff'};box-shadow:0 ${pressed ? 3 : 12}px 0 #8fb0ac">${label}</div>`;
  const held = [T.reset - 1.0, T.reset];
  $('keys').innerHTML = t < T.rest ? key('Ctrl', down(...held)) + '＋' + key('Alt', down(held[0] + 0.1, held[1]))
    : key('F9', down(T.pause, T.pause + 0.35) || down(T.resume, T.resume + 0.35));
}

window.LENGTH = LENGTH;
window.renderAt = t => {
  const s = situation(t), intro = t < T.setup, end = t >= END, step = STEPS.filter(x => t >= x.at).at(-1);
  drawPerson(t, s);
  for (const id of ['card', 'cardlabel', 'head', 'panel', 'marks', 'caption', 'keys']) $(id).style.visibility = intro ? 'hidden' : 'visible';
  $('title').style.visibility = intro ? 'visible' : 'hidden';
  $('title').style.opacity = ramp(t, 0.3, 1.1); $('title').style.transform = `translateY(${24 * (1 - ramp(t, 0.3, 1.1))}px)`;
  const live = t >= T.live && !end;
  $('state').style.visibility = $('legend').style.visibility = live ? 'visible' : 'hidden';
  $('end').style.visibility = $('note').style.visibility = end ? 'visible' : 'hidden';
  $('bar').style.width = `${1920 * t / LENGTH}px`;
  if (end) document.querySelectorAll('#end li, #end h2').forEach((e, i) => { const k = ramp(t, END + 0.2 * i, END + 0.2 * i + 0.5); e.style.opacity = k; e.style.transform = `translateX(${30 * (1 - k)}px)`; });
  if (intro || end) return;
  drawScreen(t, s);
  const z = mix(1, 1.9, zoom(t)), scale = 1120 / 1920, [hx, hy] = marks.heart;
  const ox = clamp(hx * z * scale - 660, 0, 1120 * (z - 1)), oy = clamp(hy * z * scale - 315, 0, 630 * (z - 1));
  $('desk').style.transform = `translate(${-ox}px, ${-oy}px) scale(${z * scale})`;
  $('num').textContent = step.n; $('num').style.display = step.n ? 'grid' : 'none'; $('step').textContent = step.title;
  const line = step.lines.filter(x => t >= x[0]).at(-1), next = step.lines.find(x => x[0] > t)?.[0] ?? STEPS.find(x => x.at > t)?.at ?? END;
  $('caption').innerHTML = line[1] + (line[2] ? `<small>${line[2]}</small>` : '');
  $('caption').style.opacity = Math.min(ramp(t, line[0], line[0] + 0.3), 1 - ramp(t, next - 0.15, next));
  if (live) {
    const clicked = t >= T.nod + 0.43 && t < T.nod + 1.6, state = clicked ? 'clicked' : s.mode, label = W.states[state], color = COLORS[state];
    const strong = clicked || s.mode === 'paused' || s.mode === 'reset';
    $('dot').style.background = strong ? '#fff' : color; $('statetext').textContent = label;
    Object.assign($('state').style, { background: strong ? color : 'transparent', color: strong ? '#fff' : '', padding: strong ? '0 24px 2px' : '0 0 2px' });
  }
  drawKeys(t);
};
await Promise.all(['500', '700'].flatMap(w => [document.fonts.load(`${w} 40px Zen`, '視線'), document.fonts.load(`${w} 40px ZenL`, 'Ctrl')]));
window.ready = true;
