// Gioco di partenza SayD: mondo aperto con terreno, erba nel vento, rocce, sole vero, branco vivo e sangue.
// Ogni avvio genera un mondo diverso. Per rifare lo stesso: aggiungi ?seme=123 all'indirizzo.
import { THREE, loadModel, Vento, Sangue } from 'sayd';
import { Sky } from 'three/addons/objects/Sky.js';

const seed = +(new URLSearchParams(location.search).get('seme') ?? Math.floor(Math.random() * 1e6));
let s0 = seed >>> 0;
const rng = () => { s0 = (s0 + 0x6D2B79F5) | 0; let t = Math.imul(s0 ^ (s0 >>> 15), 1 | s0); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const R = (a, b) => a + rng() * (b - a), clamp = (x, a, b) => Math.min(Math.max(x, a), b), $ = i => document.getElementById(i);

// ---------------------------------------------------------------- terreno: rumore frattale, stessa formula per grafica e fisica
const P = Array.from({ length: 512 }, () => rng());
const hash = (x, y) => P[(((x & 255) * 57 + (y & 255) * 131) ^ ((x * 7 + y * 13) & 511)) & 511];
const vn = (x, y) => { const i = Math.floor(x), j = Math.floor(y), f = x - i, g = y - j, u = f * f * f * (f * (f * 6 - 15) + 10), v = g * g * g * (g * (g * 6 - 15) + 10);
  return (hash(i, j) * (1 - u) + hash(i + 1, j) * u) * (1 - v) + (hash(i, j + 1) * (1 - u) + hash(i + 1, j + 1) * u) * v; };
const fbm = (x, y, o = 6) => { let a = .5, r = 0; for (let k = 0; k < o; k++) { r += a * vn(x, y); x = x * 2.03 + 17.1; y = y * 2.03 + 9.2; a *= .5; } return r; };
const SIZE = 240;
const height = (x, z) => { const d = Math.hypot(x, z); return (fbm(x * .018 + 40, z * .018 + 40) - .5) * 13 * Math.min(d / 26, 1) + (fbm(x * .12, z * .12, 4) - .5) * .5 + Math.max(d - 85, 0) ** 1.55 * .045; };
const normal = (x, z) => { const e = .12; return new THREE.Vector3(height(x - e, z) - height(x + e, z), 2 * e, height(x, z - e) - height(x, z + e)).normalize(); };

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75)); renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = .62;
document.body.prepend(renderer.domElement);
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(48, 1, .05, 900), wind = new Vento(R(2, 6), new THREE.Vector3(R(-1, 1), 0, R(-1, 1)));

// ---------------------------------------------------------------- sole e cielo (temperatura di colore secondo l'altezza)
const sky = new Sky(); sky.scale.setScalar(800); scene.add(sky);
Object.assign(sky.material.uniforms.turbidity, { value: R(2, 7) }); sky.material.uniforms.rayleigh.value = 1.6; sky.material.uniforms.mieCoefficient.value = .004; sky.material.uniforms.mieDirectionalG.value = .82;
const sun = new THREE.DirectionalLight('#fff', 4), hemi = new THREE.HemisphereLight('#bcd4ee', '#5b5138', .9);
sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 90 }); sun.shadow.bias = -.0005; sun.shadow.normalBias = .02;
scene.add(sun, sun.target, hemi); scene.fog = new THREE.FogExp2('#b9c7d2', .0065);
const pmrem = new THREE.PMREMGenerator(renderer), sunDir = new THREE.Vector3(); let env, ora = R(8, 17.5);
function daylight() {
  const el = Math.max(Math.sin((ora - 6) / 12 * Math.PI) * 62, 1.5) * Math.PI / 180, az = (ora - 12) / 12 * Math.PI;
  sunDir.setFromSphericalCoords(1, Math.PI / 2 - el, az); sky.material.uniforms.sunPosition.value.copy(sunDir);
  const air = 1 / (Math.sin(el) + .05), warm = Math.exp(-.09 * air);          // l'aria toglie il blu: tramonto caldo
  sun.color.setRGB(1, .55 + .42 * warm, .22 + .68 * warm ** 1.6); sun.intensity = 5 * Math.exp(-.11 * air); hemi.intensity = .35 + .75 * Math.sin(el);
  scene.fog.color.setRGB(.60 + .1 * (1 - warm), .66, .74 * (.75 + .25 * warm)).multiplyScalar(.55 + .45 * Math.sin(el));
  env?.dispose(); const es = new THREE.Scene(); const k = sky.clone(); es.add(k); env = pmrem.fromScene(es, 0, .1, 2000); scene.environment = env.texture; scene.environmentIntensity = .32;
}
daylight();

// ---------------------------------------------------------------- suolo
{ const n = 260, g = new THREE.PlaneGeometry(SIZE, SIZE, n, n); g.rotateX(-Math.PI / 2); const p = g.attributes.position, c = new Float32Array(p.count * 3), col = new THREE.Color(), a = new THREE.Color('#5d6235'), b = new THREE.Color('#7b6a48'), r = new THREE.Color('#77736a');
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), z = p.getZ(i); p.setY(i, height(x, z)); const sl = 1 - normal(x, z).y; col.copy(a).lerp(b, clamp(fbm(x * .09, z * .09, 4) * 1.7 - .45, 0, 1)).lerp(r, clamp(sl * 7 - .5, 0, 1)).multiplyScalar(.75 + .5 * vn(x * 1.7, z * 1.7)); c.set([col.r, col.g, col.b], i * 3); }
  g.setAttribute('color', new THREE.BufferAttribute(c, 3)); g.computeVertexNormals();
  const N = 256, d = new Uint8Array(N * N * 4), h = (x, y) => fbm(x * .16, y * .16, 4) + .35 * vn(x * .7, y * .7);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const u = new THREE.Vector3((h(x - 1, y) - h(x + 1, y)) * 2.4, (h(x, y - 1) - h(x, y + 1)) * 2.4, 1).normalize(); d.set([u.x * 127 + 128, u.y * 127 + 128, u.z * 127 + 128, 255], (y * N + x) * 4); }
  const t = new THREE.DataTexture(d, N, N); t.wrapS = t.wrapT = THREE.MirroredRepeatWrapping; t.repeat.set(SIZE / 1.6, SIZE / 1.6); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = 8; t.needsUpdate = true;
  const m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .96, normalMap: t, normalScale: new THREE.Vector2(.45, .45) })); m.receiveShadow = true; scene.add(m); }

// ---------------------------------------------------------------- erba: un prato fitto che segue il giocatore; ogni filo e' diverso e si piega con le raffiche
const RAGG = 15, HN = 512, grassU = { uGioc: { value: new THREE.Vector3() }, uTempoE: wind.uniforms.uTempo, uVentoE: wind.uniforms.uVento, uQuota: { value: null } };
{ const q = new Float32Array(HN * HN * 4);                 // quota, pendenza e fertilita' del terreno per la scheda grafica
  for (let j = 0; j < HN; j++) for (let i = 0; i < HN; i++) { const x = ((i + .5) / HN - .5) * SIZE, z = ((j + .5) / HN - .5) * SIZE, y = height(x, z), n = Math.hypot(height(x + .3, z) - y, height(x, z + .3) - y) / .3;
    q.set([y, clamp(1.25 - n * 1.6, 0, 1), clamp(1.75 - fbm(x * .09, z * .09, 4) * 1.75, .12, 1), vn(x * .5, z * .5)], (j * HN + i) * 4); }
  const t = new THREE.DataTexture(q, HN, HN, THREE.RGBAFormat, THREE.FloatType); t.needsUpdate = true; grassU.uQuota.value = t;
  const seg = 4, v = [], ix = []; for (let i = 0; i <= seg; i++) { const y = i / seg, w = .5 * (1 - y ** 1.6); v.push(-w, y, 0, w, y, 0); if (i < seg) { const k = i * 2; ix.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); } }
  const g = new THREE.InstancedBufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(v.map((_, i) => i % 3 === 1 ? 1 : 0), 3)); g.setIndex(ix);
  const N = innerWidth < 700 ? 60000 : 150000, a = new Float32Array(N * 4), b = new Float32Array(N * 4);
  for (let k = 0; k < N; k++) { a.set([R(0, 2 * RAGG), R(0, 6.2832), R(0, 2 * RAGG), rng()], k * 4); b.set([R(.06, .19) + (rng() < .06 ? .1 : 0), R(.004, .009), rng(), R(-.7, .7)], k * 4); }
  g.setAttribute('ia', new THREE.InstancedBufferAttribute(a, 4)); g.setAttribute('ib', new THREE.InstancedBufferAttribute(b, 4)); g.instanceCount = N;
  const m = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: .72 });
  m.onBeforeCompile = s => { Object.assign(s.uniforms, grassU);
    s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
      attribute vec4 ia, ib; uniform vec3 uGioc, uVentoE; uniform float uTempoE; uniform sampler2D uQuota; varying float vAl; varying float vTi;
      vec4 quota(vec2 p){ p = (p / ${SIZE.toFixed(1)} + .5) * ${HN.toFixed(1)} - .5; ivec2 i = ivec2(floor(p)); vec2 f = fract(p); return mix(mix(texelFetch(uQuota, i, 0), texelFetch(uQuota, i + ivec2(1,0), 0), f.x), mix(texelFetch(uQuota, i + ivec2(0,1), 0), texelFetch(uQuota, i + ivec2(1,1), 0), f.x), f.y); }
      float nz(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); vec4 h = fract(sin(vec4(dot(i,vec2(127.1,311.7)), dot(i+vec2(1,0),vec2(127.1,311.7)), dot(i+vec2(0,1),vec2(127.1,311.7)), dot(i+1.,vec2(127.1,311.7))))*43758.5); return mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y); }`)
      .replace('#include <beginnormal_vertex>', 'vec3 objectNormal = normalize(vec3(sin(ia.y) * .35, 1., cos(ia.y) * .35));')
      .replace('#include <begin_vertex>', `float y = position.y; vAl = y; vTi = ib.z; vec2 di = vec2(cos(ia.y), sin(ia.y));
      vec2 xz = mod(ia.xz - uGioc.xz, ${(2 * RAGG).toFixed(1)}) - ${RAGG.toFixed(1)}; float lo = length(xz); xz += uGioc.xz; vec4 qu = quota(xz);
      float al = ib.x * (.55 + .9 * qu.w) * smoothstep(${RAGG.toFixed(1)}, ${(RAGG * .55).toFixed(1)}, lo) * step(ia.w, qu.y * qu.z); float la = ib.y * (1. + lo * .2);
      vec3 transformed = vec3(di.x * position.x * la * 2., y * al, di.y * position.x * la * 2.);
      float gu = nz((xz - uVentoE.xz * uTempoE * .6) * .35) * 1.5 + .25 + .3 * sin(uTempoE * (5. + 4. * ib.z) + ib.z * 40.);
      vec2 be = uVentoE.xz * .055 * gu + vec2(-di.y, di.x) * ib.w * .9; vec2 pi = xz - uGioc.xz; be += normalize(pi + 1e-4) * smoothstep(.38, .05, length(pi)) * 1.6;
      float am = length(be); be /= sqrt(1. + am * am); transformed.xz += be * y * y * al; transformed.y *= 1. - .45 * dot(be, be) * y; transformed += vec3(xz.x, qu.x - .008, xz.y); if (al <= 0.) transformed = vec3(0., -999., 0.);`);
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vAl, vTi;').replace('#include <color_fragment>', 'diffuseColor.rgb = mix(mix(vec3(.060,.075,.022), vec3(.21,.27,.085), vAl), vec3(.29,.25,.11) * (.35 + vAl), step(.8, vTi) * .8) * (.8 + .4 * vTi);'); };
  const e = new THREE.Mesh(g, m); e.frustumCulled = false; e.receiveShadow = true; scene.add(e); }

// ---------------------------------------------------------------- rocce: 6 forme scolpite dal rumore, tutte girate e scalate in modo diverso
for (let k = 0; k < 6; k++) { const g = new THREE.IcosahedronGeometry(1, 14), p = g.attributes.position, o = R(0, 99), c = new Float32Array(p.count * 3), v = new THREE.Vector3(), cuts = Array.from({ length: 9 }, () => [new THREE.Vector3(R(-1, 1), R(-1, 1), R(-1, 1)).normalize(), R(.55, .9)]);
  for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); for (const [n, d] of cuts) { const q = v.dot(n) - d; if (q > 0) v.addScaledVector(n, -q * .92); } const q = fbm(v.x * 2.2 + o + v.z, v.y * 2.2 + o - v.z, 5) - .5; v.multiplyScalar(1 + q * .32); p.setXYZ(i, v.x, v.y * .72, v.z); const l = .30 + .28 * fbm(v.x * 5 + o, v.y * 5 + v.z * 5, 5); const mo = clamp(v.y * 1.6 - .2 + q * 3, 0, 1) * .55; c.set([l * (1 - mo) + .10 * mo, l * .97 * (1 - mo) + .13 * mo, l * .9 * (1 - mo) + .035 * mo], i * 3); }
  g.setAttribute('color', new THREE.BufferAttribute(c, 3)); g.computeVertexNormals();
  const n = 16, m = new THREE.InstancedMesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: .93 }), n), ob = new THREE.Object3D();
  for (let i = 0; i < n; i++) { const r = 5 + 80 * Math.sqrt(rng()), q = R(0, 6.28), x = r * Math.cos(q), z = r * Math.sin(q), sc = .12 + 1.1 * rng() ** 4; ob.position.set(x, height(x, z) + sc * .1, z); ob.rotation.set(R(-.3, .3), R(0, 6.28), R(-.3, .3)); ob.scale.set(sc * R(.8, 1.3), sc * R(.7, 1.1), sc * R(.8, 1.3)); ob.updateMatrix(); m.setMatrixAt(i, ob.matrix); }
  m.castShadow = m.receiveShadow = true; scene.add(m); }

// ---------------------------------------------------------------- personaggi
const blood = new Sangue(scene, { ground: height, normal });
const buf = await (await fetch(window.SAYD_MODELLO)).arrayBuffer();
async function actor(shells) { const m = await loadModel(buf.slice(0), { wind, shells }); const g = new THREE.Group(); g.add(m.root); scene.add(g); return Object.assign(m, { g, yaw: R(0, 6.28), v: 0, want: 0, turn: 0, hurt: 0, next: 0 }); }
const hero = await actor(20), pack = await Promise.all(Array.from({ length: 4 }, () => actor(12)));
const top = Math.max(...hero.vita?.move.map(c => c.v) ?? [0]), walk = Math.min(...hero.vita?.move.map(c => c.v) ?? [0]);
pack.forEach((a, i) => { const q = i / pack.length * 6.28 + R(0, 1), r = R(3, 7); a.g.position.set(Math.cos(q) * r, 0, Math.sin(q) * r); a.g.scale.setScalar(R(.88, 1.1)); });
const up = new THREE.Vector3(0, 1, 0), tall = hero.box.getSize(new THREE.Vector3()).y;
function move(a, dt) {
  a.v += (a.want - a.v) * (1 - Math.exp(-dt * 4)); const p = a.g.position; p.x += Math.sin(a.yaw) * a.v * dt; p.z += Math.cos(a.yaw) * a.v * dt; const d = Math.hypot(p.x, p.z); if (d > 100) { p.x *= 100 / d; p.z *= 100 / d; } p.y = height(p.x, p.z);
  const n = up.clone().lerp(normal(p.x, p.z), hero.root.getObjectByName('pl_su') ? .8 : .12).normalize(), q = new THREE.Quaternion().setFromUnitVectors(up, n).multiply(new THREE.Quaternion().setFromAxisAngle(up, a.yaw)); a.g.quaternion.slerp(q, 1 - Math.exp(-dt * 10));
  a.vita?.setSpeed(a.v / a.g.scale.x);
}
// ---------------------------------------------------------------- comandi
const key = {}; let cy = Math.PI, cp = .22, dist = tall * 3.4, touch = {};
addEventListener('keydown', e => { key[e.code] = true; if (e.code === 'KeyV') wind.speed = wind.speed > 14 ? .5 : wind.speed + 3; if (e.code === 'KeyT') { ora = ora >= 18 ? 6.5 : ora + 1; daylight(); } if (e.code === 'KeyH') $('aiuto').style.opacity = $('aiuto').style.opacity === '0' ? 1 : 0; });
addEventListener('keyup', e => { key[e.code] = false; }); addEventListener('blur', () => { for (const k in key) key[k] = false; });
const cv = renderer.domElement; cv.style.touchAction = 'none';
cv.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse') { if (document.pointerLockElement === cv) hit(); else cv.requestPointerLock?.()?.catch?.(() => {}); } touch[e.pointerId] = { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, left: e.clientX < innerWidth / 2, t: performance.now() }; });
cv.addEventListener('pointermove', e => { const look = (x, y) => { cy -= x * .0032; cp = clamp(cp + y * .0026, -.12, 1.25); }; if (document.pointerLockElement === cv) return look(e.movementX, e.movementY); const t = touch[e.pointerId]; if (!t) return; if (!t.left || e.pointerType === 'mouse') look(e.clientX - t.x, e.clientY - t.y); t.x = e.clientX; t.y = e.clientY; });
const end = e => { const t = touch[e.pointerId]; if (t && e.pointerType !== 'mouse' && performance.now() - t.t < 220 && Math.hypot(t.x - t.sx, t.y - t.sy) < 10) hit(); delete touch[e.pointerId]; }; cv.addEventListener('pointerup', end); cv.addEventListener('pointercancel', end);
cv.addEventListener('wheel', e => { dist = clamp(dist * Math.exp(e.deltaY * .001), tall * 1.5, tall * 14); }, { passive: true });
function hit() {                                             // colpo davanti al protagonista: schizzo sempre diverso, il branco reagisce
  const f = new THREE.Vector3(Math.sin(hero.yaw), 0, Math.cos(hero.yaw)), p = hero.g.position; let best = null, bd = 2.6;
  for (const a of pack) { const d = a.g.position.clone().sub(p); if (d.length() < bd && d.clone().normalize().dot(f) > .2) { best = a; bd = d.length(); } }
  if (best) { const o = best.g.position.clone().add(new THREE.Vector3(0, tall * R(.45, .7), 0)); blood.burst({ origin: o, dir: f.clone().add(new THREE.Vector3(R(-.6, .6), R(.1, .9), R(-.6, .6))), speed: R(1.8, 4), n: Math.floor(R(160, 420)), spread: R(14, 38) }); best.hurt = 6; best.yaw = Math.atan2(f.x, f.z) + R(-.7, .7); }
  for (const a of pack) if (a !== best && a.g.position.distanceTo(p) < 9) { a.hurt = R(2, 4); a.yaw = Math.atan2(a.g.position.x - p.x, a.g.position.z - p.z); }
  return !!best;
}
const resize = () => { renderer.setSize(innerWidth, innerHeight); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); }; addEventListener('resize', resize); resize();

let last = performance.now(), fps = 60, tick = 0; const aim = new THREE.Vector3();
function step(dt) {
  let x = (key.KeyD || key.ArrowRight ? 1 : 0) - (key.KeyA || key.ArrowLeft ? 1 : 0), z = (key.KeyW || key.ArrowUp ? 1 : 0) - (key.KeyS || key.ArrowDown ? 1 : 0), run = key.ShiftLeft || key.ShiftRight;
  for (const t of Object.values(touch)) if (t.left && document.pointerLockElement !== cv) { const a = (t.x - t.sx) / 60, b = (t.sy - t.y) / 60; if (Math.hypot(a, b) > .25) { x = a; z = b; run = Math.hypot(a, b) > 1.2; } }
  if (x || z) { const w = cy + Math.PI + Math.atan2(-x, z), d = Math.atan2(Math.sin(w - hero.yaw), Math.cos(w - hero.yaw)); hero.yaw += d * (1 - Math.exp(-dt * 7)); hero.want = run ? top : walk * 1.05; } else hero.want = 0;
  move(hero, dt);
  for (const a of pack) { a.next -= dt; a.hurt -= dt; if (a.hurt > 0) a.want = top * .95; else if (a.next < 0) { a.next = R(2, 9); a.want = Math.random() < .5 ? 0 : walk * (.85 + Math.random() * .4); a.turn = (Math.random() - .5) * .8; if (a.g.position.distanceTo(hero.g.position) > 22) a.yaw = Math.atan2(hero.g.position.x - a.g.position.x, hero.g.position.z - a.g.position.z); }
    if (a.want) a.yaw += a.turn * dt; move(a, dt); a.update(dt, hero.g.position.clone().add(new THREE.Vector3(0, tall * .8, 0)), camera); }
  wind.update(dt); hero.update(dt, null, camera); blood.update(dt, wind); grassU.uGioc.value.copy(hero.g.position);
  aim.lerp(hero.g.position.clone().add(new THREE.Vector3(0, tall * .72, 0)), 1 - Math.exp(-dt * 12)); camera.position.set(aim.x + Math.sin(cy) * Math.cos(cp) * dist, aim.y + Math.sin(cp) * dist, aim.z + Math.cos(cy) * Math.cos(cp) * dist);
  camera.position.y = Math.max(camera.position.y, height(camera.position.x, camera.position.z) + .18); camera.lookAt(aim);
  sun.target.position.copy(hero.g.position); sun.position.copy(hero.g.position).addScaledVector(sunDir, 45);
}
aim.copy(hero.g.position).setY(height(0, 0) + tall * .72);
renderer.setAnimationLoop(now => { const dt = Math.min((now - last) / 1000, .05); fps += (1000 / Math.max(now - last, 1) - fps) * .05; last = now; step(dt); renderer.render(scene, camera);
  if (tick++ % 20 === 0) $('stato').textContent = `mondo ${seed} · ${Math.floor(ora)}:${String(Math.floor(ora % 1 * 60)).padStart(2, '0')} · vento ${wind.now.toFixed(1)} m/s · ${Math.round(fps)} fps`; });
setTimeout(() => { $('aiuto').style.opacity = 0; }, 14000);
Object.assign(window, { pronto: true, gioco: { hero, pack, blood, wind, key, hit, step, camera, set: (a, b, d) => { cy = a; cp = b; dist = d; }, ora: h => { ora = h; daylight(); } } });
