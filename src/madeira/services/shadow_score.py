"""Stínové multi-model skóre z `ground_truth/forecast_inputs/` (Q19, krok b + c). Nic z toho se nezobrazuje ani nevstupuje do
nasazeného skóre (`served`).

Každý model se skóruje **samostatně a jen z vlastních hladin** (žádné doplňování z GFS): ze zalogovaných řádků se složí
`ForecastBundle` a projde stejnými extraktory a skórovacími funkcemi jako produkce. Výšky se berou z geopotenciální výšky
daného modelu; RH ve výšce vrcholu se interpoluje po výšce přes hladiny, které model má (850/825/800 hPa, jinak 850/700).
Referenční `best_match` se přepočítá bez hladiny 825 hPa, tj. přesně jako produkční dotaz.

Agregace (zamčeno v Q19): `min` ze skóre jednotlivých modelů (ECMWF, ICON, GFS, Météo-France), `mean` jako reference."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

from madeira.domain.config import Settings, load_locations, load_settings
from madeira.domain.models import (
    DailyInfo,
    ForecastBundle,
    HourlyPoint,
    LocationForecast,
    PressureLevel,
)
from madeira.services import forecast_inputs as fi
from madeira.services.forecast import predict_spot

INDIVIDUAL = ("ecmwf_ifs025", "icon_seamless", "gfs_seamless", "meteofrance_seamless")
REFERENCE = "best_match"
SPOT_FOR_EVENT = {"sunrise": "arieiro", "sunset": "arieiro_sunset"}
FALSE_GO_FACTOR = 2.5  # Q19: falešné GO se v vážené ztrátě násobí
ORDER = {"NO_GO": 0, "MAYBE": 1, "GO": 2}
_SFC_TO_POINT = {
    "t2": "temperature_c", "td2": "dew_point_c", "rh2": "relative_humidity_pct",
    "cc_low": "cloud_cover_low_pct", "cc_mid": "cloud_cover_mid_pct", "cc_high": "cloud_cover_high_pct",
    "vis": "visibility_m", "ws10": "wind_speed_kmh", "wd10": "wind_direction_deg", "gust": "wind_gusts_kmh",
    "precip": "precipitation_mm", "precip_prob": "precipitation_probability_pct",
}
_LV_TO_LEVEL = {"t": "temperature_c", "rh": "relative_humidity_pct", "z": "geopotential_height_m"}


def bundle_from_rows(rows: list[dict], drop_levels: tuple[int, ...] = ()) -> ForecastBundle | None:
    """Složí bundle jednoho modelu a jedné události ze zalogovaných řádků (po jednom na lokalitu)."""
    if not rows:
        return None
    locations = {loc.key: loc for loc in load_locations()}
    forecasts = {}
    for row in rows:
        day = date.fromisoformat(row["date"])
        hh, mm = (int(x) for x in row["sun"].split(":"))
        event = datetime(day.year, day.month, day.day, hh, mm, tzinfo=UTC)
        points = []
        for i, hour in enumerate(row["t"]):
            fields = {name: row["sfc"][short][i] for short, name in _SFC_TO_POINT.items() if short in row["sfc"]}
            levels = {}
            for level, cols in row["lv"].items():
                if int(level) in drop_levels:
                    continue
                levels[int(level)] = PressureLevel(
                    **{name: cols[short][i] for short, name in _LV_TO_LEVEL.items() if short in cols}
                )
            points.append(
                HourlyPoint(time_utc=datetime(day.year, day.month, day.day, int(hour), tzinfo=UTC), levels=levels, **fields)
            )
        # druhou událost dne log v tomto řádku nenese; extraktor čte jen tu, kterou skóruje
        forecasts[row["loc"]] = LocationForecast(
            location=locations[row["loc"]], hourly=points,
            daily=[DailyInfo(date=day, sunrise_utc=event, sunset_utc=event)],
        )
    run = datetime.fromisoformat(rows[0]["run"])
    return ForecastBundle(model=rows[0]["model"], fetched_at_utc=run, forecasts=forecasts)


def score_models(
    day: date, event: str, phase: str, directory: Path | None = None, settings: Settings | None = None
) -> dict:
    """Skóre každého modelu pro událost; `None` u modelu, který nemá dost dat. Přidává `min`, `mean` a verdikty."""
    settings = settings or load_settings()
    log = fi.load(day, directory)
    spot = SPOT_FOR_EVENT[event]
    out: dict = {"date": day.isoformat(), "event": event, "phase": phase, "scores": {}}
    run = None
    for model in (REFERENCE, *INDIVIDUAL):
        rows = [r for (ev, _loc, m, ph), r in log.items() if ev == event and m == model and ph == phase]
        bundle = bundle_from_rows(rows, drop_levels=(825,) if model == REFERENCE else ())
        score = None
        if bundle is not None and {"arieiro"} <= set(bundle.forecasts):
            run = run or bundle.fetched_at_utc
            try:
                score = predict_spot(day, spot, settings, None, bundle, bundle.fetched_at_utc).score_pct
            except (KeyError, ValueError):
                score = None
        out["scores"][model] = score
    own = [out["scores"][m] for m in INDIVIDUAL if out["scores"][m] is not None]
    out["min"] = min(own) if own else None
    out["mean"] = round(sum(own) / len(own), 1) if own else None
    out["verdict_min"] = verdict(out["min"], settings) if own else None
    out["run"] = run.strftime("%Y-%m-%dT%H:%MZ") if run else None
    return out


def verdict(score: float | None, settings: Settings) -> str | None:
    if score is None:
        return None
    v = settings.sunrise.verdict
    return "GO" if score >= v.go else "MAYBE" if score >= v.maybe else "NO_GO"


def weighted_loss(predicted: str, actual: str, false_go_factor: float = FALSE_GO_FACTOR) -> float:
    """Q19: cena chyby = řadová vzdálenost; chyba nadhodnocení (predikce GO/MAYBE výš než skutečnost) u GO ×2,5."""
    diff = ORDER[predicted] - ORDER[actual]
    if diff > 0 and predicted == "GO":
        return diff * false_go_factor
    return abs(diff)


def evaluate(pairs: list[tuple[str, str]], false_go_factor: float = FALSE_GO_FACTOR) -> dict:
    """pairs = [(predikovaný verdikt, skutečný verdikt)] → vážená ztráta, počet falešných GO a přesných."""
    return {
        "n": len(pairs),
        "weighted_loss": round(sum(weighted_loss(p, a, false_go_factor) for p, a in pairs), 2),
        "false_go": sum(p == "GO" and a != "GO" for p, a in pairs),
        "exact": sum(p == a for p, a in pairs),
    }
