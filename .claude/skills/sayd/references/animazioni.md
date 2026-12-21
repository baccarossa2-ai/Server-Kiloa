# Animazioni, vento, sangue, cadute

## Corpi vivi

```bash
sayd.py anima modello.blend --tipo fermo,passo,trotto,galoppo --varianti 3     # salva dentro il file
sayd.py anima modello.blend -o corsa.blend --tipo galoppo --velocita 9 --video corsa.mp4
sayd.py anima modello.blend --tipo vento --vento 8 --video vento.mp4
sayd.py anima modello.blend --tipo giro --secondi 6 --video giro.mp4           # la camera gira attorno
```

- `fermo`: respiro alla frequenza giusta per la massa, sguardi, battiti di ciglia, orecchie, coda, peso che si sposta. `--energia` 0,3 assonnato, 2 agitato.
- `passo`, `trotto`, `galoppo` per quattro zampe; `passo`, `corsa` per due gambe; `cammina` sceglie da solo.
- Il passo segue la taglia (Alexander) e cambia andatura con il numero di Froude. I piedi sono bloccati a terra: `scivolamento_piedi_mm` deve restare sotto 0,5.
- Ogni ciclo si chiude: si può ripetere senza scatti.

**Mai uguali.** Ogni variante nasce da un seme casuale diverso, stampato alla fine. Per rifare quella piaciuta usa `--seme`. In un gioco non ripetere una clip sola: genera 2 o 3 varianti per tipo e lascia che `Vita` (web) o un nodo casuale del motore le scelga.

I nomi delle ossa richiesti sono in [copy.md](copy.md#ossa).

## Sangue

```bash
sayd.py sangue -o DIR --origine '[0,0,1.2]' --direzione '[0.7,0,0.5]' --velocita 3.5 --pozza-ml 20 --video
sayd.py sangue -o DIR --scena scena.blend --pavimento 0 --eta-s 3600           # sangue di un'ora fa: più scuro
```

Gocce con densità, viscosità e tensione superficiale vere e resistenza dell'aria; macchie allungate secondo l'angolo d'impatto, con punte e gocce satellite; la pozza si allarga nel tempo. Regola la quantità sul contesto: un graffio è meno di 1 ml. Il volume totale di un corpo si trova con `scienza biologia.vitals mass_kg=70`. Tienilo legato alla scena e al pubblico: niente compiacimento, e per i minori proponi una versione senza.

## Oggetti che cadono

```bash
sayd.py cadi lingotto:oro:0.12 cubo:legno:0.09 tazza.glb:ceramica -o DIR --altezza 0.6 --video
```

`forma:materiale:metri`, oppure un file con il suo materiale. La massa viene da densità × volume, quindi l'oro cade con il peso dell'oro. `compenetrazione_mm` deve restare sotto 2.

## Altri movimenti

Per porte, veicoli, macchine o una camera scrivi uno script con `bpy` e usa le curve di `saydlib.science.mathx`: `min_jerk` per un gesto umano, `spring` per molle e rimbalzi, `catmull_rom` per i percorsi, `fbm` per tremolii naturali. Un movimento a velocità costante che parte e si ferma di colpo sembra sempre finto.

## Controllo

Non fidarti del nome della clip: estrai 6 fotogrammi e guardali in fila.

```bash
ffmpeg -i corsa.mp4 -vf "select='not(mod(n,6))',scale=240:-1,tile=6x1" -frames:v 1 fila.png
```
