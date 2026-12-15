"""🧭 Relatório do analista na API web. Dado sintético.

A regra do relatório é a de ``core.inteligencia_ativos.relatorio_analista``,
conferida em ``tests/test_relatorio_analista*.py``. Aqui se confere o caminho
da API: as três rotas, ticker inválido, ativo fora da vitrine, falha nomeada,
cache, o tom de cada bloco e o que a API não pode mostrar (limitações,
procedência, régua) nem fazer (gravar lacuna).
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.relatorio_analista as rel_api
from api.comum import TelaIndisponivel
from api.main import app
from core.inteligencia_ativos import avaliacao as av_
from core.inteligencia_ativos import relatorio_analista as ra
from core.inteligencia_ativos import veredito as vd
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")

_REF = " (fonte sintética, 2026)"


def _relatorio(ticker: str = "AAAA3", **mudancas) -> ra.RelatorioAnalista:
    base = dict(
        ticker=ticker, nome="EMPRESA TESTE", mercado="b3", moeda="R$",
        perfil="Régua sintética", limite=vd.REDUZIR,
        motivo_limite="dívida acima da régua" + _REF,
        leituras=(ra.Leitura("Qualidade", av_.ROTULO_LEITURA[av_.FORTE], 3, 1, "nota" + _REF),
                  ra.Leitura("Valuation", av_.ROTULO_LEITURA[av_.CARO], 0, 2),
                  ra.Leitura("Momento", av_.ROTULO_LEITURA[av_.JUSTO], 1, 1)),
        tese=("margem estável" + _REF,), riscos=("alavancagem alta",),
        contexto=(), faixas=(ra.FaixaImplicita(
            "pl", "P/L", "8,0x", "6,0x a 9,0x", "20 obs.", -25.0, 12.5,
            "lucro constante"),),
        gatilhos=(ra.Gatilho("Dívida/EBITDA", "acima de 3x elimina", "3,5x", True),
                  ra.Gatilho("ROE", "abaixo de 8% pede revisão", "7%", True, elimina=False),
                  ra.Gatilho("Margem", "abaixo de 5% elimina", "12%", False),
                  ra.Gatilho("Liquidez", "abaixo de 1 elimina", "—", None)),
        noticias=("notícia sintética",), limitacoes=("AAAA3: sem série longa",),
        resumo="resumo sintético", leitura_faixas="as faixas não se cruzam",
        procedencias=(_REF,),
    )
    base.update(mudancas)
    return ra.RelatorioAnalista(**base)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    rel_api._cache.clear()
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr("core.lacunas.registrar_limitacoes",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("grava")))
    yield
    rel_api._cache.clear()


def _sem_busca(monkeypatch, nome="EMPRESA TESTE", setor="Setor Teste"):
    chamadas = []

    def _nome(tk):
        chamadas.append(tk)
        return nome, setor
    for m in ("b3", "us", "fii"):
        monkeypatch.setitem(rel_api._NOME, m, _nome)
    return chamadas


def test_payload_mostra_o_que_a_tela_mostra_sem_procedencia_nem_limitacao(monkeypatch):
    _sem_busca(monkeypatch)
    recebidos = {}

    def _montar(tk, nome=None, setor=None, *, mercado="b3", **_):
        recebidos.update(tk=tk, nome=nome, setor=setor, mercado=mercado)
        return _relatorio(tk)
    monkeypatch.setattr(ra, "montar_relatorio", _montar)
    out = rel_api.montar("b3", "aaaa3")
    assert recebidos == {"tk": "AAAA3", "nome": "EMPRESA TESTE",
                         "setor": "Setor Teste", "mercado": "b3"}
    assert out["ticker"] == "AAAA3" and out["nome"] == "EMPRESA TESTE"
    assert out["limite"] == vd.REDUZIR and out["rotulo_limite"] == vd.ROTULO_LIMITE[vd.REDUZIR]
    assert (out["simbolo"], out["tom"]) == ("▼", "alerta")
    assert out["motivo"] == "dívida acima da régua"
    assert out["tese"] == ["margem estável"] and out["riscos"] == ["alavancagem alta"]
    assert [(x["simbolo"], x["tom"]) for x in out["leituras"]] == [
        ("▲", "positivo"), ("▼", "negativo"), ("●", "neutro")]
    assert out["leituras"][0]["nota"] == "nota" and out["leituras"][1]["nota"] is None
    faixa = out["faixas"][0]
    assert faixa["preco_min"] == ra.sinal_na_tela(-25.0)
    assert faixa["preco_min"].startswith("\u2212")
    assert faixa["preco_max"] == ra.sinal_na_tela(12.5)
    assert out["leitura_faixas"] == "as faixas não se cruzam"
    # Gatilho sem dado é limitação: não aparece. Os disparados vêm primeiro.
    assert [g["indicador"] for g in out["gatilhos"]] == ["Dívida/EBITDA", "ROE", "Margem"]
    assert [g["tom"] for g in out["gatilhos"]] == ["negativo", "alerta", "positivo"]
    assert out["tom_gatilhos"] == "negativo"
    texto = json.dumps(out, ensure_ascii=False)
    assert "fonte sintética" not in texto
    assert "sem série longa" not in texto and "Régua sintética" not in texto
    assert "resumo sintético" not in texto


def test_nome_igual_ao_ticker_nao_se_repete(monkeypatch):
    _sem_busca(monkeypatch, nome="AAAA3", setor="")
    monkeypatch.setattr(ra, "montar_relatorio",
                        lambda tk, nome=None, setor=None, **_: _relatorio(tk, nome=tk))
    assert rel_api.montar("b3", "AAAA3")["nome"] is None


def test_ticker_invalido_e_valueerror_e_rota_devolve_422(monkeypatch):
    chamadas = _sem_busca(monkeypatch)
    with pytest.raises(ValueError):
        rel_api.montar("b3", "!!")
    assert chamadas == []
    for url in ("/api/empresas-b3/empresa/@@/relatorio",
                "/api/empresas-americanas/empresa/@@/relatorio",
                "/api/fiis/relatorio/@@"):
        assert cliente.get(url).status_code == 422, url


def test_as_tres_rotas_levam_o_mercado_certo(monkeypatch):
    _sem_busca(monkeypatch)
    mercados = []

    def _montar(tk, nome=None, setor=None, *, mercado="b3", **_):
        mercados.append((mercado, tk))
        return _relatorio(tk, mercado=mercado)
    monkeypatch.setattr(ra, "montar_relatorio", _montar)
    for url in ("/api/empresas-b3/empresa/AAAA3/relatorio",
                "/api/empresas-americanas/empresa/USAA/relatorio",
                "/api/fiis/relatorio/CCCC11"):
        r = cliente.get(url)
        assert r.status_code == 200, url
    assert mercados == [("b3", "AAAA3"), ("us", "USAA"), ("fii", "CCCC11")]


def test_fora_da_vitrine_vira_503_com_a_mensagem_da_tela(monkeypatch):
    def _fora(tk):
        raise TelaIndisponivel(f"{tk} não está na vitrine.")
    monkeypatch.setitem(rel_api._NOME, "fii", _fora)
    monkeypatch.setattr(ra, "montar_relatorio",
                        lambda *a, **k: pytest.fail("não monta fora da vitrine"))
    r = cliente.get("/api/fiis/relatorio/DDDD11")
    assert r.status_code == 503
    assert r.json() == {"detail": "DDDD11 não está na vitrine."}


def test_falha_do_relatorio_e_nomeada_sem_detalhe_e_nao_fica_em_cache(monkeypatch):
    _sem_busca(monkeypatch)
    tentativas = []

    def _quebra(tk, *a, **k):
        tentativas.append(tk)
        raise RuntimeError("segredo interno do motor")
    monkeypatch.setattr(ra, "montar_relatorio", _quebra)
    r = cliente.get("/api/empresas-b3/empresa/AAAA3/relatorio")
    assert r.status_code == 503 and r.json() == {"detail": rel_api.FALHA}
    assert "segredo" not in r.text
    cliente.get("/api/empresas-b3/empresa/AAAA3/relatorio")
    assert tentativas == ["AAAA3", "AAAA3"]


def test_relatorio_fica_em_cache_por_mercado_e_ticker(monkeypatch):
    _sem_busca(monkeypatch)
    feitos = []

    def _montar(tk, *a, mercado="b3", **k):
        feitos.append((mercado, tk))
        return _relatorio(tk)
    monkeypatch.setattr(ra, "montar_relatorio", _montar)
    rel_api.montar("b3", "AAAA3")
    rel_api.montar("b3", "AAAA3")
    rel_api.montar("us", "USAA")
    assert feitos == [("b3", "AAAA3"), ("us", "USAA")]


def test_limite_livre_sem_disparo_tem_tom_positivo(monkeypatch):
    _sem_busca(monkeypatch)
    livre = _relatorio(limite=vd.LIVRE, motivo_limite="", gatilhos=(
        ra.Gatilho("Margem", "abaixo de 5% elimina", "12%", False),), leitura_faixas="")
    monkeypatch.setattr(ra, "montar_relatorio", lambda *a, **k: livre)
    out = rel_api.montar("b3", "AAAA3")
    assert (out["simbolo"], out["tom"]) == ("✓", "positivo")
    assert out["motivo"] is None and out["leitura_faixas"] is None
    assert out["tom_gatilhos"] == "positivo"


def test_modulo_nao_importa_streamlit_nem_views():
    import ast
    import pathlib

    arvore = ast.parse(pathlib.Path(rel_api.__file__).read_text(encoding="utf-8"))
    nomes = {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
    nomes |= {n.module or "" for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
    assert not any(n.startswith(("streamlit", "views", "design")) for n in nomes)


def test_todo_limite_tem_simbolo_tom_e_frase_e_web_e_streamlit_usam_os_mesmos():
    import design.relatorio_analista as tela

    assert set(ra.APARENCIA_LIMITE) == set(vd.ROTULO_LIMITE)
    for simbolo, tom, frase in ra.APARENCIA_LIMITE.values():
        assert simbolo and frase and tom in tela._COR_DO_TOM
    assert ra.aparencia_limite("desconhecido") == ("·", ra.NEUTRO_TOM, "")
    assert ra.sinal_na_tela(-3.0).startswith("−") and "-" not in ra.sinal_na_tela(-3.0)
