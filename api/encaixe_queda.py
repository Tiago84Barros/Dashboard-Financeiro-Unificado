"""Quanto de bolsa combina com a queda que a pessoa aguenta, na web.

Só leitura e conta: ``core.estrategia.encaixe_queda`` decide e
``core.estrategia.encaixe_tela`` escreve os textos. Fica fora da rota da
estratégia para uma carteira lenta ou fora do ar não travar a entrevista. A
queda e a parte da renda fixa que oscila vêm da tela a cada pedido: sem
resposta, a conta pergunta em vez de supor.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from api.configuracoes_estrategia import FALHA_LEITURA
from api.configuracoes_importacao import Indisponivel
from api.identidade import como_dono
from api.investimentos_payload import _avisos_carteira, _carteira
from core.estrategia import encaixe_queda as eq
from core.estrategia import encaixe_tela as tela
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from core.financeiro import patrimonio_investido_confiavel
from core.portfolio.repository import load_allocation_targets

_log = logging.getLogger("api")
proteger_logger(_log)

#: Valor da pergunta quando a carteira não tem valor lido. A tela diz que é exemplo.
VALOR_EXEMPLO = 100_000.0
SEM_CARTEIRA = "Não foi possível ler sua carteira agora. A comparação com ela ficou de fora."
SEM_GLOBAL = "Não foi possível ler a divisão do Portfólio Global para comparar."
DEMONSTRACAO = "A carteira mostrada aqui é de demonstração, não é a sua."


def _estrategia() -> tuple[dict, Any]:
    """(política da edição aberta ou da versão concluída, rascunho aberto)."""
    try:
        estado = repo.carregar()
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - frase neutra; o log guarda só o tipo
        _log.warning("encaixe: falha ao ler a estratégia (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_LEITURA) from None
    atual = estado.rascunho or estado.vigente
    return (atual.politica if atual else {}), estado.rascunho


def _ler_carteira(avisos: list[str]) -> dict | None:
    try:
        carteira = _carteira()
    except TelaIndisponivel:
        avisos.append(SEM_CARTEIRA)
        return None
    if carteira.get("data_source") == "mock":
        avisos.append(DEMONSTRACAO)
    _avisos_carteira(carteira, avisos)
    return carteira


def carregar() -> dict[str, Any]:
    def acao() -> dict[str, Any]:
        from core.estrategia import apresentacao as apr

        politica, rascunho = _estrategia()
        avisos: list[str] = []
        valor = patrimonio_investido_confiavel(_ler_carteira(avisos)) or None
        try:
            diferenca = tela.diferenca_do_global(pol.valor(politica, "asset_class_targets"),
                                                 load_allocation_targets())
        except Exception as exc:  # noqa: BLE001 - a comparação é acessória
            _log.warning("encaixe: falha ao ler o Portfólio Global (%s)", type(exc).__name__)
            diferenca = SEM_GLOBAL
        if diferenca:
            avisos.append(diferenca)
        return {
            "valor_carteira": valor or VALOR_EXEMPLO, "exemplo": valor is None,
            "queda_salva_pct": pol.valor(politica, "max_drawdown_tolerance_pct"),
            "rascunho": {"id": rascunho.id, "revisao": apr.revisao(rascunho)} if rascunho else None,
            "tabela": eq.tabela(), "avisos_fixos": list(eq.AVISOS_FIXOS),
            "legenda": tela.LEGENDA_TABELA, "origem": tela.ORIGEM_TABELA, "avisos": avisos,
        }
    return como_dono(acao)


def _resultado(queda_pct: float | None, composicao: eq.Composicao) -> dict[str, Any]:
    r = eq.avaliar(queda_pct, composicao)
    # Os fixos já ficam na tela; repetir em cada cartão só alonga.
    return {**r.para_dict(), "passado": tela.texto_da_queda(r),
            "avisos": [a for a in r.avisos if a not in eq.AVISOS_FIXOS]}


def calcular(queda_pct: float | None, rf_oscila_pct: float | None) -> dict[str, Any]:
    """O plano e a carteira de hoje contra a queda. Não grava nada."""
    def acao() -> dict[str, Any]:
        politica, _ = _estrategia()
        avisos: list[str] = []
        carteira = _ler_carteira(avisos)
        plano = eq.composicao_do_plano(pol.valor(politica, "asset_class_targets"), rf_oscila_pct)
        return {
            "teto": tela.texto_do_teto(queda_pct),
            "plano": _resultado(queda_pct, plano),
            "carteira": (_resultado(queda_pct, eq.composicao_da_carteira(
                carteira.get("posicoes"), carteira.get("posicoes_excluidas") or ()))
                if carteira is not None else None),
            "avisos": avisos,
        }
    return como_dono(acao)
