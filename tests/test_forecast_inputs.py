import json
from datetime import UTC, datetime

from madeira.domain.models import Location
from madeira.services import forecast_inputs as fi

LOC = Location(key="arieiro", name="Arieiro", lat=32.7, lon=-16.9, elevation_m=1818, role="summit")
HOURS = [f"2026-12-15T{h:02d}:00" for h in range(24)]


def _payload():
    hourly = {"time": HOURS}
    for model in fi.MODELS:
        hourly[f"relative_humidity_850hPa_{model}"] = [90.0 + i * 0.04 for i in range(24)]
        hourly[f"geopotential_height_850hPa_{model}"] = [1580.4] * 24
        hourly[f"cloud_cover_low_{model}"] = [50.0] * 24
        # 825 hPa a dohlednost mají jen některé modely
        has = model in ("best_match", "gfs_seamless")
        hourly[f"relative_humidity_825hPa_{model}"] = [70.0] * 24 if has else [None] * 24
        hourly[f"visibility_{model}"] = [1000.0] * 24 if has else [None] * 24
    daily = {"time": ["2026-12-14", "2026-12-15"]}
    for model in fi.MODELS:
        daily[f"sunrise_{model}"] = ["2026-12-14T08:01", "2026-12-15T08:02"]
        daily[f"sunset_{model}"] = ["2026-12-14T18:02", "2026-12-15T18:03"]
    return [{"hourly": hourly, "daily": daily}]


def _rows(now):
    return fi.rows_from_payload(_payload(), [LOC], datetime.fromisoformat(now).replace(tzinfo=UTC))


def test_phase_windows():
    t = lambda s: datetime.fromisoformat(s).replace(tzinfo=UTC)
    event = t("2026-12-15T08:02")
    assert fi.phase_for(event, t("2026-12-14T20:15")) == "eve"
    assert fi.phase_for(event, t("2026-12-14T23:10")) is None  # po 23:00 UTC už není „večer předem"
    assert fi.phase_for(event, t("2026-12-15T05:20")) == "morn"
    assert fi.phase_for(event, t("2026-12-15T00:25")) is None  # 7,6 h předem: mimo okno
    assert fi.phase_for(event, t("2026-12-15T07:30")) is None  # 30 min předem: už pozdě
    assert fi.phase_for(event, t("2026-12-15T09:00")) is None  # po události


def test_rows_cover_event_window_and_skip_missing_variables():
    rows = _rows("2026-12-14T20:15")
    sunrise = [r for r in rows if r["event"] == "sunrise" and r["date"] == "2026-12-15"]
    assert {r["model"] for r in sunrise} == set(fi.MODELS)
    gfs = next(r for r in sunrise if r["model"] == "gfs_seamless")
    assert gfs["t"] == ["06", "07", "08", "09", "10"] and gfs["phase"] == "eve" and gfs["lead"] == 1
    assert gfs["lv"]["825"]["rh"] == [70.0] * 5 and gfs["sfc"]["vis"] == [1000.0] * 5
    ecmwf = next(r for r in sunrise if r["model"] == "ecmwf_ifs025")
    assert "825" not in ecmwf["lv"] and "vis" not in ecmwf["sfc"]  # chybějící hladina/veličina se nezapisuje
    assert ecmwf["lv"]["850"]["z"] == [1580] * 5  # výška v celých metrech


def test_evening_and_morning_runs_do_not_overwrite_each_other(tmp_path):
    fi.write(_rows("2026-12-14T20:15"), tmp_path)
    fi.write(_rows("2026-12-15T04:20"), tmp_path)
    fi.write(_rows("2026-12-15T05:20"), tmp_path)  # přepíše jen ranní fázi
    from datetime import date

    log = fi.load(date(2026, 12, 15), tmp_path)
    eve = log[("sunrise", "arieiro", "best_match", "eve")]
    morn = log[("sunrise", "arieiro", "best_match", "morn")]
    assert eve["run"] == "2026-12-14T20:15Z" and morn["run"] == "2026-12-15T05:20Z"
    assert len(log) == 2 * len(fi.MODELS) + len(fi.MODELS)  # východ eve+morn, západ jen eve (morn ještě nenastal)
    lines = (tmp_path / "2026-12-15.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(log) and all(json.loads(x) for x in lines)


def test_cost_log_keeps_last_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(fi, "KEEP_COST_ROWS", 3)
    now = datetime(2026, 12, 14, 20, 15, tzinfo=UTC)
    for _ in range(5):
        fi.log_cost(now, {"X-RateLimit-Cost": "136.5", "X-RateLimit-Limit": "600.0"}, 70, tmp_path / "c.jsonl")
    rows = [json.loads(x) for x in (tmp_path / "c.jsonl").read_text().splitlines()]
    assert len(rows) == 3 and rows[0]["cost"] == 136.5 and rows[0]["rows"] == 70


def test_select_locations_exist():
    assert [loc.key for loc in fi.select_locations()] == list(fi.LOCATIONS)
