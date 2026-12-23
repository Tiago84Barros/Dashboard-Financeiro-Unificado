"""Textos da tela "quanto de bolsa combina com a queda que você aguenta".

A conta é de ``encaixe_queda``; aqui só o que a tela diz em volta dela, para a
web e o Streamlit falarem igual. Função pura. Os textos descrevem o passado:
não prometem ganho, não mandam comprar nem vender e não mexem na divisão salva.
"""
from __future__ import annotations

from core.estrategia import encaixe_queda as eq

LEGENDA_TABELA = ("País do meio: de 22 países, metade caiu mais do que ele e metade caiu menos. "
                  "Oscila o que pode cair de preço: ações, fundos imobiliários, exterior, "
                  "IPCA+ e prefixado.")
#: De onde vem a tabela. Mudou a base ou a conta de ``encaixe_queda``? Muda aqui.
ORIGEM_TABELA = (
    "De onde vêm os números: no Brasil, o Ibovespa dia a dia, de janeiro de 1999 a novembro de 2024. "
    "Fora do Brasil, a bolsa de 21 países: os Estados Unidos desde 1926 e os outros desde 1975. "
    "Lá os dados são mensais e a queda diária é uma estimativa. "
    "A conta supõe que a parte calma rende o CDI (fora do Brasil, o título curto do governo "
    "americano) e que a divisão é refeita todo mês, antes de imposto e custo. "
    "É um modelo com índices de bolsa: não é a queda da sua carteira.")

_TOLERANCIA_PP = 1.0    # diferença menor que isso entre as divisões é arredondamento


def _quedas(q: eq.QuedaPassada) -> str:
    return (f"{eq.numero(q.brasil_pct)}% no Brasil e a cerca de "
            f"{eq.numero(q.outros_paises_pct)}% no país do meio")


def texto_do_teto(queda_pct: float | None) -> str | None:
    """O limite que combina com a resposta e o que essa fatia já caiu."""
    if queda_pct is None:
        return None
    teto = eq.teto_do_que_oscila(queda_pct)
    return (f"Com essa resposta, no máximo {eq.numero(teto)}% do dinheiro deveria estar no que "
            f"oscila. No passado, a queda dessa fatia chegou a {_quedas(eq.queda_passada(teto))}.")


def texto_da_queda(encaixe: eq.Encaixe) -> str | None:
    """O que já caiu a fatia que a pessoa tem. Faixa, quando falta identificar parte."""
    menor, maior = encaixe.queda_passada, encaixe.queda_passada_max
    # Com posição sem valor, o percentual é só do que foi lido, não da carteira.
    if menor is None or maior is None or eq.AVISO_SEM_VALOR in encaixe.avisos:
        return None
    if encaixe.oscila_max_pct == encaixe.oscila_pct:
        return (f"Com {eq.numero(encaixe.oscila_pct)}% no que oscila, a queda já chegou a "
                f"{_quedas(menor)}.")
    return (f"O que oscila fica entre {eq.numero(encaixe.oscila_pct)}% e "
            f"{eq.numero(encaixe.oscila_max_pct)}%. No menor caso, a queda já chegou a "
            f"{_quedas(menor)}. No maior, a {_quedas(maior)}.")


def diferenca_do_global(divisao: dict | None, alocacao: dict | None) -> str | None:
    """Aviso quando a divisão salva no Portfólio Global não é a da estratégia."""
    from core.global_portfolio.alocacao_bl import CLASSE_DA_POLITICA
    from core.global_portfolio.carteira_real import alvos_globais
    from core.inteligencia_ativos.calculos import ROTULO_CLASSE

    alvos = (alocacao or {}).get("targets") or {}
    if not divisao or not alvos:
        return None
    renda_fixa = (alocacao or {}).get("renda_fixa")
    if renda_fixa is None:
        return ("O Portfólio Global não diz quanto fica em renda fixa. Por isso não dá para "
                "comparar a divisão dele com a da estratégia.")
    outra = {CLASSE_DA_POLITICA.get(c, c): v * 100 for c, v in alvos_globais(alvos, renda_fixa).items()}
    partes = [
        f"{ROTULO_CLASSE.get(c, c)}: {eq.numero(round(float(divisao.get(c) or 0), 1))}% na estratégia "
        f"e {eq.numero(round(outra.get(c, 0.0), 1))}% no Portfólio Global"
        for c in dict.fromkeys([*ROTULO_CLASSE, *divisao, *outra])
        if abs(float(divisao.get(c) or 0) - outra.get(c, 0.0)) > _TOLERANCIA_PP
    ]
    if not partes:
        return None
    return ("A divisão salva no Portfólio Global é diferente da sua estratégia. "
            + "; ".join(partes) + ". A conta aqui usa a da estratégia.")
