# Server-Kiloa — Kiloa Linux

Link: **https://kiloa-vm.startmcp.workers.dev/_k/**

Due computer, entrambi gratuiti:

| | Kiloa Linux (nel browser) | Kiloa Desktop (GPU UAU) |
|---|---|---|
| Dove gira | Nel browser di chi entra (v86) | GitHub Codespaces, con le ore gratuite del proprio account GitHub |
| Sistema | Linux 6.8 a 32 bit, terminale | Ubuntu 24.04 x86_64, desktop XFCE |
| Grafica | Schermo testuale | Scheda grafica **UAU**, Vulkan 1.4 su CPU |
| Internet | TCP tramite relay; UDP solo tra macchine Kiloa | Completo, incluso UDP (non ancora verificato) |
| Programmi | Quelli già presenti | Firefox, Roblox (Sober), `apt`, `flatpak` |

Il desktop con GPU è descritto in [`.devcontainer/LEGGIMI-DESKTOP.md`](.devcontainer/LEGGIMI-DESKTOP.md).

Un **Linux vero** (kernel 6.8, Buildroot 2024.05) che gira **nel browser** di chi entra, grazie all'emulatore open source [v86](https://github.com/copy/v86). È gratuito: non c'è nessun server a pagamento, il computer lo fa girare il browser di chi lo usa.

## Come si usa

1. Chi apre il link preme **Avvia** e scrive il proprio nome.
2. Al proprietario (`OWNER_EMAIL`) arriva un'email con un **codice di 8 cifre**, valido 24 ore e una sola volta.
3. Il proprietario lo manda solo a chi conosce, per esempio su WhatsApp.
4. Con il codice si entra e parte Linux. Si scrive direttamente nella finestra.
5. Il Linux viene **salvato in automatico** nel browser: ogni 3 minuti, quando si cambia scheda e quando si preme "Salva ora". Alla visita successiva riparte da dove era rimasto.

Ogni persona ha il **proprio** Linux, salvato nel **proprio** browser.

## Rete

Scegli la rete dal menu in alto, poi premi **Ottieni IP**.

| Rete | Cosa fa |
|---|---|
| **Internet** | Il Linux naviga via TCP (`curl`, `wget`, `links`) attraverso un relay sul server (protocollo Wisp) |
| **Kiloa (UDP)** | Tutti i Linux Kiloa accesi sono sulla stessa rete `10.77.0.x`. Tra loro passa **qualsiasi traffico, UDP compreso**: giochi in rete, `socat`, server, ping. Gli indirizzi li assegna il server (DHCP) |
| Spenta | Niente rete |

Esempio UDP tra due macchine (la seconda manda un messaggio alla prima):
```sh
# macchina A (10.77.0.2)
socat -u UDP-RECV:5000 -
# macchina B
echo ciao | socat - UDP-SENDTO:10.77.0.2:5000
```

## Limiti

- **UDP verso Internet: no.** Cloudflare non permette UDP in uscita. L'UDP funziona tra le macchine Kiloa.
- **Niente GPU.** È un PC x86 a 32 bit emulato, adatto a terminale e programmi leggeri. Non va bene per giochi 3D o lavori pesanti.
- **Programmi disponibili:** quelli già presenti nel sistema, cioè busybox, `curl`, `wget`, `socat`, `lua`, `vi`, `joe`, `tcpdump`, `links`, un server SSH e altri. Non c'è un gestore di pacchetti.
- **Salvataggio nel browser:** se si cancellano i dati del sito, o si usa la navigazione in incognito, il Linux riparte da zero. Ogni salvataggio occupa circa 21 MB.
- Il server gira sul piano gratuito di Cloudflare. Con molti utenti contemporanei si possono raggiungere i limiti giornalieri.

## Come è fatto

| Pezzo | File |
|---|---|
| Sito, accesso con codice, sessioni, file dell'emulatore in cache | `worker/src/index.js`, `worker/src/page.js` |
| Rete Kiloa: switch Ethernet + DHCP (Durable Object) | `worker/src/lan.js` |
| Relay Internet TCP, protocollo Wisp (Durable Object) | `worker/src/wisp.js` |

L'emulatore e l'immagine Linux vengono scaricati dalle fonti ufficiali (`cdn.jsdelivr.net` per v86 0.5.494, `i.copy.sh` per Linux) e restano nella cache di Cloudflare.

## Configurazione

Servono due impostazioni. Il repository è pubblico, quindi non si scrivono nei file:

- `OWNER_EMAIL`: l'email che riceve i codici. È un segreto Cloudflare.
- La chiave di **Resend** (gratuita, senza carta), per spedire i codici. Il modo più semplice è aprire il link `/_k/setup#<token>` che ti do io e incollarla nel box. Va dritta nel KV, passa una prova di invio e il token vale una volta sola. In alternativa puoi impostarla come segreto `RESEND_API_KEY` dal pannello Cloudflare.

Per pubblicare da terminale: `cd worker && npx wrangler deploy`.

## Chiudere tutto subito

- `npx wrangler kv key put --binding KV disabled 1 --remote`: il sito risponde "chiuso" a tutti.
- `npx wrangler delete`: il link smette di esistere.
- Per buttare fuori chi è già entrato, cancella le chiavi `sess:*` dal KV.

## Test

```bash
cd worker && npm test
```

Gli 11 test girano senza rete: accesso, codice monouso, limiti anti-tentativi, anti-CSRF, cache dei file, instradamento dei WebSocket, DHCP, switch, relay Wisp, blocco delle reti private e interruttore di chiusura.

Prove fatte a mano su `wrangler dev`:
- due Linux che si scambiano UDP e ping sulla rete Kiloa;
- Linux che scarica una pagina via TCP dal relay;
- in Chromium: avvio, salvataggio, ricarica della pagina con i file ancora presenti, cambio di rete.
