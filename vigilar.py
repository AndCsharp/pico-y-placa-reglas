#!/usr/bin/env python3
"""Vigilante de páginas oficiales de pico y placa.

Descarga cada día las páginas oficiales de las ciudades y detecta si cambió lo
que dicen sobre el pico y placa. No interpreta el cambio: solo deja anotado qué
ciudades hay que revisar (estado/pendientes.json). La interpretación la hace
después el agente de revisión, únicamente para esas ciudades.

Uso:  python vigilar.py            revisa todas las páginas
      python vigilar.py --prueba   revisa pero no guarda nada
"""
import datetime
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "estado", "paginas.json")
PENDING_FILE = os.path.join(HERE, "estado", "pendientes.json")
EXTRA_FILE = os.path.join(HERE, "vigilancia.json")

# Solo se compara el texto que habla de la medida, para no dar falsas alarmas
# cuando la página cambia por otra cosa (noticias, banners, menús).
KEYWORDS = ("pico y placa", "pico & placa", "placa", "rotaci", "restricci", "decreto",
            "resoluci", "suspen", "prorrog", "prórrog", "día sin carro", "dia sin carro")

MONTHS = ("enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|"
          "octubre|noviembre|diciembre")
WEEKDAYS = "lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo"

# Fechas del tipo "martes 1 de diciembre de 2026" o "01/12/2026": cambian a
# diario en las páginas que muestran "el pico y placa de hoy" y no son una
# novedad de la norma. Los números de placa NO se tocan.
DATE_PATTERNS = [
    re.compile(rf"(?:(?:{WEEKDAYS}),?\s+)?\d{{1,2}}\s+de\s+(?:{MONTHS})(?:\s+(?:de|del)\s+\d{{4}})?"),
    re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:a\.?\s?m\.?|p\.?\s?m\.?)?"),
]

MAX_BYTES = 12_000_000

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def fetch(url):
    """Devuelve (bytes, tipo de contenido). Lanza una excepción si falla."""
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-CO,es;q=0.9",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        # Se lee hasta el final (o hasta el tope): una lectura única puede
        # llegar incompleta y parecer un cambio.
        chunks, total = [], 0
        while total < MAX_BYTES:
            chunk = response.read(min(65536, MAX_BYTES - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks), response.headers.get("Content-Type", "")


def relevant_text(raw):
    """Texto de la página que habla de la medida, sin fechas del día."""
    text = raw.decode("utf-8", errors="ignore")
    text = re.sub(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>", " ", text)
    text = re.sub(r"(?s)<!--.*?-->", " ", text)
    text = re.sub(r"(?i)<(br|/p|/div|/li|/h[1-6]|/tr|/td|/th)\b[^>]*>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text).lower()
    lines = []
    for line in text.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) < 12 or not any(k in line for k in KEYWORDS):
            continue
        for pattern in DATE_PATTERNS:
            line = pattern.sub("", line)
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            lines.append(line)
    # El orden de bloques repetidos (carruseles) no importa.
    return "\n".join(sorted(set(lines)))


def fingerprint(raw, content_type, url):
    """Huella del contenido y cantidad de texto útil encontrado."""
    if "pdf" in content_type.lower() or url.lower().split("?")[0].endswith(".pdf"):
        return hashlib.sha256(raw).hexdigest(), len(raw)
    text = relevant_text(raw)
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), len(text)


def targets(rules, extra):
    """Páginas a vigilar por ciudad: la fuente de cada regla más las adicionales."""
    out = {}
    for city in rules["cities"]:
        urls = []
        url = city.get("source", {}).get("url", "")
        if url.startswith("https://") and "x.com/" not in url:
            urls.append(url)
        for u in extra.get(city["id"], []):
            if u not in urls:
                urls.append(u)
        if urls:
            out[city["id"]] = urls
    return out


def main():
    dry = "--prueba" in sys.argv
    today = datetime.date.today().isoformat()
    rules = load(os.path.join(HERE, "rules.json"), None)
    if rules is None:
        sys.exit("No se encontró rules.json")
    names = {c["id"]: c["name"] for c in rules["cities"]}
    state = load(STATE_FILE, {})
    pending = load(PENDING_FILE, {})
    ok = changed = failed = 0

    # Una misma página puede respaldar varias ciudades (por ejemplo, la del
    # Área Metropolitana): se descarga una vez y avisa a todas.
    by_url = {}
    for city_id, urls in sorted(targets(rules, load(EXTRA_FILE, {})).items()):
        for url in urls:
            by_url.setdefault(url, []).append(city_id)

    for url, city_ids in sorted(by_url.items()):
        previous = state.get(url, {})
        entry = dict(previous, cities=city_ids, checkedAt=today)
        entry.pop("city", None)
        try:
            raw, content_type = fetch(url)
            digest, size = fingerprint(raw, content_type, url)
            entry.update(status="ok", error="", size=size)
            ok += 1
            if size == 0:
                # Página sin texto sobre la medida (o que se arma con JavaScript):
                # no sirve para detectar cambios.
                entry["status"] = "sin_texto"
            elif previous.get("hash") and previous["hash"] != digest:
                # Se confirma con una segunda descarga: si las dos no coinciden
                # entre sí, la página es inestable y no cuenta como cambio.
                time.sleep(3)
                raw2, type2 = fetch(url)
                if fingerprint(raw2, type2, url)[0] != digest:
                    entry["status"] = "inestable"
                    state[url] = entry
                    print(f"INESTABLE  {url}")
                    continue
                changed += 1
                entry["changedAt"] = today
                for city_id in city_ids:
                    item = pending.setdefault(city_id, {"name": names.get(city_id, city_id),
                                                        "since": today, "urls": []})
                    if url not in item["urls"]:
                        item["urls"].append(url)
                print(f"CAMBIO  {', '.join(names.get(c, c) for c in city_ids)}: {url}")
            entry["hash"] = digest
        except urllib.error.HTTPError as e:
            failed += 1
            entry.update(status="bloqueada" if e.code in (401, 403, 429) else "error",
                         error=f"HTTP {e.code}")
        except Exception as e:  # red, certificado, tiempo de espera
            failed += 1
            entry.update(status="error", error=type(e).__name__)
        state[url] = entry

    # Se olvidan las páginas que ya no se vigilan.
    state = {u: e for u, e in state.items() if u in by_url}

    print(f"{ok} páginas leídas, {changed} con cambios, {failed} sin acceso. "
          f"Ciudades pendientes de revisión: {len(pending)}.")
    if not dry:
        save(STATE_FILE, state)
        save(PENDING_FILE, pending)


if __name__ == "__main__":
    main()
