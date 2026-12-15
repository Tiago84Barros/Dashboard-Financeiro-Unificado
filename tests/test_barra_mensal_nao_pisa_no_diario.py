"""A vela mensal da brapi não pisa no pregão diário de ``historical_prices``.

A brapi data a vela mensal (interval 1mo, o padrão de ``bootstrap`` e
``annual``) no 1º dia útil do mês, com o fechamento do FIM do mês e o volume
do mês inteiro. Pela chave (ticker, date) o upsert regravava o pregão daquele
dia com esses números (IVVB11 em 03/08/2026: 449,35 no lugar de 435,83).

Agora ``normalize.price_rows`` marca a vela agregada e o ``repository._upsert``
só a grava no mês sem pregão em outra data. Os testes com banco rodam num
banco descartável do armazém local (porta 5433); sem armazém, são pulados.
Dados sintéticos.
"""
import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, text

import data_pipeline.market.normalize as nz
from data_pipeline.market import repository as repo


def _ts(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


def _vela(y, m, d, close, volume=100):
    return {"date": _ts(y, m, d), "open": close, "high": close, "low": close,
            "close": close, "adjustedClose": close, "volume": volume}


def _mensal(*velas, intervalo="1mo"):
    q = {"symbol": "ETFX11", "historicalDataPrice": list(velas)}
    if intervalo is not None:
        q["usedInterval"] = intervalo
    return q


# ── Sem banco: a marca ───────────────────────────────────────────────────────

def test_chave_da_marca_e_a_mesma_nos_dois_modulos():
    assert repo._CHAVE_BARRA_AGREGADA == nz.CHAVE_BARRA_AGREGADA


@pytest.mark.parametrize("intervalo, periodo", [
    ("1mo", "month"), ("1wk", "week"), ("5d", "week"), ("3mo", "quarter"),
    ("1MO", "month")])
def test_intervalo_agregado_marca_a_vela_com_o_periodo(intervalo, periodo):
    rows = nz.price_rows(_mensal(_vela(2026, 8, 3, 50.0), intervalo=intervalo))
    assert rows and all(r[nz.CHAVE_BARRA_AGREGADA] == periodo for r in rows)


@pytest.mark.parametrize("dia, periodo, inicio", [
    (date(2026, 8, 13), "week", date(2026, 8, 10)),      # quinta -> segunda
    (date(2026, 8, 10), "week", date(2026, 8, 10)),
    (date(2026, 1, 1), "week", date(2025, 12, 29)),      # semana cruza o ano
    (date(2026, 8, 13), "month", date(2026, 8, 1)),
    (date(2026, 8, 13), "quarter", date(2026, 7, 1)),
    (date(2026, 12, 31), "quarter", date(2026, 10, 1))])
def test_inicio_do_periodo_segue_o_date_trunc(dia, periodo, inicio):
    assert repo._inicio_do_periodo(dia, periodo) == inicio


def test_intervalo_diario_nao_marca():
    rows = nz.price_rows(_mensal(_vela(2026, 8, 3, 50.0), _vela(2026, 8, 4, 51.0),
                                 intervalo="1d"))
    assert len(rows) == 2 and not any(nz.CHAVE_BARRA_AGREGADA in r for r in rows)


def test_sem_intervalo_espacamento_mensal_marca():
    q = _mensal(_vela(2026, 6, 1, 48.0), _vela(2026, 7, 1, 49.0),
                _vela(2026, 8, 3, 50.0), intervalo=None)
    assert all(r[nz.CHAVE_BARRA_AGREGADA] for r in nz.price_rows(q))


def test_sem_intervalo_espacamento_diario_nao_marca():
    q = _mensal(_vela(2026, 8, 3, 50.0), _vela(2026, 8, 4, 50.5),
                _vela(2026, 8, 5, 51.0), intervalo=None)
    assert not any(nz.CHAVE_BARRA_AGREGADA in r for r in nz.price_rows(q))


def test_sem_intervalo_com_poucas_velas_segue_como_pregao():
    # duas velas um ano à parte: não há como saber, fica o comportamento antigo
    q = _mensal(_vela(2024, 12, 30, 30.0), _vela(2025, 12, 30, 40.0), intervalo=None)
    assert not any(nz.CHAVE_BARRA_AGREGADA in r for r in nz.price_rows(q))


# ── Janela móvel: a primeira vela agregada é a cortada ───────────────────────
# Coleta de 13/12 com range 1y e vela mensal: a 1ª vela vem datada 13/12 do ano
# anterior (o começo da janela), com o fechamento do fim de dezembro.

def _janela(rng, *velas, intervalo="1mo"):
    return {**_mensal(*velas, intervalo=intervalo), "usedRange": rng}


@pytest.mark.parametrize("rng", ["1y", "1mo", "5y", "1Y"])
def test_janela_movel_tira_a_vela_cortada(rng):
    q = _janela(rng, _vela(2025, 12, 13, 99.0), _vela(2026, 1, 2, 50.0),
                _vela(2026, 2, 2, 51.0))
    rows = nz.price_rows(q)
    assert [r["date"] for r in rows] == [date(2026, 1, 2), date(2026, 2, 2)]
    assert all(r[nz.CHAVE_BARRA_AGREGADA] == "month" for r in rows)


def test_janela_movel_tira_a_cortada_mesmo_fora_de_ordem():
    q = _janela("1y", _vela(2026, 1, 2, 50.0), _vela(2025, 12, 13, 99.0))
    assert [r["date"] for r in nz.price_rows(q)] == [date(2026, 1, 2)]


def test_vela_cortada_sem_preco_nao_leva_a_seguinte():
    # mês sem negócio: a cortada vem sem close; a de janeiro é inteira e fica
    vazia = {"date": _ts(2025, 12, 13), "close": None}
    q = _janela("1y", vazia, _vela(2026, 1, 2, 50.0), _vela(2026, 2, 2, 51.0))
    assert [r["date"] for r in nz.price_rows(q)] == [date(2026, 1, 2), date(2026, 2, 2)]


@pytest.mark.parametrize("rng", ["max", "ytd", None, ""])
def test_janela_que_nao_corta_mantem_a_primeira_vela(rng):
    q = _mensal(_vela(2025, 12, 1, 49.0), _vela(2026, 1, 2, 50.0))
    if rng is not None:
        q["usedRange"] = rng
    assert len(nz.price_rows(q)) == 2


def test_janela_movel_diaria_mantem_a_primeira_vela():
    # range 1mo com vela diária (a rota `daily`): a 1ª vela é um pregão inteiro
    q = _janela("1mo", _vela(2026, 11, 16, 49.0), _vela(2026, 11, 17, 50.0),
                intervalo="1d")
    assert len(nz.price_rows(q)) == 2


@pytest.mark.parametrize("inicio, periodo, intervalo", [
    ((2025, 12, 1), "month", "1mo"),     # 1y coletado em 01/12: dezembro inteiro
    ((2025, 11, 3), "month", "1mo"),     # dia 1 no sábado: 1º dia útil é 03/11
    ((2025, 10, 1), "quarter", "3mo"),
    ((2026, 8, 10), "week", "1wk")])     # segunda-feira
def test_janela_que_comeca_no_inicio_do_periodo_mantem_a_primeira_vela(
        inicio, periodo, intervalo):
    q = _janela("1y", _vela(*inicio, 99.0), _vela(2027, 1, 4, 50.0), intervalo=intervalo)
    rows = nz.price_rows(q)
    assert [r["date"] for r in rows] == [date(*inicio), date(2027, 1, 4)]
    assert all(r[nz.CHAVE_BARRA_AGREGADA] == periodo for r in rows)


@pytest.mark.parametrize("inicio, intervalo", [
    ((2025, 11, 4), "1mo"), ((2025, 10, 2), "3mo"), ((2026, 8, 12), "1wk")])
def test_janela_que_comeca_no_meio_do_periodo_tira_a_primeira_vela(inicio, intervalo):
    q = _janela("1y", _vela(*inicio, 99.0), _vela(2027, 1, 4, 50.0), intervalo=intervalo)
    assert [r["date"] for r in nz.price_rows(q)] == [date(2027, 1, 4)]


def test_janela_movel_com_uma_vela_so_sai_vazia():
    assert nz.price_rows(_janela("1mo", _vela(2026, 11, 13, 49.0))) == []


def test_normalize_all_carrega_a_marca():
    q = {**_mensal(_vela(2026, 8, 3, 50.0)), "currency": "BRL"}
    assert nz.normalize_all(q)["historical_prices"][0][nz.CHAVE_BARRA_AGREGADA]


class _ConnSemConsulta:
    def execute(self, *a, **k):  # pragma: no cover - não pode ser chamado
        pytest.fail("lote sem vela agregada não consulta o banco")


def test_lote_diario_nao_consulta_o_banco_e_sai_sem_marca():
    rows = [{"ticker": "ETFX11", "date": date(2026, 8, 3), "close": 1.0}]
    assert repo._sem_barra_que_pisa_no_diario(_ConnSemConsulta(), rows) == rows


# ── Com banco: armazém local, banco descartável ──────────────────────────────

_DDL = """
CREATE SCHEMA market;
CREATE TABLE market.historical_prices (
    ticker text, date date, open numeric, high numeric, low numeric,
    close numeric, adjusted_close numeric, volume bigint,
    UNIQUE (ticker, date));
"""


@pytest.fixture
def banco():
    try:
        from scripts.construir_memoria_mercado import warehouse_url
        url = warehouse_url()
    except Exception as erro:  # noqa: BLE001
        pytest.skip(f"sem armazem local ({erro})")
    nome = f"teste_barra_{uuid.uuid4().hex[:10]}"
    administrador = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with administrador.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{nome}"'))
    except Exception as erro:  # noqa: BLE001
        administrador.dispose()
        pytest.skip(f"armazem local nao respondeu ({erro})")
    engine = create_engine(url.rsplit("/", 1)[0] + f"/{nome}")
    with engine.begin() as conn:
        conn.exec_driver_sql(_DDL)
    repo.reset_db_cols_cache()
    try:
        yield engine
    finally:
        repo.reset_db_cols_cache()
        engine.dispose()
        with administrador.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)'))
        administrador.dispose()


def _gravar(engine, quote):
    with engine.begin() as conn:
        return repo.upsert(conn, "historical_prices", nz.price_rows(quote))


def _serie(engine):
    with engine.connect() as conn:
        return {d: (float(c), v) for d, c, v in conn.execute(text(
            "SELECT date, close, volume FROM market.historical_prices "
            "WHERE ticker = 'ETFX11' ORDER BY date")).fetchall()}


def _diario(*velas):
    return _mensal(*velas, intervalo="1d")


def test_vela_mensal_nao_pisa_no_pregao_do_dia_1(banco):
    _gravar(banco, _diario(_vela(2026, 8, 3, 435.83, 10), _vela(2026, 8, 4, 437.0, 12)))
    assert _gravar(banco, _mensal(_vela(2026, 8, 3, 449.35, 900))) == 0
    assert _serie(banco) == {date(2026, 8, 3): (435.83, 10), date(2026, 8, 4): (437.0, 12)}


def test_vela_mensal_preenche_so_o_mes_vazio(banco):
    _gravar(banco, _diario(_vela(2026, 8, 3, 435.83), _vela(2026, 8, 31, 449.35)))
    n = _gravar(banco, _mensal(_vela(2026, 7, 1, 420.0, 800), _vela(2026, 8, 3, 449.35, 900)))
    assert n == 1
    s = _serie(banco)
    assert s[date(2026, 7, 1)] == (420.0, 800)          # julho vazio: entra
    assert s[date(2026, 8, 3)] == (435.83, 100)        # agosto tem pregão: fica


def test_vela_mensal_atualiza_a_propria_vela_do_mes(banco):
    # mês só com a vela mensal gravada antes (histórico só mensal): o mês
    # corrente fecha, e a vela nova substitui a antiga
    _gravar(banco, _mensal(_vela(2026, 11, 3, 100.0, 300)))
    assert _gravar(banco, _mensal(_vela(2026, 11, 3, 104.0, 650))) == 1
    assert _serie(banco) == {date(2026, 11, 3): (104.0, 650)}


def test_pregao_diario_continua_atualizando_e_corrige_a_vela(banco):
    _gravar(banco, _mensal(_vela(2026, 8, 3, 449.35, 900)))
    _gravar(banco, _diario(_vela(2026, 8, 3, 435.83, 10)))
    assert _serie(banco) == {date(2026, 8, 3): (435.83, 10)}
    _gravar(banco, _diario(_vela(2026, 8, 3, 436.0, 11)))
    assert _serie(banco) == {date(2026, 8, 3): (436.0, 11)}


def test_mesmo_resultado_por_qualquer_caminho_que_grava_vela(banco):
    """``ingest_ticker``/``renormalize`` gravam ``normalize_all(...)``;
    ``ingest_benchmark``/``backfill_series`` gravam ``price_rows(...)``.
    Os dois lotes têm de dar a mesma série."""
    _gravar(banco, _diario(_vela(2026, 8, 3, 435.83, 10), _vela(2026, 8, 4, 437.0, 12)))
    q = _mensal(_vela(2026, 7, 1, 420.0, 800), _vela(2026, 8, 3, 449.35, 900))
    with banco.begin() as conn:
        repo.upsert(conn, "historical_prices", nz.normalize_all(q)["historical_prices"])
    via_normalize_all = _serie(banco)
    with banco.begin() as conn:
        conn.exec_driver_sql("DELETE FROM market.historical_prices WHERE date < '2026-08-01'")
    _gravar(banco, q)
    assert _serie(banco) == via_normalize_all == {
        date(2026, 7, 1): (420.0, 800), date(2026, 8, 3): (435.83, 10),
        date(2026, 8, 4): (437.0, 12)}


def test_mes_so_com_o_pregao_da_data_da_vela_recebe_a_vela(banco):
    """Limite aceito: a tabela não diz se a linha do dia 1 veio de vela ou de
    pregão. Se o mês só tem o pregão do dia 1, a série diária completa diz que
    foi o único pregão do mês, e a vela mensal tem os mesmos números. No mês
    corrente, a rotina diária seguinte regrava o dia 1 com o pregão."""
    _gravar(banco, _diario(_vela(2026, 11, 3, 100.0, 300)))
    assert _gravar(banco, _mensal(_vela(2026, 11, 3, 100.0, 300))) == 1
    _gravar(banco, _diario(_vela(2026, 11, 3, 100.5, 310), _vela(2026, 11, 4, 101.0, 20)))
    assert _serie(banco) == {date(2026, 11, 3): (100.5, 310), date(2026, 11, 4): (101.0, 20)}


def _semanal(*velas):
    return _mensal(*velas, intervalo="1wk")


def test_velas_semanais_do_mesmo_mes_nao_travam_a_seguinte(banco):
    """Achado do Codex no #808: com o corte por mês, as semanas de 03 e 10/08
    gravadas travavam a de 17/08 e a atualização das anteriores."""
    _gravar(banco, _semanal(_vela(2026, 8, 3, 100.0, 50), _vela(2026, 8, 10, 101.0, 60)))
    n = _gravar(banco, _semanal(_vela(2026, 8, 10, 102.0, 70), _vela(2026, 8, 17, 103.0, 80)))
    assert n == 2
    assert _serie(banco) == {date(2026, 8, 3): (100.0, 50), date(2026, 8, 10): (102.0, 70),
                             date(2026, 8, 17): (103.0, 80)}


def test_vela_semanal_nao_pisa_no_pregao_da_mesma_semana(banco):
    _gravar(banco, _diario(_vela(2026, 8, 10, 100.0, 5), _vela(2026, 8, 11, 100.5, 6)))
    n = _gravar(banco, _semanal(_vela(2026, 8, 10, 104.0, 40), _vela(2026, 8, 17, 105.0, 45)))
    assert n == 1                                        # só a semana vazia entra
    assert _serie(banco) == {date(2026, 8, 10): (100.0, 5), date(2026, 8, 11): (100.5, 6),
                             date(2026, 8, 17): (105.0, 45)}


def test_vela_trimestral_respeita_o_trimestre(banco):
    _gravar(banco, _diario(_vela(2026, 8, 3, 100.0, 5), _vela(2026, 9, 1, 101.0, 6)))
    n = _gravar(banco, _mensal(_vela(2026, 4, 1, 90.0, 900), _vela(2026, 7, 1, 99.0, 950),
                               intervalo="3mo"))
    assert n == 1                                        # 2º tri vazio; 3º tem pregão
    s = _serie(banco)
    assert s[date(2026, 4, 1)] == (90.0, 900) and date(2026, 7, 1) not in s


def test_coleta_anual_nao_grava_a_vela_cortada(banco):
    """Rota ``annual`` (range 1y, vela mensal) coletada em 13/12: a 1ª vela
    vem datada 13/12 do ano anterior com o fechamento do fim de dezembro.
    Num mês sem outra linha, a guarda do #808 deixava ela entrar e o preço do
    fim do mês ficava gravado no dia 13. Agora o mês fica vazio até chegar a
    vela inteira (coleta ``max``) ou o pregão diário."""
    q = {**_mensal(_vela(2025, 12, 13, 99.0, 900), _vela(2026, 1, 2, 50.0, 800)),
         "usedRange": "1y"}
    assert _gravar(banco, q) == 1
    assert _serie(banco) == {date(2026, 1, 2): (50.0, 800)}
    inteira = {**_mensal(_vela(2025, 12, 1, 99.0, 1500)), "usedRange": "max"}
    assert _gravar(banco, inteira) == 1
    assert date(2025, 12, 13) not in _serie(banco)
