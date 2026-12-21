// Pagina unica: accesso con codice + Linux nel browser (v86). Nessuna dipendenza esterna:
// l'emulatore viene caricato dal Worker stesso dopo l'accesso.
export const PAGE_HTML = `<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Kiloa Linux</title>
<style>
  :root { --bg:#0e1116; --card:#171b22; --line:#2a313c; --text:#e6e9ee; --muted:#9aa4b2; --accent:#4f8cff; --ok:#2fbf71; --bad:#e5484d; }
  * { box-sizing: border-box; }
  html, body { margin:0; min-height:100%; background:var(--bg); color:var(--text); font:15px/1.5 system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }
  .wrap { max-width: 460px; margin: 0 auto; padding: 48px 20px; }
  h1 { font-size: 26px; margin: 0 0 4px; }
  p.sub { color: var(--muted); margin: 0 0 28px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 20px; margin-bottom: 16px; }
  label { display:block; font-size:13px; color:var(--muted); margin:12px 0 6px; }
  input, textarea, select { width:100%; padding:10px 12px; border-radius:8px; border:1px solid var(--line); background:#0b0e13; color:var(--text); font:inherit; }
  input.code { font: 24px/1.2 ui-monospace, monospace; letter-spacing: 6px; text-align:center; }
  button { font: inherit; font-weight: 600; border: 0; border-radius: 8px; padding: 11px 16px; cursor: pointer; background: var(--accent); color: #fff; }
  button.ghost { background: transparent; border: 1px solid var(--line); color: var(--text); }
  button.danger { background: transparent; border: 1px solid var(--bad); color: var(--bad); }
  button:disabled { opacity: .5; cursor: default; }
  .row { display:flex; gap:10px; flex-wrap:wrap; margin-top:16px; }
  .msg { min-height: 22px; margin-top: 12px; font-size: 14px; }
  .msg.err { color: var(--bad); } .msg.ok { color: var(--ok); }
  .hidden { display:none !important; }
  small.muted { color: var(--muted); }
  #linux { display:flex; flex-direction:column; height:100vh; }
  #bar { display:flex; gap:8px; align-items:center; flex-wrap:wrap; padding:8px 10px; background:var(--card); border-bottom:1px solid var(--line); }
  #bar button { padding:6px 12px; font-size:13px; }
  #bar select { width:auto; padding:6px 8px; font-size:13px; }
  #bar .spacer { flex:1; }
  #status { font-size:13px; color:var(--muted); }
  #stage { flex:1; overflow:auto; display:flex; justify-content:center; align-items:flex-start; background:#000; padding:8px; }
  #screen > div { white-space: pre; font: 14px monospace; line-height: 14px; color:#ddd; }
  #screen canvas { image-rendering: pixelated; }
  #help { padding:8px 12px; font-size:13px; color:var(--muted); background:var(--card); border-top:1px solid var(--line); }
  #help code { color: var(--text); }
</style>
</head>
<body>
<div class="wrap" id="panel">
  <h1>Kiloa Linux</h1>
  <p class="sub">Un Linux vero che gira nel tuo browser. Gratis, privato, salvato in automatico.</p>

  <div class="card hidden" id="stepRequest">
    <b>Prima volta qui?</b>
    <p><small class="muted">Premi "Avvia": il proprietario riceve un codice per email. Se ti conosce, te lo manda (per esempio su WhatsApp).</small></p>
    <label for="name">Il tuo nome</label>
    <input id="name" maxlength="60" autocomplete="name" placeholder="Come ti conosce il proprietario">
    <label for="note">Messaggio (facoltativo)</label>
    <textarea id="note" rows="2" maxlength="300" placeholder="Es. sono Marco, ti scrivo su WhatsApp"></textarea>
    <div class="row"><button id="btnRequest">Avvia</button><button class="ghost" id="btnHaveCode">Ho già un codice</button></div>
    <div class="msg" id="msgRequest"></div>
  </div>

  <div class="card hidden" id="stepCode">
    <b>Inserisci il codice</b>
    <p><small class="muted">8 cifre, valido 24 ore e una sola volta.</small></p>
    <input id="code" class="code" inputmode="numeric" maxlength="8" autocomplete="one-time-code" placeholder="••••••••">
    <div class="row"><button id="btnVerify">Entra</button><button class="ghost" id="btnBack">Indietro</button></div>
    <div class="msg" id="msgCode"></div>
  </div>
</div>

<div id="linux" class="hidden">
  <div id="bar">
    <b>Kiloa Linux</b>
    <select id="mode" title="Rete">
      <option value="internet">Rete: Internet</option>
      <option value="lan">Rete: Kiloa (UDP tra macchine)</option>
      <option value="off">Rete: spenta</option>
    </select>
    <button class="ghost" id="btnIp">Ottieni IP</button>
    <button class="ghost" id="btnSave">Salva ora</button>
    <button class="ghost" id="btnFull">Schermo intero</button>
    <button class="ghost" id="btnPlay">PlayRelay</button>
    <button id="btnDesk" title="Desktop Ubuntu con scheda grafica UAU, Internet completo (anche UDP), Firefox e Roblox">Desktop con GPU (UAU)</button>
    <span class="spacer"></span>
    <span id="status">Caricamento…</span>
    <button class="danger" id="btnReset">Ricomincia da zero</button>
    <button class="ghost" id="btnLogout">Esci</button>
  </div>
  <div id="stage"><div id="screen"><div></div><canvas></canvas></div></div>
  <div id="help">Clicca sullo schermo e scrivi. Dopo aver cambiato rete premi <b>Ottieni IP</b>.
  <b>Internet</b>: <code>curl</code> e <code>wget</code> funzionano (solo TCP: niente ping o UDP verso Internet). <b>Rete Kiloa</b>: le macchine Kiloa accese si vedono tra loro su <code>10.77.0.x</code>, anche via UDP.
  Tutto resta salvato in questo browser.</div>
</div>

<script>
(() => {
  const $ = (id) => document.getElementById(id);
  const MB = 1024 * 1024;
  let playrelayUrl = "";
  let desktopUrl = "";
  let emu = null;
  let mode = localStorage.getItem("kiloa_mode") || "internet";
  let busy = false;
  let autosave = null;

  // ---------- API ----------
  async function api(path, body) {
    const opt = body === undefined ? { method: "GET" } : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) };
    const res = await fetch("/_k/api/" + path, { credentials: "same-origin", ...opt });
    let data = {};
    try { data = await res.json(); } catch {}
    return { status: res.status, data };
  }
  function show(step) {
    for (const id of ["stepRequest", "stepCode"]) $(id).classList.toggle("hidden", id !== step);
  }
  function msg(id, text, kind) { const el = $(id); el.textContent = text || ""; el.className = "msg " + (kind || ""); }
  function status(text) { $("status").textContent = text; }

  // ---------- Salvataggio nel browser (IndexedDB, compresso) ----------
  function db() {
    return new Promise((resolve, reject) => {
      const r = indexedDB.open("kiloa", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("vm");
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
  }
  async function dbDo(kind, value) {
    const d = await db();
    return new Promise((resolve, reject) => {
      const store = d.transaction("vm", kind === "get" ? "readonly" : "readwrite").objectStore("vm");
      const r = kind === "get" ? store.get("state") : kind === "put" ? store.put(value, "state") : store.delete("state");
      r.onsuccess = () => resolve(r.result || null);
      r.onerror = () => reject(r.error);
    });
  }
  const pipe = (buf, stream) => new Response(new Blob([buf]).stream().pipeThrough(stream)).arrayBuffer();

  async function saveNow(reason) {
    if (!emu || busy) return;
    busy = true;
    try {
      status("Salvataggio…");
      const raw = await emu.save_state();
      const data = await pipe(raw, new CompressionStream("gzip"));
      await dbDo("put", { data, savedAt: Date.now() });
      status("Salvato alle " + new Date().toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" }) + " (" + Math.round(data.byteLength / MB) + " MB)");
    } catch (e) {
      status("Salvataggio non riuscito: " + e.message);
    } finally {
      busy = false;
    }
  }

  // ---------- Linux ----------
  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src; s.onload = resolve; s.onerror = () => reject(new Error("caricamento emulatore non riuscito"));
      document.head.appendChild(s);
    });
  }
  function netFor(m) {
    const secure = location.protocol === "https:";
    if (m === "lan") return { type: "ne2k", relay_url: (secure ? "wss://" : "ws://") + location.host + "/_k/net/lan" };
    if (m === "internet") return { type: "ne2k", relay_url: (secure ? "wisps://" : "wisp://") + location.host + "/_k/net/internet" };
    return undefined;
  }
  async function startLinux(state) {
    const opts = {
      wasm_path: "/_k/v86/v86.wasm",
      memory_size: 256 * MB,
      vga_memory_size: 8 * MB,
      screen_container: $("screen"),
      bios: { url: "/_k/v86/seabios.bin" },
      vga_bios: { url: "/_k/v86/vgabios.bin" },
      bzimage: { url: "/_k/v86/linux.bin" },
      cmdline: "tsc=reliable mitigations=off random.trust_cpu=on",
      autostart: true,
    };
    const net = netFor(mode);
    if (net) opts.net_device = net;
    if (state) opts.initial_state = { buffer: state };
    emu = new V86(opts);
    emu.add_listener("emulator-started", () => status(state ? "Ripreso dal salvataggio" : "Acceso"));
  }
  async function restart(useSaved) {
    let state = null;
    if (emu) {
      if (useSaved) state = await emu.save_state();
      await emu.destroy();
      emu = null;
      $("screen").innerHTML = "<div></div><canvas></canvas>";
    }
    await startLinux(state);
  }
  async function openLinux() {
    $("panel").classList.add("hidden");
    $("linux").classList.remove("hidden");
    $("mode").value = mode;
    status("Scarico Linux (circa 12 MB la prima volta)…");
    await loadScript("/_k/v86/libv86.js");
    let saved = null;
    try {
      const rec = await dbDo("get");
      if (rec && rec.data) saved = await pipe(rec.data, new DecompressionStream("gzip"));
    } catch { saved = null; }
    await startLinux(saved);
    clearInterval(autosave);
    autosave = setInterval(() => saveNow("auto"), 3 * 60 * 1000);
  }

  document.addEventListener("visibilitychange", () => { if (document.hidden) saveNow("hidden"); });

  $("mode").onchange = async () => {
    mode = $("mode").value;
    localStorage.setItem("kiloa_mode", mode);
    status("Cambio rete…");
    await restart(true);
    status("Rete cambiata: premi Ottieni IP");
  };
  $("btnIp").onclick = () => {
    if (!emu) return;
    emu.keyboard_send_text("udhcpc -i eth0 -n -q\\n");
  };
  $("btnSave").onclick = () => saveNow("manual");
  $("btnFull").onclick = () => { const el = $("stage"); el.requestFullscreen && el.requestFullscreen(); };
  $("btnPlay").onclick = () => { if (playrelayUrl) window.open(playrelayUrl, "_blank", "noopener"); };
  $("btnDesk").onclick = () => {
    if (!desktopUrl) return;
    alert("Si apre GitHub Codespaces con il tuo account GitHub (gratis con le ore incluse).\\nLa prima volta prepara il desktop in qualche minuto, poi apre la porta 6080: lì clicca vnc.html e Connect.");
    window.open(desktopUrl, "_blank", "noopener");
  };
  $("btnReset").onclick = async () => {
    if (!confirm("Cancellare il Linux salvato in questo browser e ripartire da zero?")) return;
    await dbDo("delete");
    await restart(false);
  };
  $("btnLogout").onclick = async () => { await saveNow("logout"); await api("logout", {}); location.reload(); };

  // ---------- Accesso ----------
  async function boot() {
    const cfg = await api("config");
    playrelayUrl = cfg.data.playrelayUrl || "";
    desktopUrl = cfg.data.desktopUrl || "";
    const me = await api("me");
    if (me.status === 401) { show("stepRequest"); return; }
    openLinux();
  }
  $("btnRequest").onclick = async () => {
    const name = $("name").value.trim();
    if (!name) { msg("msgRequest", "Scrivi il tuo nome, così il proprietario sa chi sei.", "err"); return; }
    $("btnRequest").disabled = true;
    const r = await api("request-code", { name, note: $("note").value });
    $("btnRequest").disabled = false;
    if (r.status !== 200) { msg("msgRequest", r.data.error || "Errore", "err"); return; }
    show("stepCode");
    msg("msgCode", "Richiesta inviata. Chiedi il codice al proprietario.", "ok");
    $("code").focus();
  };
  $("btnHaveCode").onclick = () => { show("stepCode"); msg("msgCode", ""); $("code").focus(); };
  $("btnBack").onclick = () => show("stepRequest");
  $("code").addEventListener("keydown", (e) => { if (e.key === "Enter") $("btnVerify").click(); });
  $("btnVerify").onclick = async () => {
    $("btnVerify").disabled = true;
    const r = await api("verify", { code: $("code").value });
    $("btnVerify").disabled = false;
    if (r.status !== 200) { msg("msgCode", r.data.error || "Errore", "err"); return; }
    openLinux();
  };

  boot();
})();
</script>
</body>
</html>`;

// Pagina di configurazione: il proprietario incolla qui la chiave Resend.
// Il token arriva nel frammento dell'URL (#...), che il browser non manda mai al server nei log.
export const SETUP_HTML = `<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Kiloa: chiave email</title>
<style>
  body { margin:0; background:#0e1116; color:#e6e9ee; font:15px/1.5 system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }
  .wrap { max-width: 460px; margin: 0 auto; padding: 48px 20px; }
  .card { background:#171b22; border:1px solid #2a313c; border-radius:12px; padding:20px; }
  h1 { font-size:24px; margin:0 0 6px; }
  p, li { color:#9aa4b2; }
  input { width:100%; box-sizing:border-box; padding:10px 12px; border-radius:8px; border:1px solid #2a313c; background:#0b0e13; color:#e6e9ee; font:15px ui-monospace, monospace; }
  button { margin-top:14px; font:inherit; font-weight:600; border:0; border-radius:8px; padding:11px 16px; cursor:pointer; background:#4f8cff; color:#fff; }
  button:disabled { opacity:.5; }
  .msg { margin-top:12px; min-height:22px; }
  .err { color:#e5484d; } .ok { color:#2fbf71; }
  a { color:#4f8cff; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Chiave email di Kiloa</h1>
  <p>Serve per spedirti i codici di accesso. La chiave va direttamente al server Kiloa: non passa dalla chat.</p>
  <div class="card">
    <ol>
      <li>Accedi a <a href="https://resend.com/api-keys" target="_blank" rel="noopener">resend.com/api-keys</a> (account gratuito, senza carta, con la tua email).</li>
      <li>Premi "Create API Key" e copia la chiave (inizia con <code>re_</code>).</li>
      <li>Incollala qui sotto e premi Invia.</li>
    </ol>
    <input id="key" type="password" autocomplete="off" placeholder="re_..." spellcheck="false">
    <button id="send">Invia</button>
    <div class="msg" id="msg"></div>
  </div>
</div>
<script>
(() => {
  const token = location.hash.slice(1);
  history.replaceState(null, "", location.pathname); // toglie il token dalla barra degli indirizzi
  const msg = (t, k) => { const el = document.getElementById("msg"); el.textContent = t; el.className = "msg " + k; };
  if (!token) msg("Link incompleto: usa quello che ti ho mandato.", "err");
  document.getElementById("send").onclick = async () => {
    const btn = document.getElementById("send");
    btn.disabled = true;
    msg("Provo la chiave…", "");
    const res = await fetch("/_k/api/setup", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ token, key: document.getElementById("key").value }) });
    let data = {};
    try { data = await res.json(); } catch {}
    btn.disabled = false;
    if (data.ok) { document.getElementById("key").value = ""; msg("Fatto! Ti ho mandato un'email di prova. Da ora il pulsante Avvia funziona.", "ok"); btn.disabled = true; }
    else msg(data.error || "Errore", "err");
  };
})();
</script>
</body>
</html>`;
