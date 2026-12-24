"""Quanto o aporte e o tempo pesam no resultado?

Ponto único da conta, para a web, o Streamlit e a LLM. Função pura: não lê
banco, não escreve e não supõe resposta que a pessoa não deu.

É aritmética sobre hipóteses, não previsão. Tudo sai em dinheiro de hoje (acima
da inflação), com o aporte no fim de cada mês. Isso supõe que o aporte sobe
junto com a inflação; aporte parado em reais rende menos do que a conta mostra.

De onde vieram os cenários (medido em 23/12/2026; CDI e IPCA do Banco Central e
Ibovespa, de janeiro de 1999 a novembro de 2024, antes de imposto e custo):

- CDI: 5,9% ao ano acima da inflação; em janelas de 10 anos, de 1,9% a 9,8%
  (meio: 4,5%).
- Ibovespa: 5,3% ao ano; em janelas de 10 anos, de -5,1% a 14,0% (meio: 2,1%),
  e abaixo da inflação em 32% delas.

2% é o pior período de 10 anos do CDI, 4% fica perto do meio e 6%, perto do que
os dois renderam na janela inteira.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

TAXAS_PCT = (2.0, 4.0, 6.0)
TAXA_DO_MEIO = 4.0
ANOS_MAX = 80                   # o mesmo limite do campo da estratégia

MAIS_APORTE_PCT = 20
APORTE_INICIAL_EXEMPLO = 100.0  # quem não aporta: 20% de zero não diz nada
MAIS_ANOS = 5
PONTO = 1.0                     # p.p. ao ano, de custo e de rendimento
#: Hipóteses só da alavanca do imposto. A alíquota varia com o investimento.
IMPOSTO_PCT = 15.0
INFLACAO_PCT = 4.0


@dataclass(frozen=True)
class Projecao:
    taxa_pct: float
    final: float
    colocado: float             # o que já existe mais os aportes
    rendimento: float

    def para_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Alavanca:
    chave: str
    texto: str
    controla: bool              # depende da pessoa?
    final: float
    diferenca: float
    diferenca_pct: float | None  # None: a base é zero

    def para_dict(self) -> dict:
        return asdict(self)


def _conferir(**valores: float) -> None:
    for nome, v in valores.items():
        if not math.isfinite(v) or v < 0:
            raise ValueError(f"{nome} inválido")
    if valores.get("anos", 0) > ANOS_MAX:
        raise ValueError("anos inválido")


def _mensal(taxa_anual_pct: float) -> float:
    return (1 + taxa_anual_pct / 100) ** (1 / 12) - 1


def _acumular(inicial: float, aporte: float, meses: int, i: float) -> float:
    fator = (1 + i) ** meses
    return inicial * fator + aporte * ((fator - 1) / i if i else meses)


def projetar(inicial: float, aporte: float, anos: float, taxa_pct: float) -> Projecao:
    _conferir(inicial=inicial, aporte=aporte, anos=anos)
    meses = round(anos * 12)
    final = _acumular(inicial, aporte, meses, _mensal(taxa_pct))
    colocado = inicial + aporte * meses
    return Projecao(taxa_pct, final, colocado, final - colocado)


def cenarios(inicial: float, aporte: float, anos: float) -> list[Projecao]:
    return [projetar(inicial, aporte, anos, t) for t in TAXAS_PCT]


def ano_da_virada(inicial: float, aporte: float, taxa_pct: float) -> int | None:
    """Primeiro ano em que o rendimento acumulado passa de tudo que foi colocado."""
    for ano in range(1, ANOS_MAX + 1):
        p = projetar(inicial, aporte, ano, taxa_pct)
        if p.rendimento > p.colocado:
            return ano
    return None


def depois_do_imposto(p: Projecao, inicial: float, aporte: float, anos: float) -> float:
    """O valor final, em dinheiro de hoje, com imposto só no resgate.

    O imposto incide sobre o ganho em reais, que inclui a inflação. Por isso a
    base precisa de uma hipótese de inflação, e o aporte corrigido entra como custo.
    """
    meses = round(anos * 12)
    precos = (1 + INFLACAO_PCT / 100) ** (meses / 12)
    q = 1 + _mensal(INFLACAO_PCT)
    custo = inicial + aporte * q * (precos - 1) / (q - 1)
    ganho = max(0.0, p.final * precos - custo)
    return p.final - ganho * IMPOSTO_PCT / 100 / precos


def alavancas(inicial: float, aporte: float, anos: float) -> list[Alavanca]:
    """O efeito de mudar uma coisa por vez, no cenário do meio."""
    base = projetar(inicial, aporte, anos, TAXA_DO_MEIO)

    def nova(chave: str, texto: str, final: float, *, controla: bool = True) -> Alavanca:
        dif = final - base.final
        return Alavanca(chave, texto, controla, final, dif,
                        100 * dif / base.final if base.final > 0 else None)

    def com(ap: float = aporte, n: float = anos, taxa: float = TAXA_DO_MEIO) -> float:
        return projetar(inicial, ap, n, taxa).final

    saida = [
        nova("aporte", f"Aportar {MAIS_APORTE_PCT}% a mais por mês",
             com(ap=aporte * (1 + MAIS_APORTE_PCT / 100))) if aporte > 0 else
        nova("aporte", f"Aportar R$ {APORTE_INICIAL_EXEMPLO:.0f} por mês",
             com(ap=APORTE_INICIAL_EXEMPLO)),
    ]
    if anos + MAIS_ANOS <= ANOS_MAX:
        ainda = ", aportando" if aporte > 0 else ""
        saida.append(nova("tempo", f"Deixar {MAIS_ANOS} anos a mais{ainda}", com(n=anos + MAIS_ANOS)))
    saida += [
        nova("custo", "Pagar 1 ponto a mais de custo por ano (taxas)", com(taxa=TAXA_DO_MEIO - PONTO)),
        nova("imposto", f"Pagar {IMPOSTO_PCT:.0f}% de imposto sobre o ganho no fim",
             depois_do_imposto(base, inicial, aporte, anos)),
        nova("rende_mais", "Render 1 ponto a mais por ano", com(taxa=TAXA_DO_MEIO + PONTO),
             controla=False),
        nova("rende_menos", "Render 1 ponto a menos por ano", com(taxa=TAXA_DO_MEIO - PONTO),
             controla=False),
    ]
    return saida


def faltando(inicial: float | None, aporte: float | None, anos: float | None) -> list[str]:
    """O que ainda é preciso perguntar. Zero é resposta."""
    return [n for n, v in (("inicial", inicial), ("aporte", aporte), ("anos", anos)) if v is None]
