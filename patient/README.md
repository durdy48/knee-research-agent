# Patient Profile

Your personal context. KRA uses it **only to highlight relevance** — what changed that
matters for *your* case. It never changes a scientific conclusion (Golden Rule 3) and never
prescribes (Golden Rule 5).

Edit `profile.json`. It has two kinds of data (per the design):

- **Estables** (`patient`) — age, sex, injury history, surgeries, diagnoses.
- **Variables** (`variables`) — pain, weight, strength, activity frequency, current
  treatments, last MRI, and an `updated` date. These change over time, so KRA evolves with
  you.

### Seguimiento mensual (`tracking.jsonl`)

Registra tus medidas una vez al mes. Se guardan en `patient/tracking.jsonl` (local, ignorado por git) y aparecen en la sección "Seguimiento personal" del informe de insight, con la diferencia respecto al mes anterior:

```bash
./kra track --month YYYY-MM --weight 70 --thigh-right 45.0 --thigh-left 45.5 \
            --swelling leve --strength "texto libre" --notes "texto libre"
```

Mide el contorno de muslo con cinta, 10 cm por encima del borde superior de la rótula, siempre en el mismo punto y a la misma hora. Solo se actualizan los campos que indiques.

Your goals go under `goals`. Nothing here is filled by KRA — it is yours to complete, and it
stays local. The Personal Insight Engine reads it to produce the monthly
"¿Ha cambiado algo para mí?" view (`reports/YYYY-MM-insights.md`).
