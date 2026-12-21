# Oggetti rigidi: la libreria `objects`

Per tutto ciò che ha bordi, spessori e materiali diversi: mobili, stoviglie, attrezzi, veicoli, edifici, prodotti. Scrivi un breve script Python e lancialo con `sayd.py script FILE.py [argomenti]`: gira dentro Blender e trova già `saydlib`. Esempio completo: [../assets/esempi/lampada.py](../assets/esempi/lampada.py).

```python
import sys
from saydlib import objects as O, scene as S

S.reset()
ceramica, sughero = O.pbr("ceramica", color="#2f4a5c"), O.pbr("legno", color="#b98a5a")
corpo = O.lathe("Tazza", [[0, 0], [.030, 0], [.036, .004], [.040, .050], [.041, .095],     # fuori, dal basso
                          [.0385, .095], [.0372, .050], [.033, .008], [0, .006]], ceramica)   # dentro, dall'alto
manico = O.tube("Manico", [[.038, 0, .078], [.062, 0, .078], [.068, 0, .050], [.056, 0, .026], [.036, 0, .024]], [.0055, .005, .0048, .005, .006], ceramica)
O.join("Tazza", [corpo, manico])
O.lathe("Sottobicchiere", [[0, -.005], [.05, -.005], [.05, 0], [0, 0]], sughero, smooth=False)
O.deliver(sys.argv[1], ("tre_quarti", "lato"), 720, 64)
```

## Unità e assi

Metri, Z in alto, fronte verso -Y. Appoggia l'oggetto a Z = 0.

## Forme

| Funzione | Per |
|---|---|
| `box(nome, [x,y,z], mat, bevel)` | piani, mobili, muri. Lo smusso c'è sempre: uno spigolo vivo tradisce subito il computer |
| `lathe(nome, [[raggio, z], ...], mat, smooth=True)` | tutto ciò che gira: bicchieri, ruote, manopole, colonne. `smooth=False` per profili a spigolo |
| `tube(nome, [[x,y,z], ...], raggio, mat)` | manici, cavi, telai, rami. Il raggio può cambiare per punto |
| `extrude(nome, [[x,z], ...], spessore, mat, bevel)` | sagome piatte: lastre, lettere, fianchi di un'auto |
| `blob(nome, parts, mat)` | forme morbide fuse, con le `parts` di copy.md (qui in metri, Z in alto) |
| `cut(oggetto, utensile)` | fori e incavi |
| `join(nome, [pezzi])` | un oggetto solo, una texture sola. I vetri restano separati |
| `deliver(cartella, viste, lato, campioni)` | luci, pavimento, `modello.blend` e render |

Tutte accettano `at=(x,y,z)` e `rot=(gradi)`. Per ciò che manca usa `bpy` direttamente: è la vera Blender.

## Materiali

`O.pbr(nome, color=None, rough=None, wear=.35, seed=0, scale=1.0)`

- **Metalli**: ferro, acciaio, oro, argento, rame, alluminio, titanio, piombo, ottone, ghisa
- **Trasparenti**: vetro, quarzo, diamante, ghiaccio, acqua
- **Pietre e muri**: marmo, granito, cemento, mattone, intonaco, terracotta, asfalto, terra
- **Vivi**: legno, corteccia, foglia, osso, pelle, carne, sangue
- **Fatti dall'uomo**: ceramica, vernice, plastica, gomma, tessuto, cuoio, carta

I colori dei metalli sono riflettanze misurate: cambiali solo per vernici o ossidi. `wear` da 0 (nuovo) a 1 (vissuto) aggiunge graffi, sporco negli angoli e ruvidità irregolare. `light_material(colore, forza)` è per lampadine e schermi.

## Cosa rende credibile un oggetto

- Spessori veri: una tazza ha 3 mm di parete, una lamiera 1 mm.
- Le giunzioni: dove due pezzi si toccano c'è una fessura, una saldatura, una vite.
- Un'asimmetria: un cavo che si piega, un cuscino schiacciato, un libro storto.
- Un oggetto appoggiato tocca il piano: controlla che non galleggi e non affondi.
