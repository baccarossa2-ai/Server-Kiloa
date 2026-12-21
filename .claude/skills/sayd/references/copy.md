# Copy: da una foto al 3D (e formato della spec)

Copy lavora in coppia: tu guardi la foto e la descrivi in una **spec**, lo strumento la costruisce, la fotografa dalla stessa posizione e corregge colori e luce finché coincide.

Indice: [passi](#passi) · [cosa guardare](#cosa-guardare-nella-foto) · [coordinate](#coordinate) · [spec](#la-spec) · [ossa](#ossa) · [giudicare](#giudicare-il-risultato)

## Passi

1. `sayd.py copy analizza foto.png -o DIR` produce `griglia.png` (foto con coordinate in pixel e verso del pelo), `mask.png` (ritaglio), `analisi.json`.
2. **Apri `griglia.png` e `mask.png`.** Se il ritaglio sbaglia, rilancia con `--ritaglio '{"box":[x0,y0,x1,y1],"fg":[[[x,y],...]],"bg":[[[x,y],...]]}'`: `box` contiene il soggetto, `fg` sono poligoni sicuramente dentro, `bg` sicuramente fuori. Copia gli stessi valori in `segmentation`.
3. Scrivi `DIR/spec.json`. Un esempio completo e funzionante è [../assets/esempi/gatto.json](../assets/esempi/gatto.json).
4. `sayd.py copy costruisci DIR/spec.json -o DIR --giri 2 --lato 460 --campioni 16 --viste lato` per le bozze.
5. Guarda `confronto.png` (foto a sinistra, copia a destra) e le viste laterali. Correggi la spec, ripeti.
6. Finale: `--giri 4 --lato 1400 --campioni 200`.

Escono `modello.blend`, `copia.png`, `confronto.png`, `vista_*.png`, `rapporto.json`.

## Cosa guardare nella foto

- **Proporzioni**: quante teste è alto? Dove sono spalle, gomiti, anche? Misura sulla griglia, non a occhio.
- **Profondità**: cosa sta davanti? Ombre, sovrapposizioni e dimensioni lo dicono. È il dato che la foto non ha, quindi pensaci bene: una testa di gatto è profonda quanto larga.
- **Pelo**: verso, lunghezza e ciuffi cambiano da zona a zona. Sul muso è cortissimo e va dal naso all'indietro.
- **Luce**: da dove viene, quanto sono nette le ombre. `luce_uvw` è una stima; se `luce_affidabilita` è sotto 0,4 fidati dei tuoi occhi.
- **Vento**, dai segni visibili:

| Cosa si vede | m/s |
|---|---|
| Nulla si muove, il fumo sale dritto | 0–0,2 |
| Il fumo si piega, il pelo è fermo | 0,3–1,5 |
| Punte del pelo appena mosse, si sente sul viso | 1,6–3,3 |
| Foglie e capelli sempre in movimento, bandierine tese | 3,4–5,4 |
| Polvere e carta che volano, capelli spettinati | 5,5–7,9 |
| Alberelli che ondeggiano, pelo schiacciato da un lato | 8–10,7 |
| Rami grossi in moto, ombrelli difficili da tenere | 10,8–13,8 |

`scienza fisica.beaufort 6` dà il grado per una velocità.

## Coordinate

`u` va a destra e `v` in basso, in **pixel della foto**. `w` è la profondità **verso chi guarda**, negli stessi pixel. Destra e sinistra sono quelle dell'immagine. `altezza_reale_m` trasforma i pixel in metri. Senza foto puoi usare l'unità che vuoi, per esempio millimetri con v negativo verso l'alto (così fanno i modelli di partenza).

## La spec

```json
{
 "nome": "Gatto",
 "image": "foto.png",
 "altezza_reale_m": 0.44,
 "suolo_v": 760,
 "segmentation": {"box": [25, 8, 516, 790], "fg": [], "bg": []},
 "parts": [
  {"nome": "petto", "shape": "chain", "pts": [[165,225,-30,88],[172,390,-20,122]], "blend": 14,
   "colore": "#8a6a45", "pelo": {"lunghezza_mm": 8, "verso": [0,1,0.15], "alzata_gradi": 24}},
  {"nome": "cranio", "shape": "ellipsoid", "c": [168,152,10], "r": [108,93,98], "blend": 16,
   "pelo": {"lunghezza_mm": 4, "da": [161,214,120]}}
 ],
 "pelo": {"ciocche": 420000, "lunghezza_mm": 14, "alzata_gradi": 22, "ciuffi": 0.5, "diametro_um": 45},
 "vento": {"velocita_ms": 4, "verso": [1,0,0]}
}
```

`image` è relativa alla cartella della spec. Senza `image` si costruisce da zero e contano i `colore` delle parti.

### Parti (`parts`)

| Forma | Campi |
|---|---|
| `ellipsoid` | `c` centro, `r` tre raggi |
| `chain` | `pts` lista di `[u,v,w,raggio]`: arti, colli, code. È la più utile |
| `box` | `c`, `half` mezze misure, `round` raggio dello spigolo |
| `lathe` | `c`, `profile` `[[raggio, altezza], ...]`: oggetti di rivoluzione |

Comuni: `nome`, `rot` (gradi su u, v, w), `blend` (quanto si fonde con il resto: 5 = netto, 40 = morbido), `op: "sub"` per scavare (orecchie, bocca), `colore`.

`pelo` di una parte: `densita` 0–1 (0 = nudo), `lunghezza_mm`, `alzata_gradi` (10 = liscio, 40 = arruffato) e poi `verso` `[u,v,w]` **oppure** `da` `[u,v,w]` (il pelo cresce allontanandosi da quel punto: perfetto per i musi, partendo dal naso).

### Il resto

| Chiave | Contenuto |
|---|---|
| `pelo` | `ciocche`, `lunghezza_mm`, `alzata_gradi`, `ciuffi` 0–1, `disordine`, `riccio`, `gravita`, `diametro_um`, `rugosita`, `densita_reale_cm2`, `segui_foto` 0–1, `colore` (forza un colore unico, es. capelli) |
| `zone_nude` | `[{"c":[u,v],"r":[a,b],"angolo":0}]` niente pelo: naso, palpebre. Con `c` di tre numeri vale anche `prof` |
| `zone_corte` | stessa forma: pelo accorciato |
| `zone_pelo` | `[{"c":[u,v,w],"r":[a,b],"prof":26,"densita":0.8,"lunghezza_mm":8,"alzata_gradi":14,"verso":[1,0.1,-0.2]}]` pelo in più: sopracciglia, barba, criniera |
| `occhi` | `[{"c":[u,v],"r":21,"apertura":[17.5,13.5],"angolo":8,"colore":"#7f9f62","colore_interno":"#a9bf7c","pupilla":[0.13,0.55],"iride":0.79,"sclera":"#3a2a22","guarda":[0,0],"sporge":0}]`. La profondità si trova da sola. Pupilla stretta e alta = fessura |
| `baffi` | `[{"c":[u,v,w],"verso":[-1,0.12,0.25],"n":11,"lunghezza":100,"apertura":0.25}]` |
| `materiale` | `rugosita`, `metallo`, `trasparenza`, `ior`, `lucido` (smalto), `carne` (luce che entra nella pelle), `carne_mm`, `rilievo` |
| `luce` | `verso` `[u,v,w]` da dove arriva, `forza`, `morbidezza_gradi`, `colore`, `cielo`, `terra`, `ambiente` |
| `mantello` | `{"tipo":"tigrato"/"maculato"/"pezzato","scuro":"#1d1510","scala_mm":15,"forza":0.85,"verso":[1,0,0]}`. `scala_mm` è la larghezza di una striscia o macchia (gatto 10-15, tigre 40-60), `verso` la direzione della colonna: `[1,0,0]` in piedi di profilo, `[0,0,1]` visto di fronte, `[0,1,0]` seduto. Con una foto disegna solo il lato che non si vede: usalo per ogni animale tigrato o maculato, altrimenti il retro resta liscio |
| `tessuto_dietro` | poligono della foto da cui prendere il colore per il lato che non si vede |
| `voxel`, `liscia` | finezza della superficie: `voxel` più piccolo = più dettagli e più memoria |
| `sfuma_colori` | quanto si mescolano i colori tra parti vicine |
| `massa_kg`, `fronte` | servono alle animazioni; `fronte` è la direzione `[u,v,w]` in cui guarda |

## Ossa

Con `ossa` il modello si anima. Ogni osso: `nome`, `da`, `a` (punti `[u,v,w]`), `padre`, `parti` (nomi delle parti che trascina). Il padre va scritto prima del figlio. **I nomi contano**, perché le animazioni li cercano:

- `bacino`, `busto`, `collo`, `testa`, `orecchio_1`, `orecchio_2`, `coda_1`, `coda_2`, `coda_3`
- quattro zampe: `al_su`, `al_giu`, `al_piede` (anteriore sinistra), `ar_…`, `pl_…` (posteriore), `pr_…`
- due gambe: `l_su`, `l_giu`, `l_piede`, `r_…`; braccia `bl_su`, `bl_giu`, `bl_mano`, `br_…`

## Giudicare il risultato

| Misura | Buono | Se no |
|---|---|---|
| `sagoma_iou` | > 0,96 | ritaglio, o una parte che manca o sporge |
| `colore_deltaE` | < 6 con pelo, < 9 senza | luce sbagliata: imposta `luce.verso` |

I numeri guardano solo il davanti. Controlla sempre `vista_lato.png` e `vista_dietro.png`: è lì che una profondità sbagliata si vede.

## Modelli di partenza

`modello quadrupede` accetta `height` (garrese, m), `color`, `belly`, `pattern` (un `mantello`), `fur_mm`, `snout`, `legs`, `tail`. `modello umano` accetta `height`, `skin`, `hair`, `shirt`, `trousers`, `shoes`, `lips`. Entrambi salvano `spec.json`: è il modo più rapido per partire e poi modificare parti e ossa a mano.
