"""O que oscila na divisão do dinheiro cabe na queda que a pessoa tolera?

Ponto único da conta, para a web, o Streamlit e a LLM. Função pura: não lê
banco, não escreve e não supõe resposta que a pessoa não deu.

A REGRA: a soma do que oscila não passa da queda tolerada. Quem aguenta ver a
carteira cair 20% fica com no máximo 20% em ações, FIIs, exterior e renda fixa
marcada a mercado (IPCA+, prefixado).

De onde veio (estudo de 22/12/2026, só descrição do passado):

- A primeira tabela, calibrada no Brasil (20% de queda -> 30% oscilando), foi
  reprovada fora da amostra: em 22 mercados, estourou em 23% das janelas de 10
  anos. Não usar.
- A regra atual passou o critério fixado antes do teste (no máximo 5% das
  janelas de 10 anos estourando; ao menos 80% dos mercados sem estouro na
  história inteira) em cada ponto de 1% a 100%: até 2% das janelas, e 19 a 22
  dos 22 mercados. A forma simples foi escolhida depois de ver que 65% da
  tabela antiga passava; por isso foi conferida nas duas metades dos países.
- No Brasil (diário, 2005-2024) nenhuma mistura das classes do app a furou.

Limites: antes de imposto e custos; ações entram como índice, e carteira de
poucos papéis cai mais; nos outros países a parte segura rende a letra dos EUA
e a queda mensal é corrigida para diária pela razão medida no Ibovespa (1,209).
Os EUA de 1929 e a Irlanda de 2008 furaram a regra.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from core.estrategia import politica

CABE = "CABE"
PASSA = "PASSA"
INDEFINIDO = "INDEFINIDO"            # falta saber o que há dentro da carteira
FALTA_RESPOSTA = "FALTA_RESPOSTA"    # falta a queda ou a divisão: perguntar

_EPS = 1e-6

# fatia que oscila (%) -> pior queda (%), parte segura no CDI/letra, rebalanceio
# mensal. (Brasil: Ibovespa diário 1999-2024/11; mediana de 22 mercados, est.)
_QUEDAS: tuple[tuple[int, float, float], ...] = (
    (0, 0.0, 0.0), (5, 2.2, 2.8), (10, 4.6, 6.8), (15, 7.2, 11.0),
    (20, 11.1, 15.1), (25, 14.9, 19.3), (30, 18.5, 23.5), (35, 22.2, 27.5),
    (40, 25.7, 31.5), (45, 29.0, 35.4), (50, 32.3, 39.2), (55, 35.5, 42.7),
    (60, 38.6, 46.0), (65, 41.6, 49.2), (70, 44.5, 52.4), (75, 47.3, 55.4),
    (80, 50.0, 59.7), (85, 52.6, 62.8), (90, 55.1, 65.6), (95, 57.6, 68.2),
    (100, 60.0, 70.7),
)

AVISO_PASSADO = ("O passado não garante o futuro: a queda pode passar do limite. "
                 "Isso já aconteceu, como nos EUA em 1929.")
AVISO_CONCENTRACAO = ("A conta usa índices de mercado. Uma carteira com poucos papéis "
                      "pode cair mais.")
AVISO_RF_DESCONHECIDA = ("Parte da renda fixa não foi identificada. Títulos IPCA+ e "
                         "prefixados também caem, então ela não foi contada como segura.")
AVISO_SEM_HISTORICO = "Há ativo de classe sem histórico medido: a conta está incompleta."
AVISO_SEM_VALOR = "Há posição sem valor conhecido: a conta está incompleta."
AVISO_NA_CURVA = ("CDB, LCI e LCA não mostram queda no dia a dia, mas vender antes do "
                  "prazo pode dar perda ou nem ser possível.")
MOTIVO_SEM_SABER = "Não dá para dizer se cabe sem saber mais sobre parte do dinheiro."
AVISO_NAO_RECOMENDA = ("Isto não é uma recomendação de compra ou venda. É o que já aconteceu "
                       "com índices de mercado.")
AVISO_FORA_DA_CONTA = ("A reserva de emergência e o dinheiro com data marcada ficam fora "
                       "desta conta.")
#: Sempre visíveis na tela, com ou sem resposta.
AVISOS_FIXOS = (AVISO_PASSADO, AVISO_NAO_RECOMENDA, AVISO_FORA_DA_CONTA)


@dataclass(frozen=True)
class Composicao:
    """Divisão do dinheiro pelo que importa aqui. Percentuais do total.

    Com ``sem_valor`` o total é só o do que foi lido, e nenhum percentual vale
    para a carteira inteira: ``avaliar`` não os devolve.
    """
    calmo_pct: float = 0.0
    oscila_pct: float = 0.0
    desconhecido_pct: float = 0.0
    sem_historico_pct: float = 0.0
    sem_valor: bool = False
    avisos: tuple[str, ...] = ()
    erro: str | None = None


@dataclass(frozen=True)
class QuedaPassada:
    brasil_pct: float
    outros_paises_pct: float


@dataclass(frozen=True)
class Encaixe:
    situacao: str
    motivo: str
    queda_tolerada_pct: float | None = None
    teto_pct: float | None = None
    oscila_pct: float | None = None        # o que com certeza oscila
    oscila_max_pct: float | None = None    # se tudo que falta saber oscilar
    excesso_pp: float | None = None        # quanto passa do teto, com certeza
    incompleto: bool = False
    queda_passada: QuedaPassada | None = None       # para oscila_pct
    queda_passada_max: QuedaPassada | None = None   # para oscila_max_pct
    avisos: tuple[str, ...] = ()

    def para_dict(self) -> dict:
        return asdict(self)


def numero(valor: float) -> str:
    """12.5 -> "12,5"; 20.0 -> "20"."""
    return f"{valor:g}".replace(".", ",")


def tabela() -> list[dict]:
    """A tabela inteira, para a tela mostrar a mesma da conta."""
    return [{"oscila_pct": x, "brasil_pct": b, "outros_paises_pct": o} for x, b, o in _QUEDAS]


def teto_do_que_oscila(queda_tolerada_pct: float) -> float:
    """Maior fatia que pode oscilar. É a própria queda (ver o docstring do módulo)."""
    return float(queda_tolerada_pct)


def queda_passada(oscila_pct: float) -> QuedaPassada:
    """Pior queda já vista com essa fatia oscilando, interpolada na tabela."""
    x = min(max(float(oscila_pct), 0.0), 100.0)
    for (x0, b0, o0), (x1, b1, o1) in zip(_QUEDAS, _QUEDAS[1:]):
        if x <= x1:
            p = (x - x0) / (x1 - x0)
            return QuedaPassada(round(b0 + p * (b1 - b0), 1), round(o0 + p * (o1 - o0), 1))
    raise AssertionError("a tabela cobre de 0 a 100")


def _percentual(bruto) -> float | None:
    if bruto is None or isinstance(bruto, bool):
        return None
    try:
        v = float(bruto)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and 0.0 <= v <= 100.0 else None


def composicao_do_plano(divisao, rf_oscila_pct=None) -> Composicao:
    """Da divisão-alvo da estratégia (quatro classes, soma 100).

    ``rf_oscila_pct``: de 0 a 100, quanto DA RENDA FIXA é IPCA+ ou prefixado. A
    estratégia não pergunta isso; sem resposta, a renda fixa fica desconhecida.
    """
    if not divisao:
        return Composicao(erro="Falta dizer como o dinheiro será dividido entre as classes.")
    alvo, erro = politica.normalizar("asset_class_targets", divisao)
    if erro:
        return Composicao(erro=erro)
    rf = float(alvo.get("renda_fixa") or 0.0)
    risco = sum(float(v or 0.0) for c, v in alvo.items() if c != "renda_fixa")
    parte = _percentual(rf_oscila_pct)
    if parte is None:
        return Composicao(oscila_pct=round(risco, 2), desconhecido_pct=round(rf, 2))
    oscila_rf = rf * parte / 100.0
    return Composicao(calmo_pct=round(rf - oscila_rf, 2), oscila_pct=round(risco + oscila_rf, 2))


def _grupo(posicao: dict) -> tuple[str, bool]:
    """(grupo, está na curva), pelos classificadores que o app já usa."""
    from core import stress_tests as st
    from core.inteligencia_ativos import calculos

    classe = calculos.classe_politica(posicao)
    if classe is None:
        return "sem_historico_pct", False
    if classe != "renda_fixa":
        return "oscila_pct", False
    if calculos.subclasse(posicao) == "Tesouro Selic":
        return "calmo_pct", False
    balde = st.classificar_exposicao(posicao)["bucket"]
    if balde == st.ROTULO_CURVA:
        return "calmo_pct", True
    if balde in (st.ROTULO_IPCA, st.ROTULO_PRE):
        return "oscila_pct", False
    # Fundo de renda fixa, crédito privado e título sem indexador legível.
    return "desconhecido_pct", False


def composicao_da_carteira(posicoes, excluidas=()) -> Composicao:
    """Das posições reais, com os pesos da Inteligência dos Ativos.

    ``excluidas``: tickers que o leitor da carteira deixou de fora por falta de
    câmbio. Eles existem, só não têm valor: a conta fica incompleta.
    """
    from core.inteligencia_ativos import calculos

    posicoes = list(posicoes or [])
    # Os pesos voltam do maior para o menor: daqui só saem o total e a base, e o
    # valor é lido de cada posição, sem casar as duas listas pela ordem.
    _, total, base = calculos.pesos(posicoes)
    if total <= 0:
        return Composicao(erro="Não há posição com valor para comparar com a queda.")
    soma = dict.fromkeys(("calmo_pct", "oscila_pct", "desconhecido_pct", "sem_historico_pct"), 0.0)
    na_curva, sem_valor = False, bool(excluidas)
    for posicao in posicoes:
        valor = calculos._num(posicao.get(base))
        if valor <= 0:
            sem_valor = True
            continue
        grupo, curva = _grupo(posicao)
        soma[grupo] += valor / total * 100
        na_curva = na_curva or curva
    return Composicao(**{k: round(v, 2) for k, v in soma.items()}, sem_valor=sem_valor,
                      avisos=(AVISO_NA_CURVA,) if na_curva else ())


def avaliar(queda_tolerada_pct, composicao: Composicao) -> Encaixe:
    """A queda tolerada contra o que oscila. Só descreve: não manda comprar nem vender."""
    queda = _percentual(queda_tolerada_pct)
    if queda is None:
        return Encaixe(FALTA_RESPOSTA, "Falta dizer qual queda você aguenta, de 0% a 100%.")
    if composicao.erro:
        return Encaixe(FALTA_RESPOSTA, composicao.erro, queda_tolerada_pct=queda)

    teto = teto_do_que_oscila(queda)
    certo = composicao.oscila_pct
    maximo = round(min(certo + composicao.desconhecido_pct + composicao.sem_historico_pct, 100.0), 2)
    sem_medida = composicao.sem_historico_pct > 0

    avisos = list(composicao.avisos)
    if composicao.desconhecido_pct > 0:
        avisos.append(AVISO_RF_DESCONHECIDA)
    if composicao.sem_historico_pct > 0:
        avisos.append(AVISO_SEM_HISTORICO)
    if composicao.sem_valor:
        avisos.append(AVISO_SEM_VALOR)
    if maximo > 0:
        avisos.append(AVISO_CONCENTRACAO)
    avisos.append(AVISO_PASSADO)

    if composicao.sem_valor:
        # Falta parte do total: nem o "pelo menos" vale, porque o que falta pode
        # aumentar o total e diminuir a fatia que oscila.
        return Encaixe(INDEFINIDO, MOTIVO_SEM_SABER, queda_tolerada_pct=queda, teto_pct=teto,
                       incompleto=True, avisos=tuple(avisos))
    if certo > teto + _EPS:
        situacao = PASSA
        piso = "Pelo menos " if maximo > certo else ""
        motivo = f"{piso}{numero(certo)}% oscila, acima dos {numero(teto)}% que combinam com essa queda."
    elif sem_medida or maximo > teto + _EPS:
        situacao = INDEFINIDO
        motivo = MOTIVO_SEM_SABER
    else:
        situacao = CABE
        motivo = f"No máximo {numero(maximo)}% oscila, dentro dos {numero(teto)}% que combinam com essa queda."
    return Encaixe(
        situacao, motivo, queda_tolerada_pct=queda, teto_pct=teto, oscila_pct=certo,
        oscila_max_pct=maximo, excesso_pp=round(max(certo - teto, 0.0), 2),
        incompleto=composicao.desconhecido_pct > 0 or sem_medida,
        queda_passada=queda_passada(certo), queda_passada_max=queda_passada(maximo),
        avisos=tuple(avisos))
