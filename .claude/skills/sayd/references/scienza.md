# Matematica, fisica, chimica, biologia

```bash
sayd.py scienza                                        # elenco completo con firme
sayd.py scienza fisica.beaufort 9.5
sayd.py scienza biologia.vitals mass_kg=4.2
sayd.py scienza chimica.molar_mass C6H12O6
sayd.py scienza chimica.balance --testo "C3H8 + O2 = CO2 + H2O"
```

Negli script: `from saydlib.science import mathx, physics, chemistry, biology`.

| Domanda | Funzione |
|---|---|
| Quanto si piega un pelo con questo vento? | `fisica.hair_bend` |
| A che velocità cade? Dove arriva? | `fisica.terminal_velocity`, `fisica.projectile` |
| Che macchia lascia una goccia? | `fisica.blood_stain` |
| Che colore ha un metallo a 1200 K? | `fisica.blackbody_rgb` |
| Quanto riflette vetro o acqua di taglio? | `fisica.fresnel` |
| Quanto galleggia? | `fisica.buoyancy_fraction` |
| Quanti atomi ci sono in 1 cm³ d'oro? (volume in m³) | `chimica.count_atoms oro 1e-6` |
| Battito, respiro, litri di sangue per la massa? | `biologia.vitals` |
| A che velocità passa dal passo al trotto? | `biologia.walk_speed_limit`, `biologia.gait_for` |
| Come si forma un manto a macchie? | `biologia.turing`, `biologia.coat` |
| Movimento naturale di un arto | `matematica.min_jerk`, `matematica.two_bone_ik` |

## Quanto fidarsi

- Costanti e masse atomiche sono valori pubblicati; i test (`sayd.py test scienza`) confrontano le funzioni con numeri noti.
- Le leggi di scala biologiche (Kleiber, Alexander) sono **medie tra specie**: un singolo animale può scostarsi anche del 30–50%.
- Resistenza dell'aria: sfere e cilindri lisci, sotto numero di Reynolds 2×10⁵.
- Il sangue usa valori umani a 37 °C con ematocrito normale.
- Questi strumenti servono a fare grafica credibile. Non usarli per medicina, sicurezza o perizie.
