"""Rótulo da fonte em prices_daily, dividends e splits (EUA).

Por que estes testes existem: até 07/12/2026 o repositório gravava
``source='fmp'`` fixo nas três tabelas. As 18,7 milhões de barras de
``market_us.prices_daily`` vinham do Yahoo (yfinance), não da FMP. Um rótulo
errado engana quem audita a procedência do preço e quem decide o que fazer
quando uma fonte falha.

Agora o rótulo sai do provedor que de fato baixou o dado, e o repositório não
aceita gravar sem dizê-lo (``source`` é argumento obrigatório, sem padrão que
possa repetir o defeito).
"""
from contextlib import contextmanager
from datetime import date

import pytest

from data_pipeline.us import ingest
from data_pipeline.us import repository as repo
from data_pipeline.us.ingest import CompositeProvider, fonte_de_mercado
from data_pipeline.us.prices_yf import YFinanceProvider
from data_pipeline.us.providers import FmpProvider


class _SemNome:
    """Provedor que não declara de onde vem."""


class _ComNome:
    def __init__(self, nome):
        self.source_name = nome


# ── fonte_de_mercado ──────────────────────────────────────────────────────

def test_padrao_de_producao_e_yahoo():
    """O provedor padrão (EDGAR + yfinance) tem de rotular o preço como yfinance."""
    prov = CompositeProvider(_ComNome("edgar"), YFinanceProvider())
    assert fonte_de_mercado(prov) == "yfinance"


def test_composto_rotula_pelo_lado_do_mercado_nao_pelo_nome_do_conjunto():
    """O conjunto se chama 'edgar+yfinance'; o preço é só do lado de mercado."""
    prov = CompositeProvider(_ComNome("edgar"), _ComNome("outra_fonte"))
    assert prov.source_name == "edgar+yfinance"
    assert fonte_de_mercado(prov) == "outra_fonte"


def test_fmp_continua_rotulada_fmp():
    assert fonte_de_mercado(FmpProvider.__new__(FmpProvider)) == "fmp"


def test_provedor_sem_nome_vira_desconhecida():
    assert fonte_de_mercado(_SemNome()) == ingest.FONTE_DESCONHECIDA == "desconhecida"


@pytest.mark.parametrize("nome", [None, "", "   "])
def test_nome_vazio_vira_desconhecida(nome):
    assert fonte_de_mercado(_ComNome(nome)) == "desconhecida"


def test_composto_com_mercado_sem_nome_vira_desconhecida():
    prov = CompositeProvider(_ComNome("edgar"), _SemNome())
    assert fonte_de_mercado(prov) == "desconhecida"


# ── Repositório: grava o rótulo recebido ──────────────────────────────────

@pytest.fixture
def gravadas(monkeypatch):
    saida: dict[str, list[dict]] = {}

    def _captura(conn, table, rows, conflict, update=None):
        saida.setdefault(table, []).extend(rows)
        return len(rows)

    monkeypatch.setattr(repo, "_exec_many", _captura)
    return saida


def test_tres_upserts_gravam_o_rotulo_recebido(gravadas):
    repo.upsert_prices_daily(None, "KO", [
        {"date": "2026-10-01", "close": 60.0, "adjClose": 60.0, "volume": 10}],
        source="yfinance")
    repo.upsert_dividends(None, "KO", [
        {"date": "2026-09-12", "dividend": 0.51}], source="yfinance")
    repo.upsert_splits(None, "KO", [
        {"date": "2012-08-13", "numerator": 2.0, "denominator": 1.0}],
        source="yfinance")

    for tabela in ("prices_daily", "dividends", "splits"):
        assert [r["source"] for r in gravadas[tabela]] == ["yfinance"], tabela


def test_upserts_nao_aceitam_chamada_sem_fonte():
    """Sem padrão: quem esquecer o rótulo leva erro, não um 'fmp' silencioso."""
    with pytest.raises(TypeError):
        repo.upsert_prices_daily(None, "KO", [])  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        repo.upsert_dividends(None, "KO", [])  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        repo.upsert_splits(None, "KO", [])  # type: ignore[call-arg]


# ── Ingestão: o rótulo do provedor chega às três gravações ────────────────

class _EngineFake:
    @contextmanager
    def begin(self):
        yield object()


class _Mercado:
    """Mercado de brinquedo: uma barra, um provento, um split."""

    def __init__(self, nome):
        self.source_name = nome

    def get_prices_daily(self, symbol, start=None, end=None):
        return [{"date": "2026-09-04", "close": 10.0, "adjClose": 10.0, "volume": 100}]

    def get_dividends(self, symbol, start=None, end=None):
        return [{"date": "2026-09-04", "dividend": 0.2}]

    def get_splits(self, symbol, start=None, end=None):
        return [{"date": "2026-09-04", "numerator": 2.0, "denominator": 1.0}]


@pytest.fixture
def fontes_recebidas(monkeypatch):
    recebidas: dict[str, set] = {}

    def _espiao(tabela):
        def _f(conn, sym, rows, *, source):
            recebidas.setdefault(tabela, set()).add(source)
            return len(rows)
        return _f

    monkeypatch.setattr(ingest.repo, "upsert_prices_daily", _espiao("prices"))
    monkeypatch.setattr(ingest.repo, "upsert_dividends", _espiao("dividends"))
    monkeypatch.setattr(ingest.repo, "upsert_splits", _espiao("splits"))
    monkeypatch.setattr(ingest.repo, "ajustados_guardados",
                        lambda conn, sym, desde: {})
    return recebidas


def test_passagem_diaria_passa_o_rotulo_do_provedor(fontes_recebidas):
    prov = CompositeProvider(_ComNome("edgar"), _Mercado("yfinance"))
    ingest.ingest_prices_only(prov, _EngineFake(), ["KO"],
                              desde={"KO": date(2026, 9, 4)})
    assert fontes_recebidas == {
        "prices": {"yfinance"}, "dividends": {"yfinance"}, "splits": {"yfinance"}}


def test_passagem_diaria_com_provedor_sem_nome_grava_desconhecida(fontes_recebidas):
    class _MercadoSemNome(_Mercado):
        def __init__(self):
            pass

    ingest.ingest_prices_only(_MercadoSemNome(), _EngineFake(), ["KO"],
                              desde={"KO": date(2026, 9, 4)})
    assert fontes_recebidas == {
        "prices": {"desconhecida"}, "dividends": {"desconhecida"},
        "splits": {"desconhecida"}}
