"""Leituras sem Streamlit que a criação de carteira usa na web e no Streamlit:
composição de revisão, portão da Inteligência e resumo da carteira salva.
Dados sintéticos (USAA, USBB, USCC)."""
from __future__ import annotations

import inspect

import core.carteira_salva_resumo as cs
import core.portao_inteligencia_texto as pt
import core.revisao_carteira as rc


def test_revisao_kpis_e_ordem():
    result = {"allocated_weight": 0.6, "unallocated_weight": 0.4, "items": [
        {"ticker": "USBB", "weight": 0.3, "entry_score": 60.0, "quality": 2},
        {"ticker": "USAA", "weight": 0.3, "entry_score": 70.0, "quality": 5}]}
    k = rc.kpis(result)
    assert [c["valor"] for c in k] == ["60.0%", "40.0%", "65.0"]
    assert k[0]["detalhe"] == "2 ativos · maior peso 30.00%"
    assert [r["ticker"] for r in rc.ordenados(result["items"])] == ["USAA", "USBB"]
    assert rc.kpis({"items": []})[0]["detalhe"] == "nenhum ativo comporta os limites"


def test_revisao_linha_eua_usa_situacao_da_industria():
    linha = rc.linha_tabela({"ticker": "USAA", "weight": 0.05, "sector_group": "Tecnologia",
                             "entry_score": 70.0, "industry_group": "Software",
                             "situacao_grupo": "Indústria aprovada"})
    assert linha["Indústria"] == "Software"
    assert linha["Situação da indústria"] == "Indústria aprovada"
    assert rc.texto_score({"score_sem_par": True}) == "sem par comparável"


def test_portao_linhas_na_ordem_da_tela():
    log = {"vetados": [{"tk": "USAA", "segmento": "Software", "limite": "trocar",
                        "motivo": "alerta"}],
           "substituicoes": [{"entra": "USBB", "sai": "USAA", "segmento": "Software"}],
           "vagas_vazias": [{"sai": "USCC", "segmento": "Bancos"}],
           "indisponiveis": [{"tk": "USBB", "segmento": "Software", "erro": "timeout"}],
           "persistentes": []}
    linhas = pt.linhas(log, pt.GRUPO["us"])
    assert [linha["tipo"] for linha in linhas] == [
        "vetado", "substituicao", "vaga_vazia", "indisponivel"]
    assert "mesmo indústria" in linhas[2]["texto"]
    assert linhas[3]["detalhe"] == "Avaliação indisponível: timeout"
    assert pt.tem_conteudo(log) and pt.aberto(log)
    assert not pt.tem_conteudo({"vetados": []})


def test_design_do_portao_usa_o_core():
    import design.portao_inteligencia as d
    assert "portao_inteligencia_texto" in inspect.getsource(d)


def test_resumo_carteira_salva():
    assert cs.resumo_da_carteira_salva(None, ["USAA"]).startswith(
        "**Nenhuma carteira padrão salva.**")
    ativa = {"items": [{"symbol": "USAA"}, {"ticker": "usbb"}],
             "created_at": "2026-01-02T10:00:00"}
    igual = cs.resumo_da_carteira_salva(ativa, ["USAA", "USBB"])
    assert igual.endswith("Mesmos ativos da carteira acima.")
    difere = cs.resumo_da_carteira_salva(ativa, ["USAA", "USCC"])
    assert "(1 entram, 1 saem)" in difere
