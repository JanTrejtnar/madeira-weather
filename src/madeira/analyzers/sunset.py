"""Západ slunce na pobřežní vyhlídce (Farol da Ponta do Pargo, západní cíp ostrova)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from madeira.analyzers.features import _avg, _max, mean_wind_dir, window_values
from madeira.analyzers.inversion import estimate_deck_top, summit_clear_factor, summit_rh
from madeira.analyzers.mountain import (
    CLOUD_BASE_M_PER_C,
    cloud_cover,
    high_deck_gate,
    low_cloud_moist_cap,
    spillover_cap,
    wind_driven_fog,
)
from madeira.analyzers.scoring_utils import pw
from madeira.analyzers.sunrise import DEWPOINT_DEP, NEUTRAL, _confidence
from madeira.domain.config import Settings, horizon_key, terrain_cutoff_deg, terrain_gate
from madeira.domain.models import ForecastBundle, ScoreComponent, SunsetAnalysis
from madeira.domain.solar import sun_azimuth_deg

WIND_GUST = [(25, 1.0), (45, 0.5), (70, 0.0)]  # na útesu nad mořem je nad 45 km/h nepříjemně
LOCAL_LOW = [(10, 1.0), (30, 0.7), (70, 0.0)]  # mlha/mrak přímo na vyhlídce (312 m)
LOCAL_BASE_CLEARANCE_M = 150  # základna mraků alespoň tolik nad vyhlídkou = spot není v mlze, mraky jsou „strop“
HORIZON_GATE_SPAN = 30  # o kolik % nad prahem brána klesne na minimum
HORIZON_GATE_MIN = 0.4
VISIBILITY_GATE_MIN = 0.3

_NAMES_CS = {
    "horizon_clarity": "čistý obzor",
    "cloud_canvas": "barvy oblohy",
    "low_cloud_penalty": "mlha na vyhlídce",
    "wind_comfort": "vítr",
}


@dataclass
class SunsetFeatures:
    target_date: date
    sunset_utc: datetime
    days_ahead: int
    horizon_low_cloud: float | None  # nízká oblačnost nad mořem na západě (blokuje slunce)
    canvas_cloud: float | None  # vysoká oblačnost (cirrus) na západě = plátno pro barvy; střední blokuje (west_mid_cloud)
    local_low_cloud: float | None  # nízká oblačnost přímo na vyhlídce
    precip_mm: float
    gust_kmh: float | None
    wind_kmh: float | None
    wind_dir_deg: float | None
    visibility_m: float | None
    dewpoint_depression_c: float | None
    temp_c: float | None
    summit_clear: float | None = None  # jen vrcholy: 0..1, nakolik je vrchol nad mraky pod ním
    west_mid_cloud: float | None = None  # střední oblačnost na západě (zatažení)
    rh_aloft: float | None = None  # jen vrcholy: RH v 800 hPa
    summit_rh: float | None = None  # jen vrcholy: RH ve výšce vrcholu
    deck_top_m: float | None = None  # jen vrcholy: horní hranice vlhké vrstvy
    summit_elevation_m: float | None = None  # jen vrcholy: výška vyhlídky
    coast_dd_c: float | None = None  # jen vrcholy: T − rosný bod na pobřeží (základna mraků od moře)
    sun_azimuth_deg: float | None = None  # azimut západu slunce ten den (° od severu)
    terrain_cutoff_deg: float = 0.0  # výška terénu v ose slunce (°), 0 = otevřený obzor


def extract_sunset_features(
    bundle: ForecastBundle,
    target_date: date,
    now_utc: datetime,
    settings: Settings,
    spot_key: str = "ponta_do_pargo",
    west_key: str = "west_horizon",
    mountain: bool = False,
    config_key: str | None = None,
) -> SunsetFeatures:
    """`spot_key` je klíč lokality v bundlu; `mountain` zapne model mraků pod vrcholem.

    `config_key` je klíč spotu v `settings.spots` (u `pico_ruivo_sunset` se liší od lokality): podle něj se čte
    dynamický bod obzoru v ose západu a stínění terénem. Bez něj platí pevný `west_key`."""
    spot = bundle.forecasts[spot_key]
    day = next((d for d in spot.daily if d.date == target_date), None)
    if day is None:
        raise ValueError(f"Pro {target_date} nemám data (předpověď pokrývá jen několik dní).")
    sunset = day.sunset_utc
    win = settings.sunset.window
    start = sunset - timedelta(minutes=win.before_min)
    end = sunset + timedelta(minutes=win.after_min)
    pts = spot.hourly

    def avg(getter) -> float | None:
        return _avg(window_values(pts, getter, start, end))

    # Horizont a barevné plátno se čtou z bodu na moři západně od ostrova; bez něj z vyhlídky.
    dyn = horizon_key(config_key) if config_key else None
    if dyn and dyn in bundle.forecasts:
        west_key = dyn  # bod 55 km v azimutu západu daného dne
    west = bundle.forecasts[west_key].hourly if west_key in bundle.forecasts else pts
    west_low = _avg(window_values(west, lambda p: p.cloud_cover_low_pct, start, end))
    west_mid = _avg(window_values(west, lambda p: p.cloud_cover_mid_pct, start, end))
    west_high = _avg(window_values(west, lambda p: p.cloud_cover_high_pct, start, end))

    precip = [p.precipitation_mm or 0.0 for p in pts if start <= p.time_utc <= end]
    temp = avg(lambda p: p.temperature_c)
    dew = avg(lambda p: p.dew_point_c)
    clear = rh800 = peak_rh = deck_top = coast_dd = None
    if mountain:  # profil atmosféry v okně západu: je vrchol nad vrstvou mraků?
        def lvl(level: int, attr: str) -> float | None:
            return avg(lambda p: getattr(p.levels[level], attr) if level in p.levels else None)

        levels = (925, 850, 825, 800, 700)  # 825 hPa jen z logu vstupů (stínový režim)
        profile = SimpleNamespace(
            z={lv: lvl(lv, "geopotential_height_m") for lv in levels},
            rh={lv: lvl(lv, "relative_humidity_pct") for lv in levels},
            summit_m=spot.location.elevation_m,
        )
        clear = summit_clear_factor(profile)
        rh800 = profile.rh.get(800)
        peak_rh = summit_rh(profile)
        deck_top = estimate_deck_top(profile)
        if "funchal" in bundle.forecasts:
            fp = bundle.forecasts["funchal"].hourly
            ct = _avg(window_values(fp, lambda p: p.temperature_c, start, end))
            cd = _avg(window_values(fp, lambda p: p.dew_point_c, start, end))
            coast_dd = None if ct is None or cd is None else ct - cd
    az = sun_azimuth_deg(spot.location.lat, target_date, "sunset")
    cfg_spot = settings.spots.get(config_key) if config_key else None
    cutoff = terrain_cutoff_deg(cfg_spot, az, settings.terrain.edge_deg) if cfg_spot else 0.0
    return SunsetFeatures(
        target_date=target_date,
        sunset_utc=sunset,
        days_ahead=(target_date - now_utc.date()).days,
        horizon_low_cloud=west_low,
        canvas_cloud=west_high,
        local_low_cloud=_max(window_values(pts, lambda p: p.cloud_cover_low_pct, start, end)),
        precip_mm=sum(precip),
        gust_kmh=_max(window_values(pts, lambda p: p.wind_gusts_kmh, start, end)),
        wind_kmh=avg(lambda p: p.wind_speed_kmh),
        wind_dir_deg=mean_wind_dir(pts, start, end),
        visibility_m=avg(lambda p: p.visibility_m),
        dewpoint_depression_c=None if temp is None or dew is None else temp - dew,
        temp_c=temp,
        summit_clear=clear,
        west_mid_cloud=west_mid,
        rh_aloft=rh800,
        summit_rh=peak_rh,
        deck_top_m=deck_top,
        summit_elevation_m=spot.location.elevation_m if mountain else None,
        coast_dd_c=coast_dd,
        sun_azimuth_deg=az,
        terrain_cutoff_deg=cutoff,
    )


def _above_deck(f: SunsetFeatures) -> SunsetFeatures:
    """Vrchol nad mraky: mraky pod ním západ neblokují, takže se tlumí (viz východ na horách)."""
    if f.summit_clear is None:
        return f
    keep = 1 - f.summit_clear

    def scale(v: float | None) -> float | None:
        return None if v is None else v * keep

    dd = f.dewpoint_depression_c
    return replace(
        f,
        horizon_low_cloud=scale(f.horizon_low_cloud),
        local_low_cloud=scale(f.local_low_cloud),
        dewpoint_depression_c=None if dd is None else dd + f.summit_clear * max(0.0, 3.0 - dd),
    )


def _mountain_fog(f: SunsetFeatures, cfg, mc, cover) -> float:
    """0..1: pravděpodobnost, že je vrchol přímo v mraku (RH v 800 hPa nebo ve výšce vrcholu)."""
    parts = [wind_driven_fog(f.rh_aloft, f.gust_kmh, cover, mc)]
    if f.rh_aloft is not None:
        parts.append(pw(f.rh_aloft, [(cfg.fog_rh_clear, 0.0), (cfg.fog_rh_fog, 1.0)]))
    if f.summit_rh is not None:
        parts.append(pw(f.summit_rh, [(cfg.summit_rh_clear, 0.0), (cfg.summit_rh_fog, 1.0)]))
    return max(parts, default=0.0)


def _inversion_bonus(f: SunsetFeatures, cfg) -> float:
    """Body navíc, když vrchol svítí nad mořem mraků (suchý vzduch nahoře, vrstva mraků nízko)."""
    if f.summit_clear is None or f.deck_top_m is None or f.rh_aloft is None:
        return 0.0
    if f.rh_aloft >= cfg.bonus_rh_max or f.deck_top_m >= cfg.bonus_deck_max_m:
        return 0.0
    low = max(v for v in (f.horizon_low_cloud, f.local_low_cloud, 0.0) if v is not None)
    return cfg.inversion_bonus * f.summit_clear * pw(low, cfg.bonus_low_cloud)


def score_sunset(f: SunsetFeatures, settings: Settings) -> SunsetAnalysis:
    cfg = settings.sunset
    bonus = _inversion_bonus(f, cfg.mountain)  # z původních (netlumených) hodnot mraků
    mc = settings.mountain_clouds
    cover = cloud_cover(f.local_low_cloud, f.west_mid_cloud)
    low_cap = (  # z původní (netlumené) nízké oblačnosti, dřív než ji _above_deck zeslabí
        low_cloud_moist_cap(f.local_low_cloud, f.rh_aloft, f.summit_rh, mc)
        if f.summit_clear is not None
        else None
    )
    fog = _mountain_fog(f, cfg.mountain, mc, cover) if f.summit_clear is not None else None
    f = _above_deck(f)
    curves = cfg.piecewise
    warnings: list[str] = []
    comps: list[tuple[str, float, str]] = []

    # --- horizon_clarity: nízké mraky na západním obzoru ---
    if f.horizon_low_cloud is not None:
        value = pw(f.horizon_low_cloud, curves.horizon_low_clouds) / 100
        comps.append(
            ("horizon_clarity", value, f"nízká oblačnost na západním obzoru {f.horizon_low_cloud:.0f} %")
        )
    else:
        comps.append(("horizon_clarity", NEUTRAL, "chybí data o oblačnosti"))
        warnings.append("Chybí data o oblačnosti.")

    # --- cloud_canvas: střední + vysoká oblačnost jako plátno pro barvy ---
    if f.canvas_cloud is not None:
        value = pw(f.canvas_cloud, curves.canvas_clouds) / 100
        comps.append(("cloud_canvas", value, f"vysoká oblačnost (cirry) {f.canvas_cloud:.0f} %"))
    else:
        comps.append(("cloud_canvas", NEUTRAL, "chybí data"))

    # --- low_cloud_penalty: mlha/mrak přímo na vyhlídce ---
    fog_parts, fog_txt = [], []
    # pobřežní vyhlídka: když je odhadnutá základna mraků (125 m za °C T − rosný bod) dost nad ní, nízká oblačnost
    # nad hlavou vyhlídku nezamlžuje – procento mraků pak mlhu nevyjadřuje (horské spoty řeší _above_deck)
    base_above = (
        None
        if f.dewpoint_depression_c is None
        else CLOUD_BASE_M_PER_C * max(f.dewpoint_depression_c, 0.0)
    )
    ceiling_only = f.summit_clear is None and base_above is not None and base_above >= LOCAL_BASE_CLEARANCE_M
    if f.local_low_cloud is not None and not ceiling_only:
        fog_parts.append(pw(f.local_low_cloud, LOCAL_LOW))
        fog_txt.append(f"nízká oblačnost na vyhlídce {f.local_low_cloud:.0f} %")
    elif f.local_low_cloud is not None:
        fog_txt.append(
            f"nízká oblačnost {f.local_low_cloud:.0f} % je nad vyhlídkou (základna ~{base_above:.0f} m nad ní)"
        )
    if f.dewpoint_depression_c is not None:
        fog_parts.append(pw(f.dewpoint_depression_c, DEWPOINT_DEP))
        fog_txt.append(f"rozdíl T − rosný bod {f.dewpoint_depression_c:.1f} °C")
    comps.append(
        ("low_cloud_penalty", min(fog_parts, default=NEUTRAL), ", ".join(fog_txt) or "chybí data")
    )

    # --- wind_comfort ---
    if f.gust_kmh is not None:
        comps.append(("wind_comfort", pw(f.gust_kmh, WIND_GUST), f"nárazy {f.gust_kmh:.0f} km/h"))
    else:
        comps.append(("wind_comfort", NEUTRAL, "chybí data"))

    weights = cfg.weights.model_dump()
    total_w = sum(weights[name] for name, _, _ in comps)
    components = [
        ScoreComponent(
            name=name,
            value=round(value, 3),
            weight=round(weights[name] / total_w, 3),
            contribution=round(100 * value * weights[name] / total_w, 1),
            explanation=expl,
        )
        for name, value, expl in comps
        if weights[name] > 0
    ]
    raw = min(100.0, sum(c.contribution for c in components) + bonus)

    # --- brány: srážky = okamžité NO-GO, zakrytý obzor a špatná dohlednost skóre srazí ---
    g = cfg.gates
    horizon_gate = 1.0
    if f.horizon_low_cloud is not None:
        horizon_gate = pw(
            f.horizon_low_cloud,
            [
                (g.max_horizon_low_clouds, 1.0),
                (g.max_horizon_low_clouds + HORIZON_GATE_SPAN, HORIZON_GATE_MIN),
            ],
        )
    vis_gate = 1.0
    if f.visibility_m is not None:
        vis_gate = pw(
            f.visibility_m,
            [(g.min_visibility_m / 3, VISIBILITY_GATE_MIN), (g.min_visibility_m, 1.0)],
        )
    if f.summit_clear is not None:  # model má u vrcholu přízemní dohlednost "z mraku": nad vrstvou neplatí
        vis_gate = 1 - (1 - vis_gate) * (1 - f.summit_clear)
    # zatažení: souvislá nízká/střední oblačnost na západě (100 % stratus) = slunce není vidět
    cover = max((v for v in (f.horizon_low_cloud, f.west_mid_cloud) if v is not None), default=0.0)
    overcast_gate = pw(cover, [(g.overcast_from, 1.0), (100, g.overcast_gate_min)])
    # střední oblačnost už nevstupuje do barev, jen blokuje: brána začíná dřív než u nízké (mid_block_from)
    if f.west_mid_cloud is not None:
        overcast_gate = min(
            overcast_gate, pw(f.west_mid_cloud, [(g.mid_block_from, 1.0), (100, g.overcast_gate_min)])
        )
    gates = {
        "precip": 1.0 if f.precip_mm <= g.max_precipitation_mm else 0.0,
        "horizon": round(horizon_gate, 2),
        "visibility": round(vis_gate, 2),
        "overcast": round(overcast_gate, 2),
    }
    if fog is not None:  # mlha přímo na vrcholu
        gates["fog"] = round(1 - cfg.mountain.fog_gate_strength * fog, 2)
    score = raw * gates["precip"] * gates["horizon"] * gates["visibility"] * gates["overcast"]
    # terén v ose západu (Cristo Rei v létě: slunce zapadne za svahy nad Funchalem desítky minut před mořem)
    terrain = terrain_gate(f.terrain_cutoff_deg, settings.terrain)
    if terrain < 1:
        gates["terrain"] = round(terrain, 2)
        score *= terrain
        warnings.append(
            f"Slunce zapadne za terén ({f.terrain_cutoff_deg:.1f}° nad obzorem) dřív než nad mořem."
        )
    deck_gate = 1.0
    if f.summit_clear is not None and f.summit_elevation_m is not None:
        # základna mraků nad vrcholem + zakrytá obloha: vrchol je pod mraky, ne nad mořem mraků
        trust = pw(
            f.rh_aloft if f.rh_aloft is not None else 100.0,
            [(settings.sunrise.fog.aloft_dry_rh, 0.0), (settings.sunrise.fog.aloft_moist_rh, 1.0)],
        )
        if f.deck_top_m is not None and f.summit_elevation_m - f.deck_top_m >= 100:
            trust = 0.0  # potvrzená inverze: vrchol je nad horní hranicí mraků
        deck_gate = high_deck_gate(f.summit_elevation_m, f.coast_dd_c, cover, trust, mc)
        if deck_gate < 1:
            gates["high_deck"] = round(deck_gate, 2)
            warnings.append("Základna mraků je nad vrcholem – vrchol je pod mraky, ne nad nimi.")
    # brány mlhy a mraků nad vrcholem popisují stejný jev → platí přísnější, netrestá se dvakrát
    score *= min(gates.get("fog", 1.0), deck_gate)
    if low_cap is not None and score > low_cap:
        score = low_cap
        gates["low_cloud"] = round(low_cap / 100, 2)
        warnings.append(
            f"Hodně nízké oblačnosti ({f.local_low_cloud:.0f} %) a vlhko u vrcholu – hrozí mlha."
        )
    if f.summit_elevation_m is not None:
        cap = spillover_cap(f.deck_top_m, f.summit_elevation_m, f.rh_aloft, mc, f.gust_kmh)
        if cap is not None and score > cap:
            score = cap
            gates["spillover"] = round(cap / 100, 2)
            warnings.append(
                f"Mraky sahají k ~{f.deck_top_m:.0f} m, tedy těsně pod hřeben – hrozí přelévání."
            )

    if gates["precip"] < 1:
        warnings.append(f"Srážky kolem západu: {f.precip_mm:.1f} mm (NO-GO).")
    if gates["horizon"] < 1:
        warnings.append(
            f"Nízké mraky na západním obzoru ({f.horizon_low_cloud:.0f} %) mohou zakrýt slunce."
        )
    if gates["visibility"] < 1:
        warnings.append(f"Snížená dohlednost ({f.visibility_m / 1000:.0f} km).")
    if gates["overcast"] < 1:
        warnings.append("Zataženo nízkou/střední oblačností na západě – slunce nebude vidět.")
    if gates.get("fog", 1.0) < 0.6:
        warnings.append("Vrchol bude pravděpodobně v mraku/mlze.")

    confidence, margin = _confidence(f.days_ahead)
    verdict = (
        "GO" if score >= cfg.verdict.go else "MAYBE" if score >= cfg.verdict.maybe else "NO_GO"
    )
    return SunsetAnalysis(
        target_date=f.target_date,
        sunset_utc=f.sunset_utc,
        score_pct=round(score, 1),
        score_range=(round(max(0, score - margin), 1), round(min(100, score + margin), 1)),
        verdict=verdict,
        confidence=confidence,
        components=components,
        gates=gates,
        summary_cs=_summary_cs(score, verdict, components, gates),
        warnings=warnings,
    )


def _summary_cs(score, verdict, components, gates) -> str:
    head = {
        "GO": "Západ slunce vypadá slibně.",
        "MAYBE": "Hazard, výsledek je nejistý.",
        "NO_GO": "Dnes to nevypadá na západ, který by stál za cestu.",
    }[verdict]
    parts = [f"{head} Skóre {score:.0f} %."]
    weakest = min(components, key=lambda c: c.value)
    if gates["precip"] < 1:
        parts.append("Největší problém jsou srážky.")
    elif (
        min(
            gates.get("fog", 1.0),
            gates.get("high_deck", 1.0),
            gates.get("spillover", 1.0),
            gates.get("low_cloud", 1.0),
        )
        < 0.6
    ):
        parts.append("Největší problém je mlha/mrak na vrcholu.")
    elif gates["overcast"] < 0.6:
        parts.append("Největší problém je úplné zatažení.")
    elif gates["horizon"] < 0.6:
        parts.append("Největší problém jsou nízké mraky na obzoru.")
    elif weakest.value < 0.6:
        parts.append(f"Nejslabší stránka: {_NAMES_CS[weakest.name]} ({weakest.explanation}).")
    return " ".join(parts)


def analyze_sunset(
    bundle: ForecastBundle, target_date: date, settings: Settings, now_utc: datetime
) -> SunsetAnalysis:
    f = extract_sunset_features(bundle, target_date, now_utc, settings, config_key="ponta_do_pargo")
    return score_sunset(f, settings)
