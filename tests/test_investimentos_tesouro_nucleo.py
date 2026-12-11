"""Núcleo da sub-aba Tesouro (core/investimentos_tesouro_tela.py), sem Streamlit."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from core import investimentos_tesouro_tela as it


def _pos(ticker, mercado, custo, pct, classe="Tesouro Direto", cotacao_fonte=None):
    return {"ticker": ticker, "classe": classe, "valor_mercado": mercado,
            "total_investido": custo, "pct_carteira": pct, "cotacao_fonte": cotacao_fonte}


_IPCA = _pos("TIPCA2029", 1100.0, 1000.0, 11.0, cotacao_fonte="curva_tesouro")
_PRE = _pos("TPRE2028", 900.0, 1000.0, 9.0, cotacao_fonte="curva_tesouro")
_SEM_ANO = _pos("TESOURO", 300.0, 0.0, 3.0)


def test_nucleo_sem_streamlit():
    codigo = ("import sys, core.investimentos_tesouro_tela; "
              "sys.exit(1 if 'streamlit' in sys.modules else 0)")
    raiz = Path(__file__).resolve().parent.parent
    assert subprocess.run([sys.executable, "-c", codigo], cwd=raiz).returncode == 0
    assert "streamlit" not in Path(it.__file__).read_text("utf-8")


def test_posicoes_tesouro_filtra_pela_classe():
    acao = _pos("AAAA3", 100.0, 100.0, 1.0, classe="Ações")
    sem_classe = {"ticker": "BBBB4", "classe": None}
    assert it.posicoes_tesouro([acao, _IPCA, sem_classe, _PRE]) == [_IPCA, _PRE]


def test_kpis_tons_e_valores():
    bloco = it.montar_kpis_tesouro([_IPCA, _PRE])
    assert bloco["titulo"] == it.TITULO_KPIS
    assert [k["id"] for k in bloco["kpis"]] == ["valor_mercado", "custo", "resultado", "retorno"]
    assert [k["tom"] for k in bloco["kpis"]] == ["texto", "info", "positivo", "positivo"]
    assert bloco["kpis"][3]["valor"] == "+0.00%"


def test_kpis_sem_custo_retorno_indisponivel_e_neutro():
    bloco = it.montar_kpis_tesouro([_SEM_ANO])
    retorno = bloco["kpis"][3]
    assert retorno["valor"] == "Indisponível"
    assert retorno["tom"] == "neutro"
    assert bloco["kpis"][2]["tom"] == "positivo"


def test_kpis_resultado_negativo():
    bloco = it.montar_kpis_tesouro([_PRE])
    assert bloco["kpis"][2]["tom"] == "negativo"
    assert bloco["kpis"][2]["valor"].startswith("-") or "-" in bloco["kpis"][2]["valor"]
    assert bloco["kpis"][3]["valor"] == "-10.00%"


def test_cards_ordenados_pelo_retorno_e_sem_celula_de_marcacao():
    cards = it.montar_cards_titulos([_PRE, _IPCA], {}, tem_mtm=False, ano_atual=2026)
    assert [c["ticker"] for c in cards] == ["TIPCA2029", "TPRE2028"]
    assert [c["rotulo"] for c in cards[0]["celulas"]] == [
        "CUSTO", "MERCADO", "RESULTADO R$", "% NA CARTEIRA"]
    assert cards[0]["retorno"] == "+10.00%"
    assert cards[1]["celulas"][2]["tom"] == "negativo"
    assert cards[0]["sub"] == "TIPCA2029 · Vencimento 2029 (3 anos a frente)"


def test_cards_com_marcacao():
    cards = it.montar_cards_titulos([_IPCA, _PRE], {"TIPCA2029": 0.05}, tem_mtm=True,
                                    ano_atual=2026)
    marc = {c["ticker"]: c["celulas"][-1] for c in cards}
    assert marc["TIPCA2029"] == {"rotulo": "MARCAÇÃO", "valor": "+5.00%", "tom": "positivo"}
    assert marc["TPRE2028"] == {"rotulo": "MARCAÇÃO", "valor": "—", "tom": "neutro"}


@pytest.mark.parametrize("ticker,esperado", [
    ("TIPCA2027", "Vencimento 2027 (1 ano a frente)"),
    ("TIPCA2026", "Vencimento 2026 (este ano)"),
    ("TIPCA2024", "Vencimento em 2024 já ocorreu"),
    ("TESOURO", "Data de referência não identificada"),
])
def test_prazo_dos_cards(ticker, esperado):
    card = it.montar_cards_titulos([_pos(ticker, 100.0, 100.0, 1.0)], {}, tem_mtm=False,
                                   ano_atual=2026)[0]
    assert card["sub"] == f"{ticker} · {esperado}"


def test_lacunas_sem_mtm():
    aviso, detalhe = it.lacunas_sem_mtm()
    assert (aviso["tipo"], aviso["codigo"]) == ("aviso", it.CODIGO_SEM_MTM)
    assert (detalhe["tipo"], detalhe["codigo"]) == ("detalhe", it.CODIGO_DETALHE_MTM)


def test_medias_lacunas_na_ordem():
    medias = it.montar_medias_tesouro([_IPCA, _PRE, _SEM_ANO], 2026)
    assert [c["tom"] for c in medias["cards"]] == ["texto", "texto", "positivo", "info"]
    assert [x["codigo"] for x in medias["lacunas"]] == [
        "carteira.tesouro_prazo_cobertura", "tela.carteira.tesouro_titulo_sem_ano",
        "carteira.tesouro_valor_de_mercado"]
    assert medias["composicao"].startswith("Composição por indexador: ")


def test_medias_vazio():
    medias = it.montar_medias_tesouro([], 2026)
    assert medias["composicao"] is None
    assert [x["codigo"] for x in medias["lacunas"]] == ["carteira.tesouro_prazo_cobertura"]
    assert medias["cards"][3]["valor"] == "—"


def test_conjuntura_vazia_erro_e_serie():
    assert it.montar_conjuntura({}) is None
    erro = it.montar_conjuntura({"erro": "sem banco"})
    assert erro["erro"] == it.ERRO_CONJUNTURA and erro["cards"] == []
    assert erro["lacunas"][0]["codigo"] == "tela.carteira.db_macro_indisponivel"
    linha = {"ano": 2025, "selic": 10.5, "ipca": None, "juros_real_ex_ante": 6.25,
             "cambio": 5.5}
    um = it.montar_conjuntura({"atual": linha, "anos": [linha]})
    assert um["anos"] == []
    assert [c["valor"] for c in um["cards"]] == ["10.50", "—", "6.25", "5.50"]
    assert um["lacunas"][0]["texto"].startswith("Fonte: public.macro.")
    dois = it.montar_conjuntura({"atual": linha, "anos": [linha, {**linha, "ano": 2024}],
                                 "fonte": "public.macro (Supabase)"})
    assert len(dois["anos"]) == 2
    assert "public.macro (Supabase)" in dois["lacunas"][0]["texto"]


def test_painel_venda_aplica_sem_engine_ou_dono_nao_consulta(monkeypatch):
    from core import tesouro_posicao

    def explode(*a, **k):
        raise AssertionError("não devia consultar")

    monkeypatch.setattr(tesouro_posicao, "carregar_titulos", explode)
    assert it.painel_venda_aplica(None, "dono") is False
    assert it.painel_venda_aplica(object(), None) is False


def test_painel_venda_aplica_segue_os_lotes(monkeypatch):
    from core import tesouro_posicao

    monkeypatch.setattr(tesouro_posicao, "carregar_titulos", lambda *a, **k: [])
    assert it.painel_venda_aplica(object(), "dono") is False
    monkeypatch.setattr(tesouro_posicao, "carregar_titulos", lambda *a, **k: [{"lote": 1}])
    assert it.painel_venda_aplica(object(), "dono") is True


def _carregar_com_falha(lotes):
    def carregar(engine, owner, diagnostico=None):
        if diagnostico is not None:
            diagnostico.setdefault("falhas", []).append(
                "lotes do Extrato Analítico: OperationalError")
        return lotes
    return carregar


def test_painel_venda_aplica_leitura_que_falhou_nao_vira_ausencia(monkeypatch):
    """Lista vazia com falha é "não consegui ler", nunca "não há lotes"."""
    from core import tesouro_posicao

    monkeypatch.setattr(tesouro_posicao, "carregar_titulos", _carregar_com_falha([]))
    with pytest.raises(it.LotesDoTesouroIlegiveis, match="OperationalError"):
        it.painel_venda_aplica(object(), "dono")


def test_painel_venda_aplica_com_lotes_apesar_da_falha_segue_aplicavel(monkeypatch):
    """A Movimentação remontou os lotes: o painel abre, como no Streamlit."""
    from core import tesouro_posicao

    monkeypatch.setattr(tesouro_posicao, "carregar_titulos",
                        _carregar_com_falha([{"lote": 1}]))
    assert it.painel_venda_aplica(object(), "dono") is True
