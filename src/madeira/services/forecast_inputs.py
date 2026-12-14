"""Log vstupů předpovědi: co přesně vracely jednotlivé numerické modely, než model skóre rozhodl.

Hindcast z archivu (`historical_forecast`) pro Arieiro vrací GFS, živý `best_match` je ale ICON doplněný z GFS tam, kde ICON
proměnnou nemá (např. 825 hPa). Backtest tak neověřuje to, co vidí uživatel. Tento log proto ukládá surové vstupy (profil
925/850/825/800/700 hPa a přízemní veličiny) z `best_match` a ze čtyř modelů zvlášť, aby se šlo později přehrát přesně to, co
model viděl, a stínově spočítat skóre z více modelů. Nic z toho zatím nevstupuje do skóre.

Soubor na den události: `ground_truth/forecast_inputs/YYYY-MM-DD.jsonl`, jeden řádek na (událost, lokalita, model, fáze).
Fáze se navzájem nepřepisují:
  * `eve`  – večer předem (lead 1): poslední běh před 23:00 UTC dne předtím; podle něj se člověk rozhoduje, zda vstávat,
  * `morn` – finální potvrzení (lead 0): poslední běh 1–4 h před událostí (cílově 2–3 h).
Běh mimo tato okna nic nezapíše."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from madeira.domain.config import load_locations
from madeira.fetchers.open_meteo import URL, OpenMeteoFetcher

INPUTS_DIR = Path(__file__).resolve().parents[3] / "ground_truth" / "forecast_inputs"
COST_LOG = INPUTS_DIR / "api_cost.jsonl"
KEEP_COST_ROWS = 400
LOCATIONS = (
    "arieiro", "east_horizon", "west_horizon", "funchal", "sao_vicente", "bica_da_cana", "ponta_do_pargo",
)
MODELS = ("best_match", "ecmwf_ifs025", "icon_seamless", "gfs_seamless", "meteofrance_seamless")
LEVELS = (925, 850, 825, 800, 700)
LEVEL_FIELDS = {  # zkratka v logu → proměnná Open-Meteo
    "z": "geopotential_height", "rh": "relative_humidity", "t": "temperature",
    "ws": "wind_speed", "wd": "wind_direction",
}
SURFACE_FIELDS = {
    "t2": "temperature_2m", "td2": "dew_point_2m", "rh2": "relative_humidity_2m",
    "cc_low": "cloud_cover_low", "cc_mid": "cloud_cover_mid", "cc_high": "cloud_cover_high",
    "vis": "visibility", "ws10": "wind_speed_10m", "wd10": "wind_direction_10m", "gust": "wind_gusts_10m",
    "precip": "precipitation", "precip_prob": "precipitation_probability",
}
EVENTS = ("sunrise", "sunset")
HALF_WINDOW_H = 2  # hodiny kolem události (±2 h)
EVE_BEFORE_UTC_HOUR = 23
MORN_WINDOW_H = (1.0, 4.0)  # běh se bere jako „ranní/finální", je-li do události 1–4 h


def hourly_vars() -> list[str]:
    return list(SURFACE_FIELDS.values()) + [f"{v}_{lv}hPa" for lv in LEVELS for v in LEVEL_FIELDS.values()]


def params(locs: list) -> dict:
    return {
        "latitude": ",".join(str(loc.lat) for loc in locs),
        "longitude": ",".join(str(loc.lon) for loc in locs),
        "elevation": ",".join(str(loc.elevation_m) for loc in locs),
        "hourly": ",".join(hourly_vars()),
        "daily": "sunrise,sunset",
        "timezone": "UTC",
        "forecast_days": 2,
        "wind_speed_unit": "kmh",
        "models": ",".join(MODELS),
    }


def select_locations() -> list:
    by_key = {loc.key: loc for loc in load_locations()}
    return [by_key[k] for k in LOCATIONS]


def phase_for(event: datetime, now: datetime) -> str | None:
    """`eve` / `morn` / None podle toho, kdy běh probíhá vůči události (vše UTC)."""
    lead = (event.date() - now.date()).days
    if lead == 1 and now.hour < EVE_BEFORE_UTC_HOUR:
        return "eve"
    hours_before = (event - now).total_seconds() / 3600
    if lead == 0 and MORN_WINDOW_H[0] <= hours_before <= MORN_WINDOW_H[1]:
        return "morn"
    return None


def _num(value, ndigits: int):
    return None if value is None else round(value, ndigits) if ndigits else round(value)


def _column(hourly: dict, name: str, model: str, idx: list[int], ndigits: int):
    series = hourly.get(f"{name}_{model}")
    if series is None:
        return None
    col = [_num(series[i], ndigits) for i in idx]
    return None if all(v is None for v in col) else col


def rows_from_payload(payload: list[dict], locs: list, now: datetime) -> list[dict]:
    """Řádky logu pro všechny události, jejichž okno právě platí (viz `phase_for`)."""
    run = now.strftime("%Y-%m-%dT%H:%MZ")
    out = []
    for loc, res in zip(locs, payload, strict=True):
        hourly, daily = res["hourly"], res["daily"]
        times = [datetime.fromisoformat(t).replace(tzinfo=UTC) for t in hourly["time"]]
        for model in MODELS:
            for event_name in EVENTS:
                for ev_s in daily.get(f"{event_name}_{model}") or daily.get(f"{event_name}_best_match") or []:
                    event = datetime.fromisoformat(ev_s).replace(tzinfo=UTC)
                    phase = phase_for(event, now)
                    if phase is None:
                        continue
                    centre = (event + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
                    wanted = [centre + timedelta(hours=h) for h in range(-HALF_WINDOW_H, HALF_WINDOW_H + 1)]
                    idx = [times.index(t) for t in wanted if t in times]
                    if not idx:
                        continue
                    sfc, lv = {}, {}
                    for short, name in SURFACE_FIELDS.items():
                        col = _column(hourly, name, model, idx, 1)
                        if col is not None:
                            sfc[short] = col
                    for level in LEVELS:
                        fields = {}
                        for short, name in LEVEL_FIELDS.items():
                            col = _column(hourly, f"{name}_{level}hPa", model, idx, 0 if short in ("z", "wd") else 1)
                            if col is not None:
                                fields[short] = col
                        if fields:
                            lv[str(level)] = fields
                    out.append({
                        "date": event.date().isoformat(), "event": event_name, "phase": phase,
                        "lead": (event.date() - now.date()).days, "run": run, "loc": loc.key, "model": model,
                        "sun": event.strftime("%H:%M"), "t": [times[i].strftime("%H") for i in idx],
                        "sfc": sfc, "lv": lv,
                    })
    return out


def _key(row: dict) -> tuple[str, str, str, str]:
    return row["event"], row["loc"], row["model"], row["phase"]


def write(rows: Iterable[dict], directory: Path | None = None) -> int:
    """Zapíše/přepíše řádky do souborů podle dne události; fáze `eve` a `morn` se nepřepisují navzájem."""
    directory = directory or INPUTS_DIR
    by_day: dict[str, list[dict]] = {}
    for row in rows:
        by_day.setdefault(row["date"], []).append(row)
    n = 0
    for day, new in by_day.items():
        path = directory / f"{day}.jsonl"
        current = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    current[_key(rec)] = rec
        for rec in new:
            current[_key(rec)] = rec
            n += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for _, r in sorted(current.items())]
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    return n


def load(day: date, directory: Path | None = None) -> dict[tuple[str, str, str, str], dict]:
    path = (directory or INPUTS_DIR) / f"{day.isoformat()}.jsonl"
    if not path.exists():
        return {}
    return {_key(r): r for r in (json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip())}


def fetch(locs: list, client: httpx.Client | None = None) -> tuple[list[dict], dict]:
    """Jedna dávka Open-Meteo pro všechny lokality a modely; vrací (payload, hlavičky limitu)."""
    seen: dict[str, str] = {}

    def hook(resp: httpx.Response) -> None:
        for name in ("X-RateLimit-Cost", "X-RateLimit-Remaining", "X-RateLimit-Limit"):
            if name in resp.headers:
                seen[name] = resp.headers[name]

    own = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60, connect=20), event_hooks={"response": [hook]})
    try:
        payload = OpenMeteoFetcher(client=client)._get(params(locs), URL)
    finally:
        if own:
            client.close()
    if not isinstance(payload, list) or len(payload) != len(locs):
        raise ValueError(f"Čekal jsem {len(locs)} lokalit, přišlo {len(payload) if isinstance(payload, list) else 1}")
    return payload, seen


def log_cost(now: datetime, headers: dict, n_rows: int, path: Path | None = None) -> None:
    """Spotřeba limitu Open-Meteo na běh (kvůli Q12); drží posledních `KEEP_COST_ROWS` řádků."""
    path = path or COST_LOG
    rec = {
        "run": now.strftime("%Y-%m-%dT%H:%MZ"), "rows": n_rows,
        "cost": float(headers["X-RateLimit-Cost"]) if "X-RateLimit-Cost" in headers else None,
        "minute_limit": float(headers["X-RateLimit-Limit"]) if "X-RateLimit-Limit" in headers else None,
    }
    old = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([*old, json.dumps(rec, separators=(",", ":"))][-KEEP_COST_ROWS:]) + "\n", encoding="utf-8")


def record(now: datetime | None = None, client: httpx.Client | None = None) -> tuple[int, dict]:
    """Stáhne, vybere řádky platných oken a zapíše je; vrací (počet řádků, hlavičky limitu)."""
    now = now or datetime.now(UTC)
    locs = select_locations()
    payload, headers = fetch(locs, client)
    n = write(rows_from_payload(payload, locs, now))
    log_cost(now, headers, n)
    return n, headers
