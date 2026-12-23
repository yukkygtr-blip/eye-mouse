// 実在しない CG の人物。角度は度で、画面の右・下が正（鏡と同じ向き）。
import * as THREE from 'three';

const mat = (color, roughness = 0.75) => new THREE.MeshStandardMaterial({ color, roughness });
const SKIN = 0xf3c4a2, HAIR = 0x46322d, CLOTH = 0x2b8c86;
const rad = THREE.MathUtils.degToRad;

function mesh(geometry, material, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(geometry, material);
  m.position.set(x, y, z);
  m.castShadow = m.receiveShadow = true;
  return m;
}

// ---- 髪 ----
// 方向は、正面を 0 度とした左右の角度 az（画面の右が正）と、上下の角度 el で表す。
const smooth = THREE.MathUtils.smoothstep, lerp = THREE.MathUtils.lerp;

/** 頭の表面の点。lift は表面からの高さ。 */
function onHead(az, el, lift = 0) {
  const y = Math.sin(rad(el)), flat = Math.cos(rad(el)), k = y < 0 ? 1 - 0.22 * Math.pow(-y, 1.6) : 1;
  const p = new THREE.Vector3(Math.sin(rad(az)) * flat * 0.88 * k, y * 1.08, Math.cos(rad(az)) * flat * 0.9);
  return p.addScaledVector(p.clone().normalize(), lift);
}

/** 生え際の高さ。額は高く、もみあげと襟足に向かって下がる。 */
function hairline(az) {
  const table = [[0, 46], [35, 42], [55, 30], [70, 6], [80, -8], [92, 4], [108, 2], [125, -18], [150, -34], [180, -38]];
  const a = Math.abs(az), i = Math.max(1, table.findIndex(([x]) => x >= a)), [x0, y0] = table[i - 1], [x1, y1] = table[i];
  return lerp(y0, y1, smooth(a, x0, x1));
}

/** 先の細い毛束。path は [az, el, lift] の並びで、根元から毛先へ向かう。 */
function lock(path, width, thick, material) {
  const curve = new THREE.CatmullRomCurve3(path.map(q => onHead(...q))), N = 36, M = 14, position = [], index = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N, c = curve.getPointAt(t), along = curve.getTangentAt(t), out = c.clone().normalize();
    const side = new THREE.Vector3().crossVectors(along, out).normalize(), up = new THREE.Vector3().crossVectors(side, along).normalize();
    const size = Math.pow(Math.sin(Math.PI * Math.min(1, 0.16 + 0.84 * t) ** 0.72), 0.8) * (t > 0.999 ? 0 : 1);
    for (let j = 0; j < M; j++) {
      const a = j / M * Math.PI * 2;
      position.push(...c.clone().addScaledVector(side, Math.cos(a) * width * size).addScaledVector(up, Math.sin(a) * thick * size).toArray());
      if (i < N) { const p = i * M + j, q = i * M + (j + 1) % M; index.push(p, p + M, q, q, p + M, q + M); }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(position, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return mesh(g, material);
}

function makeHair() {
  const hair = new THREE.Group(), material = mat(HAIR, 0.8);
  // 頭全体を包む地の髪。生え際では頭の内側へなめらかに沈める
  const shell = new THREE.SphereGeometry(1, 160, 110), p = shell.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const el = THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp(p.getY(i), -1, 1))), az = THREE.MathUtils.radToDeg(Math.atan2(p.getX(i), p.getZ(i)));
    const inside = smooth(el - hairline(az), -3, 9), crown = smooth(el, 10, 75);
    const strands = 0.006 * Math.sin(rad(az) * 26 + el * 0.05) * (1 - smooth(el, 20, 60));
    p.setXYZ(i, ...onHead(az, el, lerp(-0.05, 0.085 + 0.075 * crown + strands, inside)).toArray());
  }
  shell.computeVertexNormals();
  hair.add(mesh(shell, material));

  // 前髪: 分け目（画面の左寄り）から左右へ流す。後の束ほど上に重なる
  const part = -24;
  const bangs = [[62, 12, 0.13], [50, 19, 0.15], [36, 24, 0.16], [21, 26, 0.17], [6, 28, 0.17], [-8, 31, 0.15], [-58, 12, 0.13], [-48, 20, 0.14], [-37, 27, 0.14], [-18, 34, 0.13], [-28, 31, 0.13]];
  bangs.forEach(([az, el, w], i) => {
    const root = part + (az - part) * 0.22, k = 0.11 + 0.006 * (i % 3);
    hair.add(lock([[root, 74, k], [lerp(root, az, 0.45), 62, k + 0.05], [lerp(root, az, 0.82), lerp(el, 62, 0.45), k + 0.02], [az + Math.sign(az - part) * 3, el, 0.03]], w, 0.055, material));
  });
  // もみあげ
  for (const s of [-1, 1]) for (const [az, el, w] of [[69, 2, 0.1], [78, -5, 0.09]])
    hair.add(lock([[s * (az - 8), 48, 0.03], [s * (az - 3), 26, 0.09], [s * az, 8, 0.07], [s * (az + 1), el, 0.02]], w, 0.04, material));
  return hair;
}

const cap = (r, angle) => new THREE.SphereGeometry(r, 48, 24, 0, Math.PI * 2, 0, angle).rotateX(Math.PI / 2);

function makeEye(side) {
  const R = 0.2, eye = new THREE.Group();
  eye.position.set(side * 0.33, 0.06, 0.72);
  eye.add(mesh(new THREE.SphereGeometry(R, 48, 32), mat(0xfcfcfa, 0.3)));
  const ball = new THREE.Group();
  ball.add(mesh(cap(R * 1.012, 0.60), mat(0x5a3a28, 0.35)), mesh(cap(R * 1.022, 0.33), mat(0x120c0c, 0.25)));
  const shine = mesh(new THREE.SphereGeometry(0.026, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffffff }), side * 0.02 + 0.045, 0.06, R * 1.0);
  shine.castShadow = false;
  eye.add(ball, shine);
  const lid = new THREE.Group();
  lid.add(mesh(new THREE.SphereGeometry(R * 1.09, 48, 24, 0, Math.PI * 2, 0, Math.PI / 2), mat(SKIN)));
  const lash = mesh(new THREE.TorusGeometry(R * 1.09, 0.017, 10, 48, Math.PI), mat(HAIR));
  lash.rotation.x = Math.PI / 2;
  lid.add(lash);
  const lower = mesh(new THREE.SphereGeometry(R * 1.07, 48, 24, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), mat(SKIN));
  lower.rotation.x = 0.80;
  eye.add(lid, lower);
  return { eye, ball, lid };
}

export function makePerson() {
  const person = new THREE.Group(), neck = new THREE.Group(), head = new THREE.Group();

  // 顔: 球のあごを細くする
  const skull = new THREE.SphereGeometry(1, 96, 72), p = skull.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i), k = y < 0 ? 1 - 0.22 * Math.pow(-y, 1.6) : 1;
    p.setXYZ(i, p.getX(i) * 0.88 * k, y * 1.08, p.getZ(i) * 0.9 * (y < 0 ? 1 - 0.1 * y * y : 1));
  }
  skull.computeVertexNormals();
  head.add(mesh(skull, mat(SKIN)));
  for (const s of [-1, 1]) {
    const ear = mesh(new THREE.SphereGeometry(0.19, 32, 24), mat(0xecb692), s * 0.88, 0.0, 0.0);
    ear.scale.set(0.45, 1, 0.75);
    const cheek = mesh(new THREE.SphereGeometry(0.13, 24, 16), new THREE.MeshStandardMaterial({ color: 0xf0907c, transparent: true, opacity: 0.35, roughness: 1 }), s * 0.5, -0.27, 0.655);
    cheek.scale.set(1.1, 0.7, 0.3);
    cheek.rotation.y = s * 0.6;
    cheek.castShadow = false;
    head.add(ear, cheek);
  }

  head.add(makeHair());

  const eyes = [makeEye(-1), makeEye(1)], brows = [];
  for (const { eye } of eyes) head.add(eye);
  for (const s of [-1, 1]) {
    const brow = mesh(new THREE.CapsuleGeometry(0.03, 0.22, 8, 16), mat(HAIR), s * 0.35, 0.36, 0.82);
    brow.rotation.set(0, s * 0.35, Math.PI / 2 + s * -0.1);
    brows.push(brow);
    head.add(brow);
  }
  const nose = mesh(new THREE.SphereGeometry(0.09, 32, 24), mat(0xeeb48f), 0, -0.17, 0.9);
  nose.scale.set(0.85, 0.8, 0.8);
  const mouth = mesh(new THREE.TorusGeometry(0.2, 0.022, 12, 40, Math.PI * 0.62), mat(0xa8443e), 0, -0.36, 0.8);
  mouth.rotation.set(0.32, 0, Math.PI * 1.19);
  head.add(nose, mouth);

  head.position.y = 1.22;
  neck.add(head);
  neck.position.y = -1.35;
  person.add(neck);
  person.add(mesh(new THREE.CylinderGeometry(0.31, 0.36, 0.7, 40), mat(0xe6b08c), 0, -1.35, -0.06));

  // 上半身: 肩のなだらかな回転体を、前後に薄くする
  const profile = [[0.01, -1.42], [0.42, -1.45], [0.62, -1.54], [0.95, -1.69], [1.24, -1.93], [1.38, -2.3], [1.34, -3.2], [1.28, -4.2]].map(q => new THREE.Vector2(...q));
  const body = mesh(new THREE.LatheGeometry(new THREE.SplineCurve(profile).getPoints(60).reverse(), 72), mat(CLOTH, 0.9));
  body.scale.z = 0.62;
  const collar = mesh(new THREE.TorusGeometry(0.42, 0.1, 16, 56), mat(0x24766f, 0.9), 0, -1.5, 0.02);
  collar.rotation.x = Math.PI / 2 - 0.12;
  person.add(body, collar);
  for (const s of [-1, 1]) {
    const arm = mesh(new THREE.CapsuleGeometry(0.34, 1.6, 16, 40), mat(CLOTH, 0.9), s * 1.12, -3.02, 0.02);
    arm.rotation.z = s * 0.1;
    person.add(arm);
  }

  // 目印（目尻・目頭・虹彩）の位置。確認画面の緑の点に使う
  const markers = [];
  for (const s of [-1, 1]) for (const [x, y, z] of [[-0.17, 0, 0.12], [0.17, 0, 0.12], [0, 0.13, 0.16], [0, -0.12, 0.17]]) {
    const m = new THREE.Object3D();
    m.position.set(s * 0.33 + x, 0.06 + y, 0.72 + z);
    head.add(m);
    markers.push(m);
  }
  for (const { ball } of eyes) { const m = new THREE.Object3D(); m.position.z = 0.2; ball.add(m); markers.push(m); }

  return {
    group: person, head, eyes, markers,
    /** closed: 0 = 開いている、1 = 閉じている。joy: 0〜1 で眉が上がる */
    pose({ yaw = 0, pitch = 0, eyeRight = 0, eyeDown = 0, closed = 0, joy = 0 }) {
      neck.rotation.set(rad(pitch), rad(yaw), 0, 'YXZ');
      for (const { ball, lid } of eyes) {
        ball.rotation.set(rad(eyeDown), rad(eyeRight), 0, 'YXZ');
        const open = -0.50 + rad(eyeDown) * 0.75;
        lid.rotation.x = open + (0.75 - open) * closed;
      }
      brows.forEach(b => { b.position.y = 0.36 + 0.05 * joy; });
      mouth.scale.set(1 + 0.18 * joy, 1 + 0.25 * joy, 1);
    },
  };
}
