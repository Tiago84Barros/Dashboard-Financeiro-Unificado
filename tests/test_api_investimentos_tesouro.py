"""Payload da sub-aba Tesouro da Análise (API web, etapa 4e3b-1).

Dado sintético (repositório público). A equivalência view ↔ API é a do mesmo
núcleo: os goldens de ``test_investimentos_tesouro_tela.py`` prendem a view ao
núcleo, e aqui o payload é conferido contra o que o núcleo devolve.
"""
from __future__ import annotations

from datetime import date

import pytest

import api.investimentos_payload as ip
import core.investimentos_tesouro_tela as it


def _pos(ticker, mercado, custo, pct, classe="Tesouro Direto", cotacao_fonte="curva_tesouro"):
    return {"ticker": ticker, "classe": classe, "valor_mercado": mercado,
            "total_investido": custo, "pct_carteira": pct, "cotacao_fonte": cotacao_fonte}


_TESOUROS = [_pos("TIPCA2029", 1100.0, 1000.0, 11.0), _pos("TPRE2028", 900.0, 1000.0, 9.0),
             _pos("TESOURO", 300.0, 0.0, 3.0)]
_ACAO = _pos("AAAA3", 500.0, 400.0, 5.0, classe="Ações", cotacao_fonte=None)
_LINHA = {"ano": 2025, "selic": 10.5, "ipca": 4.0, "juros_real_ex_ante": 6.25, "cambio": 5.5}
_MACRO = {"atual": _LINHA, "anos": [{**_LINHA, "ano": 2024}, _LINHA], "fonte": "public.macro"}


def _falsos(monkeypatch, *, posicoes=None, painel=False, macro=None):
    pos = [_ACAO, *_TESOUROS] if posicoes is None else posicoes
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": pos, "data_source": "real"})

    def decide():
        if isinstance(painel, Exception):
            raise painel
        return painel

    def conjuntura():
        if isinstance(macro, Exception):
            raise macro
        return _MACRO if macro is None else macro

    monkeypatch.setattr(ip, "_painel_tesouro_aplica", decide)
    monkeypatch.setattr(ip.pdba, "analise_tesouro_db", conjuntura)


def test_sem_titulos(monkeypatch):
    _falsos(monkeypatch, posicoes=[_ACAO])
    assert ip.montar_analise_tesouro() == {
        "tem_titulos": False, "mensagem": it.TEXTO_SEM_TITULOS, "avisos": [], "detalhes": []}


def test_carteira_com_erro_vira_503(monkeypatch):
    monkeypatch.setattr(ip, "get_carteira", lambda: {"data_source": "error"})
    with pytest.raises(ip.TelaIndisponivel):
        ip.montar_analise_tesouro()


def test_caminho_sem_marcacao_usa_o_nucleo(monkeypatch):
    _falsos(monkeypatch)
    out = ip.montar_analise_tesouro()
    ano = date.today().year
    assert set(out) == {"tem_titulos", "painel_venda", "nota_painel", "pobre", "medias",
                        "conjuntura", "nota_chat", "avisos", "detalhes"}
    assert out["painel_venda"] is False and out["nota_painel"] is None
    k = it.montar_kpis_tesouro(_TESOUROS)
    assert out["pobre"] == ip._json_seguro({
        "titulo": k["titulo"], "subtitulo": k["subtitulo"], "kpis": k["kpis"],
        "alerta": it.ALERTA_SEM_MTM, "titulo_cards": it.TITULO_CARDS,
        "cards": it.montar_cards_titulos(_TESOUROS, {}, tem_mtm=False, ano_atual=ano),
        "nota_cards": it.NOTA_CARDS})
    medias = it.montar_medias_tesouro(_TESOUROS, ano)
    assert out["medias"] == ip._json_seguro(
        {c: medias[c] for c in ("titulo", "nota", "cards", "composicao")})
    conj = it.montar_conjuntura(_MACRO)
    assert out["conjuntura"] == ip._json_seguro({c: v for c, v in conj.items() if c != "lacunas"})
    assert out["nota_chat"] == it.NOTA_CHAT
    # Mesma ordem do Streamlit: aviso do caminho, lacunas das médias, conjuntura.
    assert out["avisos"] == [it.AVISO_SEM_MTM,
                             "Parte do valor está em títulos sem ano identificável no código "
                             "e ficou fora do prazo médio."]
    assert out["detalhes"][0] == it.DETALHE_MTM
    assert [d for d in out["detalhes"][1:]] == [
        lac["texto"] for lac in medias["lacunas"] + conj["lacunas"] if lac["tipo"] == "detalhe"]


def test_painel_aplicavel_so_avisa_que_esta_no_streamlit(monkeypatch):
    _falsos(monkeypatch, painel=True)
    out = ip.montar_analise_tesouro()
    assert out["painel_venda"] is True
    assert out["nota_painel"] == it.NOTA_PAINEL
    assert out["pobre"] is None
    assert it.AVISO_SEM_MTM not in out["avisos"]
    assert it.DETALHE_MTM not in out["detalhes"]
    assert out["medias"]["titulo"] == it.TITULO_MEDIAS


def test_decisao_do_painel_que_falha_cai_no_caminho_sem_marcacao(monkeypatch):
    _falsos(monkeypatch, painel=RuntimeError("banco"))
    out = ip.montar_analise_tesouro()
    assert out["painel_venda"] is False and out["pobre"] is not None
    assert out["avisos"][0] == "Fonte indisponível: lotes do Tesouro (RuntimeError)."


def test_lotes_ilegiveis_viram_aviso_de_fonte_e_nao_ausencia(monkeypatch):
    """Do leitor real até o aviso: a falha anotada no diagnóstico chega à tela."""
    from core import tesouro_posicao

    _falsos(monkeypatch)
    monkeypatch.setattr(ip, "_painel_tesouro_aplica",
                        lambda: it.painel_venda_aplica(object(), "dono"))

    def carregar(engine, owner, diagnostico=None):
        diagnostico.setdefault("falhas", []).append("lotes do Extrato Analítico: OperationalError")
        return []

    monkeypatch.setattr(tesouro_posicao, "carregar_titulos", carregar)
    out = ip.montar_analise_tesouro()
    assert out["painel_venda"] is False and out["pobre"] is not None
    assert out["avisos"][0] == "Fonte indisponível: lotes do Tesouro (LotesDoTesouroIlegiveis)."


def test_conjuntura_que_levanta_vira_aviso_e_some(monkeypatch):
    _falsos(monkeypatch, macro=RuntimeError("banco"))
    out = ip.montar_analise_tesouro()
    assert out["conjuntura"] is None
    assert "Fonte indisponível: conjuntura (RuntimeError)." in out["avisos"]


def test_conjuntura_com_erro_mostra_o_erro_e_nomeia_a_causa(monkeypatch):
    _falsos(monkeypatch, macro={"erro": "Banco sem a tabela de macro."})
    out = ip.montar_analise_tesouro()
    assert out["conjuntura"]["erro"] == it.ERRO_CONJUNTURA
    assert out["conjuntura"]["cards"] == []
    assert "Banco sem a tabela de macro." in out["avisos"]


def test_conjuntura_vazia_nao_aparece(monkeypatch):
    _falsos(monkeypatch, macro={})
    assert ip.montar_analise_tesouro()["conjuntura"] is None


def test_decisao_do_painel_usa_engine_e_dono(monkeypatch):
    vistos = []
    monkeypatch.setattr(ip, "get_engine", lambda: "engine")
    monkeypatch.setattr(ip.settings, "OWNER_USER_ID", "dono", raising=False)
    monkeypatch.setattr(it, "painel_venda_aplica", lambda e, o: vistos.append((e, o)) or True)
    assert ip._painel_tesouro_aplica() is True
    assert vistos == [("engine", "dono")]
