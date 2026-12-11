"""Faixa fechada de anos no COTAHIST de FII (historico antigo, 2002 a 2009).

A carga do historico antigo pede `first_year` e `last_year`. Ela precisa:

* baixar so os anos pedidos, sem tocar o ano corrente nem os de 2010 em diante;
* nao duplicar nada ao rodar de novo;
* nao mexer nas linhas que ja estavam no banco.

Usa o mesmo banco descartavel do armazem local de `test_fii_b3_history_frescor`;
sem armazem de pe, os testes sao pulados.
"""
import io
import zipfile

from sqlalchemy import text

from data_pipeline.market import fii_b3_history as fbh
from tests.test_fii_b3_history_frescor import _linha, banco  # noqa: F401


def _zip_do_ano(ano: int, *datas: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as compactado:
        compactado.writestr(f"COTAHIST_A{ano}.TXT",
                            "\n".join(_linha("TEST11", d) for d in datas))
    return buffer.getvalue()


def _servir_por_ano(monkeypatch, datas_por_ano: dict[int, tuple[str, ...]]) -> list[int]:
    pedidos: list[int] = []

    def fetch(year, timeout=180):
        pedidos.append(year)
        return _zip_do_ano(year, *datas_por_ano[year]), "https://teste/COTAHIST", {}

    monkeypatch.setattr(fbh, "fetch_year", fetch)
    return pedidos


def test_faixa_baixa_so_os_anos_pedidos(banco, monkeypatch):  # noqa: F811
    pedidos = _servir_por_ano(monkeypatch, {
        2008: ("20080102", "20080103"), 2009: ("20090105",)})
    relatorio = fbh.ingest_b3_history(first_year=2008, last_year=2009)
    assert relatorio["status"] == "completed"
    assert pedidos == [2008, 2009]
    with banco.connect() as conn:
        anos = conn.execute(text("""
            SELECT extract(year FROM trade_date)::int, count(*)
            FROM market.fii_b3_security_history GROUP BY 1 ORDER BY 1
        """)).all()
    assert [tuple(a) for a in anos] == [(2008, 2), (2009, 1)]


def test_faixa_repetida_nao_duplica_nem_baixa_de_novo(banco, monkeypatch):  # noqa: F811
    pedidos = _servir_por_ano(monkeypatch, {2009: ("20090105", "20090106")})
    fbh.ingest_b3_history(first_year=2009, last_year=2009)
    fbh.ingest_b3_history(first_year=2009, last_year=2009)
    with banco.connect() as conn:
        linhas, pares = conn.execute(text("""
            SELECT count(*), count(DISTINCT (ticker, trade_date))
            FROM market.fii_b3_security_history""")).one()
    assert (linhas, pares) == (2, 2)
    # Ano fechado ja carregado nao e baixado outra vez.
    assert pedidos == [2009]


def test_faixa_nao_altera_linhas_de_outros_anos(banco, monkeypatch):  # noqa: F811
    _servir_por_ano(monkeypatch, {2012: ("20120102",), 2009: ("20090105",)})
    fbh.ingest_b3_history(first_year=2012, last_year=2012)
    with banco.connect() as conn:
        antes = conn.execute(text("""
            SELECT ticker, trade_date, close, archive_sha256
            FROM market.fii_b3_security_history""")).all()
    fbh.ingest_b3_history(first_year=2009, last_year=2009)
    with banco.connect() as conn:
        depois = conn.execute(text("""
            SELECT ticker, trade_date, close, archive_sha256
            FROM market.fii_b3_security_history
            WHERE trade_date >= '2012-01-01'""")).all()
    assert [tuple(r) for r in depois] == [tuple(r) for r in antes]
