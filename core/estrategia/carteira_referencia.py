"""A divisão a que os estudos chegaram e quanto falta para a carteira chegar nela.

Conta pura: sem banco, sem tela. A divisão 30/20/40/10 saiu das simulações de
28/12/2026 (entradas de 2013 a 2022, até novembro de 2026). Ela é **aceitável,
não provada**: foi escolhida depois de olhar esse passado. Por isso o app a
oferece como referência e nunca a grava sozinho na estratégia de ninguém.

O progresso é medido contra qualquer divisão -- a da estratégia salva ou esta.
As classes e os pesos vêm de ``core.inteligencia_ativos.calculos`` e o destino do
aporte, de ``core.aporte``: as mesmas contas das outras telas. Nada é vendido.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from core.aporte import plano_de_aporte
from core.estrategia import politica as pol

#: % do patrimônio investido, nas classes da estratégia.
DIVISAO: dict[str, float] = {"renda_fixa": 10.0, "acoes_br": 30.0, "fiis": 20.0, "exterior": 40.0}
#: % da parte internacional.
ETFS: tuple[tuple[str, float], ...] = (("SPY", 60.0), ("IEFA", 20.0), ("IEMG", 20.0))
NOME_ETF = {"SPY": "500 maiores empresas dos EUA",
            "IEFA": "países desenvolvidos fora dos EUA e do Canadá",
            "IEMG": "países emergentes"}
EMPRESAS_B3_MAX = 20
FUNDOS = 10
PRAZO_MINIMO_ANOS = 8

SEM_CLASSE = "sem_classe"
ROTULO_SEM_CLASSE = "Fora das quatro classes"
CLASSE_DO_MERCADO = {"b3": "acoes_br", "fii": "fiis", "us": "exterior"}
_CENTAVO = 0.005


@dataclass(frozen=True)
class Linha:
    classe: str
    rotulo: str
    valor: float
    atual_pct: float
    alvo_pct: float
    diferenca_pp: float            # atual - alvo; negativo = falta
    aportar: float                 # parte do próximo aporte
    falta: float | None            # quanto aportar no total, sem vender


@dataclass(frozen=True)
class Progresso:
    total: float
    linhas: tuple[Linha, ...]
    no_lugar_pct: float
    fora_do_lugar_pct: float
    falta_aportar: float | None    # None = só com aporte não chega
    meses: int | None              # None = sem aporte informado ou não chega


@dataclass(frozen=True)
class PorDentro:
    empresas_b3: int
    fundos: int
    #: (ETF, % atual da parte internacional ou None, % do estudo)
    etfs: tuple[tuple[str, float | None, float], ...]
    fora_dos_etfs_pct: float | None


def etfs_no_total(exterior_pct: float) -> tuple[tuple[str, float], ...]:
    return tuple((t, exterior_pct * f / 100) for t, f in ETFS)


def fatia_media(classe_pct: float, n_ativos: int) -> float | None:
    """% do patrimônio de cada ativo, com partes iguais."""
    return classe_pct / n_ativos if n_ativos > 0 else None


def progresso(posicoes: Iterable[dict] | None, alvos: Mapping[str, float] | None,
              aporte: float = 0.0) -> Progresso | None:
    """Atual contra alvo por classe; None sem carteira ou sem alvo.

    O que falta aportar é o menor total em que nenhuma classe precisa ser
    vendida: a classe mais acima do alvo fica parada e as outras a alcançam.
    Supõe preços parados -- a tela tem de dizer isso.
    """
    # Aqui dentro: o pacote inteligencia_ativos importa este módulo ao abrir.
    from core.inteligencia_ativos import calculos

    pesos, total, _ = calculos.pesos(posicoes)
    alvo = {c: float((alvos or {}).get(c) or 0.0) for c, _ in pol.CLASSES}
    if total <= 0 or sum(alvo.values()) <= 0:
        return None

    valores = {c: 0.0 for c in alvo}
    fora = 0.0
    for p in pesos:
        if p.classe_politica in valores:
            valores[p.classe_politica] += p.valor
        else:
            fora += p.valor
    if fora > 0:
        valores[SEM_CLASSE], alvo[SEM_CLASSE] = fora, 0.0

    soma = sum(alvo.values())
    presa = any(v > _CENTAVO and alvo[c] <= 0 for c, v in valores.items())
    final = None if presa else max(v * soma / alvo[c] for c, v in valores.items() if alvo[c] > 0)
    falta_total = None if final is None else max(final - total, 0.0)
    if falta_total is not None and falta_total < _CENTAVO:
        falta_total = 0.0

    aporte = max(float(aporte or 0.0), 0.0)
    destino: dict[str, float] = {}
    if aporte > 0:
        plano = plano_de_aporte(valores, {c: a for c, a in alvo.items() if a > 0}, aporte)
        destino = {a.symbol: a.valor_aportado for a in plano.alocacoes}

    rotulos = {**dict(pol.CLASSES), SEM_CLASSE: ROTULO_SEM_CLASSE}
    linhas = tuple(Linha(
        classe=c, rotulo=rotulos[c], valor=v,
        atual_pct=v / total * 100, alvo_pct=alvo[c] / soma * 100,
        diferenca_pp=v / total * 100 - alvo[c] / soma * 100,
        aportar=destino.get(c, 0.0),
        falta=None if final is None else max(final * alvo[c] / soma - v, 0.0),
    ) for c, v in valores.items())
    fora_pct = sum(abs(x.diferenca_pp) for x in linhas) / 2

    meses = None
    if falta_total == 0:
        meses = 0
    elif falta_total is not None and aporte > 0:
        meses = math.ceil(round(falta_total / aporte, 6))
    return Progresso(total=total, linhas=linhas, no_lugar_pct=100 - fora_pct,
                     fora_do_lugar_pct=fora_pct, falta_aportar=falta_total, meses=meses)


def por_dentro(posicoes: Iterable[dict] | None) -> PorDentro:
    """Quantas empresas e fundos há, e como está a parte internacional."""
    from core.inteligencia_ativos import calculos

    pesos, _, _ = calculos.pesos(posicoes)
    vivos = [p for p in pesos if p.valor > 0]
    exterior = [p for p in vivos if p.classe_politica == "exterior"]
    total = sum(p.valor for p in exterior)
    por_etf = {t: sum(p.valor for p in exterior if p.ticker == t) for t, _ in ETFS}
    return PorDentro(
        empresas_b3=len({p.ticker for p in vivos if p.classe_politica == "acoes_br"}),
        fundos=len({p.ticker for p in vivos if p.classe_politica == "fiis"}),
        etfs=tuple((t, por_etf[t] / total * 100 if total else None, f) for t, f in ETFS),
        fora_dos_etfs_pct=(total - sum(por_etf.values())) / total * 100 if total else None,
    )
