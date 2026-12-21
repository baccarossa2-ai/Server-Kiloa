# Kiloa Desktop (GPU UAU)

Un computer Ubuntu 24.04 x86_64 vero, con desktop XFCE nel browser, Internet completo e la scheda grafica **UAU**. Gira su **GitHub Codespaces**: è gratuito finché restano le ore incluse nel tuo account GitHub e non serve una carta.

## Aprire il desktop

1. Sul sito Kiloa premi **Desktop con GPU (UAU)**, oppure apri
   https://codespaces.new/baccarossa2-ai/Server-Kiloa/tree/claude/loving-gates-uzia42?quickstart=1
2. Accedi con GitHub e conferma "Create codespace". La prima volta la preparazione richiede qualche minuto: compila UAU, installa il desktop e scarica Firefox e Sober.
3. Quando la porta **6080** si apre nel browser, clicca `vnc.html` e poi **Connect**. Se non si apre da sola, cercala nella scheda **Ports**.

## Cosa c'è

| Sul desktop | Cosa fa |
|---|---|
| **Firefox** | Navigazione e download veri |
| **Roblox (UAU)** | Avvia Roblox con il client Sober e la GPU UAU |
| **Scheda grafica UAU** | Mostra la GPU vista dai programmi: `UAU (CPU Software GPU)`, discreta, Vulkan 1.4, 768 MB |
| Terminale | `sudo apt install ...` e `flatpak install ...` per aggiungere programmi |

Tutti i programmi del desktop vedono UAU, perché `UAU_ENABLE=1` è attivo in tutta la sessione.

## Comandi utili

- `kiloa-desktop-start`: riaccende il desktop se si è fermato.
- `kiloa-install-apps`: reinstalla Firefox e Sober e rimette UAU in Flatpak.
- `kiloa-roblox`: avvia Roblox da terminale.
- `LP_NUM_THREADS=4 kiloa-roblox`: Roblox più fluido, ma usa più CPU.
- `KILOA_SCREEN=1024x768x24 kiloa-desktop-start` al primo avvio: schermo più piccolo, quindi più veloce.

## Limiti

- **UAU disegna con la CPU** (Mesa Lavapipe). Basta per interfacce, giochi leggeri e la schermata di login di Roblox. Nei giochi 3D pesanti gli FPS saranno bassi.
- **Roblox con Sober:** al primo avvio Sober chiede di accettare i suoi termini e avverte che **l'account Roblox potrebbe essere moderato**, perché Sober non è un client ufficiale. La scelta è tua.
- **Ore gratuite:** di solito GitHub dà 120 "core-ora" al mese. Questa macchina ha 4 core, quindi sono circa 30 ore di uso. Il Codespace si ferma da solo dopo un periodo di inattività. File e programmi installati restano: alla riapertura si riparte da lì.
- **La porta 6080 deve restare "Private"**, come è di default. Se la rendi pubblica, chiunque abbia il link controlla il desktop senza password.

## Verificato

Prove fatte in Docker con questa stessa immagine:
- con UAU Vulkan vede `UAU (CPU Software GPU)` discreta, senza vede `llvmpipe`;
- vkcube gira su UAU dentro il desktop;
- Firefox e Sober si installano da zero (in circa 45 secondi) e si aprono;
- Sober arriva alla schermata di benvenuto.

Non verificati, perché non posso avviare un Codespace dal mio ambiente:
- l'avvio dentro Codespaces;
- l'UDP verso Internet;
- una partita Roblox.
