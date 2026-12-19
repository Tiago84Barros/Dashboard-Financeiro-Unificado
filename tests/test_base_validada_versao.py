"""Versão congelada e leitor único, sem banco (engine falso)."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date

import pandas as pd
import pytest

from core.base_validada import inventario
from core.base_validada import versao as V


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "DIR_VERSOES", tmp_path / "versoes")
    monkeypatch.setattr(V, "ARQ_VIGENTE", tmp_path / "VIGENTE")
    return tmp_path


CHECK_OK = [{"nome": "a", "status": "passou", "resumo": "ok"}]
TABELAS = {"market.historical_prices": {"fisica": "market.historical_prices",
                                        "filtro": "\"date\" <= DATE '2026-12-01'",
                                        "linhas": 10, "soma": "123"}}


def _gravar(nome="base_2026-12-01"):
    m = V.montar_manifesto(nome, date(2026, 12, 1), TABELAS, CHECK_OK, {})
    V.gravar(m)
    return m


def test_filtro_com_corte_e_exclusoes_escapadas():
    spec = inventario.POR_NOME["market.historical_prices"]
    f = V.filtro_de(spec, date(2026, 12, 1), [{"chave": "AB'C3"}, {"chave": "XPTO3"}])
    assert f == "\"date\" <= DATE '2026-12-01' AND \"ticker\" NOT IN ('AB''C3', 'XPTO3')"


def test_filtro_sem_chave_de_ativo_ignora_exclusoes():
    spec = inventario.POR_NOME["public.info_economica_mensal"]
    assert "NOT IN" not in V.filtro_de(spec, date(2026, 12, 1), [{"chave": "x"}])


def test_checagem_reprovada_bloqueia_o_congelamento():
    chk = CHECK_OK + [{"nome": "b", "status": "reprovou", "resumo": "x"}]
    with pytest.raises(V.BaseNaoValidada, match="b"):
        V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, chk, {})
    m = V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, chk, {},
                           aceites={"b": "avaliado pelo Tiago"})
    assert m["aceites"] == {"b": "avaliado pelo Tiago"}


def test_inconclusivo_tambem_bloqueia():
    chk = [{"nome": "c", "status": "inconclusivo", "resumo": "x"}]
    with pytest.raises(V.BaseNaoValidada):
        V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, chk, {})


def test_nome_invalido_recusado():
    with pytest.raises(ValueError):
        V.caminho("../fora")


def test_sem_versao_aprovada_o_estudo_falha(pasta):
    with pytest.raises(V.BaseNaoValidada, match="validar_base.py"):
        V.carregar()


def test_versao_nao_se_regrava(pasta):
    m = _gravar()
    assert V.carregar()["nome"] == "base_2026-12-01"
    with pytest.raises(V.BaseNaoValidada, match="já existe"):
        V.gravar(m)


class _Engine:
    @contextmanager
    def connect(self):
        yield object()


def _leitor(monkeypatch, medida):
    monkeypatch.setattr(V, "medir", lambda con, f, filtro: medida)
    lidos = []
    monkeypatch.setattr(pd, "read_sql", lambda sql, con, params=None: (
        lidos.append(str(sql)), pd.DataFrame({"x": [1, 2]}))[1])
    return V.LeitorBase(engine=_Engine()), lidos


def test_leitor_le_com_o_filtro_da_versao_e_carimba(pasta, monkeypatch):
    _gravar()
    base, lidos = _leitor(monkeypatch, (10, "123"))
    df = base.ler("market.historical_prices", ["ticker", "close"])
    assert len(df) == 2
    assert "DATE '2026-12-01'" in lidos[0]
    assert base.carimbo() == {"versao_base": "base_2026-12-01", "data_corte": "2026-12-01",
                              "tabelas_lidas": {"market.historical_prices": 2},
                              "aceites": {}}


def test_leitor_recusa_tabela_fora_da_versao(pasta, monkeypatch):
    _gravar()
    base, _ = _leitor(monkeypatch, (10, "123"))
    with pytest.raises(V.BaseNaoValidada, match="não está na versão"):
        base.ler("market_us.prices_daily")


def test_leitor_falha_se_o_dado_mudou(pasta, monkeypatch):
    _gravar()
    base, _ = _leitor(monkeypatch, (10, "999"))  # mesma contagem, linha reescrita
    with pytest.raises(V.BaseNaoValidada, match="mudou"):
        base.ler("market.historical_prices")


def test_leitor_recusa_coluna_com_sql(pasta, monkeypatch):
    _gravar()
    base, _ = _leitor(monkeypatch, (10, "123"))
    with pytest.raises(ValueError):
        base.ler("market.historical_prices", ["close; drop table x"])


def test_conferir_versao_serve_a_migracao(monkeypatch):
    medidas = iter([(10, "123"), (11, "5")])
    monkeypatch.setattr(V, "medir", lambda con, f, filtro: next(medidas))
    m = {"tabelas": {"a.a": {"fisica": "a.a", "filtro": "true", "linhas": 10, "soma": "123"},
                     "b.b": {"fisica": "b.b", "filtro": "true", "linhas": 10, "soma": "5"}}}
    out = V.conferir_versao(None, m)
    assert out["a.a"] == "ok" and out["b.b"].startswith("mudou")


def test_inventario_coerente():
    for t in inventario.TABELAS:
        assert V._IDENT_OK.match(t.nome), t.nome
        assert t.fonte and t.uso
    assert len(inventario.POR_NOME) == len(inventario.TABELAS)
