"""Zlatá sada: ručně hodnocené dny se počítají z uložených archivních dat Open-Meteo (bez sítě).

Test hlídá, že změna modelu nezhorší žádný hodnocený den. Dny, které model už teď míjí, mají povolenou
dosavadní chybu (`MAX_ERROR`); zlepšení je v pořádku, zhoršení ne. Až se model zlepší, chybu tady sniž."""

from datetime import date

import pytest

from madeira.services import backtest

# (den, spot) -> největší povolená absolutní řadová chyba (NO_GO < MAYBE < GO)
MAX_ERROR = {
    (date(2026, 11, 5), "pico_ruivo_sunset"): 0,
    (date(2026, 11, 6), "cristo_rei"): 1,  # hezké ~2 minuty, model NO_GO 28 %
    (date(2026, 11, 8), "ponta_do_pargo"): 0,
    (date(2026, 11, 12), "arieiro"): 0,
    (date(2026, 11, 12), "bica_da_cana"): 1,  # mlhová brána 0,76; strop přelévání odstraněn opravou wet-column
    (date(2026, 11, 12), "ponta_do_pargo"): 2,  # brána dohlednosti 0,59; skutečně pěkný, částečně štěstí
    # Arieiro 24.11.–1.12. (východy a západy), viz ground_truth/ratings.json
    (date(2026, 11, 24), "arieiro"): 0,
    (date(2026, 11, 24), "arieiro_sunset"): 0,
    (date(2026, 11, 25), "arieiro"): 0,
    (date(2026, 11, 25), "arieiro_sunset"): 0,
    (date(2026, 11, 26), "arieiro"): 2,  # model GO 88 %, skutečně mlha (vrchol jen ~154 m nad vrstvou mraků)
    (date(2026, 11, 26), "arieiro_sunset"): 0,
    (date(2026, 11, 27), "arieiro"): 0,
    (date(2026, 11, 27), "arieiro_sunset"): 0,
    (date(2026, 11, 28), "arieiro"): 0,
    (date(2026, 11, 28), "arieiro_sunset"): 0,
    (date(2026, 11, 29), "arieiro"): 0,
    (date(2026, 11, 29), "arieiro_sunset"): 0,
    (date(2026, 11, 30), "arieiro"): 2,  # model NO_GO 24 % (mlhová brána), skutečně pěkný
    (date(2026, 11, 30), "arieiro_sunset"): 0,
    (date(2026, 12, 1), "arieiro"): 1,  # model NO_GO 25 %, skutečně maybe
    (date(2026, 12, 1), "arieiro_sunset"): 0,
    # Arieiro 2.–7. 12. (viz Q16 v OPEN_QUESTIONS.md)
    (date(2026, 12, 2), "arieiro"): 2,  # model NO_GO 20 % (mlhová brána, vrstva 522 m pod vrcholem), skutečně pěkný
    (date(2026, 12, 2), "arieiro_sunset"): 0,
    (date(2026, 12, 3), "arieiro"): 0,
    (date(2026, 12, 4), "arieiro"): 0,
    (date(2026, 12, 5), "arieiro"): 0, (date(2026, 12, 5), "arieiro_sunset"): 0,
    (date(2026, 12, 6), "arieiro"): 2,  # model NO_GO 25 % (strop přelévání bez vrstvy mraků, Q1), skutečně pěkný
    (date(2026, 12, 6), "arieiro_sunset"): 0,
    (date(2026, 12, 7), "arieiro"): 1,  # model NO_GO 22 % (mlhová brána, vrstva 739 m pod vrcholem), skutečně maybe
    (date(2026, 12, 7), "arieiro_sunset"): 0,
    # Arieiro 8.–14. 12. (viz Q18 v OPEN_QUESTIONS.md): tři dny mlhy a model hlásí GO
    (date(2026, 12, 8), "arieiro"): 0, (date(2026, 12, 8), "arieiro_sunset"): 0,
    (date(2026, 12, 9), "arieiro"): 1,  # model MAYBE 66 %, vrchol jen 117 m nad odhadnutou vrstvou, skutečně mlha
    (date(2026, 12, 9), "arieiro_sunset"): 2,  # model GO 78 %, skutečně mlha
    (date(2026, 12, 10), "arieiro"): 2,  # model GO 89 %, vrchol 149 m nad odhadnutou vrstvou, skutečně mlha (jako 26/11)
    (date(2026, 12, 10), "arieiro_sunset"): 2,
    (date(2026, 12, 11), "arieiro"): 2,  # model GO 91 %, vrchol 143 m nad odhadnutou vrstvou, skutečně mlha
    (date(2026, 12, 11), "arieiro_sunset"): 2,
    (date(2026, 12, 12), "arieiro"): 2,  # model GO 95 %, žádná vrstva nenalezena, RH800 27 %, skutečně mlha (nevysvětleno)
    (date(2026, 12, 12), "arieiro_sunset"): 0,
    (date(2026, 12, 13), "arieiro"): 0,
    (date(2026, 12, 13), "arieiro_sunset"): 1,  # model NO_GO 2 %, skutečně maybe (hodně mraků, občas hezký pohled)
    (date(2026, 12, 14), "arieiro"): 2,  # model GO 90 %, dohlednost 1 km, skutečně hodně mraků (nevysvětleno)
}


@pytest.fixture(scope="module")
def results():
    res, _ = backtest.run()
    return {(r.day, r.spot): r for r in res}


@pytest.mark.parametrize("key", sorted(MAX_ERROR))
def test_golden_day_does_not_get_worse(results, key):
    assert key in results, f"chybí fixture nebo štítek pro {key}"
    assert abs(results[key].error) <= MAX_ERROR[key], (results[key], MAX_ERROR[key])


def test_golden_set_has_no_unlisted_day(results):
    assert set(results) <= set(MAX_ERROR), "nový hodnocený den: přidej ho do MAX_ERROR"
