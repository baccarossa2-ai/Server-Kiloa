// Test senza rete: KV e cache finti in memoria, fetch finto per Resend e per i file dell'emulatore.
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { ASSETS } from "../src/index.js";
import { parseDhcp, buildDhcpReply, LanSwitch } from "../src/lan.js";
import { serveWisp, isBlocked } from "../src/wisp.js";

function makeKV() {
  const m = new Map();
  return {
    m,
    async get(k) { return m.has(k) ? m.get(k) : null; },
    async put(k, v) { m.set(k, String(v)); },
    async delete(k) { m.delete(k); },
  };
}

const cacheStore = new Map();
globalThis.caches = {
  default: {
    async match(req) { const r = cacheStore.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { cacheStore.set(req.url, res); },
  },
};

function setup() {
  const state = { lastEmail: null, upstream: [], doCalls: [] };
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith("https://api.resend.com/")) {
      state.lastEmail = JSON.parse(init.body);
      return new Response(JSON.stringify({ id: "x" }), { status: 200 });
    }
    state.upstream.push(url);
    return new Response("BYTES:" + url, { status: 200 });
  };
  const stubNs = (name) => ({
    idFromName: (n) => ({ name: n }),
    newUniqueId: () => ({ name: "unique" }),
    get: (id) => ({ fetch: async () => { state.doCalls.push({ ns: name, id: id.name }); return new Response("ws-ok", { status: 200 }); } }),
  });
  const env = { KV: makeKV(), OWNER_EMAIL: "owner@example.com", RESEND_API_KEY: "re_x", PLAYRELAY_URL: "https://example.org", LAN: stubNs("LAN"), WISP: stubNs("WISP") };
  return { env, state };
}

const ORIGIN = "https://kiloa.example.workers.dev";
const req = (path, { method = "GET", body, cookie, ip = "1.2.3.4", headers = {} } = {}) =>
  new Request(ORIGIN + path, {
    method,
    headers: { "content-type": "application/json", origin: ORIGIN, "cf-connecting-ip": ip, ...(cookie ? { cookie } : {}), ...headers },
    body: body ? JSON.stringify(body) : undefined,
  });
const call = (env, r) => worker.fetch(r, env, { waitUntil(p) { return p; } });

async function login(env, state) {
  let res = await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "Marco <b>" } }));
  assert.equal(res.status, 200);
  const code = state.lastEmail.html.match(/<b>(\d{8})<\/b>/)[1];
  res = await call(env, req("/_k/api/verify", { method: "POST", body: { code } }));
  assert.equal(res.status, 200);
  return { cookie: res.headers.get("set-cookie").split(";")[0], code };
}

test("pagina pubblica, tutto il resto richiede la sessione", async () => {
  const { env } = setup();
  assert.equal((await call(env, req("/"))).headers.get("location"), ORIGIN + "/_k/");
  const page = await call(env, req("/_k/"));
  assert.equal(page.status, 200);
  assert.match(await page.text(), /Kiloa Linux/);
  assert.equal((await call(env, req("/_k/api/me"))).status, 401);
  assert.equal((await call(env, req("/_k/v86/linux.bin"))).status, 401);
  assert.equal((await call(env, req("/_k/net/lan", { headers: { upgrade: "websocket" } }))).status, 401);
});

test("codice via email: arriva al proprietario, nome escapato, monouso", async () => {
  const { env, state } = setup();
  const { cookie, code } = await login(env, state);
  assert.deepEqual(state.lastEmail.to, ["owner@example.com"]);
  assert.match(state.lastEmail.html, /Marco &lt;b&gt;/);
  assert.match(cookie, /^kiloa_s=[a-f0-9]{64}$/);
  assert.equal((await call(env, req("/_k/api/verify", { method: "POST", body: { code } }))).status, 401);
  assert.equal((await (await call(env, req("/_k/api/me", { cookie }))).json()).name, "Marco <b>");
});

test("limite richieste per IP e blocco dopo troppi codici sbagliati", async () => {
  const { env } = setup();
  assert.equal((await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "A" } }))).status, 200);
  assert.equal((await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "A" } }))).status, 429);
  for (let i = 0; i < 8; i++) {
    assert.equal((await call(env, req("/_k/api/verify", { method: "POST", body: { code: "00000000" }, ip: "9.9.9.9" }))).status, 401);
  }
  assert.equal((await call(env, req("/_k/api/verify", { method: "POST", body: { code: "00000000" }, ip: "9.9.9.9" }))).status, 429);
});

test("POST da un'altra origine rifiutato (anti-CSRF)", async () => {
  const { env } = setup();
  const r = new Request(ORIGIN + "/_k/api/request-code", { method: "POST", headers: { origin: "https://evil.example" }, body: "{}" });
  assert.equal((await call(env, r)).status, 403);
});

test("file dell'emulatore: solo quelli previsti, scaricati una volta e poi dalla cache", async () => {
  const { env, state } = setup();
  const { cookie } = await login(env, state);
  const a = await call(env, req("/_k/v86/linux.bin", { cookie }));
  assert.equal(a.status, 200);
  assert.equal(await a.text(), "BYTES:" + ASSETS["linux.bin"].url);
  await call(env, req("/_k/v86/linux.bin", { cookie }));
  assert.equal(state.upstream.filter((u) => u === ASSETS["linux.bin"].url).length, 1, "seconda volta dalla cache");
  assert.equal((await call(env, req("/_k/v86/v86.wasm", { cookie }))).headers.get("content-type"), "application/wasm");
  assert.equal((await call(env, req("/_k/v86/..%2Fsecret", { cookie }))).status, 404);
  assert.equal((await call(env, req("/_k/v86/constructor", { cookie }))).status, 404);
});

test("WebSocket di rete: instradati ai Durable Object giusti, con controllo dell'origine", async () => {
  const { env, state } = setup();
  const { cookie } = await login(env, state);
  await call(env, req("/_k/net/lan", { cookie, headers: { upgrade: "websocket" } }));
  await call(env, req("/_k/net/internet", { cookie, headers: { upgrade: "websocket" } }));
  assert.deepEqual(state.doCalls, [{ ns: "LAN", id: "lan" }, { ns: "WISP", id: "unique" }]);
  const evil = await call(env, req("/_k/net/lan", { cookie, headers: { upgrade: "websocket", origin: "https://evil.example" } }));
  assert.equal(evil.status, 403);
});

test("interruttore di chiusura: tutto risponde 503", async () => {
  const { env } = setup();
  await env.KV.put("disabled", "1");
  assert.equal((await call(env, req("/_k/"))).status, 503);
});

// ---------- Rete Kiloa (switch + DHCP) ----------

function dhcpDiscover(mac, type = 1) {
  const reply = buildDhcpReply({ xid: [1, 2, 3, 4], flags: [0, 0], chaddr: [...mac, ...new Array(10).fill(0)] }, [0, 0, 0, 0], type);
  // Trasforma la risposta in una richiesta: op=1, porta 67, mittente = client.
  reply[42] = 1;
  reply.set([0, 68, 0, 67], 34);
  reply.set(mac, 6);
  return reply;
}

test("DHCP: riconosce DISCOVER/REQUEST e risponde con un IP 10.77.0.x", () => {
  const mac = [0x00, 0x22, 0x15, 0x55, 0x12, 0xac];
  const req1 = parseDhcp(dhcpDiscover(mac, 1));
  assert.equal(req1.type, 1);
  assert.equal(req1.mac, "00:22:15:55:12:ac");
  const offer = buildDhcpReply(req1, [10, 77, 0, 5], 2);
  assert.deepEqual([...offer.subarray(42 + 16, 42 + 20)], [10, 77, 0, 5]);
  // checksum IPv4 corretto: la somma dell'header con il checksum fa 0xffff
  let s = 0;
  for (let i = 14; i < 34; i += 2) s += (offer[i] << 8) | offer[i + 1];
  while (s >> 16) s = (s & 0xffff) + (s >> 16);
  assert.equal(s, 0xffff);
  assert.equal(parseDhcp(offer), null, "una risposta non è una richiesta");
});

function fakeWs(name) {
  return { name, sent: [], att: null, send(b) { this.sent.push(b); }, serializeAttachment(a) { this.att = a; }, deserializeAttachment() { return this.att; } };
}
function fakeCtx(sockets) {
  const store = new Map();
  return {
    getWebSockets: () => sockets,
    storage: { async get(k) { return store.get(k); }, async put(obj) { for (const [k, v] of Object.entries(obj)) store.set(k, v); } },
  };
}
function eth(dst, src, payload = [0x08, 0x06, 1, 2, 3]) {
  return new Uint8Array([...dst, ...src, ...payload, ...new Array(40).fill(0)]).buffer;
}

test("switch: broadcast a tutti tranne il mittente, unicast solo al destinatario, IP stabili", async () => {
  const a = fakeWs("a"), b = fakeWs("b"), c = fakeWs("c");
  const sw = new LanSwitch(fakeCtx([a, b, c]), {});
  const A = [2, 0, 0, 0, 0, 0xa], B = [2, 0, 0, 0, 0, 0xb], C = [2, 0, 0, 0, 0, 0xc];
  await sw.webSocketMessage(b, eth([255, 255, 255, 255, 255, 255], B));
  await sw.webSocketMessage(c, eth([255, 255, 255, 255, 255, 255], C));
  assert.equal(a.sent.length, 2);
  assert.equal(b.sent.length, 1);
  a.sent.length = b.sent.length = c.sent.length = 0;
  await sw.webSocketMessage(a, eth(B, A));
  assert.equal(b.sent.length, 1);
  assert.equal(c.sent.length, 0, "l'unicast non va agli altri");

  await sw.webSocketMessage(a, dhcpDiscover(A, 1));
  const ip1 = [...a.sent.at(-1).subarray(58, 62)];
  await sw.webSocketMessage(b, dhcpDiscover(B, 1));
  const ip2 = [...b.sent.at(-1).subarray(58, 62)];
  await sw.webSocketMessage(a, dhcpDiscover(A, 3));
  assert.deepEqual([...a.sent.at(-1).subarray(58, 62)], ip1, "stesso MAC, stesso IP");
  assert.notDeepEqual(ip1, ip2);
  assert.equal(ip1[0], 10);
  assert.equal(c.sent.length, 0, "le risposte DHCP non vengono diffuse");
});

// ---------- Relay Internet (Wisp) ----------

function wispFrame(type, id, payload) {
  const out = new Uint8Array(5 + payload.length);
  out[0] = type;
  new DataView(out.buffer).setUint32(1, id, true);
  out.set(payload, 5);
  return out.buffer;
}
function connectFrame(id, kind, port, host) {
  const h = new TextEncoder().encode(host);
  return wispFrame(1, id, [kind, port & 0xff, port >> 8, ...h]);
}

test("Wisp: TCP inoltrato nei due sensi, UDP e reti private rifiutati", async () => {
  const listeners = {};
  const out = [];
  const ws = { send: (b) => out.push(new Uint8Array(b)), addEventListener: (ev, fn) => (listeners[ev] = fn) };
  const written = [];
  let push;
  const fakeSocket = {
    writable: new WritableStream({ write(chunk) { written.push(new TextDecoder().decode(chunk)); } }),
    readable: new ReadableStream({ start(c) { push = c; } }),
    close() {},
  };
  const opened = [];
  serveWisp(ws, (opts) => { opened.push(opts); return fakeSocket; });

  assert.equal(out[0][0], 3, "CONTINUE iniziale sullo stream 0");
  const tick = () => new Promise((r) => setTimeout(r, 10));
  // Il runtime può consegnare i messaggi binari come Blob: CONNECT e DATA devono restare in ordine.
  listeners.message({ data: new Blob([connectFrame(7, 1, 80, "93.184.215.14")]) });
  listeners.message({ data: wispFrame(2, 7, new TextEncoder().encode("GET / HTTP/1.0\r\n\r\n")) });
  await tick();
  assert.deepEqual(opened, [{ hostname: "93.184.215.14", port: 80 }]);
  assert.deepEqual(written, ["GET / HTTP/1.0\r\n\r\n"]);
  push.enqueue(new TextEncoder().encode("HTTP/1.0 200 OK"));
  await new Promise((r) => setTimeout(r, 10));
  const data = out.find((f) => f[0] === 2);
  assert.equal(new TextDecoder().decode(data.subarray(5)), "HTTP/1.0 200 OK");

  listeners.message({ data: connectFrame(8, 2, 53, "1.1.1.1") }); // UDP
  await tick();
  assert.deepEqual([...out.at(-1).subarray(0, 6)], [4, 8, 0, 0, 0, 0x41]);
  listeners.message({ data: connectFrame(9, 1, 22, "192.168.1.1") });
  await tick();
  assert.deepEqual([...out.at(-1).subarray(0, 6)], [4, 9, 0, 0, 0, 0x48]);
  assert.equal(opened.length, 1);
});

test("Wisp: blocco degli indirizzi privati", () => {
  for (const h of ["127.0.0.1", "10.1.2.3", "192.168.0.10", "172.20.0.1", "169.254.169.254", "localhost", "100.100.1.1"]) assert.equal(isBlocked(h), true, h);
  for (const h of ["1.1.1.1", "93.184.215.14", "example.com", "172.32.0.1"]) assert.equal(isBlocked(h), false, h);
});

// ---------- Configurazione della chiave email ----------

test("setup: la chiave arriva al KV con un token monouso, viene provata e poi usata per i codici", async () => {
  const { env, state } = setup();
  delete env.RESEND_API_KEY;
  const token = "a".repeat(48);
  const crypto = await import("node:crypto");
  const h = crypto.createHash("sha256").update(token).digest("hex");
  await env.KV.put(`setup:${h}`, JSON.stringify({ tries: 0 }));

  assert.equal((await call(env, req("/_k/setup"))).status, 200);
  assert.equal((await call(env, req("/_k/api/setup", { method: "POST", body: { token: "b".repeat(48), key: "re_abcdefghijklmnop" } }))).status, 401);
  assert.equal((await call(env, req("/_k/api/setup", { method: "POST", body: { token, key: "sbagliata" } }))).status, 400);
  const ok = await call(env, req("/_k/api/setup", { method: "POST", body: { token, key: "re_abcdefghijklmnop" } }));
  assert.equal(ok.status, 200);
  assert.equal(await env.KV.get("cfg:resend_key"), "re_abcdefghijklmnop");
  assert.match(state.lastEmail.subject, /attivata/);
  assert.equal((await call(env, req("/_k/api/setup", { method: "POST", body: { token, key: "re_abcdefghijklmnop" } }))).status, 401, "monouso");

  // senza segreto Cloudflare, i codici usano la chiave salvata
  let usedAuth = null;
  const orig = globalThis.fetch;
  globalThis.fetch = async (u, i) => { if (String(u).includes("resend")) usedAuth = new Headers(i.headers).get("authorization"); return orig(u, i); };
  assert.equal((await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "Z" }, ip: "5.5.5.5" }))).status, 200);
  assert.equal(usedAuth, "Bearer re_abcdefghijklmnop");
  globalThis.fetch = orig;
});
