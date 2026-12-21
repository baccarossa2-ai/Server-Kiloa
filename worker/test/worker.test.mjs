// Test senza rete: KV finto in memoria e fetch finto per RunPod, Resend e il pod.
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { idleCheck } from "../src/index.js";

function makeKV() {
  const m = new Map();
  return {
    m,
    async get(k) { return m.has(k) ? m.get(k) : null; },
    async put(k, v) { m.set(k, String(v)); },
    async delete(k) { m.delete(k); },
  };
}

function setup(overrides = {}) {
  const calls = [];
  const state = { podStatus: "EXITED", cpu: 0, gpu: 0, uptime: 3600, lastEmail: null };
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    calls.push({ url, method: init.method || "GET", headers: new Headers(init.headers) });
    if (url.startsWith("https://api.resend.com/")) {
      state.lastEmail = JSON.parse(init.body);
      return new Response(JSON.stringify({ id: "x" }), { status: 200 });
    }
    if (url.startsWith("https://rest.runpod.io/v1/pods/pod123/start")) { state.podStatus = "RUNNING"; return new Response("{}"); }
    if (url.startsWith("https://rest.runpod.io/v1/pods/pod123/stop")) { state.podStatus = "EXITED"; return new Response("{}"); }
    if (url.startsWith("https://rest.runpod.io/v1/pods/pod123")) {
      return new Response(JSON.stringify({ desiredStatus: state.podStatus, machine: { gpuDisplayName: "RTX A4000" } }));
    }
    if (url.startsWith("https://api.runpod.io/graphql")) {
      return new Response(JSON.stringify({ data: { pod: { runtime: { uptimeInSeconds: state.uptime, container: { cpuPercent: state.cpu }, gpus: [{ gpuUtilPercent: state.gpu }] } } } }));
    }
    if (url.startsWith("https://pod123-3000.proxy.runpod.net")) {
      return new Response("desktop", { status: 200, headers: { "x-frame-options": "DENY", "www-authenticate": "Basic" } });
    }
    throw new Error("fetch inatteso: " + url);
  };
  const env = {
    KV: makeKV(), OWNER_EMAIL: "owner@example.com", RESEND_API_KEY: "re_x", RUNPOD_API_KEY: "rp_x",
    POD_ID: "pod123", DESKTOP_PASSWORD: "pw", PLAYRELAY_URL: "https://example.org", IDLE_MINUTES: "45",
    ...overrides,
  };
  return { env, calls, state };
}

const ORIGIN = "https://kiloa.example.workers.dev";
const req = (path, { method = "GET", body, cookie, ip = "1.2.3.4" } = {}) =>
  new Request(ORIGIN + path, {
    method,
    headers: { "content-type": "application/json", origin: ORIGIN, "cf-connecting-ip": ip, ...(cookie ? { cookie } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
const call = (env, r) => worker.fetch(r, env, { waitUntil() {} });

async function login(env, state) {
  let res = await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "Marco <b>" } }));
  assert.equal(res.status, 200);
  const code = state.lastEmail.html.match(/<b>(\d{8})<\/b>/)[1];
  res = await call(env, req("/_k/api/verify", { method: "POST", body: { code } }));
  assert.equal(res.status, 200);
  return { cookie: res.headers.get("set-cookie").split(";")[0], code };
}

test("senza sessione: desktop reindirizza alla pagina di accesso, API 401", async () => {
  const { env } = setup();
  let res = await call(env, req("/"));
  assert.equal(res.status, 302);
  assert.equal(res.headers.get("location"), ORIGIN + "/_k/");
  res = await call(env, req("/_k/api/status"));
  assert.equal(res.status, 401);
  res = await call(env, req("/_k/"));
  assert.equal(res.status, 200);
  assert.match(await res.text(), /Kiloa VM/);
});

test("codice via email: arriva al proprietario, nome escapato, monouso", async () => {
  const { env, state } = setup();
  const { cookie, code } = await login(env, state);
  assert.deepEqual(state.lastEmail.to, ["owner@example.com"]);
  assert.match(state.lastEmail.html, /Marco &lt;b&gt;/);
  assert.match(cookie, /^kiloa_s=[a-f0-9]{64}$/);
  const again = await call(env, req("/_k/api/verify", { method: "POST", body: { code } }));
  assert.equal(again.status, 401, "il codice non deve funzionare due volte");
});

test("limite richieste per IP e blocco dopo troppi codici sbagliati", async () => {
  const { env } = setup();
  assert.equal((await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "A" } }))).status, 200);
  assert.equal((await call(env, req("/_k/api/request-code", { method: "POST", body: { name: "A" } }))).status, 429);
  for (let i = 0; i < 8; i++) {
    const r = await call(env, req("/_k/api/verify", { method: "POST", body: { code: "00000000" }, ip: "9.9.9.9" }));
    assert.equal(r.status, 401);
  }
  const blocked = await call(env, req("/_k/api/verify", { method: "POST", body: { code: "00000000" }, ip: "9.9.9.9" }));
  assert.equal(blocked.status, 429);
});

test("POST da un'altra origine rifiutato (anti-CSRF)", async () => {
  const { env } = setup();
  const r = new Request(ORIGIN + "/_k/api/request-code", { method: "POST", headers: { origin: "https://evil.example" }, body: "{}" });
  assert.equal((await call(env, r)).status, 403);
});

test("accensione, stato, proxy desktop con credenziali e spegnimento", async () => {
  const { env, state, calls } = setup();
  const { cookie } = await login(env, state);
  let st = await (await call(env, req("/_k/api/status", { cookie }))).json();
  assert.equal(st.state, "stopped");
  assert.equal((await (await call(env, req("/_k/api/start", { method: "POST", body: {}, cookie }))).json()).ok, true);
  st = await (await call(env, req("/_k/api/status", { cookie }))).json();
  assert.equal(st.state, "running");
  assert.equal(st.gpu, "RTX A4000");

  const desk = await call(env, req("/vnc/index.html?x=1", { cookie }));
  assert.equal(desk.status, 200);
  assert.equal(desk.headers.get("x-frame-options"), null);
  assert.equal(desk.headers.get("www-authenticate"), null);
  const proxied = calls.find((c) => c.url === "https://pod123-3000.proxy.runpod.net/vnc/index.html?x=1");
  assert.ok(proxied, "deve inoltrare percorso e query");
  assert.equal(proxied.headers.get("authorization"), "Basic " + btoa("kiloa:pw"));
  assert.equal(proxied.headers.get("cookie"), null, "il cookie di sessione non va al pod");

  await call(env, req("/_k/api/stop", { method: "POST", body: {}, cookie }));
  assert.equal(state.podStatus, "EXITED");
});

test("spegnimento automatico: mai se c'è lavoro in background, sì se inattiva", async () => {
  const { env, state } = setup();
  state.podStatus = "RUNNING";
  const now = Date.now();
  await env.KV.put("last_active", String(now - 60 * 60 * 1000)); // ultimo uso 1 ora fa

  state.cpu = 80; // qualcosa sta girando
  assert.equal((await idleCheck(env, now)).reason, "busy");
  assert.equal(state.podStatus, "RUNNING");

  state.cpu = 2;
  assert.equal((await idleCheck(env, now)).reason, "recent-activity", "appena smesso di lavorare: aspetta");
  assert.equal((await idleCheck(env, now + 46 * 60 * 1000)).action, "stopped");
  assert.equal(state.podStatus, "EXITED");
});

test("spegnimento automatico: senza metriche non spegne", async () => {
  const { env, state } = setup();
  state.podStatus = "RUNNING";
  const orig = globalThis.fetch;
  globalThis.fetch = async (u, i) => (String(u).includes("graphql") ? new Response("no", { status: 500 }) : orig(u, i));
  assert.equal((await idleCheck(env, Date.now() + 10 * 3600e3)).reason, "no-metrics");
  assert.equal(state.podStatus, "RUNNING");
});

test("interruttore di chiusura: tutto risponde 503", async () => {
  const { env } = setup();
  await env.KV.put("disabled", "1");
  assert.equal((await call(env, req("/_k/"))).status, 503);
  assert.equal((await call(env, req("/"))).status, 503);
});
