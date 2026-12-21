# Add: materia, dall'atomo al visibile

`add` non fa una pelle di triangoli: riempie la forma di particelle sferiche di materia. Parte dall'atomo e sale di scala.

| File | Cosa mostra |
|---|---|
| `1_atomo.png` | un atomo: nucleo e densità degli elettroni |
| `2_struttura.png` | come gli atomi si dispongono davvero (cristallo o liquido, distanze vere) |
| `3_nanoparticella.png` | alcuni nanometri di materia, atomo per atomo |
| `4_oggetto.png` | l'oggetto visibile |
| `assemblaggio_*.png` | con `--assembla`: la materia che si raccoglie nella forma |
| `materia.blend` | tutto in Blender |
| `materia_splat.ply` | le particelle, per il web e per i motori che leggono i Gaussian splat |
| `materia.json` | i numeri: massa, atomi veri, atomi per particella, errore di forma |

```bash
sayd.py add --elenco                                                   # 26 materiali con densità e composizione
sayd.py add -o DIR --materiale oro --forma vaso --dimensione 0.27
sayd.py add -o DIR --materiale marmo --sorgente statua.glb --colore-materiale --particelle 1500000
sayd.py esporta DIR/materia_splat.ply -o DIR --unico                   # pagina web con il pulsante "Ricostruisci dagli atomi"
```

Forme pronte: `sfera`, `cubo`, `goccia`, `lingotto`, `vaso`. Con `--sorgente` usa qualsiasi `.blend .glb .obj .ply .stl`, quindi anche ciò che hai fatto con Copy o con `script`. Senza `--colore-materiale` le particelle tengono i colori della sorgente.

## Cosa è esatto e cosa no

- **Esatto**: masse atomiche, celle cristalline, densità, numero di atomi per la massa ottenuta.
- **Rappresentazione**: una particella vale molti atomi. Un grammo di ferro ne ha 1,08×10²², nessun computer può tenerli. Scrivi all'utente quanti ne vale ciascuna.
- **Errore di forma**: `errore_relativo` è lo scarto massimo rispetto alla sorgente. Sotto 0,003 l'occhio non lo vede; se è più alto, alza `--particelle`. Il numero cresce con il quadrato della finezza: per dimezzare l'errore servono 4 volte le particelle.
- **Memoria e tempo**, misurati con un vaso su 4 core e un render piccolo: 1,5 milioni di particelle 1,3 GB e 21 s, 4 milioni 2,4 GB e 52 s. Con immagini grandi il render si aggiunge.
