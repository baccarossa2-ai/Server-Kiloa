# Siti web e giochi

## Esportare

```bash
sayd.py esporta modello.blend -o DIR/nome --web           # cartella web/ con index.html e moduli
sayd.py esporta modello.blend -o DIR/nome --unico         # una pagina .html sola: si apre con un doppio clic
sayd.py esporta modello.blend -o DIR/nome --gioco         # gioco di partenza in terza persona
sayd.py esporta modello.blend -o DIR/nome --fbx --pelo-alembic     # Unreal, Unity: FBX e pelo vero (Groom)
```

Esce sempre `nome.glb`: tre livelli di dettaglio, texture di colore, normali, ruvidità e metallo, scheletro, tutte le clip. `--lod 60000,22000,6000` decide i triangoli, `--texture 1024` le texture. Per una pagina web leggera resta sotto 5 MB: `--lod 22000,8000 --texture 1024`.

## In un sito

```html
<script type="importmap">{"imports": {"sayd": "./sayd/sayd.js", "three": "./sayd/three/three.module.min.js",
  "three/core": "./sayd/three/three.core.min.js", "three/addons/": "./sayd/three/addons/"}}</script>
<script type="module">import 'sayd';</script>
<sayd-modello src="lampada.glb" alt="Lampada da tavolo in ottone e marmo" style="height:420px"></sayd-modello>
```

Copia la cartella `sayd/` creata da `--web` accanto alla pagina; se la metti altrove, cambia i percorsi nell'`importmap`. Serve un server (anche `python3 -m http.server`), perché il browser blocca i moduli aperti da file; per un file solo usa `--unico`.

| Attributo | Significato |
|---|---|
| `src` | `.glb`, oppure `materia_splat.ply` fatto con `add` |
| `alt` | descrizione per chi non vede: mettila sempre |
| `vento` | m/s, muove il pelo |
| `strati` | strati di pelo, 20 di base; 12 per telefoni lenti |
| `angolo`, `distanza` | posizione iniziale della camera; `distanza` 1 = tutto dentro |
| `zoom` | permette lo zoom con rotella e dita |
| `metallo`, `rugosita` | solo per i `.ply` |

Da codice: evento `pronto`; `el.schizzo()` per il sangue; `el.riassembla()` per la materia; `el.wind.speed`; `el.model.vita.setSpeed(1.4)` per far camminare. Lo sfondo è trasparente: decide la pagina. Se l'utente ha chiesto meno animazioni al sistema, il componente si ferma da solo.

Regole per la pagina: un solo elemento 3D protagonista per schermata, il testo importante fuori dal 3D, un'immagine di riserva (il render) se WebGL manca. Verifica con uno screenshot vero, largo e da telefono, e con la console senza errori.

## Il gioco di partenza

`--gioco` crea un mondo con terreno, 150 mila fili d'erba mossi dal vento, sole che si sposta, un branco che vive da solo, sangue, comandi per tastiera, mouse e tocco. È codice leggibile (`gioco.js`): cambialo.

- WASD o frecce muovono, Shift corre, il mouse guida la camera, il clic colpisce; V vento, T ora del giorno, H aiuto.
- `?seme=123` nell'indirizzo ripete lo stesso mondo; senza, è sempre nuovo.

Per crescere, in quest'ordine: collisioni e obiettivo, poi suono, poi personaggi e missioni, poi salvataggi. Porta un pezzo alla volta fino a "si gioca", non dieci a metà.

## Motori grandi

- **Unreal Engine**: FBX per corpo e animazioni, `.abc` come Groom per il pelo a ciocche. È la strada per il realismo più alto.
- **Unity, Godot**: FBX o GLB. Il pelo va rifatto con lo strumento del motore; il GLB porta gli attributi `_PELO` (direzione e lunghezza) e `_TINTA`.

L'importazione dentro Unreal, Unity e Godot non è stata provata qui: verifica scala (1 unità = 1 metro) e orientamento al primo import.
