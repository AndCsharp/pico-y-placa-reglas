# Reglas de pico y placa de Colombia

`rules.json` contiene las reglas de pico y placa para vehículos particulares
(carros y motos) de las principales ciudades de Colombia. Cada ciudad indica la
entidad y la norma que la respaldan, el enlace a la página oficial y la fecha en
que se verificó.

- `vigilar.py` revisa cada día las páginas oficiales y avisa cuáles cambiaron.
  Cuando una cambia, se revisa la norma y se actualiza la regla. Cada semana se
  hace además una revisión completa.
- Solo se cargan como regla calculable los datos que pudieron leerse en una
  fuente oficial. Lo que no se pudo confirmar queda marcado como tal.
- `BITACORA.md` registra qué se revisó y qué cambió en cada revisión.
- `validate.py` comprueba el archivo antes de cada publicación.

La información es de consulta. Ante cualquier diferencia prevalece la norma
publicada por la autoridad de tránsito de cada ciudad.
