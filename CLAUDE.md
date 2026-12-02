# Reglas de pico y placa de Colombia

Este repositorio publica `rules.json`: las reglas de pico y placa para vehículos
PARTICULARES (carros y motos) por ciudad. Una app móvil lo descarga desde la rama
`main` y con él le dice a cada conductor si puede circular. **Un dato equivocado
le cuesta una multa a una persona.** Por eso la regla de oro es:

> Un dato faltante es aceptable. Un dato inventado o tomado de la prensa no lo es.

## Fuentes válidas

- Válidas: alcaldía, secretaría de movilidad o tránsito, área metropolitana, el
  texto del decreto o resolución, y las cuentas oficiales de esas entidades.
- NO válidas como respaldo: prensa, blogs, agregadores (pyphoy, picoyplacaya,
  grupor5 y similares). Sirven solo como pista para llegar a la fuente oficial.
  Ya se han encontrado tablas de prensa que contradicen a la alcaldía.
- No uses datos de memoria. Todo se confirma en la web el día de la revisión.

## Qué revisar en cada ejecución diaria

1. **Ciudades con reglas** (`rules` no vacío): abre la página oficial de
   `source.url` y busca en el sitio de la entidad novedades de pico y placa de
   los últimos días. Interesa: nueva rotación, cambio de horario, suspensiones
   (fin de año, Semana Santa, emergencias), prórrogas y decretos nuevos.
2. **Reglas que vencen en los próximos 15 días** (`to` cercano) y ciudades con
   notas de "pendiente" o "por confirmar": búscalas con prioridad; suele haber
   un decreto nuevo que aún no se ha cargado.
3. **Rotación de ciudades sin regla** (`rules` vacío): revisa cada día unas 8,
   empezando por las de `verifiedAt` más antiguo, para intentar confirmar si hay
   medida y cuál es. Así todas se revisan cada semana aproximadamente.

No hace falta re-investigar desde cero una ciudad cuya página oficial no cambió.

## Cómo editar `rules.json`

Esquema de cada ciudad:

```json
{
  "id": "bucaramanga",            // minúsculas, sin tildes, guion bajo
  "name": "Bucaramanga",
  "confidence": "alta",           // alta = leíste la norma; media = comunicado oficial; baja = sin confirmar
  "source": {"entity": "...", "norm": "Resolución 854 de 2025", "url": "https://...", "verifiedAt": "2026-12-01"},
  "noMeasureTypes": ["moto"],     // tipos SIN medida en la ciudad ("carro", "moto")
  "rules": [{
    "types": ["carro"],
    "from": "2026-10-05", "to": "2026-12-31",   // "to": null solo si la norma es indefinida
    "weekdays": [1,2,3,4,5],                     // 1 = lunes ... 7 = domingo
    "windows": [["06:00","20:00"]],              // una o varias franjas
    "scheme": {"kind": "weekday", "days": {"1":[5,6],"2":[7,8],"3":[9,0],"4":[1,2],"5":[3,4]}},
    "digit": "last",                             // "last" o "first" (primer número de la placa)
    "skipHolidays": true,                        // true = no rige en festivos; false = sí rige; null = la fuente no lo dice
    "exemptFuels": ["electrico","hibrido","gas"],
    "exemptNote": "",
    "suspended": [["2026-12-24","2026-12-24"]]   // suspensiones oficiales, inicio y fin incluidos
  }],
  "notes": ["Texto corto para el usuario sobre lo que la app no calcula."]
}
```

Esquemas disponibles en `scheme`:

- `{"kind":"weekday","days":{"1":[..],...}}`: dígitos fijos por día de la semana.
- `{"kind":"dateParity","even":[..],"odd":[..]}`: según la fecha sea par o impar (Bogotá).
- `{"kind":"dates","days":{"2026-12-05":[5,6],...}}`: calendario fecha por fecha
  (sábados rotativos, ciclos). Úsalo cuando la autoridad publique el calendario.

Reglas de edición:

- Si confirmas que una regla sigue igual, actualiza solo `source.verifiedAt` a hoy.
  **Nunca** cambies `verifiedAt` de una ciudad que no revisaste de verdad.
- Si hay una rotación nueva, agrega la regla nueva con su `from` y cierra la
  anterior poniéndole `to` el día previo. No borres la anterior hasta que venza.
- Si se anuncia una suspensión, agrégala en `suspended` de cada regla afectada.
- Si la información oficial es ambigua, contradictoria o no puedes leer la norma:
  no adivines. Acorta `to` hasta la última fecha segura (o deja `rules: []`),
  baja `confidence` y explica en `notes` qué falta, en lenguaje para el usuario.
  La app mostrará "norma por confirmar" en vez de un dato dudoso.
- Lo que el esquema no puede expresar (zonas, lugar de matrícula, vías exentas)
  va en `notes`. Si eso hace que la regla no sirva para todos, deja `rules: []`.
- Una ciudad con `confidence: "baja"` no puede tener reglas.
- Los textos de `notes` y `exemptNote` van en español claro, sin tecnicismos.
- Cada vez que cambie algo: sube `version` en 1 y pon `updatedAt` con la fecha de hoy.
- No reordenes ni reformatees el archivo: cambia solo lo necesario (indentación de 1 espacio).

## Antes de publicar

1. Ejecuta `git show origin/main:rules.json > /tmp/anterior.json && python validate.py /tmp/anterior.json`.
   Debe terminar en "rules.json válido". Corrige lo que marque.
2. Agrega al inicio de `BITACORA.md` una entrada con la fecha y, por cada ciudad
   tocada: qué cambió, la URL oficial donde lo leíste y lo que quedó pendiente.
   Si no hubo cambios en ninguna ciudad, igual deja una línea con las ciudades revisadas.
3. Haz commit solo de `rules.json` y `BITACORA.md` con un mensaje como
   `Revisión 2026-12-02: Medellín suspende del 21-dic al 15-ene`.
4. Publica: intenta `git push origin HEAD:main`. Si no se permite, empuja a una
   rama `claude/revision-AAAA-MM-DD`; el flujo de GitHub Actions la valida y la
   pasa a `main` sola. No abras pull request salvo que el flujo falle.

No modifiques `validate.py`, este archivo ni la carpeta `.github`. Si crees que
el esquema necesita ampliarse, anótalo en `BITACORA.md` bajo "Para revisión manual".
