# UAU — GPU software su CPU (idea di Sebastiano, 2026-12-18)

Obiettivo: far credere alle app di avere una GPU, disegnando davvero con la CPU,
usando pochissima CPU (risoluzione bassa, pochi thread, texture leggere).

## Come è fatta la v0
- Motore di disegno: Mesa Lavapipe (Vulkan su CPU) / llvmpipe (OpenGL su CPU), già presenti nel runtime.
- UAU è uno strato Vulkan (`uau_vulkan_layer.c` -> `libVkLayer_UAU.so`) che presenta
  Lavapipe come `UAU (CPU Software GPU)`, tipo DISCRETE_GPU, invece di `llvmpipe`, tipo CPU.
- Manifest: `VkLayer_UAU_software_gpu.json` (esplicito) e `VkLayer_UAU_implicit.json`
  (implicito, attivo solo con `UAU_ENABLE=1`, installato in
  `~/.var/app/org.vinegarhq.Sober/config/vulkan/implicit_layer.d/` e `.../data/vulkan/implicit_layer.d/`).
- Sonda: `probe_vulkan.py` — con UAU attiva vede `UAU (CPU Software GPU) type=DISCRETE_GPU api=1.4.354`;
  senza UAU vede `llvmpipe (LLVM 22.1.8, 256 bits) type=CPU`.

## Prove con Sober/Roblox (2026-12-18, nessun login)
- Senza UAU: crash "couldn't find a supported graphics device" dopo fallback OpenGL.
- Solo Lavapipe forzato: stesso crash.
- Con UAU attiva: niente più quel crash; Roblox arriva alle estensioni Vulkan
  (VK_KHR_surface / get_physical_device_properties2 / android_surface), poi esce in silenzio
  (schermo nero, crash dump in `~/.var/app/org.vinegarhq.Sober/data/sober/crashes/`).
  Il log UAU dentro il processo Roblox resta vuoto: da capire se lo strato viene caricato
  lì o se Sober usa un suo percorso Vulkan.
- Modalità OpenGL + UAU: ancora crash "supported graphics device" — serve anche uno
  shim OpenGL/EGL che presenti il renderer come UAU (glGetString GL_RENDERER).

## Basso consumo CPU (design)
- Finestra 800x600 o meno, LP_NUM_THREADS=2-3 (quota ambiente ~1,5 core, 4 vCPU, ~8 GB RAM).
- graphics_optimization_mode=performance, texture basse, niente effetti pesanti.
- Lavapipe è tile-based: disegna solo i tile cambiati, adatto a interfacce e giochi leggeri.

## Prossimi passi
1. Capire perché il log UAU è vuoto nel processo Roblox (env ripulite da Sober? loader proprio?).
2. Shim OpenGL/EGL per il controllo renderer di Sober.
3. Se Vulkan parte: misurare FPS/CPU alla schermata di login, senza login finché Sebastiano non decide.

## RISULTATO 2026-12-18 ~18:15 CET: ROBLOX PARTE CON UAU 🎉
Schermata di login Roblox renderizzata a 800x600 (swapchain 4 immagini) su Lavapipe/UAU.
Screenshot: `schermata_roblox_uau.png`. CPU processo Main ~62% di un core in avvio, LP_NUM_THREADS=2.

### La chiave
Il motore Roblox/Sober crashava caricando la libreria UAU da home/workspace/data.
UAU va installata nel runtime GL di Flatpak, accanto ai layer Mesa:
`~/.local/share/flatpak/runtime/org.freedesktop.Platform.GL.default/x86_64/*/active/files/lib/libVkLayer_UAU.so`
Manifest implicito in `~/.var/app/org.vinegarhq.Sober/config/vulkan/implicit_layer.d/`
con `library_path=/usr/lib/x86_64-linux-gnu/GL/default/lib/libVkLayer_UAU.so`, attivo con `UAU_ENABLE=1`.
Inoltre UAU deve intercettare `vkCreateDevice` e inoltrare `vkGetDeviceProcAddr`
con il GDPA della catena device, altrimenti crash alla prima chiamata device.

### Lancio riproducibile
- `~/workspace/uau/install-uau.sh` — compila e installa UAU + manifest.
- `~/workspace/uau/run-sober-uau.sh` — Xvfb :99, dbus, installa UAU, avvia Sober con
  `UAU_ENABLE=1 VK_ICD_FILENAMES=lvp_icd LP_NUM_THREADS=2`.
- Se la VM viene sostituita: Flatpak di sistema sparisce (reinstallare o estrarre dai .deb in cache),
  Xvfb e dbus di sistema vanno riavviati (lo script lo fa), UAU va reinstallata nel runtime (lo script lo fa).

### Non fatto
Nessun login: Sebastiano deve decidere esplicitamente, Sober è un client non ufficiale
e l'account potrebbe essere moderato.
