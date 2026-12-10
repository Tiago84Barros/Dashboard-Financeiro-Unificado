"""Montador da aba IPCA Pessoal v2 (``montar_ipca_pessoal_v2``).

Só dado sintético. O catálogo e a leitura da cesta, no módulo da API, são trocados; nada
toca banco nem rede. As contas moram em ``core.ipca_pessoal_v2`` (testadas lá); aqui se
confere o que o montador junta, os estados e o contrato.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

import api.controle_financeiro_payload as cf
from api.comum import TelaIndisponivel
from core.ipca_pessoal_v2 import PREREGISTRO_IDENTIDADE, calcular_laspeyres, painel
from core.ipca_pessoal_v2.catalogo import CatalogoIpca
from tests.test_ipca_pessoal_v2_painel import _catalogo, _snapshot

BASE, JAN, FEV = date(2021, 12, 1), date(2022, 1, 1), date(2022, 2, 1)


def _cat(v104_jan="2,00", v105_jan="2,00", v104_fev="3,00", v105_fev="3,00"):
    return _catalogo(
        (BASE, "0,35", "0,10", "0,20"),
        (JAN, "1,00", v104_jan, v105_jan),
        (FEV, "2,00", v104_fev, v105_fev),
    )


def _chaves(obj) -> set[str]:
    """Todas as chaves de dicionário do JSON, em qualquer profundidade."""
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _chaves(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _chaves(v)}
    return set()


@pytest.fixture
def ambiente(monkeypatch):
    """Catálogo sintético + cesta; devolve o dict para os testes trocarem as peças."""
    cat = _cat()
    est = {"catalogo": cat, "cestas": [_snapshot(cat, BASE, JAN)]}

    def le_cestas(user_id):
        r = est["cestas"]
        if isinstance(r, Exception):
            raise r
        return r

    def le_catalogo():
        c = est["catalogo"]
        if isinstance(c, Exception):
            raise c
        return c

    monkeypatch.setattr(cf, "catalogo_publicado_estrito", le_catalogo)
    monkeypatch.setattr(cf, "cestas_do_dono_estrito", le_cestas)
    monkeypatch.setattr(cf.settings, "MOCK_MODE", False)
    return est


def test_ok_traz_janela_serie_e_cesta_sem_pesos(ambiente):
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "ok" and r["mensagem"] is None
    # A janela começa na vigência (primeiro mês que entra no acumulado), não no mês-base.
    assert r["janela"] == {"inicio": "2022-01-01", "fim": "2022-02-01"}
    assert len(r["serie"]) == 2
    assert r["cesta"] == {
        "base": "2021-12-01", "valid_from": "2022-01-01",
        "criada_em": ambiente["cestas"][0].created_at.isoformat(), "n_subitens": 2}
    # A chave "pesos" não aparece em lugar nenhum (a palavra existe no texto da explicação, por isso a
    # conferência é pelas chaves do JSON, não pelo texto).
    assert "pesos" not in _chaves(r)


def test_equivale_ao_nucleo(ambiente):
    cat, snap = ambiente["catalogo"], ambiente["cestas"][0]
    esperado = calcular_laspeyres(
        catalogo=painel.catalogo_do_calculo(cat, snap), snapshot=snap,
        serie_variacoes=painel.serie_variacoes(cat), fim=max(cat.competencias()))
    oficial = painel.acumulado_oficial(cat, [p.competencia for p in esperado.pontos])
    r = cf.montar_ipca_pessoal_v2()
    assert len(r["serie"]) == len(esperado.pontos)
    for linha, ponto in zip(r["serie"], esperado.pontos):
        assert linha["competencia"] == ponto.competencia.isoformat()
        assert linha["pessoal"] == pytest.approx(float(ponto.acumulado))
    assert r["kpis"]["pessoal"]["valor"] == pytest.approx(float(esperado.pontos[-1].acumulado))
    assert r["kpis"]["oficial"]["valor"] == pytest.approx(float(oficial))
    assert r["kpis"]["diferenca"]["valor"] == pytest.approx(float(esperado.pontos[-1].acumulado - oficial))
    assert r["serie"][-1]["oficial"] == pytest.approx(float(oficial))


def test_vigencia_depois_do_mes_seguinte_ao_base_comeca_a_janela_na_vigencia(ambiente):
    """Cesta real: vigência >= base+2. O acumulado e a janela começam na vigência."""
    ambiente["cestas"] = [_snapshot(ambiente["catalogo"], BASE, FEV)]
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "ok"
    assert r["janela"] == {"inicio": "2022-02-01", "fim": "2022-02-01"}
    assert [linha["competencia"] for linha in r["serie"]] == ["2022-02-01"]
    assert r["kpis"]["oficial"]["valor"] == pytest.approx(0.02)


def test_erro_na_linha_oficial_vira_tela_indisponivel(ambiente, monkeypatch):
    def quebra(*_a, **_k):
        raise ValueError("detalhe interno")

    monkeypatch.setattr(cf, "resumo_do_resultado", quebra)
    with pytest.raises(TelaIndisponivel):
        cf.montar_ipca_pessoal_v2()


def test_oficial_a_mao(ambiente):
    r = cf.montar_ipca_pessoal_v2()
    assert r["kpis"]["oficial"]["valor"] == pytest.approx(1.01 * 1.02 - 1)  # 3,02%
    assert r["serie"][0]["oficial"] == pytest.approx(0.01)


def test_tom_da_diferenca_alerta_quando_a_cesta_corre_acima(ambiente):
    ambiente["catalogo"] = _cat("5,00", "5,00", "5,00", "5,00")
    ambiente["cestas"] = [_snapshot(ambiente["catalogo"], BASE, JAN)]
    r = cf.montar_ipca_pessoal_v2()
    assert r["kpis"]["diferenca"]["valor"] > 0
    assert r["kpis"]["diferenca"]["tom"] == "alerta"


def test_tom_da_diferenca_positivo_quando_a_cesta_corre_abaixo_ou_igual(ambiente):
    ambiente["catalogo"] = _cat("0,10", "0,10", "0,10", "0,10")
    ambiente["cestas"] = [_snapshot(ambiente["catalogo"], BASE, JAN)]
    r = cf.montar_ipca_pessoal_v2()
    assert r["kpis"]["diferenca"]["valor"] < 0
    assert r["kpis"]["diferenca"]["tom"] == "positivo"


def test_tom_da_diferenca_funcao():
    assert cf._tom_diferenca(None) == "info"
    assert cf._tom_diferenca(0.0) == "positivo"
    assert cf._tom_diferenca(0.001) == "alerta"
    assert cf._tom_diferenca(-0.001) == "positivo"


def test_modo_demonstracao_nao_le_a_cesta(ambiente, monkeypatch):
    def nao_deve_ser_chamado(_uid):
        raise AssertionError("não pode ler cesta em modo demonstração")

    monkeypatch.setattr(cf.settings, "MOCK_MODE", True)
    monkeypatch.setattr(cf, "cestas_do_dono_estrito", nao_deve_ser_chamado)
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "sem_cesta"
    assert r["meta"] == cf._meta_fonte("mock")
    assert r["kpis"] is None and r["cesta"] is None


def test_leitura_da_cesta_falhando_nao_vira_sem_cesta(ambiente):
    ambiente["cestas"] = RuntimeError("senha=segredo")
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "cesta_indisponivel"
    assert r["mensagem"]["tom"] == "alerta"
    assert r["cesta"] is None and r["kpis"] is None
    assert "segredo" not in json.dumps(r)


def test_lista_vazia_e_sem_cesta(ambiente):
    ambiente["cestas"] = []
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "sem_cesta"
    assert r["mensagem"] == {"texto": cf.MSG_IPCA_SEM_CESTA, "tom": "info"}
    assert r["cesta"] is None and r["kpis"] is None


def test_catalogo_diferente(ambiente):
    antigo = _cat()
    ambiente["catalogo"] = _catalogo(
        (BASE, "9,99", "0,10", "0,20"), (JAN, "1,00", "2,00", "2,00"), (FEV, "2,00", "3,00", "3,00"))
    ambiente["cestas"] = [_snapshot(antigo, BASE, JAN)]
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "catalogo_diferente"
    assert r["cesta"] is not None and r["kpis"] is None and r["serie"] == []
    assert r["mensagem"]["tom"] == "alerta"


def test_aguardando_ibge(ambiente):
    so_base = _catalogo((BASE, "0,35", "0,10", "0,20"))
    ambiente["catalogo"] = so_base
    ambiente["cestas"] = [_snapshot(so_base, BASE, JAN)]
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "aguardando_ibge"
    assert "01/2022" in r["mensagem"]["texto"] and "12/2021" in r["mensagem"]["texto"]
    assert r["mensagem"]["tom"] == "info"
    assert r["kpis"] is None and r["janela"] is None and r["cesta"] is not None


def test_erro_no_calculo_vira_tela_indisponivel_sem_detalhe(ambiente, monkeypatch):
    def quebra(**_k):
        raise ValueError("detalhe interno")

    monkeypatch.setattr(cf, "calcular_laspeyres", quebra)
    with pytest.raises(TelaIndisponivel) as exc:
        cf.montar_ipca_pessoal_v2()
    assert str(exc.value) == cf.IPCA_V2_INDISPONIVEL and "detalhe" not in str(exc.value)


def test_resultado_sem_pontos(ambiente, monkeypatch):
    real = calcular_laspeyres

    def sem_pontos(**k):
        from dataclasses import replace
        return replace(real(**k), pontos=())

    monkeypatch.setattr(cf, "calcular_laspeyres", sem_pontos)
    r = cf.montar_ipca_pessoal_v2()
    assert r["estado"] == "sem_pontos" and r["mensagem"]["tom"] == "alerta"
    assert r["kpis"] is None


def test_catalogo_ausente_ou_vazio_vira_tela_indisponivel(ambiente):
    ambiente["catalogo"] = FileNotFoundError("sem arquivo")
    with pytest.raises(TelaIndisponivel):
        cf.montar_ipca_pessoal_v2()
    ambiente["catalogo"] = CatalogoIpca(itens={})
    with pytest.raises(TelaIndisponivel):
        cf.montar_ipca_pessoal_v2()


def test_textos_e_metadados(ambiente):
    r = cf.montar_ipca_pessoal_v2()
    assert r["aviso_beta"] == painel.AVISO_BETA
    assert r["explicacao"] == painel.EXPLICACAO_3_DEGRAUS
    assert r["preregistro"] == dict(PREREGISTRO_IDENTIDADE)
    assert r["preregistro"]["mes_base"] == "2021-12"
    assert r["ultimo_ibge"] == "2022-02-01"
    assert r["meta"] == cf._meta_fonte("real")


def test_resposta_serializa_em_json(ambiente):
    json.dumps(cf.montar_ipca_pessoal_v2())
