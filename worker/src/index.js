// Kiloa Linux: un Linux vero (kernel 6.8) che gira nel browser di chi entra, con v86.
// Flusso: "Avvia" -> codice monouso via email al proprietario -> il visitatore inserisce il codice
// -> sessione -> Linux nel browser, salvato in automatico nel browser stesso.
// Rete: "Internet" (TCP tramite il relay Wisp) oppure "Rete Kiloa" (switch Ethernet: UDP e TCP
// tra tutte le macchine Kiloa collegate).
import { PAGE_HTML, SETUP_HTML } from "./page.js";
export { LanSwitch } from "./lan.js";
export { WispRelay } from "./wisp.js";

const COOKIE = "kiloa_s";
const SESSION_TTL = 60 * 60 * 24 * 30; // 30 giorni
const CODE_TTL = 60 * 60 * 24; // il codice vale 24 ore
const REQUEST_COOLDOWN = 120; // secondi tra due richieste di codice dallo stesso IP
const MAX_CODES_PER_DAY = 20; // tetto globale: evita di riempirti la casella
const MAX_FAILS_PER_HOUR = 8; // tentativi di codice sbagliati per IP

// File dell'emulatore e del sistema, presi dalle fonti ufficiali e tenuti in cache da Cloudflare.
const V86_VERSION = "0.5.494";
export const ASSETS = {
  "libv86.js": { url: `https://cdn.jsdelivr.net/npm/v86@${V86_VERSION}/build/libv86.js`, type: "application/javascript" },
  "v86.wasm": { url: `https://cdn.jsdelivr.net/npm/v86@${V86_VERSION}/build/v86.wasm`, type: "application/wasm" },
  "seabios.bin": { url: "https://raw.githubusercontent.com/copy/v86/master/bios/seabios.bin", type: "application/octet-stream" },
  "vgabios.bin": { url: "https://raw.githubusercontent.com/copy/v86/master/bios/vgabios.bin", type: "application/octet-stream" },
  // Buildroot 2024.05, kernel Linux 6.8.12 (i686)
  "linux.bin": { url: "https://i.copy.sh/buildroot-bzimage68.bin", type: "application/octet-stream" },
};

export default {
  async fetch(request, env, ctx) {
    try {
      return await route(request, env, ctx);
    } catch (err) {
      console.error(err);
      return json({ error: "Errore interno" }, 500);
    }
  },
};

async function route(request, env, ctx) {
  const url = new URL(request.url);
  const path = url.pathname;

  if (await isDisabled(env)) {
    return new Response("Questo servizio è stato chiuso dal proprietario.", {
      status: 503,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }

  if (path === "/" || path === "/_k") return Response.redirect(`${url.origin}/_k/`, 302);
  if (path === "/_k/") {
    return new Response(PAGE_HTML, {
      headers: {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
      },
    });
  }

  if (path === "/_k/setup") {
    return new Response(SETUP_HTML, {
      headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-frame-options": "DENY", "referrer-policy": "no-referrer" },
    });
  }

  if (path.startsWith("/_k/api/")) {
    if (request.method !== "POST" && request.method !== "GET") return json({ error: "Metodo non ammesso" }, 405);
    // Le chiamate che cambiano stato devono arrivare dalla nostra pagina (anti-CSRF).
    if (request.method === "POST" && !sameOrigin(request, url)) return json({ error: "Origine non valida" }, 403);
    const api = path.slice("/_k/api/".length);
    if (api === "request-code" && request.method === "POST") return requestCode(request, env);
    if (api === "verify" && request.method === "POST") return verifyCode(request, env);
    if (api === "config") return json({ playrelayUrl: env.PLAYRELAY_URL || "", desktopUrl: env.DESKTOP_URL || "" });
    if (api === "setup" && request.method === "POST") return saveSetup(request, env);

    const session = await getSession(request, env);
    if (!session) return json({ error: "Non autorizzato" }, 401);
    if (api === "me") return json({ name: session.name });
    if (api === "logout" && request.method === "POST") {
      await env.KV.delete(`sess:${session.token}`);
      return json({ ok: true }, 200, { "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax` });
    }
    return json({ error: "Non trovato" }, 404);
  }

  // Da qui in poi serve una sessione valida.
  const session = await getSession(request, env);
  if (!session) return json({ error: "Non autorizzato" }, 401);

  if (path.startsWith("/_k/v86/")) return serveAsset(path.slice("/_k/v86/".length), ctx);

  if (path === "/_k/net/internet" || path === "/_k/net/lan") {
    if (request.headers.get("upgrade") !== "websocket") return json({ error: "Serve un WebSocket" }, 426);
    if (!sameOrigin(request, url)) return json({ error: "Origine non valida" }, 403);
    if (path === "/_k/net/lan") {
      const stub = env.LAN.get(env.LAN.idFromName("lan"));
      return stub.fetch(request);
    }
    const stub = env.WISP.get(env.WISP.newUniqueId());
    return stub.fetch(request);
  }

  return json({ error: "Non trovato" }, 404);
}

// ---------- File dell'emulatore (cache Cloudflare) ----------

async function serveAsset(name, ctx) {
  const asset = Object.hasOwn(ASSETS, name) ? ASSETS[name] : null;
  if (!asset) return json({ error: "Non trovato" }, 404);
  const cache = caches.default;
  const key = new Request(`https://kiloa-cache.invalid/${V86_VERSION}/${name}`);
  let res = await cache.match(key);
  if (!res) {
    const upstream = await fetch(asset.url, { cf: { cacheTtl: 2592000, cacheEverything: true } });
    if (!upstream.ok) return json({ error: `Download non riuscito (${upstream.status})` }, 502);
    res = new Response(upstream.body, {
      headers: { "content-type": asset.type, "cache-control": "public, max-age=2592000" },
    });
    ctx.waitUntil(cache.put(key, res.clone()));
  }
  const out = new Response(res.body, res);
  out.headers.set("cache-control", "private, max-age=86400");
  return out;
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
  const apiKey = await resendKey(env);
  if (!apiKey || !env.OWNER_EMAIL) {
    console.error("Chiave Resend o OWNER_EMAIL mancanti");
    return false;
  }
  const html = `
    <h2>Richiesta di accesso a Kiloa Linux</h2>
    <p><b>Nome dichiarato:</b> ${escapeHtml(name)}</p>
    ${note ? `<p><b>Messaggio:</b> ${escapeHtml(note)}</p>` : ""}
    <p><b>IP:</b> ${escapeHtml(ip)}</p>
    <p>Codice di accesso (valido 24 ore, una sola volta):</p>
    <p style="font-size:28px;letter-spacing:4px;font-family:monospace"><b>${code}</b></p>
    <p>Dallo solo a chi conosci, per esempio su WhatsApp. Se non riconosci la richiesta, ignora questa email.</p>`;
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${apiKey}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: env.EMAIL_FROM || "Kiloa Linux <onboarding@resend.dev>",
      to: [env.OWNER_EMAIL],
      subject: `Codice accesso Kiloa per "${name}"`,
      html,
    }),
  });
  if (!res.ok) console.error("Resend", res.status, await res.text());
  return res.ok;
}

// ---------- Configurazione della chiave email (pagina /_k/setup) ----------

async function resendKey(env) {
  return env.RESEND_API_KEY || (await env.KV.get("cfg:resend_key"));
}

// Il proprietario apre /_k/setup#<token> e incolla la chiave Resend: va dritta nel KV,
// senza passare dalla chat. Il token è monouso e la chiave viene provata prima di salvarla.
async function saveSetup(request, env) {
  const body = await readJson(request);
  const token = String(body.token || "");
  const key = String(body.key || "").trim();
  if (!/^[a-f0-9]{32,64}$/.test(token)) return json({ error: "Link di configurazione non valido." }, 400);
  const tokenKey = `setup:${await sha256(token)}`;
  const record = await env.KV.get(tokenKey);
  if (!record) return json({ error: "Link scaduto o già usato." }, 401);
  const tries = Number(JSON.parse(record).tries || 0);
  if (tries >= 5) return json({ error: "Troppi tentativi con questo link." }, 429);
  if (!/^re_[A-Za-z0-9_]{10,120}$/.test(key)) {
    await env.KV.put(tokenKey, JSON.stringify({ tries: tries + 1 }), { expirationTtl: 86400 });
    return json({ error: "La chiave Resend inizia con re_ ed è lunga circa 36 caratteri." }, 400);
  }
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${key}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: env.EMAIL_FROM || "Kiloa Linux <onboarding@resend.dev>",
      to: [env.OWNER_EMAIL],
      subject: "Kiloa: email dei codici attivata",
      html: "<p>La chiave email di Kiloa funziona. Da ora i codici di accesso arrivano qui.</p>",
    }),
  });
  if (!res.ok) {
    await env.KV.put(tokenKey, JSON.stringify({ tries: tries + 1 }), { expirationTtl: 86400 });
    const detail = (await res.text()).slice(0, 160);
    return json({ error: `Resend ha rifiutato la chiave (${res.status}). ${detail}` }, 400);
  }
  await env.KV.put("cfg:resend_key", key);
  await env.KV.delete(tokenKey);
  return json({ ok: true });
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
