"""Dificuldade do app não aparece na tela: sai da resposta e vira lacuna."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import resposta_tela
from core import avisos_tela as at
from core.lacunas import painel

FONTE = "Fonte indisponível: histórico anual."
CONTEUDO = "Fundos que você tem e que estão fora da carteira-alvo ficam como estão."


@pytest.fixture
def registradas(monkeypatch):
    vistas: list[tuple[str, str]] = []
    monkeypatch.setattr(resposta_tela, "registrar_lacuna",
                        lambda fonte, codigo, texto, *, modulo: vistas.append((texto, modulo)))
    return vistas


@pytest.fixture
def cliente():
    app = FastAPI(default_response_class=resposta_tela.RespostaDaTela)
    app.add_middleware(resposta_tela.GuardaRota)

    corpo = {"avisos": [FONTE, CONTEUDO], "aviso_memoria": "Memória fora do ar.",
             "bloco": [{"aviso": "O quadro não pôde ser lido agora.", "avisos": []},
                       {"aviso": "Explicação fixa da conta."}], "valor": 1.5}

    @app.get("/api/fiis/{ticker}")
    def tela(ticker: str):
        return corpo

    @app.get("/api/configuracoes/importacao")
    def importacao():
        return corpo

    return TestClient(app)


def test_a_dificuldade_sai_da_tela_e_fica_registrada_com_a_rota(cliente, registradas):
    corpo = cliente.get("/api/fiis/AAAA11").json()
    assert corpo["avisos"] == [CONTEUDO]
    assert corpo["aviso_memoria"] is None
    assert [b["aviso"] for b in corpo["bloco"]] == [None, "Explicação fixa da conta."]
    assert corpo["valor"] == 1.5
    assert {t for t, _ in registradas} == {FONTE, "Memória fora do ar.",
                                          "O quadro não pôde ser lido agora."}
    assert {m for _, m in registradas} == {"/api/fiis/{ticker}"}


def test_configuracoes_mostra_o_retorno_da_importacao(cliente, registradas):
    assert cliente.get("/api/configuracoes/importacao").json()["avisos"] == [FONTE, CONTEUDO]
    assert registradas == []


def test_o_app_da_web_responde_por_essa_classe():
    from api.main import app

    assert app.router.default_response_class is resposta_tela.RespostaDaTela
    assert any(m.cls is resposta_tela.GuardaRota for m in app.user_middleware)


def test_aviso_que_ninguem_classificou_nasce_fora_da_tela():
    assert at.separar(["Um aviso novo qualquer"]) == ([], ["Um aviso novo qualquer"])


def test_item_em_dicionario_e_negrito_sao_lidos():
    item = {"codigo": "x", "texto": "O intervalo **atravessa o zero**."}
    assert at.separar([item]) == ([item], [])


def test_aviso_solto_em_dicionario_perde_o_texto_e_guarda_a_legenda():
    texto = "Carteira atual indisponível: não dá para separar."
    com = {"codigo": "x", "texto": texto, "legenda": "Mostrando todos os ativos."}
    corpo, fora = at.limpar({"a": {"aviso": com}, "b": {"aviso": {"codigo": "x", "texto": texto}}})
    assert corpo["a"]["aviso"] == {**com, "texto": None}
    assert corpo["b"]["aviso"] is None
    assert fora == [texto, texto]


def test_erro_que_a_tela_nao_mostra_e_registrado_e_segue_como_estado():
    corpo = {"dossie": {"erro": "Dossiê indisponível."}, "cadeia": {"erros": ["elo 3 quebrado"]},
             "acao": {"erro": "Valor inválido."}}
    limpo, fora = at.limpar(corpo)
    assert limpo == corpo
    assert fora == ["Dossiê indisponível.", "elo 3 quebrado"]
    assert at.limpar({"dossie": {"erro": None}, "cadeia": {"erros": []}})[1] == []


def test_decisao_do_motor_sobre_a_carteira_continua_na_tela():
    from core.b3_lider_selecao import texto_relaxada
    from core.fii_carteira_integrada import aviso_de_protecao_excedida
    from core.portfolio_constraints import project_class_capped, project_sector_capped
    avisos = [
        aviso_de_protecao_excedida({"protecao_excedida": [
            {"ticker": "EXEM11", "peso_final": 0.12, "teto_spec": 0.08}]}),
        texto_relaxada([{"tk": "EXEM3", "peso": 0.4}], ["ativo"]),
        *project_sector_capped({"A": 0.5, "B": 0.5}, {"A": "X", "B": "X"}, 0.5, 0.3)[1],
        *project_class_capped({"A": 0.9, "B": 0.1}, {"A": True, "B": False}, 0.3, 0.2)[1],
        "Teto por ativo ajustado de 5.0% para 10.0% para manter viabilidade.",
        "Teto por indústria inviável: mínimo matemático 50.0%.",
        "2 líder(es) reprovado(s) no piso de qualidade — 2 substituída(s) pelo próximo da mesma indústria.",
        "Nenhuma indústria aprovada: o piso de score de entrada está em 90 e a melhor alcança 70.0.",
    ]
    assert len(avisos) >= 8
    assert at.limpar({"avisos": avisos}) == ({"avisos": avisos}, [])
    # O teto que não pôde ser medido é dificuldade do app, não decisão.
    sem_dado = "Teto por gestora sem dados: a fonte não informa."
    assert at.limpar({"avisos": [sem_dado]}) == ({"avisos": []}, [sem_dado])


def test_inflacao_pessoal_so_perde_a_mensagem_que_e_dificuldade_do_app():
    from api import controle_financeiro_payload as cf

    for estado, texto in (("cesta_indisponivel", cf.MSG_IPCA_CESTA_INDISPONIVEL),
                          ("sem_pontos", cf.MSG_IPCA_SEM_PONTOS)):
        corpo = {"estado": estado, "mensagem": {"texto": texto, "tom": "alerta"}, "kpis": None}
        assert at.limpar(corpo) == ({"estado": estado, "mensagem": None, "kpis": None}, [texto])
    # O que a pessoa resolve, ou precisa saber, fica.
    for estado, texto in (("sem_cesta", cf.MSG_IPCA_SEM_CESTA),
                          ("catalogo_diferente", cf.MSG_IPCA_CATALOGO_DIFERENTE),
                          ("aguardando_ibge", "Cesta criada. Ela vale a partir de 01/2027.")):
        corpo = {"estado": estado, "mensagem": {"texto": texto, "tom": "info"}}
        assert at.limpar(corpo) == (corpo, [])


def test_a_resposta_original_nao_e_alterada():
    corpo = {"avisos": [FONTE]}
    at.limpar(corpo)
    assert corpo == {"avisos": [FONTE]}


def test_os_textos_do_nucleo_que_ficam_continuam_reconhecidos():
    from core.analise_empresa_eua import AVISO_DILUICAO
    from core.b3_aprovacao_segmento import AVISO_SAFRAS_SEM_APROVADOS
    from core.b3_nota_fatores_tela import AVISO_FILTRO_SEM_CARTEIRA
    from core.estrategia import encaixe_queda as eq

    for texto in (AVISO_DILUICAO, AVISO_SAFRAS_SEM_APROVADOS, AVISO_FILTRO_SEM_CARTEIRA,
                  *eq.AVISOS_FIXOS, eq.AVISO_CONCENTRACAO, eq.AVISO_NA_CURVA):
        assert at.e_conteudo(texto), texto


def test_restricoes_mostra_o_nome_da_tela_da_web():
    assert painel.tela_do_modulo("/api/fiis/{ticker}") == "Seleção de FIIs"
