// Pagina unica del sito (accesso + pannello VM + desktop). Nessuna dipendenza esterna.
export const PAGE_HTML = `<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Kiloa VM</title>
<style>
  :root { --bg:#0e1116; --card:#171b22; --line:#2a313c; --text:#e6e9ee; --muted:#9aa4b2; --accent:#4f8cff; --ok:#2fbf71; --warn:#e0a526; --bad:#e5484d; }
  * { box-sizing: border-box; }
  html, body { margin:0; height:100%; background:var(--bg); color:var(--text); font:15px/1.5 system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }
  .wrap { max-width: 460px; margin: 0 auto; padding: 48px 20px; }
  h1 { font-size: 26px; margin: 0 0 4px; }
  p.sub { color: var(--muted); margin: 0 0 28px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 20px; margin-bottom: 16px; }
  label { display:block; font-size:13px; color:var(--muted); margin:12px 0 6px; }
  input, textarea { width:100%; padding:10px 12px; border-radius:8px; border:1px solid var(--line); background:#0b0e13; color:var(--text); font:inherit; }
  input.code { font: 24px/1.2 ui-monospace, monospace; letter-spacing: 6px; text-align:center; }
  button { font: inherit; font-weight: 600; border: 0; border-radius: 8px; padding: 11px 16px; cursor: pointer; background: var(--accent); color: #fff; }
  button.ghost { background: transparent; border: 1px solid var(--line); color: var(--text); }
  button.danger { background: var(--bad); }
  button:disabled { opacity: .5; cursor: default; }
  .row { display:flex; gap:10px; flex-wrap:wrap; margin-top:16px; }
  .msg { min-height: 22px; margin-top: 12px; font-size: 14px; }
  .msg.err { color: var(--bad); } .msg.ok { color: var(--ok); }
  .pill { display:inline-flex; align-items:center; gap:8px; padding:4px 10px; border-radius:999px; border:1px solid var(--line); font-size:13px; }
  .dot { width:9px; height:9px; border-radius:50%; background: var(--muted); }
  .running .dot { background: var(--ok); } .booting .dot, .working .dot { background: var(--warn); } .stopped .dot { background: var(--bad); }
  code.cmd { display:block; padding:10px; background:#0b0e13; border:1px solid var(--line); border-radius:8px; font-size:12.5px; word-break:break-all; margin-top:8px; }
  .hidden { display:none !important; }
  #desk { position:fixed; inset:0; display:flex; flex-direction:column; background:#000; }
  #desk .bar { display:flex; gap:8px; align-items:center; padding:6px 10px; background:var(--card); border-bottom:1px solid var(--line); }
  #desk .bar button { padding:6px 12px; font-size:13px; }
  #desk .bar .spacer { flex:1; }
  #desk iframe { flex:1; border:0; width:100%; }
  small.muted { color: var(--muted); }
</style>
</head>
<body>
<div class="wrap" id="panel">
  <h1>Kiloa VM</h1>
  <p class="sub">Computer Linux nel browser, con GPU.</p>

  <!-- 1. Richiesta codice -->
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

  <!-- 2. Inserimento codice -->
  <div class="card hidden" id="stepCode">
    <b>Inserisci il codice</b>
    <p><small class="muted">8 cifre, valido 24 ore e una sola volta.</small></p>
    <input id="code" class="code" inputmode="numeric" maxlength="8" autocomplete="one-time-code" placeholder="••••••••">
    <div class="row"><button id="btnVerify">Entra</button><button class="ghost" id="btnBack">Indietro</button></div>
    <div class="msg" id="msgCode"></div>
  </div>

  <!-- 3. Pannello VM -->
  <div class="hidden" id="stepVm">
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px">
        <b>Macchina virtuale</b>
        <span class="pill stopped" id="pill"><span class="dot"></span><span id="pillText">…</span></span>
      </div>
      <p><small class="muted" id="vmInfo"></small></p>
      <div class="row">
        <button id="btnStart">Accendi la VM</button>
        <button id="btnOpen" class="hidden">Apri il desktop</button>
        <button id="btnStop" class="danger hidden">Spegni</button>
      </div>
      <div class="msg" id="msgVm"></div>
    </div>
    <div class="card">
      <b>Collegamenti</b>
      <div class="row">
        <button class="ghost" id="btnPlayRelay">Collega a PlayRelay</button>
        <button class="ghost" id="btnNewTab">Desktop in una nuova scheda</button>
      </div>
      <p style="margin-top:16px"><b>Traffico UDP (facoltativo)</b><br>
      <small class="muted">Dal terminale del desktop, questo comando collega la VM alla tua rete privata Tailscale, così i tuoi dispositivi la raggiungono anche via UDP:</small></p>
      <code class="cmd" id="udpCmd"></code>
    </div>
    <div class="row"><button class="ghost" id="btnLogout">Esci</button></div>
  </div>
</div>

<!-- Desktop a schermo pieno -->
<div id="desk" class="hidden">
  <div class="bar">
    <b>Kiloa VM</b>
    <span class="spacer"></span>
    <button class="ghost" id="btnFull">Schermo intero</button>
    <button class="ghost" id="btnDeskPlay">PlayRelay</button>
    <button class="ghost" id="btnClose">Torna al pannello</button>
  </div>
  <iframe id="frame" title="Desktop" allow="clipboard-read; clipboard-write; fullscreen; autoplay; microphone"></iframe>
</div>

<script>
(() => {
  const $ = (id) => document.getElementById(id);
  let playrelayUrl = "";
  let pollTimer = null;
  let beatTimer = null;

  async function api(path, body) {
    const opt = body === undefined ? { method: "GET" } : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) };
    const res = await fetch("/_k/api/" + path, { credentials: "same-origin", ...opt });
    let data = {};
    try { data = await res.json(); } catch {}
    return { status: res.status, data };
  }
  function show(step) {
    for (const id of ["stepRequest", "stepCode", "stepVm"]) $(id).classList.toggle("hidden", id !== step);
  }
  function msg(id, text, kind) { const el = $(id); el.textContent = text || ""; el.className = "msg " + (kind || ""); }

  async function boot() {
    const cfg = await api("config");
    playrelayUrl = cfg.data.playrelayUrl || "";
    $("udpCmd").textContent = "curl -fsSL " + location.origin + "/_k/udp.sh | bash";
    const st = await api("status");
    if (st.status === 401) { show("stepRequest"); return; }
    enterVm(st.data);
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
    const st = await api("status");
    enterVm(st.data);
  };

  function enterVm(status) {
    show("stepVm");
    render(status);
    clearInterval(pollTimer);
    pollTimer = setInterval(refresh, 10000);
    // Segnale "qualcuno sta usando la VM": ogni 4 minuti finché la pagina è aperta e visibile.
    clearInterval(beatTimer);
    beatTimer = setInterval(() => { if (!document.hidden) api("heartbeat", {}); }, 240000);
  }
  async function refresh() {
    const st = await api("status");
    if (st.status === 401) { location.reload(); return; }
    render(st.data);
  }
  function render(s) {
    const labels = { running: "Accesa", booting: "Si sta avviando…", stopped: "Spenta", unknown: "Stato sconosciuto" };
    const state = s.state || "unknown";
    $("pill").className = "pill " + state;
    $("pillText").textContent = labels[state] || state;
    const info = [];
    if (s.gpu) info.push("GPU: " + s.gpu);
    if (s.autoStopMinutes) info.push("Si spegne da sola dopo " + s.autoStopMinutes + " minuti senza uso e senza lavori in corso; i file restano salvati.");
    if (s.error) info.push(s.error);
    $("vmInfo").textContent = info.join(" · ");
    $("btnStart").classList.toggle("hidden", state === "running" || state === "booting");
    $("btnStop").classList.toggle("hidden", state === "stopped");
    $("btnOpen").classList.toggle("hidden", state !== "running");
  }

  $("btnStart").onclick = async () => {
    $("btnStart").disabled = true;
    msg("msgVm", "Accensione in corso… può volerci qualche minuto.", "");
    const r = await api("start", {});
    $("btnStart").disabled = false;
    if (!r.data.ok) { msg("msgVm", r.data.error || "Accensione non riuscita", "err"); return; }
    refresh();
  };
  $("btnStop").onclick = async () => {
    if (!confirm("Spegnere la VM? I file nella cartella home restano salvati.")) return;
    const r = await api("stop", {});
    msg("msgVm", r.data.ok ? "VM in spegnimento." : (r.data.error || "Errore"), r.data.ok ? "ok" : "err");
    refresh();
  };
  $("btnOpen").onclick = () => {
    $("frame").src = "/";
    $("desk").classList.remove("hidden");
    api("heartbeat", {});
  };
  $("btnClose").onclick = () => { $("desk").classList.add("hidden"); $("frame").src = "about:blank"; };
  $("btnFull").onclick = () => { $("desk").requestFullscreen && $("desk").requestFullscreen(); };
  $("btnNewTab").onclick = () => { api("heartbeat", {}); window.open("/", "_blank", "noopener"); };
  const openPlay = () => { if (playrelayUrl) window.open(playrelayUrl, "_blank", "noopener"); };
  $("btnPlayRelay").onclick = openPlay;
  $("btnDeskPlay").onclick = openPlay;
  $("btnLogout").onclick = async () => { await api("logout", {}); location.reload(); };

  boot();
})();
</script>
</body>
</html>`;
