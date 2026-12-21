---
name: sayd
description: "SayD (\"dillo in 3D\"): crea in 3D, realistico, qualsiasi cosa si debba vedere. Usala SEMPRE quando c'è da creare o mostrare un oggetto, un animale, una persona, un prodotto, una scena o un effetto: modelli 3D, giochi, siti web (hero, vetrine, sfondi, prodotti), render, icone 3D, filmati. Strumenti: Copy ricostruisce in 3D una foto (pelo, vento, luce, occhi, colori); Add costruisce un oggetto con particelle di materia, dal singolo atomo al visibile, senza triangoli; poi oggetti rigidi con materiali fisici, persone e animali con scheletro, animazioni sempre diverse, sangue, oggetti che cadono, matematica, fisica, chimica e biologia, esportazione GLB/FBX, componente web e gioco di partenza. Blender è incluso. Attivala anche se l'utente non dice \"3D\" né \"SayD\": bastano frasi come \"fammi un gatto\", \"metti una lampada nel sito\", \"copia questa immagine\", \"voglio un gioco\", \"anima questo\", \"build a 3D model\", \"make a realistic game\". Non serve per grafici di dati, testo, icone piatte o codice senza parti visibili."
model: opus
---

# SayD

Dal dire al 3D. L'utente vuole oggetti che sembrino veri, animazioni mai uguali e un solo posto da cui nasce tutto ciò che si vede. Tu guardi, misuri e decidi; gli strumenti costruiscono, misurano l'errore e te lo dicono.

I percorsi qui sotto partono dalla cartella di questa skill (la "Base directory" mostrata quando viene caricata).

## Avvio

```bash
python3 scripts/sayd.py doctor          # dice se Blender è già installato
python3 scripts/sayd.py setup           # solo la prima volta: installa Blender e three.js dentro la skill (runtime/, circa 1,4 GB)
python3 scripts/sayd.py <comando> --help
```

`setup` serve una volta per macchina: `runtime/` non sta nel repository perché è troppo grande. Se la rete blocca il download, dillo all'utente: i siti necessari sono `pypi.org`, `files.pythonhosted.org`, `github.com` (Python) e `registry.npmjs.org`.

## Quale strumento

| Serve | Comando | Prima leggi |
|---|---|---|
| Una foto da rifare in 3D | `copy analizza`, poi `copy costruisci` | [references/copy.md](references/copy.md) |
| Un oggetto rigido: tazza, sedia, auto, edificio | `script` con la libreria `objects` | [references/oggetti.md](references/oggetti.md) |
| Una persona o un animale | `modello umano` / `modello quadrupede`, o una spec tua | [references/copy.md](references/copy.md) |
| Materia vera, dagli atomi in su | `add` | [references/add.md](references/add.md) |
| Movimento, vento, sangue, cadute | `anima`, `sangue`, `cadi` | [references/animazioni.md](references/animazioni.md) |
| Un sito o un gioco | `esporta --web / --unico / --gioco` | [references/web-e-giochi.md](references/web-e-giochi.md) |
| Un numero giusto di scienza | `scienza` | [references/scienza.md](references/scienza.md) |

Esempi rapidi:

```bash
S="python3 scripts/sayd.py"
$S copy analizza foto.png -o lavoro/gatto                 # misure e griglia; poi scrivi lavoro/gatto/spec.json
$S copy costruisci lavoro/gatto/spec.json -o lavoro/gatto
$S modello quadrupede height=0.6 color="#4a4744" -o lavoro/cane --clip fermo,passo,trotto,galoppo --varianti 2
$S script assets/esempi/lampada.py lavoro/lampada
$S add -o lavoro/anello --materiale oro --sorgente anello.glb --assembla
$S esporta lavoro/cane/modello.blend -o lavoro/cane/cane --web --gioco
```

## Come lavorare

1. **Decidi cosa conta.** Chi lo guarda, da che distanza, in che mezzo. Un oggetto lontano nel gioco non merita la cura di un primo piano.
2. **Misure vere.** Tutto è in metri. Una tazza è alta 9,5 cm, una sedia ha la seduta a 45 cm. Se la scala è sbagliata lo sono anche luce, pelo, passo e caduta.
3. **Prima la sagoma, poi i volumi, poi i dettagli.** Se la sagoma non si riconosce, nessun materiale la salva.
4. **Guarda i render.** Apri ogni immagine che gli strumenti producono, di fronte, di lato e da dietro. I numeri dicono se è vicino, l'occhio dice se è giusto. Correggi e ripeti: di solito servono 2 o 3 giri.
5. **Bozza veloce, finale lento.** Prova con `--lato 420 --campioni 16`. Solo alla fine usa `--lato 1600 --campioni 256`.
6. **Consegna** ciò che l'utente può aprire: immagini, `.glb`, pagina `.html` unica. Riporta le misure ottenute, comprese quelle non buone.

## Regole dell'utente

- **Ogni oggetto visibile nasce qui**, anche nei siti: niente emoji, forme CSS o modelli finti al posto di un oggetto. Restano fuori testo, icone d'interfaccia e grafici.
- **Animazioni sempre diverse.** Non passare `--seme` se non per rifare un risultato già scelto: senza, ogni esecuzione cambia passo, sguardo, raffiche e schizzi. Per giochi e siti crea più varianti (`--varianti 3`) e lascia che `Vita` le mescoli. Il seme viene sempre stampato: annotalo.
- **Realismo fisico.** Se non sai quanto deve essere veloce, pesante o ruvido, chiedilo a `scienza` invece di inventare.

## Limiti da dire con onestà

- **Gli atomi di un oggetto visibile non si possono memorizzare uno per uno**: un gatto ne ha circa 4×10²⁶. `add` usa atomi veri alla scala nanometrica e, sopra, particelle sferiche che valgono ciascuna un numero dichiarato di atomi. Riporta sempre quel numero e l'errore di forma, che trovi in `materia.json`.
- **Una foto mostra un lato solo.** Dietro, Copy ricostruisce in modo plausibile, non esatto. Se servono i lati veri, chiedi altre foto.
- **Persone:** `umano` è una base vestita e generica, non un sosia. Non ricostruire persone reali riconoscibili in situazioni mai avvenute.
- **Il pelo del web è a strati**, quello di Blender è fatto di ciocche vere: nel primo piano estremo vince Blender.
- **Un gioco completo** richiede anche missioni, suono, personaggi, server. `--gioco` è una base che funziona, non un titolo finito: non promettere risultati "oltre" un gioco commerciale.

## Se qualcosa va storto

| Sintomo | Causa e rimedio |
|---|---|
| Sagoma sotto il 95% | Il ritaglio è sporco (guarda `mask.png`, aggiungi `fg`/`bg`) o manca una parte |
| Sembra un pupazzo | Volumi troppo tondi o troppo pochi: aggiungi muscoli, guance, articolazioni, e abbassa `blend` |
| Pelo a casco | `alzata_gradi` troppo alto o `verso` sbagliato: segui la foto parte per parte |
| "Sembra plastica" | Ruvidità uguale ovunque: usa `objects.pbr` con `wear`, non un colore piatto |
| Il processo si ferma da solo | Memoria finita: meno `ciocche`, `particelle` o comandi insieme |
| Dopo una modifica agli script | `python3 scripts/sayd.py test` (circa 30 secondi) |
