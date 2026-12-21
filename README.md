# Server-Kiloa — Kiloa VM

Un link pubblico che apre un **computer Linux con GPU nel browser**.

1. Chi apre il link preme **Avvia** e scrive il proprio nome.
2. Al proprietario (`OWNER_EMAIL`) arriva un'email con un **codice di 8 cifre** (vale 24 ore, una sola volta).
3. Il proprietario lo manda solo a chi conosce (per esempio su WhatsApp).
4. Con il codice si entra: si può **accendere la VM**, aprire il **desktop** (XFCE su Ubuntu) e usarla come un computer vero.
5. La VM **si spegne da sola** quando nessuno la usa dal browser da 45 minuti **e** CPU e GPU sono quasi ferme. Se qualcosa lavora in background non si spegne. Allo spegnimento i file nella home (`/config`) restano salvati, e si riaccende con un pulsante.

Pulsanti extra: **Collega a PlayRelay** (apre `PLAYRELAY_URL`) e un comando per il **traffico UDP** via Tailscale.

## Come è fatto

| Pezzo | Dove |
|---|---|
| Sito, codici, sessioni, proxy verso il desktop, spegnimento automatico | Cloudflare Worker (`worker/`) |
| Macchina virtuale | Pod RunPod con immagine `lscr.io/linuxserver/webtop:ubuntu-xfce` |
| Dati salvati | Disco volume RunPod montato su `/config` (home dell'utente) |
| Email | Resend (gratuito; senza dominio può scrivere solo all'indirizzo con cui ti sei registrato) |

Il desktop non è mai esposto direttamente: passa dal Worker, che controlla la sessione e aggiunge lui la password del pod.

## Limiti da conoscere

- **UDP:** RunPod non apre porte UDP pubbliche (lo dice la sua documentazione). La soluzione è Tailscale: dal terminale del desktop lancia `curl -fsSL https://<tuo-link>/_k/udp.sh | bash`. Così la VM entra nella tua rete privata e i tuoi dispositivi la raggiungono al suo IP `100.x.y.z`. Non ho ancora provato che la modalità userspace di Tailscale inoltri l'UDP in entrata dentro un pod RunPod.
- **Programmi installati con `apt`:** finiscono sul disco del container, che si **cancella allo spegnimento**. Quello che sta in `/config` resta: file, impostazioni, Flatpak `--user`, AppImage.
- **GPU:** è disponibile per i programmi CUDA. L'accelerazione grafica del desktop stesso (KasmVNC) con schede NVIDIA non è garantita.
- **Riaccensione:** "Accendi" riaccende il pod sulla stessa macchina fisica. Se quella GPU è occupata da altri, RunPod può rifiutare e conviene riprovare più tardi.
- Il comando UDP va rilanciato dopo ogni riaccensione.

## Installazione

Serve una volta sola. I segreti non vanno mai nel repository.

1. **RunPod:** ricarica il credito e crea una chiave API (Settings → API Keys).
2. **Pod:** crea un pod con queste impostazioni:
   - immagine `lscr.io/linuxserver/webtop:ubuntu-xfce`
   - porta `3000/http`
   - volume 50 GB su `/config`, disco container 30 GB
   - variabili: `PUID=1000`, `PGID=1000`, `TZ=Europe/Rome`, `CUSTOM_USER=kiloa`, `PASSWORD=<password lunga casuale>`

   Annota l'ID del pod.
3. **Resend:** registrati su resend.com con l'email che deve ricevere i codici e crea una chiave API.
4. **Cloudflare:**
   ```bash
   cd worker
   npx wrangler kv namespace create KV        # copia l'id in wrangler.toml
   # in wrangler.toml imposta POD_ID
   npx wrangler secret put RUNPOD_API_KEY
   npx wrangler secret put RESEND_API_KEY
   npx wrangler secret put DESKTOP_PASSWORD  # la stessa PASSWORD del pod
   npx wrangler deploy
   ```
5. Il link da condividere è `https://kiloa-vm.<tuo-sottodominio>.workers.dev/_k/`.

## Chiudere tutto subito

In ordine di velocità:

- `npx wrangler kv key put --binding KV disabled 1 --remote`: il sito risponde "chiuso" a tutti.
- `npx wrangler delete`: il link smette di esistere.
- Ferma o elimina il pod da RunPod.

Per buttare fuori chi è già entrato senza chiudere il sito, cancella le chiavi `sess:*` dal KV.

## Test

```bash
cd worker && npm test
```

Gli 8 test girano senza rete e coprono: accesso, codice monouso, limiti anti-tentativi, anti-CSRF, proxy del desktop, accensione e spegnimento, spegnimento automatico con lavoro in background, interruttore di chiusura.
