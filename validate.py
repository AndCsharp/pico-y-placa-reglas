#!/usr/bin/env python3
"""Valida rules.json antes de publicarlo.

Uso:  python validate.py [archivo_anterior.json]

Si se pasa el archivo anterior (el que está publicado), además comprueba que
la versión subió y que no desaparecieron ciudades de golpe. Sale con código 1
y la lista de problemas si algo no cumple.
"""
import datetime
import json
import re
import sys

TYPES = {"carro", "moto"}
FUELS = {"electrico", "hibrido", "gas"}
CONFIDENCE = {"alta", "media", "baja"}
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

errors = []


def err(where, msg):
    errors.append(f"{where}: {msg}")


def date(where, value, nullable=False):
    if value is None and nullable:
        return None
    try:
        return datetime.date.fromisoformat(value)
    except Exception:
        err(where, f"fecha inválida: {value!r}")
        return None


def digits(where, value):
    if not isinstance(value, list) or not value:
        err(where, "lista de dígitos vacía")
        return
    for d in value:
        if not isinstance(d, int) or not 0 <= d <= 9:
            err(where, f"dígito inválido: {d!r}")


def check_rule(where, r):
    if not r.get("types") or not set(r["types"]) <= TYPES:
        err(where, f"types inválido: {r.get('types')!r}")
    start = date(where + ".from", r.get("from"))
    end = date(where + ".to", r.get("to"), nullable=True)
    if start and end and end < start:
        err(where, "'to' es anterior a 'from'")
    weekdays = r.get("weekdays")
    if not weekdays or any(not isinstance(w, int) or not 1 <= w <= 7 for w in weekdays):
        err(where, f"weekdays inválido: {weekdays!r}")
        weekdays = []
    windows = r.get("windows")
    if not windows:
        err(where, "sin franjas horarias")
    for w in windows or []:
        if len(w) != 2 or not all(isinstance(x, str) and HHMM.match(x) for x in w):
            err(where, f"franja inválida: {w!r}")
        elif w[0] >= w[1]:
            err(where, f"la franja termina antes de empezar: {w!r}")
    scheme = r.get("scheme") or {}
    kind = scheme.get("kind")
    if kind == "weekday":
        days = scheme.get("days") or {}
        for wd in weekdays:
            if str(wd) not in days:
                err(where, f"falta el día {wd} en scheme.days")
        for k, v in days.items():
            digits(f"{where}.scheme.days[{k}]", v)
    elif kind == "dateParity":
        digits(where + ".scheme.even", scheme.get("even"))
        digits(where + ".scheme.odd", scheme.get("odd"))
    elif kind == "dates":
        days = scheme.get("days") or {}
        if not days:
            err(where, "scheme.days vacío")
        for k, v in days.items():
            date(f"{where}.scheme.days[{k}]", k)
            digits(f"{where}.scheme.days[{k}]", v)
    else:
        err(where, f"scheme.kind inválido: {kind!r}")
    if r.get("digit") not in ("last", "first"):
        err(where, f"digit inválido: {r.get('digit')!r}")
    if r.get("skipHolidays") not in (True, False, None):
        err(where, "skipHolidays debe ser true, false o null")
    if not set(r.get("exemptFuels") or []) <= FUELS:
        err(where, f"exemptFuels inválido: {r.get('exemptFuels')!r}")
    for i, s in enumerate(r.get("suspended") or []):
        if len(s) != 2:
            err(where, f"suspended[{i}] debe tener inicio y fin")
            continue
        a, b = date(f"{where}.suspended[{i}]", s[0]), date(f"{where}.suspended[{i}]", s[1])
        if a and b and b < a:
            err(where, f"suspended[{i}] termina antes de empezar")


def check(data):
    today = datetime.date.today() + datetime.timedelta(days=1)  # margen por zona horaria
    if not isinstance(data.get("version"), int) or data["version"] < 1:
        err("version", "debe ser un entero positivo")
    date("updatedAt", data.get("updatedAt"))
    cities = data.get("cities")
    if not isinstance(cities, list) or not cities:
        err("cities", "lista vacía")
        return
    seen = set()
    for c in cities:
        cid = c.get("id", "?")
        where = f"ciudad {cid}"
        if not re.match(r"^[a-z0-9_]+$", str(cid)):
            err(where, "id inválido (solo minúsculas, números y guion bajo)")
        if cid in seen:
            err(where, "id repetido")
        seen.add(cid)
        if not c.get("name"):
            err(where, "sin nombre")
        if c.get("confidence") not in CONFIDENCE:
            err(where, f"confidence inválido: {c.get('confidence')!r}")
        source = c.get("source") or {}
        if not source.get("entity"):
            err(where, "sin entidad en la fuente")
        verified = date(where + ".source.verifiedAt", source.get("verifiedAt"))
        if verified and verified > today:
            err(where, "verifiedAt está en el futuro")
        if not set(c.get("noMeasureTypes") or []) <= TYPES:
            err(where, f"noMeasureTypes inválido: {c.get('noMeasureTypes')!r}")
        rules = c.get("rules") or []
        if rules:
            # Una regla calculable exige fuente oficial enlazada y verificación real.
            if not str(source.get("url", "")).startswith("https://"):
                err(where, "tiene reglas pero la fuente no tiene url https")
            if c.get("confidence") == "baja":
                err(where, "tiene reglas con confidence 'baja': deja rules vacío")
        for i, r in enumerate(rules):
            check_rule(f"{where}.rules[{i}]", r)
        for t in c.get("noMeasureTypes") or []:
            if any(t in (r.get("types") or []) for r in rules):
                err(where, f"'{t}' figura sin medida y también con regla")
        if not isinstance(c.get("notes", []), list):
            err(where, "notes debe ser una lista")


def main():
    with open("rules.json", encoding="utf-8") as f:
        data = json.load(f)
    check(data)
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            old = json.load(f)
        if data != old and data.get("version", 0) <= old.get("version", 0):
            err("version", f"cambió el contenido pero la versión no subió ({old.get('version')})")
        old_ids = {c["id"] for c in old.get("cities", [])}
        new_ids = {c.get("id") for c in data.get("cities", [])}
        missing = sorted(old_ids - new_ids)
        if len(missing) > 3:
            err("cities", f"desaparecieron {len(missing)} ciudades: {', '.join(missing[:8])}")
        old_rules = sum(1 for c in old.get("cities", []) if c.get("rules"))
        new_rules = sum(1 for c in data.get("cities", []) if c.get("rules"))
        if old_rules and new_rules < old_rules * 0.5:
            err("cities", f"las ciudades calculables bajaron de {old_rules} a {new_rules}")
    if errors:
        print("rules.json NO es válido:")
        for e in errors:
            print(" -", e)
        sys.exit(1)
    cities = data["cities"]
    print(f"rules.json válido: versión {data['version']}, {len(cities)} ciudades, "
          f"{sum(1 for c in cities if c.get('rules'))} con regla calculable.")


if __name__ == "__main__":
    main()
