import json
from datetime import UTC, date, datetime
from types import SimpleNamespace

from madeira.analyzers.inversion import estimate_deck_top, summit_rh
from madeira.domain.config import load_settings
from madeira.services import forecast_inputs as fi
from madeira.services import shadow_score as ss


def _f(rh, z, summit=1818.0):
    return SimpleNamespace(rh=rh, z=z, summit_m=summit)


def test_summit_rh_without_825_is_unchanged_two_level_interpolation():
    f = _f({850: 98.0, 800: 18.0}, {850: 1587.0, 800: 2084.0})
    assert abs(summit_rh(f) - (98 + (18 - 98) * (1818 - 1587) / (2084 - 1587))) < 1e-9


def test_summit_rh_with_825_follows_non_monotonic_profile():
    # 12. 12.: RH 850/825/800 = 66/76/27 %; lineární dopočet 850 → 800 dává ~47 %, vlhká vrstva leží u vrcholu
    rh = {850: 66.0, 825: 76.0, 800: 27.0}
    z = {850: 1567.0, 825: 1813.0, 800: 2066.0}
    without = summit_rh(_f({850: 66.0, 800: 27.0}, {850: 1567.0, 800: 2066.0}, 1818.0))
    with825 = summit_rh(_f(rh, z, 1818.0))
    assert without < 50
    assert 75 < with825 < 76.5


def test_deck_top_uses_825_when_present_and_ignores_it_when_not():
    base = SimpleNamespace(rh={925: 97.0, 850: 98.0, 800: 18.0, 700: 10.0}, z={925: 887.0, 850: 1587.0, 800: 2084.0, 700: 3179.0})
    plain = estimate_deck_top(base)
    fine = SimpleNamespace(
        rh={**base.rh, 825: 64.0}, z={**base.z, 825: 1829.0}
    )
    # RH 825 hPa (64 %) leží nad lineárním dopočtem 850 → 800 (≈ 58 %): přechod přes 85 % je mezi 850 a 825 hPa
    assert abs(plain - 1668.1) < 1 and abs(estimate_deck_top(fine) - 1679.5) < 1
    assert estimate_deck_top(SimpleNamespace(rh=base.rh, z=base.z)) == plain  # bez 825 beze změny


def _row(model, loc, event="sunrise", rh850=95.0, with825=False, run="2026-12-14T20:15Z"):
    lv = {
        "925": {"z": [880] * 5, "rh": [90.0] * 5, "t": [10.0] * 5},
        "850": {"z": [1580] * 5, "rh": [rh850] * 5, "t": [6.0] * 5},
        "800": {"z": [2075] * 5, "rh": [20.0] * 5, "t": [7.0] * 5},
        "700": {"z": [3170] * 5, "rh": [10.0] * 5, "t": [3.0] * 5},
    }
    if with825:
        lv["825"] = {"z": [1830] * 5, "rh": [60.0] * 5, "t": [6.5] * 5}
    sfc = {"t2": [4.0] * 5, "td2": [3.5] * 5, "cc_low": [0.0] * 5, "cc_mid": [0.0] * 5, "cc_high": [10.0] * 5,
           "gust": [10.0] * 5, "ws10": [5.0] * 5, "wd10": [30] * 5, "precip": [0.0] * 5}
    return {"date": "2026-12-15", "event": event, "phase": "eve", "lead": 1, "run": run, "loc": loc, "model": model,
            "sun": "08:02" if event == "sunrise" else "18:03", "t": ["06", "07", "08", "09", "10"], "sfc": sfc, "lv": lv}


def _write_all(tmp_path, models, **kw):
    rows = []
    for m in models:
        for loc in ("arieiro", "east_horizon", "funchal", "sao_vicente"):
            rows.append(_row(m, loc, with825=kw.get("with825", {}).get(m, False), rh850=kw.get("rh850", {}).get(m, 95.0)))
    fi.write(rows, tmp_path)


def test_best_match_reference_is_scored_without_825(tmp_path):
    rows = [_row("best_match", loc, with825=True) for loc in ("arieiro", "east_horizon", "funchal", "sao_vicente")]
    with_ = ss.bundle_from_rows(rows)
    without = ss.bundle_from_rows(rows, drop_levels=(825,))
    assert 825 in with_.forecasts["arieiro"].hourly[0].levels
    assert 825 not in without.forecasts["arieiro"].hourly[0].levels


def test_score_models_aggregates_min_and_mean_and_skips_missing_models(tmp_path):
    _write_all(tmp_path, ["best_match", "ecmwf_ifs025", "gfs_seamless"], rh850={"gfs_seamless": 99.0})
    r = ss.score_models(date(2026, 12, 15), "sunrise", "eve", tmp_path, load_settings())
    s = r["scores"]
    assert s["icon_seamless"] is None and s["meteofrance_seamless"] is None  # model bez dat se nedoplňuje
    assert s["ecmwf_ifs025"] is not None and s["gfs_seamless"] is not None
    assert r["min"] == min(s["ecmwf_ifs025"], s["gfs_seamless"])
    assert abs(r["mean"] - (s["ecmwf_ifs025"] + s["gfs_seamless"]) / 2) < 0.1
    assert r["run"] == "2026-12-14T20:15Z"
    assert json.dumps(r)  # serializovatelné


def test_weighted_loss_penalises_false_go():
    assert ss.weighted_loss("GO", "NO_GO") == 2 * 2.5  # o dva stupně, falešné GO ×2,5
    assert ss.weighted_loss("MAYBE", "NO_GO") == 1  # nadhodnocení bez GO se neváží
    assert ss.weighted_loss("NO_GO", "GO") == 2  # zmeškané pěkné ráno
    res = ss.evaluate([("GO", "NO_GO"), ("NO_GO", "NO_GO"), ("MAYBE", "GO")])
    assert res == {"n": 3, "weighted_loss": 6.0, "false_go": 1, "exact": 1}


def test_wired_into_fixture_time_utc():
    rows = [_row("ecmwf_ifs025", "arieiro")]
    b = ss.bundle_from_rows(rows)
    assert b.forecasts["arieiro"].hourly[2].time_utc == datetime(2026, 12, 15, 8, tzinfo=UTC)
