"""Payload da aba 🚀 Criação de Portfólio de Empresas B3 (etapa 6c1).

Só leitura. A regra mora em ``core.criacao_portfolio_b3``, a mesma que o
``render`` de ``views/portfolio_b3.py`` chama: os 26 controles, os perfis
medidos, o selo do perfil em uso e o quadro "Como os segmentos são aprovados".

Fica no Streamlit, por ora: o botão **Gerar portfólio B3** (a seleção e o
resultado chegam na etapa seguinte) e salvar a carteira-padrão (escrita).
O parecer qualitativo por IA fica desligado: a API nunca chama LLM. A API não
registra lacuna: o que o Streamlit manda para a aba Restrições vai aqui em
``detalhes``.
"""
from __future__ import annotations

from typing import Any, Mapping

import core.criacao_portfolio_b3 as cr
from api.empresas_b3_payload import MERCADO, _reserva, _selo, conferir_volta_do_armazem
from api.investimentos_payload import _json_seguro

TITULO = "🚀 Criação de Portfólio"
NOTA_STREAMLIT = ("Gerar o portfólio e salvar a carteira-padrão continuam no "
                  "modo legado (Streamlit), em Empresas B3 → 🚀 Criação de Portfólio. "
                  "Aqui você monta e confere a configuração.")
AVISO_GATE_QUALI = ("O parecer qualitativo (LLM) fica desligado na versão web: "
                    "ela não chama IA.")


def _textos() -> dict[str, Any]:
    return {
        "intro": cr.INTRO, "titulo_parametros": cr.TITULO_PARAMETROS,
        "legenda_parametros": cr.LEGENDA_PARAMETROS,
        "titulo_aprovacao": cr.TITULO_APROVACAO, "rotulo_botao": cr.ROTULO_BOTAO,
        "titulo_perfil": cr.TITULO_PERFIL, "ajuda_perfil": cr.AJUDA_PERFIL,
        "rotulo_aplicar": cr.ROTULO_APLICAR, "nota_streamlit": NOTA_STREAMLIT,
    }


def _estado(valores: Mapping[str, Any]) -> dict[str, Any]:
    """Selo do perfil e quadro de aprovação para os valores dados."""
    params = cr.params_de_valores(valores)
    return {"perfil": cr.estado_perfil(valores),
            "aprovacao": cr.textos_aprovacao(params["criterio_modo"],
                                             params["usar_ew_como_criterio"])}


def montar_spec() -> dict[str, Any]:
    """Controles, perfis e textos da aba, antes de rodar."""
    conferir_volta_do_armazem()
    valores = cr.valores_iniciais()
    out: dict[str, Any] = {
        "titulo": TITULO, "metadados": [{"rotulo": "Mercado", "valor": MERCADO}],
        "avisos": [], "detalhes": [], "vazio": None,
        "grupos": list(cr.GRUPOS), "parametros": list(cr.PARAMETROS),
        "gate_quali": {**cr.PARAMETRO_GATE_QUALI, "disponivel": False,
                       "aviso": AVISO_GATE_QUALI},
        "perfis": cr.perfis(), "valores": valores, **_estado(valores),
        "textos": _textos(),
    }
    _selo(out)
    _reserva(out)
    return _json_seguro(out)


def montar_perfil(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Selo, alertas e quadro de aprovação para os valores atuais dos controles.

    ``ValueError`` sobe para a rota, que responde 422."""
    return _json_seguro(_estado(cr.normalizar_valores(brutos)))
