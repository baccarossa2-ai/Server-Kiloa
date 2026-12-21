// SayD per il web: modelli, pelo vero a strati, vento, sangue, materia fatta di particelle e animazioni mai uguali.
// Uso in un sito:  <sayd-modello src="gatto.glb" vento="4"></sayd-modello>
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const rnd = (a = 0, b = 1) => a + Math.random() * (b - a);
const gauss = () => Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
const clamp = (x, a, b) => Math.min(Math.max(x, a), b);
const jerk = t => { t = clamp(t, 0, 1); return t * t * t * (10 - 15 * t + 6 * t * t); };

// ------------------------------------------------------------------ luce
/** Studio fotografico morbido, calcolato qui: nessuna immagine HDR da scaricare. */
export function studioEnv(renderer) {
  const s = new THREE.Scene();
  const dome = new THREE.Mesh(new THREE.SphereGeometry(20, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide,
    vertexShader: 'varying vec3 p; void main(){ p = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: 'varying vec3 p; void main(){ float h = normalize(p).y; vec3 c = mix(vec3(.16,.145,.13), vec3(.62,.70,.80), smoothstep(-.35,.6,h)); gl_FragColor = vec4(c, 1.); }',
  }));
  s.add(dome);
  const box = (x, y, z, w, h, k, col) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(col).multiplyScalar(k), side: THREE.DoubleSide }));
    m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m);
  };
  box(-8, 9, 7, 7, 7, 9, '#fff1df'); box(10, 4, 5, 8, 8, 2.6, '#dfeaff'); box(3, 7, -10, 9, 5, 7, '#ffffff');
  const g = new THREE.PMREMGenerator(renderer);
  const t = g.fromScene(s, .03).texture;
  g.dispose();
  return t;
}

// ------------------------------------------------------------------ vento
/** Vento condiviso da pelo, erba e particelle. Velocita' in m/s; le raffiche seguono lo spettro -5/3. */
export class Vento {
  constructor(speed = 1.5, dir = new THREE.Vector3(1, 0, .3)) {
    this.speed = speed; this.dir = dir.clone().normalize(); this.now = speed; this.t = rnd(0, 1000);
    this.k = Array.from({ length: 9 }, (_, i) => ({ f: .07 * 1.6 ** i, a: (1.6 ** i) ** (-1 / 3), p: rnd(0, 6.28) }));
    this.uniforms = { uVento: { value: new THREE.Vector3() }, uTempo: { value: 0 } };
  }
  update(dt) {
    this.t += dt;
    let n = 0, q = 0;
    for (const c of this.k) { n += c.a * Math.sin(6.2832 * c.f * this.t + c.p); q += c.a * c.a / 2; }
    this.now = Math.max(this.speed * (1 + .2 * n / Math.sqrt(q)), 0);
    this.uniforms.uTempo.value = this.t;
    this.uniforms.uVento.value.copy(this.dir).multiplyScalar(this.now);
  }
}
const GLSL_VENTO = `
uniform vec3 uVento; uniform float uTempo;
float sdHash(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float sdNoise(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(sdHash(i), sdHash(i + vec3(1,0,0)), f.x), mix(sdHash(i + vec3(0,1,0)), sdHash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(sdHash(i + vec3(0,0,1)), sdHash(i + vec3(1,0,1)), f.x), mix(sdHash(i + vec3(0,1,1)), sdHash(i + vec3(1,1,1)), f.x), f.y), f.z); }
float sdRaffica(vec3 p, float scala){ return .35 + 1.3 * sdNoise((p - uVento * uTempo * .5) / scala + uTempo * .7); }
`;

// ------------------------------------------------------------------ pelo
let furTex;
/** Mappa ripetibile di peli: ogni pelo e' un cono; il valore e' l'altezza fino a cui esiste in quel punto. */
function strandTexture() {
  if (furTex) return furTex;
  const N = 256, d = new Uint8Array(N * N * 4), cell = 6, G = Math.floor(N / cell);
  const h = new Float32Array(N * N), id = new Float32Array(N * N).fill(.5);
  for (let i = 0; i < G * G * 1.6; i++) {
    const gx = i % G, gy = Math.floor(i / G) % G;
    const x = (gx + rnd()) * N / G, y = (gy + rnd()) * N / G, r = rnd(3, 5.2), H = .5 + .5 * Math.random() ** .7, c = Math.random();
    for (let a = -7; a <= 7; a++) for (let b = -7; b <= 7; b++) {
      const px = ((Math.floor(x) + a) % N + N) % N, py = ((Math.floor(y) + b) % N + N) % N;
      const q = H * (1 - (Math.hypot(Math.floor(x) + a - x, Math.floor(y) + b - y) / r) ** 2);
      if (q > h[py * N + px]) { h[py * N + px] = q; id[py * N + px] = c; }
    }
  }
  for (let i = 0; i < N * N; i++) { d[4 * i] = 255 * h[i]; d[4 * i + 1] = 255 * id[i]; d[4 * i + 3] = 255; }
  furTex = new THREE.DataTexture(d, N, N);
  furTex.wrapS = furTex.wrapT = THREE.RepeatWrapping;
  furTex.magFilter = THREE.LinearFilter; furTex.minFilter = THREE.LinearMipmapLinearFilter;
  furTex.generateMipmaps = true; furTex.anisotropy = 4; furTex.needsUpdate = true;
  return furTex;
}

/** Aggiunge il pelo a una mesh esportata da SayD (attributo _pelo = direzione x lunghezza). Ritorna gli strati. */
export function addFur(mesh, wind, { shells = 20, bend = .012, tile = 0 } = {}) {
  const g = mesh.geometry, at = g.attributes._pelo;
  if (!at) return [];
  let mean = 0;
  for (let i = 0; i < at.count; i += 7) mean += Math.hypot(at.getX(i), at.getY(i), at.getZ(i));
  mean /= Math.ceil(at.count / 7);
  if (mean < 1e-4) return [];
  const out = [], base = mesh.material, dye = g.attributes._tinta;
  const ATT = dye ? 'attribute vec3 _tinta; varying vec3 vTinta;' : '';
  if (dye && !base.userData.tinto) {                       // la pelle sotto il pelo prende il suo colore, in ombra
    base.userData.tinto = true;
    base.onBeforeCompile = s => {
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec3 _pelo, _tinta; varying vec3 vTinta;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvTinta = mix(vec3(1.), _tinta * .8, smoothstep(2e-4, 2e-3, length(_pelo)));');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vTinta;').replace('#include <map_fragment>', '#include <map_fragment>\ndiffuseColor.rgb *= vTinta;');
    };
    base.customProgramCacheKey = () => 'sayd-pelle'; base.needsUpdate = true;
  }
  for (let i = 1; i <= shells; i++) {
    const h = i === 1 ? .06 : (i / shells) ** .9, m = base.clone();
    m.normalMap = null; m.roughness = .62; m.metalness = 0; m.alphaToCoverage = true;
    // l'alfa serve solo a sfumare i bordi: nel canvas deve restare 1, altrimenti traspare lo sfondo della pagina
    Object.assign(m, { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor });
    m.onBeforeCompile = s => {
      Object.assign(s.uniforms, wind.uniforms, { uH: { value: h }, uPelo: { value: strandTexture() }, uTile: { value: tile || Math.max(mean * 2.4, .018) }, uPiega: { value: bend } });
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
        attribute vec3 _pelo; uniform float uH, uPiega; varying vec3 vRest, vRestN; varying float vLung;` + ATT + GLSL_VENTO)
        .replace('#include <begin_vertex>', `#include <begin_vertex>
        float lu = length(_pelo); vec3 di = lu > 1e-6 ? _pelo / lu : normal;
        vRest = position; vRestN = normal; vLung = lu; ${dye ? 'vTinta = _tinta;' : ''}
        vec3 ve = (inverse(mat3(modelMatrix)) * uVento);
        float gu = sdRaffica((modelMatrix * vec4(position, 1.)).xyz, .12);
        vec3 pi = ve * uPiega * gu * uH * uH; pi *= 1. / (1. + length(pi));
        transformed += (normalize(mix(normal, di, .45 + .55 * uH)) * uH + pi) * lu;`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
        uniform float uH, uTile; uniform sampler2D uPelo; varying vec3 vRest, vRestN; varying float vLung; ${dye ? 'varying vec3 vTinta;' : ''}`)
        .replace('#include <lights_physical_fragment>', '#include <lights_physical_fragment>\n material.specularColor *= .6 * uH; material.specularF90 *= .35 * uH;')
        .replace('#include <map_fragment>', `#include <map_fragment>
        vec3 an = abs(vRestN); vec2 qq = (an.x > an.y && an.x > an.z) ? vRest.yz : (an.y > an.z ? vRest.xz : vRest.xy);
        // da lontano le ciocche si raggruppano: ogni pelo resta sempre largo almeno un pixel, senza sparire ne' sfarfallare
        float px = max(length(dFdx(qq)), length(dFdy(qq))), li = max(log2(px * 95. / uTile), 0.), t0 = uTile * exp2(floor(li));
        vec4 pe = mix(texture2D(uPelo, qq / t0), texture2D(uPelo, qq / (t0 * 2.)), smoothstep(.25, .75, fract(li)));
        vec4 ci = texture2D(uPelo, qq / t0 * .13);
        float co = pe.r * (.88 + .3 * ci.r) - uH * .92; float aa = clamp(fwidth(pe.r), 1e-3, .22), lon = smoothstep(.5, 3.5, li); if (uH < .09) co = 1.;      // il primo strato e' pieno: la pelle non traspare mai
        if (vLung < 6e-4 || co < -aa * .4) discard;
        diffuseColor.a = clamp(co / aa + .5, 0., 1.);
        diffuseColor.rgb *= mix(mix(.6, 1.95, uH), 1.32, lon) * mix(.8 + .4 * pe.g, 1., lon * .5) ${dye ? '* vTinta' : ''};`);
    };
    m.customProgramCacheKey = () => 'sayd-pelo' + !!dye;
    const c = mesh.isSkinnedMesh ? new THREE.SkinnedMesh(g, m) : new THREE.Mesh(g, m);
    if (mesh.isSkinnedMesh) c.bind(mesh.skeleton, mesh.bindMatrix);
    c.position.copy(mesh.position); c.quaternion.copy(mesh.quaternion); c.scale.copy(mesh.scale);
    c.castShadow = false; c.receiveShadow = true; c.frustumCulled = false; c.renderOrder = i;
    mesh.parent.add(c); out.push(c);
  }
  return out;
}

// ------------------------------------------------------------------ animazioni sempre diverse
/** Sceglie, mescola e varia le clip. Due esecuzioni non sono mai identiche: ordine, tempi, sguardo e ritmo cambiano. */
export class Vita {
  constructor(root, clips) {
    this.root = root; this.mixer = new THREE.AnimationMixer(root); this.speed = 0; this.t = rnd(0, 100);
    let meta = [];
    root.traverse(o => { if (o.userData?.sayd_clip) meta = JSON.parse(o.userData.sayd_clip); });
    this.clips = clips.map(c => {
      const m = meta.find(x => x.nome === c.name) || {};
      const a = this.mixer.clipAction(c); a.setEffectiveWeight(0);
      return { action: a, name: c.name, tipo: m.tipo || c.name.split('_')[0], v: m.velocita_ms || 0, seed: m.seme };
    });
    this.idle = this.clips.filter(c => c.v === 0); this.move = this.clips.filter(c => c.v > 0).sort((a, b) => a.v - b.v);
    this.head = root.getObjectByName('testa'); this.look = new THREE.Vector3(); this.lookW = 0; this.want = 0; this.nextLook = rnd(1, 4);
    this.noise = [0, 1, 2].map(() => [rnd(.13, .3), rnd(.4, .8), rnd(0, 6), rnd(0, 6)]);
    this.cur = null; this.play(this.idle.length ? this.pick(this.idle) : this.clips[0], 0);
  }
  pick(list) { const l = list.filter(c => c !== this.cur); return l.length ? l[Math.floor(Math.random() * l.length)] : list[0]; }
  play(c, fade = .45) {
    if (!c) return;
    if (c === this.cur) return;
    const a = c.action; a.reset(); a.time = this.cur && this.cur.v && c.v ? (this.cur.action.time / this.cur.action.getClip().duration) * a.getClip().duration : Math.random() * a.getClip().duration;
    a.setEffectiveWeight(1); a.play();
    if (this.cur) { this.cur.action.crossFadeTo(a, fade, false); }
    this.cur = c; this.rate = rnd(.94, 1.06); this.left = rnd(.8, 1.6) * a.getClip().duration;
  }
  /** Velocita' desiderata in m/s: passo, trotto o galoppo vengono scelti e sincronizzati da soli. */
  setSpeed(v) { this.speed = v; }
  update(dt, target) {
    this.t += dt; this.left -= dt;
    if (this.speed > .05 && this.move.length) {
      const near = this.move.reduce((a, b) => Math.abs(Math.log(b.v / this.speed)) < Math.abs(Math.log(a.v / this.speed)) ? b : a);
      const same = this.move.filter(c => c.tipo === near.tipo && Math.abs(Math.log(c.v / near.v)) < .25);
      if (!this.cur?.v || this.cur.tipo !== near.tipo || this.left < 0) this.play(this.left < 0 && same.length > 1 ? this.pick(same) : near, .35);
      this.cur.action.setEffectiveTimeScale(this.speed / this.cur.v);      // i piedi restano fermi a terra
    } else if (this.idle.length) {
      if (this.cur?.v || this.left < 0) this.play(this.pick(this.idle), .8);
      this.cur?.action.setEffectiveTimeScale(this.rate);
    }
    this.mixer.update(dt);
    if (!this.head) return;
    if ((this.nextLook -= dt) < 0) { this.want = this.want ? 0 : 1; this.nextLook = this.want ? rnd(1.2, 4) : rnd(2, 7); }
    this.lookW += (((target && this.want) ? 1 : 0) - this.lookW) * (1 - Math.exp(-dt * 5));
    const s = this.noise.map(n => .5 * Math.sin(n[0] * 6.28 * this.t + n[2]) + .3 * Math.sin(n[1] * 6.28 * this.t + n[3]));
    let yaw = .05 * s[0], pit = .03 * s[1];
    if (target && this.lookW > .01) {                       // ogni tanto guarda chi lo osserva
      const p = this.head.getWorldPosition(new THREE.Vector3()), f = new THREE.Vector3(0, 0, 1).applyQuaternion(this.root.getWorldQuaternion(new THREE.Quaternion()));
      const d = target.clone().sub(p), y = Math.atan2(d.x, d.z) - Math.atan2(f.x, f.z);
      const yw = Math.atan2(Math.sin(y), Math.cos(y));
      if (Math.abs(yw) < 1.5) { yaw += clamp(yw, -.75, .75) * .6 * this.lookW; pit -= clamp(Math.atan2(d.y, Math.hypot(d.x, d.z)), -.4, .4) * .5 * this.lookW; }
    }
    const q = this.head.parent.getWorldQuaternion(new THREE.Quaternion()), rq = this.root.getWorldQuaternion(new THREE.Quaternion());
    const r = new THREE.Quaternion().setFromEuler(new THREE.Euler(pit, yaw, .03 * s[2], 'YXZ'));
    r.premultiply(rq).multiply(rq.clone().invert());
    this.head.quaternion.premultiply(q.clone().invert().multiply(r).multiply(q));
  }
}

// ------------------------------------------------------------------ sangue
const RHO = 1060, SIG = .058;
const visc = s => .00345 + (.056 - .00345) * (1 + (3.313 * s) ** 2) ** ((.3568 - 1) / 2);
/** Gocce con resistenza dell'aria, macchie con forma e dimensione calcolate (Scheller-Bousfield, Balthazard, Knock-Davison). */
export class Sangue {
  constructor(scene, { ground = () => 0, normal = null, drops = 1800, stains = 5000 } = {}) {
    this.ground = ground; this.normal = normal; this.live = []; this.head = 0; this.max = stains; this.nd = drops;
    const m = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(.30, .005, .004), roughness: .16, clearcoat: .3, clearcoatRoughness: .05, ior: 1.35, envMapIntensity: .5 });
    this.drops = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), m, drops);
    this.drops.count = 0; this.drops.frustumCulled = false; this.drops.castShadow = true; scene.add(this.drops);
    const [alpha, norm] = Sangue.atlas();
    const sm = new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: .22, clearcoat: .3, clearcoatRoughness: .06, ior: 1.35, envMapIntensity: .45, alphaMap: alpha, alphaTest: .5, normalMap: norm,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    sm.onBeforeCompile = s => {
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec2 cella;')
        .replace('#include <uv_vertex>', '#include <uv_vertex>\n vAlphaMapUv = (uv + cella) * vec2(.25, .5); vNormalMapUv = vAlphaMapUv;');
    };
    const g = new THREE.PlaneGeometry(2, 2); g.rotateX(-Math.PI / 2);
    this.cell = new THREE.InstancedBufferAttribute(new Float32Array(stains * 2), 2); g.setAttribute('cella', this.cell);
    this.stains = new THREE.InstancedMesh(g, sm, stains); this.stains.count = 0; this.stains.frustumCulled = false; this.stains.receiveShadow = true;
    this.stains.setColorAt(0, new THREE.Color(1, 1, 1)); scene.add(this.stains);
    this.grow = []; this.born = new Float32Array(stains); this.time = 0; this.o = new THREE.Object3D(); this.c = new THREE.Color();
  }
  static atlas() {
    const N = 128, W = N * 4, H = N * 2, h = new Float32Array(W * H), a = new Uint8Array(W * H * 4), nn = new Uint8Array(W * H * 4);
    for (let k = 0; k < 8; k++) {
      const spikes = [0, 5, 9, 14, 20, 28, 12, 7][k], A = 720, e = new Float32Array(A).fill(.62);
      for (let w = 2; w < 7; w++) { const b = gauss() * .022 / w * 2, p = rnd(0, 6.28); for (let i = 0; i < A; i++) e[i] += b * Math.cos(w * i / A * 6.2832 + p); }
      for (let s = 0; s < spikes; s++) { const c = rnd(0, 6.28), w = rnd(.03, .07), L = Math.min(-Math.log(1 - Math.random()) * .08, .3);
        for (let i = 0; i < A; i++) { let d = i / A * 6.2832 - c; d = Math.atan2(Math.sin(d), Math.cos(d)); e[i] += L * Math.exp(-((d / w) ** 2)); } }
      const ox = (k % 4) * N, oy = (k >> 2) * N;
      for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
        const u = (x + .5) / N * 2 - 1, v = (y + .5) / N * 2 - 1, r = Math.hypot(u, v), an = (Math.atan2(v, u) / 6.2832 + 1) % 1, q = r / e[Math.floor(an * A) % A];
        const i = (oy + y) * W + ox + x; h[i] = q < 1 ? Math.sqrt(1 - q ** 6) * (.55 + .45 * q * q) : 0;
        const al = clamp((1 - q) * e[0] * N * .5 + .5, 0, 1) * 255; a.set([al, al, al, 255], i * 4);
      }
    }
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = y * W + x, dx = h[y * W + Math.min(x + 1, W - 1)] - h[y * W + Math.max(x - 1, 0)], dy = h[Math.min(y + 1, H - 1) * W + x] - h[Math.max(y - 1, 0) * W + x];
      const n = new THREE.Vector3(-dx * 2.2, -dy * 2.2, 1).normalize(); nn.set([n.x * 127 + 128, n.y * 127 + 128, n.z * 127 + 128, 255], i * 4);
    }
    return [a, nn].map(d => { const t = new THREE.DataTexture(d, W, H); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t; });
  }
  /** Schizzo: ogni chiamata e' diversa. origin/dir in Vector3, speed in m/s, spread in gradi, mm = diametro medio. */
  burst({ origin, dir, speed = 3.5, n = 220, spread = 24, mm = 2.2 }) {
    const u = dir.clone().normalize(), e1 = new THREE.Vector3(0, 1, 0).cross(u); if (e1.lengthSq() < .01) e1.set(1, 0, 0); e1.normalize(); const e2 = u.clone().cross(e1);
    for (let i = 0; i < n && this.live.length < this.nd; i++) {
      const th = Math.abs(gauss()) * spread * Math.PI / 270, ph = rnd(0, 6.2832);
      const v = u.clone().multiplyScalar(Math.cos(th)).addScaledVector(e1, Math.sin(th) * Math.cos(ph)).addScaledVector(e2, Math.sin(th) * Math.sin(ph));
      this.live.push({ p: origin.clone().addScaledVector(v, rnd(0, .01)), v: v.multiplyScalar(speed * rnd(.35, 1.1)), d: clamp(mm * 1e-3 * Math.exp(gauss() * .55 - .25), 2e-4, 6e-3), wait: -Math.log(1 - Math.random()) * .035 });
    }
  }
  stain(p, len, wid, ang, spikes, grow) {
    const i = this.head; this.head = (this.head + 1) % this.max; this.stains.count = Math.min(this.stains.count + 1, this.max);
    const k = spikes < 3 ? 0 : spikes < 7 ? 1 : spikes < 11 ? 2 : spikes < 17 ? 3 : spikes < 24 ? 4 : 5;
    this.cell.setXY(i, k % 4, k >> 2); this.cell.needsUpdate = true; this.born[i] = this.time;
    this.grow.push({ i, p, len, wid, ang, t: 0, T: grow });
    this.stains.setColorAt(i, this.c.setRGB(.24, .004, .003)); this.stains.instanceColor.needsUpdate = true;
  }
  place(s, f) {
    const n = this.normal ? this.normal(s.p.x, s.p.z) : new THREE.Vector3(0, 1, 0);
    this.o.position.copy(s.p); this.o.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), n).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), -s.ang));
    this.o.scale.set(s.len * .8 * f, 1, s.wid * .8 * f); this.o.updateMatrix(); this.stains.setMatrixAt(s.i, this.o.matrix);
  }
  update(dt, wind) {
    this.time += dt;
    const w = wind ? wind.dir.clone().multiplyScalar(wind.now) : null, sub = Math.max(Math.ceil(dt / .004), 1), h = dt / sub;
    let k = 0;
    this.live = this.live.filter(b => {
      if (b.wait > 0) { b.wait -= dt; return true; }
      for (let s = 0; s < sub; s++) {
        const r = w ? b.v.clone().sub(w) : b.v, sp = r.length(), re = Math.max(1.2 * sp * b.d / 1.81e-5, 1e-3), cd = re < 1000 ? 24 / re * (1 + .15 * re ** .687) : .44;
        b.v.addScaledVector(r, -Math.min(.75 * cd * 1.2 / RHO / b.d * sp * h, .5)); b.v.y -= 9.80665 * h; b.p.addScaledVector(b.v, h);
        const y = this.ground(b.p.x, b.p.z);
        if (b.p.y <= y) {
          const v = b.v.length(), si = clamp(-b.v.y / v, .05, 1), vn = v * si, mu = visc(v / b.d), R = RHO * vn * b.d / mu, W = RHO * vn * vn * b.d / SIG;
          const wid = b.d * Math.max(.61 * (R * R * Math.sqrt(W) / R) ** .166, 1), len = Math.min(wid / si, wid * 6), sk = .76 * Math.sqrt(RHO * v * v * b.d / SIG) * si ** 3, an = Math.atan2(b.v.z, b.v.x);
          b.p.y = y + rnd(.0004, .0012); this.stain(b.p.clone(), len, wid, an, sk, Math.max(8 * b.d / v / 3, .01));
          for (let s2 = 0, m = Math.min(Math.floor(sk * .18 * rnd(.4, 1.6)), 6); s2 < m; s2++) {
            const f = an + gauss() * 1.1, D = wid * (.6 - Math.log(1 - Math.random()) * .55), z = b.d * rnd(.1, .35), q = b.p.clone(); q.x += Math.cos(f) * D; q.z += Math.sin(f) * D; q.y = this.ground(q.x, q.z) + .0006;
            this.stain(q, z * 2.2, z * 1.6, f, 0, .02);
          }
          return false;
        }
      }
      const v = b.v.length(); this.o.position.copy(b.p); this.o.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), b.v.clone().divideScalar(v || 1));
      const st = clamp(v * .006 / b.d, 1, 5); this.o.scale.set(b.d / 2, b.d / 2, b.d / 2 * st); this.o.updateMatrix(); this.drops.setMatrixAt(k++, this.o.matrix);
      return true;
    });
    this.drops.count = k; this.drops.instanceMatrix.needsUpdate = true;
    if (this.grow.length) { this.grow = this.grow.filter(s => { s.t += dt; this.place(s, Math.sqrt(clamp(s.t / s.T, .02, 1))); return s.t < s.T; }); this.stains.instanceMatrix.needsUpdate = true; }
    if ((this.aging = (this.aging || 0) + dt) > 2) {        // asciugando diventa bruno
      this.aging = 0; for (let i = 0; i < this.stains.count; i++) { const f = 1 - Math.exp(-(this.time - this.born[i]) / 900); this.stains.setColorAt(i, this.c.setRGB(.24 - .19 * f, .004 + .008 * f, .003 + .003 * f)); }
      if (this.stains.count) this.stains.instanceColor.needsUpdate = true;
    }
  }
}

// ------------------------------------------------------------------ materia (tool Add)
/** Legge materia_splat.ply e la disegna come milioni di piccole particelle illuminate: nessun triangolo. */
export async function loadMatter(src, { metal = 0, rough = .4 } = {}) {
  const buf = src instanceof ArrayBuffer ? src : await (await fetch(src)).arrayBuffer();
  const head = new TextDecoder().decode(buf.slice(0, 2048)), end = head.indexOf('end_header\n') + 11;
  const n = +head.match(/element vertex (\d+)/)[1], names = [...head.matchAll(/property float (\w+)/g)].map(m => m[1]), k = names.length;
  const f = new Float32Array(buf.slice(end, end + n * k * 4)), ix = s => names.indexOf(s);
  const P = new Float32Array(n * 3), N = new Float32Array(n * 3), C = new Float32Array(n * 3), B = new Float32Array(n), c = new THREE.Color();
  const [x, y, z] = ['x', 'y', 'z'].map(ix), [a, b, d] = ['nx', 'ny', 'nz'].map(ix), r = ix('f_dc_0'), sc = ix('scale_0');
  for (let i = 0; i < n; i++) {
    const o = i * k; P.set([f[o + x], f[o + z], -f[o + y]], i * 3); N.set([f[o + a], f[o + d], -f[o + b]], i * 3);
    c.setRGB(...[0, 1, 2].map(j => clamp(.5 + .28209479 * f[o + r + j], 0, 1)), THREE.SRGBColorSpace); C.set([c.r, c.g, c.b], i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('normal', new THREE.BufferAttribute(N, 3)); g.setAttribute('color', new THREE.BufferAttribute(C, 3));
  g.computeBoundingSphere();
  const ce = g.boundingSphere.center, R = g.boundingSphere.radius;
  for (let i = 0; i < n; i++) B[i] = clamp(Math.hypot(P[3 * i] - ce.x, P[3 * i + 1] - ce.y, P[3 * i + 2] - ce.z) / R * .8 + Math.random() * .2, 0, 1);
  g.setAttribute('nascita', new THREE.BufferAttribute(B, 1));
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, metalness: metal, roughness: rough });
  const u = m.userData.u = { uDim: { value: Math.exp(f[sc]) / .62 * 3.2 }, uProg: { value: 1.4 }, uVista: { value: 800 }, uRag: { value: R } };
  m.onBeforeCompile = s => {
    Object.assign(s.uniforms, u);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute float nascita; uniform float uDim, uProg, uVista, uRag; varying float vEta;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vEta = clamp((uProg - nascita) / .3, 0., 1.); float re = 1. - vEta; re *= re;
        vec3 rr = fract(sin(vec3(dot(position, vec3(127.1, 311.7, 74.7)), dot(position, vec3(269.5, 183.3, 246.1)), dot(position, vec3(113.5, 271.9, 124.6)))) * 43758.5453) * 2. - 1.;
        transformed += rr * uRag * 1.6 * re;`)
      .replace('#include <project_vertex>', '#include <project_vertex>\n gl_PointSize = vEta <= 0. ? 0. : max(uDim * uVista / -mvPosition.z, 1.5);');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vEta;')
      .replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\n if (vEta <= 0. || length(gl_PointCoord - .5) > .5) discard;');
  };
  const pts = new THREE.Points(g, m);
  pts.onBeforeRender = (rn, s2, cam) => { u.uVista.value = rn.getDrawingBufferSize(new THREE.Vector2()).y / (2 * Math.tan(cam.fov * Math.PI / 360)); };
  pts.userData.progress = v => { u.uProg.value = v * 1.4; };
  pts.userData.count = n;
  return pts;
}

// ------------------------------------------------------------------ modello completo
const loader = new GLTFLoader();
/** Carica un GLB di SayD con pelo, livelli di dettaglio, occhi e vita propria. */
export async function loadModel(src, { wind = new Vento(), shells = 20, fur = true } = {}) {
  const gltf = src instanceof ArrayBuffer ? await loader.parseAsync(src, '') : await loader.loadAsync(src);
  const root = gltf.scene, lods = {}, box = new THREE.Box3().setFromObject(root);
  const list = []; root.traverse(o => o.isMesh && list.push(o));
  for (const o of list) {
    o.castShadow = !/Cornea/.test(o.name); o.receiveShadow = true; o.frustumCulled = false;
    const m = o.name.match(/_LOD(\d)/); if (m) (lods[+m[1]] ||= []).push(o);
    if (/Cornea/.test(o.material.name)) Object.assign(o.material, { transparent: true, opacity: .12, roughness: .03, depthWrite: false, envMapIntensity: 1.4 });
  }
  const furLevel = lods[1] || lods[0] || [], coat = fur ? furLevel.flatMap(o => addFur(o, wind, { shells })) : [];
  const levels = Object.keys(lods).map(Number).sort();
  // con il pelo la pelle usa la stessa mesh degli strati, altrimenti spunterebbe in mezzo ai peli
  const setLOD = l => { const v = coat.length && l === 0 && lods[1] ? 1 : l; levels.forEach(k => lods[k].forEach(o => { o.visible = k === v; })); coat.forEach((c, i) => { c.visible = l === 0 || (l === 1 && i % 2 === 1); }); };
  if (levels.length) setLOD(0);
  const vita = gltf.animations.length ? new Vita(root, gltf.animations) : null, size = box.getSize(new THREE.Vector3()).length();
  return {
    root, vita, coat, box, size, wind, setLOD,
    update(dt, target, cam) {
      vita?.update(dt, target);
      if (cam && levels.length > 1) { const d = cam.position.distanceTo(root.getWorldPosition(new THREE.Vector3())) / size; const l = d < 9 ? 0 : d < 22 ? 1 : 2; if (l !== this.level) setLOD(this.level = Math.min(l, levels.at(-1))); }
    },
  };
}

// ------------------------------------------------------------------ <sayd-modello>
class SaydModello extends HTMLElement {
  connectedCallback() {
    if (this.ready) return; this.ready = true;
    if (getComputedStyle(this).display === 'inline') this.style.display = 'block';
    if (!this.style.height && this.clientHeight < 10) this.style.height = '420px';
    this.style.position ||= 'relative';
    const io = new IntersectionObserver(e => { this.seen = e.at(-1).isIntersecting; if (this.seen && !this.renderer) this.start().catch(err => this.fail(err)); }, { rootMargin: '200px' });
    io.observe(this); this.io = io;
  }
  disconnectedCallback() { queueMicrotask(() => { if (!this.isConnected) { this.io?.disconnect(); this.renderer?.setAnimationLoop(null); this.renderer?.dispose(); this.ro?.disconnect(); this.renderer = null; this.ready = false; this.replaceChildren(); } }); }
  fail(err) { console.error(err); const p = document.createElement('p'); p.textContent = 'Il modello 3D non si carica: ' + err.message; p.style.cssText = 'padding:1rem;font:14px system-ui'; this.append(p); this.dispatchEvent(new CustomEvent('errore', { detail: err })); }
  async start() {
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches, num = (k, d) => this.hasAttribute(k) ? +this.getAttribute(k) : d;
    const r = this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    r.setPixelRatio(Math.min(devicePixelRatio, 2)); r.shadowMap.enabled = true; r.shadowMap.type = THREE.VSMShadowMap; r.toneMapping = THREE.NeutralToneMapping;
    r.domElement.style.cssText = 'display:block;width:100%;height:100%;touch-action:pan-y'; r.domElement.setAttribute('role', 'img'); r.domElement.setAttribute('aria-label', this.getAttribute('alt') || 'Modello 3D'); this.append(r.domElement);
    const scene = this.scene = new THREE.Scene(); scene.environment = studioEnv(r); scene.environmentIntensity = .75;
    const cam = this.camera = new THREE.PerspectiveCamera(32, 1, .01, 200), ctl = this.controls = new OrbitControls(cam, r.domElement);
    ctl.enableDamping = true; ctl.enablePan = false; ctl.enableZoom = this.hasAttribute('zoom');
    const wind = this.wind = new Vento(num('vento', 1.5));
    const src = this.data || this.getAttribute('src'), matter = this.hasAttribute('materia') || /\.ply$/i.test(this.getAttribute('src') || '');
    let box;
    if (matter) { this.matter = await loadMatter(src, { metal: num('metallo', 0), rough: num('rugosita', .4) }); scene.add(this.matter); box = new THREE.Box3().setFromObject(this.matter); this.t0 = still ? -99 : 0; }
    else { this.model = await loadModel(src, { wind, shells: num('strati', 20) }); scene.add(this.model.root); box = this.model.box; }
    const c = box.getCenter(new THREE.Vector3()), R = box.getSize(new THREE.Vector3()).length() / 2;
    const key = new THREE.DirectionalLight('#fff0dc', 2.6); key.position.copy(c).add(new THREE.Vector3(-1, 1.5, 1.2).multiplyScalar(R * 2.4)); key.target.position.copy(c); key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024); Object.assign(key.shadow.camera, { left: -R * 1.6, right: R * 1.6, top: R * 1.6, bottom: -R * 1.6, near: .01, far: R * 9 }); key.shadow.bias = -.0004; key.shadow.normalBias = R * .004; key.shadow.radius = 9; key.shadow.blurSamples = 20;
    scene.add(key, key.target);
    const rim = new THREE.DirectionalLight('#dfe9ff', 1.6); rim.position.copy(c).add(new THREE.Vector3(1.4, 1.1, -1.8).multiplyScalar(R * 2)); rim.target = key.target; scene.add(rim);
    const floor = new THREE.Mesh(new THREE.CircleGeometry(R * 6, 64), new THREE.ShadowMaterial({ opacity: .32 })); floor.rotation.x = -Math.PI / 2; floor.position.y = box.min.y; floor.receiveShadow = true; scene.add(floor);
    this.floor = box.min.y; this.blood = null;
    const az = num('angolo', 28) * Math.PI / 180, fit = () => {
      const w = this.clientWidth || 1, h = this.clientHeight || 1; r.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix();
      const t = Math.tan(cam.fov * Math.PI / 360) * Math.min(1, cam.aspect), D = R / Math.sin(Math.atan(t)) * num('distanza', 1);
      if (!this.framed) { cam.position.set(c.x + Math.sin(az) * D, c.y + D * .16, c.z + Math.cos(az) * D); ctl.target.copy(c); this.framed = true; } ctl.minDistance = R * .6; ctl.maxDistance = D * 2.5; ctl.maxPolarAngle = Math.PI * .52;
    };
    fit(); this.ro = new ResizeObserver(fit); this.ro.observe(this);
    let last = performance.now();
    r.setAnimationLoop(now => {
      const dt = Math.min((now - last) / 1000, .05); last = now; if (!this.seen && this.seen !== undefined) return;
      const k = still ? 0 : dt; wind.update(k); this.model?.update(k, cam.position); this.blood?.update(k, wind);
      if (this.matter && this.t0 >= 0 && this.t0 < 5) { this.t0 += dt; this.matter.userData.progress(jerk(this.t0 / 5)); }
      ctl.update(); r.render(scene, cam);
    });
    this.dispatchEvent(new CustomEvent('pronto'));
  }
  /** Schizzo di sangue dal punto indicato (metri, coordinate della scena). */
  schizzo(origin = null, dir = null, opt = {}) {
    this.blood ||= new Sangue(this.scene, { ground: () => this.floor });
    const b = this.model?.box; const o = origin || new THREE.Vector3(0, b ? (b.min.y + b.max.y) / 2 : .5, 0).add(new THREE.Vector3(rnd(-.02, .02), 0, .1));
    this.blood.burst({ origin: o, dir: dir || new THREE.Vector3(rnd(-1, 1), rnd(.2, .9), rnd(.3, 1)), speed: rnd(1.6, 3), n: 260, ...opt });
  }
  riassembla() { if (this.matter) this.t0 = 0; }
}
if (typeof customElements !== 'undefined' && !customElements.get('sayd-modello')) customElements.define('sayd-modello', SaydModello);
export { THREE, SaydModello };
