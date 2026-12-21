// Kiloa VM: sito di accesso + controllo di una VM Linux (pod RunPod con desktop nel browser).
// Flusso: "Avvia" -> codice monouso via email al proprietario -> il visitatore inserisce il codice
// -> sessione -> può accendere/spegnere la VM e usare il desktop (proxy autenticato verso il pod).
import { PAGE_HTML } from "./page.js";
import { UDP_SCRIPT } from "./udp.js";

const COOKIE = "kiloa_s";
const SESSION_TTL = 60 * 60 * 24 * 30; // 30 giorni
const CODE_TTL = 60 * 60 * 24; // il codice vale 24 ore
const REQUEST_COOLDOWN = 120; // secondi tra due richieste di codice dallo stesso IP
const MAX_CODES_PER_DAY = 20; // tetto globale: evita di riempirti la casella
const MAX_FAILS_PER_HOUR = 8; // tentativi di codice sbagliati per IP
const RUNPOD_REST = "https://rest.runpod.io/v1";
const RUNPOD_GQL = "https://api.runpod.io/graphql";

export default {
  async fetch(request, env, ctx) {
    try {
      return await route(request, env, ctx);
    } catch (err) {
      console.error(err);
      return json({ error: "Errore interno" }, 500);
    }
  },
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(idleCheck(env));
  },
};

async function route(request, env) {
  const url = new URL(request.url);
  const path = url.pathname;

  if (await isDisabled(env)) {
    return new Response("Questo servizio è stato chiuso dal proprietario.", {
      status: 503,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }

  if (path === "/_k" || path === "/_k/") {
    return new Response(PAGE_HTML, {
      headers: {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
      },
    });
  }
  if (path === "/_k/udp.sh") {
    return new Response(UDP_SCRIPT, { headers: { "content-type": "text/plain; charset=utf-8" } });
  }

  if (path.startsWith("/_k/api/")) {
    if (request.method !== "POST" && request.method !== "GET") return json({ error: "Metodo non ammesso" }, 405);
    // Le chiamate che cambiano stato devono arrivare dalla nostra pagina (anti-CSRF).
    if (request.method === "POST" && !sameOrigin(request, url)) return json({ error: "Origine non valida" }, 403);
    const api = path.slice("/_k/api/".length);
    if (api === "request-code" && request.method === "POST") return requestCode(request, env);
    if (api === "verify" && request.method === "POST") return verifyCode(request, env);
    if (api === "config") return json({ playrelayUrl: env.PLAYRELAY_URL || "" });

    const session = await getSession(request, env);
    if (!session) return json({ error: "Non autorizzato" }, 401);

    if (api === "status") return json(await vmStatus(env));
    if (api === "start" && request.method === "POST") return json(await vmAction(env, "start"));
    if (api === "stop" && request.method === "POST") return json(await vmAction(env, "stop"));
    if (api === "heartbeat" && request.method === "POST") {
      await env.KV.put("last_active", String(Date.now()));
      return json({ ok: true });
    }
    if (api === "logout" && request.method === "POST") {
      await env.KV.delete(`sess:${session.token}`);
      return json({ ok: true }, 200, { "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax` });
    }
    return json({ error: "Non trovato" }, 404);
  }

  // Tutto il resto è il desktop: solo con sessione valida, altrimenti alla pagina di accesso.
  const session = await getSession(request, env);
  if (!session) return Response.redirect(`${url.origin}/_k/`, 302);
  return proxyDesktop(request, env, url);
}

// ---------- Accesso con codice ----------

async function requestCode(request, env) {
  const ip = clientIp(request);
  if (await env.KV.get(`rl:${ip}`)) {
    return json({ error: "Hai già chiesto un codice da poco. Riprova tra 2 minuti." }, 429);
  }
  const day = new Date().toISOString().slice(0, 10);
  const sentToday = Number((await env.KV.get(`codes:${day}`)) || 0);
  if (sentToday >= MAX_CODES_PER_DAY) {
    return json({ error: "Limite giornaliero di richieste raggiunto. Riprova domani." }, 429);
  }

  const body = await readJson(request);
  const name = cleanText(body.name, 60) || "Anonimo";
  const note = cleanText(body.note, 300);

  const code = randomDigits(8);
  await env.KV.put(`code:${await sha256(code)}`, JSON.stringify({ name, ip, at: Date.now() }), {
    expirationTtl: CODE_TTL,
  });

  const sent = await sendOwnerEmail(env, { code, name, note, ip });
  if (!sent) return json({ error: "Invio email non riuscito. Riprova più tardi." }, 502);

  await env.KV.put(`rl:${ip}`, "1", { expirationTtl: REQUEST_COOLDOWN });
  await env.KV.put(`codes:${day}`, String(sentToday + 1), { expirationTtl: 60 * 60 * 48 });
  return json({ ok: true });
}

async function verifyCode(request, env) {
  const ip = clientIp(request);
  const failKey = `fail:${ip}`;
  const fails = Number((await env.KV.get(failKey)) || 0);
  if (fails >= MAX_FAILS_PER_HOUR) {
    return json({ error: "Troppi tentativi sbagliati. Riprova tra un'ora." }, 429);
  }

  const body = await readJson(request);
  const code = String(body.code || "").replace(/\D/g, "");
  if (code.length !== 8) return json({ error: "Il codice ha 8 cifre." }, 400);

  const key = `code:${await sha256(code)}`;
  const record = await env.KV.get(key);
  if (!record) {
    await env.KV.put(failKey, String(fails + 1), { expirationTtl: 3600 });
    return json({ error: "Codice non valido o scaduto." }, 401);
  }
  await env.KV.delete(key); // monouso

  const token = randomToken();
  const { name } = JSON.parse(record);
  await env.KV.put(`sess:${token}`, JSON.stringify({ name, at: Date.now() }), { expirationTtl: SESSION_TTL });
  return json({ ok: true, name }, 200, {
    "set-cookie": `${COOKIE}=${token}; Path=/; Max-Age=${SESSION_TTL}; HttpOnly; Secure; SameSite=Lax`,
  });
}

async function getSession(request, env) {
  const token = readCookie(request, COOKIE);
  if (!token || !/^[a-f0-9]{64}$/.test(token)) return null;
  const data = await env.KV.get(`sess:${token}`);
  return data ? { token, ...JSON.parse(data) } : null;
}

async function sendOwnerEmail(env, { code, name, note, ip }) {
  if (!env.RESEND_API_KEY || !env.OWNER_EMAIL) {
    console.error("RESEND_API_KEY o OWNER_EMAIL mancanti");
    return false;
  }
  const html = `
    <h2>Richiesta di accesso alla VM Kiloa</h2>
    <p><b>Nome dichiarato:</b> ${escapeHtml(name)}</p>
    ${note ? `<p><b>Messaggio:</b> ${escapeHtml(note)}</p>` : ""}
    <p><b>IP:</b> ${escapeHtml(ip)}</p>
    <p>Codice di accesso (valido 24 ore, una sola volta):</p>
    <p style="font-size:28px;letter-spacing:4px;font-family:monospace"><b>${code}</b></p>
    <p>Dallo solo a chi conosci, per esempio su WhatsApp. Se non riconosci la richiesta, ignora questa email.</p>`;
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: env.EMAIL_FROM || "Kiloa VM <onboarding@resend.dev>",
      to: [env.OWNER_EMAIL],
      subject: `Codice accesso VM per "${name}"`,
      html,
    }),
  });
  if (!res.ok) console.error("Resend", res.status, await res.text());
  return res.ok;
}

// ---------- VM (RunPod) ----------

async function vmStatus(env) {
  const pod = await runpod(env, "GET", `/pods/${env.POD_ID}`);
  if (!pod.ok) return { state: "unknown", error: pod.error };
  const status = pod.data.desiredStatus; // RUNNING | EXITED | TERMINATED
  let ready = false;
  if (status === "RUNNING") ready = await desktopReachable(env);
  return {
    state: status === "RUNNING" ? (ready ? "running" : "booting") : status === "EXITED" ? "stopped" : "unknown",
    raw: status,
    gpu: pod.data.machine?.gpuDisplayName || pod.data.gpu?.displayName || null,
    autoStopMinutes: idleMinutes(env),
  };
}

async function vmAction(env, action) {
  const res = await runpod(env, "POST", `/pods/${env.POD_ID}/${action}`);
  if (!res.ok) return { ok: false, error: res.error };
  if (action === "start") {
    await env.KV.put("last_active", String(Date.now()));
    await env.KV.delete("last_busy");
  }
  return { ok: true };
}

async function runpod(env, method, path) {
  if (!env.RUNPOD_API_KEY || !env.POD_ID) return { ok: false, error: "VM non configurata" };
  const res = await fetch(`${RUNPOD_REST}${path}`, {
    method,
    headers: { authorization: `Bearer ${env.RUNPOD_API_KEY}` },
  });
  const text = await res.text();
  if (!res.ok) {
    console.error("RunPod", method, path, res.status, text);
    // Errore tipico su "start": la GPU di quella macchina è occupata da altri.
    return { ok: false, error: `RunPod ha risposto ${res.status}. ${text.slice(0, 200)}` };
  }
  try {
    return { ok: true, data: text ? JSON.parse(text) : {} };
  } catch {
    return { ok: true, data: {} };
  }
}

async function desktopReachable(env) {
  try {
    const res = await fetch(desktopOrigin(env) + "/", {
      headers: { authorization: basicAuth(env) },
      redirect: "manual",
    });
    return res.status < 500;
  } catch {
    return false;
  }
}

// Metriche di utilizzo del pod: servono a non spegnerlo mentre qualcosa lavora in background.
async function podUsage(env) {
  const query = `query { pod(input: {podId: "${env.POD_ID}"}) { runtime { uptimeInSeconds container { cpuPercent } gpus { gpuUtilPercent } } } }`;
  const res = await fetch(RUNPOD_GQL, {
    method: "POST",
    headers: { authorization: `Bearer ${env.RUNPOD_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) return null;
  const data = await res.json().catch(() => null);
  const rt = data?.data?.pod?.runtime;
  if (!rt) return null;
  const cpu = Number(rt.container?.cpuPercent ?? 0);
  const gpu = Math.max(0, ...(rt.gpus || []).map((g) => Number(g.gpuUtilPercent || 0)));
  return { cpu, gpu, uptime: Number(rt.uptimeInSeconds || 0) };
}

function idleMinutes(env) {
  const n = Number(env.IDLE_MINUTES);
  return Number.isFinite(n) && n >= 10 ? n : 45;
}

// Gira ogni 5 minuti (cron). Spegne la VM solo se: nessuno l'ha usata dal browser da X minuti
// E CPU/GPU sono quasi ferme da X minuti. Se le metriche non arrivano, NON spegne (lato sicuro).
export async function idleCheck(env, now = Date.now()) {
  if (await isDisabled(env)) return { action: "none", reason: "disabled" };
  const pod = await runpod(env, "GET", `/pods/${env.POD_ID}`);
  if (!pod.ok || pod.data.desiredStatus !== "RUNNING") return { action: "none", reason: "not-running" };

  const usage = await podUsage(env);
  if (!usage) return { action: "none", reason: "no-metrics" };

  const cpuLimit = Number(env.BUSY_CPU_PERCENT) || 15;
  const gpuLimit = Number(env.BUSY_GPU_PERCENT) || 10;
  if (usage.cpu >= cpuLimit || usage.gpu >= gpuLimit) {
    await env.KV.put("last_busy", String(now));
    return { action: "none", reason: "busy", usage };
  }

  const lastActive = Number((await env.KV.get("last_active")) || 0);
  const lastBusy = Number((await env.KV.get("last_busy")) || 0);
  const startedAt = now - usage.uptime * 1000;
  const lastSign = Math.max(lastActive, lastBusy, startedAt);
  const limitMs = idleMinutes(env) * 60 * 1000;
  if (now - lastSign < limitMs) return { action: "none", reason: "recent-activity", usage };

  const stop = await runpod(env, "POST", `/pods/${env.POD_ID}/stop`);
  return { action: stop.ok ? "stopped" : "stop-failed", usage };
}

// ---------- Proxy verso il desktop ----------

function desktopOrigin(env) {
  return env.DESKTOP_ORIGIN || `https://${env.POD_ID}-${env.DESKTOP_PORT || "3000"}.proxy.runpod.net`;
}

function basicAuth(env) {
  return "Basic " + btoa(`${env.DESKTOP_USER || "kiloa"}:${env.DESKTOP_PASSWORD || ""}`);
}

async function proxyDesktop(request, env, url) {
  const target = desktopOrigin(env) + url.pathname + url.search;
  const headers = new Headers(request.headers);
  headers.set("authorization", basicAuth(env));
  headers.delete("cookie"); // il cookie di sessione del sito non deve arrivare al pod
  headers.delete("cf-connecting-ip");
  const init = { method: request.method, headers, redirect: "manual" };
  if (!["GET", "HEAD"].includes(request.method)) init.body = request.body;
  const res = await fetch(target, init);
  if (res.status === 101) return res; // WebSocket: passa così com'è
  const out = new Response(res.body, res);
  out.headers.delete("www-authenticate"); // niente popup di login: l'accesso è già il codice
  out.headers.delete("x-frame-options"); // il desktop viene mostrato dentro la nostra pagina
  return out;
}

// ---------- Utilità ----------

async function isDisabled(env) {
  if (env.DISABLED === "1") return true;
  return (await env.KV.get("disabled")) === "1";
}

function json(data, status = 200, extra = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...extra },
  });
}

async function readJson(request) {
  try {
    const text = await request.text();
    if (text.length > 4096) return {};
    return JSON.parse(text) || {};
  } catch {
    return {};
  }
}

function sameOrigin(request, url) {
  const origin = request.headers.get("origin");
  return !origin || origin === url.origin;
}

function clientIp(request) {
  return request.headers.get("cf-connecting-ip") || "0.0.0.0";
}

function readCookie(request, name) {
  const raw = request.headers.get("cookie") || "";
  for (const part of raw.split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return v.join("=");
  }
  return null;
}

function cleanText(value, max) {
  return String(value || "").replace(/[\u0000-\u001f]/g, " ").trim().slice(0, max);
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function randomDigits(n) {
  // Rifiuta i valori oltre il multiplo di 10 per evitare bias del modulo.
  const out = [];
  const buf = new Uint8Array(1);
  while (out.length < n) {
    crypto.getRandomValues(buf);
    if (buf[0] < 250) out.push(buf[0] % 10);
  }
  return out.join("");
}

function randomToken() {
  const b = new Uint8Array(32);
  crypto.getRandomValues(b);
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}

async function sha256(text) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((x) => x.toString(16).padStart(2, "0")).join("");
}
