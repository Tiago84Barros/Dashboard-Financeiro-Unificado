"""Os 10 fundos imobiliários do estudo da divisão 30/20/40/10 (28/12/2026).

A regra, escrita antes de medir:

1. universo leve (:func:`universo_leve`): tipo válido, liquidez de R$ 300 mil
   por dia, 24 meses de histórico, dividendo e P/VP positivos;
2. renda em pelo menos 11 dos 12 últimos meses com dado completo (mais de 0,05%
   do preço no mês) e P/VP de até 1,15;
3. dividendo de até uma vez e meia a mediana dos que passaram: muito acima
   disso costuma ser pagamento que não se repete;
4. do maior dividendo para o menor, até 10 fundos e até 3 do mesmo tipo. Os
   aprovados na elegibilidade integrada entram primeiro;
5. partes iguais, refeito uma vez por ano. Faltando fundo, o estudo pôs o
   resto num fundo de índice do IFIX.

Esta é a única cópia da regra: a tela Streamlit e a web leem daqui. Puro: sem
Streamlit e sem banco; quem chama entrega o leitor de rendimentos.

Diferença para o estudo: a renda do mês é comparada com o preço de hoje, não
com o preço de cada mês, que a vitrine não tem.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from statistics import median
from typing import Any

import pandas as pd

from core.carteira20_tela import data_br
from core.estrategia.carteira_referencia import FUNDOS
from core.fii_integrated_model import (
    ColunasDeElegibilidadeAusentes,
    IntegratedEligibilityPolicy,
    _number,
    apply_integrated_eligibility,
)
from core.fii_lista_explicacao import explicar
from core.fii_metodo_liquidez import proxima_revisao
from core.fii_safras_carteira import chave_do_segmento

METODO_ID = "fii_lista_estudo_v1"
METODO_NOME = f"Carteira de FIIs ({FUNDOS} fundos)"
SUBTITULO = f"Carteira de FIIs: até {FUNDOS} fundos"

LEVE_LIQUIDEZ_MIN = 300_000.0
LEVE_HISTORICO_MIN = 24
MESES_MIN = 11
RENDA_MINIMA_DO_MES = 0.0005
PVP_MAX = 1.15
DY_MAX_SOBRE_MEDIANA = 1.5
MAX_POR_TIPO = 3
REVISAO_MESES = 12
#: Até onde a janela de 12 meses recua quando o dado do último mês não chegou.
ATRASO_MAX_MESES = 3
#: Mês com menos pagadores que isso, perto do mês típico, é dado que não chegou.
MES_COMPLETO_MIN = 0.95
_PVP_ESCRITO = f"{PVP_MAX:.2f}".replace(".", ",")

TEXTO_METODO = (
    f"Escolhe até {FUNDOS} fundos, em partes iguais, do maior dividendo para o menor. "
    f"Só entra quem pagou em pelo menos {MESES_MIN} dos últimos 12 meses, custa até "
    f"{_PVP_ESCRITO} vez o patrimônio e negocia R$ 300 mil por dia. "
    f"São no máximo {MAX_POR_TIPO} fundos do mesmo tipo. Dividendo muito acima dos outros "
    "fica de fora, porque costuma não se repetir."
)
LIMITES: tuple[str, ...] = (
    "A escolha é aceitável, não provada: a regra foi escolhida depois de olhar o passado.",
    "Preferir quem paga mais costuma trazer fundos com mais risco.",
    "A lista usa os dados de hoje e pode ser diferente da que o estudo formou em março.",
)
RESTRICAO = ("regra aceitável, não provada: foi escolhida depois de olhar o passado e ainda "
             "não tem teste com dados novos")
#: Método e limites: não vão para a tela; as telas os registram em Restrições.
TEXTO_TECNICO: tuple[str, ...] = (TEXTO_METODO, *LIMITES, RESTRICAO)


FALHA_RENDIMENTOS = {
    "titulo": "Os rendimentos dos fundos não foram lidos",
    "texto": ("Sem eles não dá para saber quem pagou todo mês, e a carteira não foi montada. "
              "Nenhum fundo foi reprovado por isso. Tente de novo em alguns minutos."),
    "detalhe": "Leitura dos rendimentos dos FIIs (market.dividends): falhou ou voltou vazia."}
ROTULO_STATUS = {"completa": "Carteira completa", "incompleta": "Carteira incompleta",
                 "inviavel": "Nenhum fundo passou"}


class RendimentosIndisponiveis(RuntimeError):
    """Os rendimentos dos fundos não foram lidos: não dá para dizer quem pagou."""


def _ticker(linha: Mapping[str, Any]) -> str:
    return str(linha.get("ticker") or "").strip().upper()


def _texto(valor: Any) -> str | None:
    texto = "" if valor is None or valor != valor else str(valor).strip()
    return texto or None


def universo_leve(linhas: Iterable[dict] | None) -> list[dict]:
    """Fundos do quadro no universo leve da hipótese 2.

    Liquidez diária >= R$ 300 mil, histórico >= 24 meses, DY 12m > 0 e P/VP
    > 0, de tipo válido. Sem os portões de proteção da elegibilidade integrada
    (concentração, vencimentos, drawdown, renda recorrente mínima). Valor
    ausente ou não finito reprova: dado ausente não vira aprovação.
    """
    out: list[dict] = []
    for row in linhas or []:
        if chave_do_segmento(row) is None:
            continue
        liq = _number(row.get("liquidez_diaria"))
        hist = _number(row.get("history_months"))
        dy = _number(row.get("dy_12m"))
        pvp = _number(row.get("pvp"))
        if (liq is not None and liq >= LEVE_LIQUIDEZ_MIN
                and hist is not None and hist >= LEVE_HISTORICO_MIN
                and dy is not None and dy > 0 and pvp is not None and pvp > 0):
            out.append(row)
    return out


def janela_de_renda(hoje: date) -> tuple[date, date]:
    """Primeiro e último dia dos 12 meses fechados até ``hoje``."""
    amanha = hoje + timedelta(days=1)
    fim = hoje if amanha.day == 1 else hoje.replace(day=1) - timedelta(days=1)
    seguinte = fim + timedelta(days=1)
    return seguinte.replace(year=seguinte.year - 1), fim


_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _recuar(mes: date, n: int) -> date:
    """Primeiro dia do mês, ``n`` meses antes."""
    total = mes.year * 12 + mes.month - 1 - n
    return date(total // 12, total % 12 + 1, 1)


def periodo_de_renda(eventos: pd.DataFrame, fim: date) -> dict[str, Any] | None:
    """Os 12 meses terminados no último mês com dado completo, ou ``None``.

    A tabela de rendimentos pode chegar atrasada. Contar o mês que ainda não
    chegou diria que todo fundo deixou de pagar: em 01/01/2027 isso tirava da
    lista quem paga no fim do mês. Mês completo é o que tem pelo menos 95% dos
    pagadores do mês típico; a janela recua até três meses atrás dele.
    """
    quadro = eventos[pd.to_numeric(eventos["amount"], errors="coerce") > 0]
    meses = pd.to_datetime(quadro["event_date"], errors="coerce").dt.to_period("M")
    pagadores = quadro.groupby(meses)["ticker"].nunique()
    if pagadores.empty:
        return None
    minimo = MES_COMPLETO_MIN * float(pagadores.median())
    for atraso in range(ATRASO_MAX_MESES + 1):
        mes = _recuar(fim, atraso)
        if pagadores.get(pd.Period(mes, "M"), 0) >= minimo:
            inicio, ultimo = _recuar(mes, 11), _recuar(mes, -1) - timedelta(days=1)
            return {"inicio": inicio.isoformat(), "fim": ultimo.isoformat(),
                    "rotulo": (f"{_MESES[inicio.month - 1]}/{inicio.year} a "
                               f"{_MESES[ultimo.month - 1]}/{ultimo.year}"),
                    "meses_de_atraso": atraso}
    return None


def detalhe_do_periodo(resultado: Mapping[str, Any]) -> str | None:
    """Registro técnico do atraso dos rendimentos. Não vai para a tela."""
    periodo = resultado.get("periodo_renda") or {}
    atraso = periodo.get("meses_de_atraso") or 0
    if not atraso:
        return None
    return (f"Rendimentos dos FIIs (market.dividends) com {atraso} "
            f"{'mês' if atraso == 1 else 'meses'} de atraso: a contagem de meses com renda usou "
            f"{periodo['rotulo']}.")


def meses_com_renda(eventos: pd.DataFrame, precos: Mapping[str, Any],
                    inicio: date, fim: date) -> dict[str, int]:
    """``{ticker: meses}`` com renda acima de 0,05% do preço na janela."""
    if eventos.empty:
        return {}
    datas = pd.to_datetime(eventos["event_date"], errors="coerce")
    dentro = (datas >= pd.Timestamp(inicio)) & (datas < pd.Timestamp(fim) + pd.Timedelta(days=1))
    quadro = pd.DataFrame({
        "ticker": eventos["ticker"].astype(str).str.strip().str.upper(),
        "mes": datas.dt.to_period("M"),
        "valor": pd.to_numeric(eventos["amount"], errors="coerce"),
    })[dentro]
    somas = quadro.groupby(["ticker", "mes"])["valor"].sum()
    meses: Counter[str] = Counter()
    for (ticker, _mes), valor in somas.items():
        preco = _number(precos.get(ticker))
        if preco is not None and preco > 0 and valor > RENDA_MINIMA_DO_MES * preco:
            meses[ticker] += 1
    return dict(meses)


def _rigorosos(linhas: list[dict]) -> tuple[list[dict], str | None]:
    """Aprovados na elegibilidade integrada e o aviso, quando ela não rodou."""
    try:
        return apply_integrated_eligibility(linhas, IntegratedEligibilityPolicy())[0], None
    except ColunasDeElegibilidadeAusentes:
        return [], ("A peneira mais rigorosa não rodou por falta de dados. A lista usa só "
                    "a peneira simples.")


def _regra() -> dict[str, Any]:
    return {"n_alvo": FUNDOS, "meses_min": MESES_MIN, "pvp_max": PVP_MAX,
            "dy_max_sobre_mediana": DY_MAX_SOBRE_MEDIANA, "max_por_tipo": MAX_POR_TIPO,
            "liquidez_min": LEVE_LIQUIDEZ_MIN, "historico_min_meses": LEVE_HISTORICO_MIN,
            "revisao_meses": REVISAO_MESES}


def montar_lista(linhas: Iterable[dict], meses: Mapping[str, int], *,
                 periodo: str | None = None) -> dict[str, Any]:
    """A carteira de até 10 fundos com o quadro de hoje. Não levanta por falta de fundo:
    ``status`` diz ``completa``, ``incompleta`` ou ``inviavel``. ``explicacao`` traz os
    blocos da tela (:mod:`core.fii_lista_explicacao`); não muda a escolha."""
    linhas = [dict(linha) for linha in linhas]

    def filtrar(grupo: list[dict]) -> list[dict]:
        fica = []
        for linha in grupo:
            pvp, dy = _number(linha.get("pvp")), _number(linha.get("dy_12m"))
            if (pvp is not None and pvp <= PVP_MAX and dy is not None
                    and chave_do_segmento(linha) is not None
                    and meses.get(_ticker(linha), 0) >= MESES_MIN):
                fica.append(linha)
        return fica

    simples = universo_leve(linhas)
    leves = filtrar(simples)
    aprovados, aviso = _rigorosos(linhas)
    avisos = [aviso] if aviso else []
    mediana = median(float(_number(z["dy_12m"])) for z in leves) if leves else None
    teto = None if mediana is None else DY_MAX_SOBRE_MEDIANA * mediana

    escolhidos: list[dict] = []
    vistos: set[str] = set()
    por_tipo: Counter[str] = Counter()
    for grupo in ((filtrar(aprovados), leves) if teto is not None else ()):
        for linha in sorted(grupo, key=lambda z: (-float(_number(z["dy_12m"])), _ticker(z))):
            ticker, tipo = _ticker(linha), str(chave_do_segmento(linha))
            if (len(escolhidos) >= FUNDOS or ticker in vistos or por_tipo[tipo] >= MAX_POR_TIPO
                    or float(_number(linha["dy_12m"])) > teto):
                continue
            escolhidos.append(linha)
            vistos.add(ticker)
            por_tipo[tipo] += 1

    base = {_ticker(z): z for z in (*aprovados, *simples) if chave_do_segmento(z) is not None}
    n_universo = len({_ticker(linha) for linha in linhas if _ticker(linha)})
    explicacao = explicar(
        contagens=[n_universo, len(base), sum(meses.get(t, 0) >= MESES_MIN for t in base),
                   len({_ticker(z) for z in (*filtrar(aprovados), *leves)})],
        aptos=[{"ticker": _ticker(z), "nome": _texto(z.get("name")), "tipo": chave_do_segmento(z),
                "dy": float(_number(z["dy_12m"])), "pvp": float(_number(z["pvp"])),
                "meses": meses.get(_ticker(z), 0),
                "liquidez": float(_number(z.get("liquidez_diaria")) or 0.0)}
               for z in filtrar(list(base.values()))],
        escolhidos=[_ticker(z) for z in escolhidos], rigorosos={_ticker(z) for z in aprovados},
        regra=_regra(), mediana=mediana, teto=teto, periodo=periodo)

    n = len(escolhidos)
    if n and n < FUNDOS:
        avisos.append(f"Só {n} fundos passaram na regra, de {FUNDOS}. A parte que falta "
                      "pode ir para um fundo de índice do IFIX.")
    pesos = {_ticker(linha): 1.0 / n for linha in escolhidos}
    return {
        "metodo": METODO_ID, "regra": _regra(),
        "status": "completa" if n == FUNDOS else "incompleta" if n else "inviavel",
        "carteira": [{
            "posicao": i, "ticker": _ticker(linha), "nome": _texto(linha.get("name")),
            "tipo": chave_do_segmento(linha), "segmento": _texto(linha.get("sector")),
            "dy_12m": _number(linha.get("dy_12m")), "pvp": _number(linha.get("pvp")),
            "meses_com_renda": meses.get(_ticker(linha), 0), "peso": 1.0 / n,
        } for i, linha in enumerate(escolhidos, start=1)],
        "pesos": pesos, "avisos": avisos,
        "motivos_inviavel": [] if n else [
            f"Nenhum fundo pagou em {MESES_MIN} dos últimos 12 meses e passou nas outras regras."],
        "n_elegiveis": len(leves),
        "n_universo": n_universo,
        "mediana_dy": mediana, "teto_dy": teto, "explicacao": explicacao,
    }


def montar_da_vitrine(linhas: Iterable[dict],
                      ler_rendimentos: Callable[[tuple[str, ...], date, date], pd.DataFrame],
                      hoje: date) -> dict[str, Any]:
    """Lê os rendimentos e monta a lista com os 12 últimos meses completos.

    Leitura que falhou, que voltou vazia para o universo inteiro ou que está
    mais de três meses atrasada (:func:`periodo_de_renda`) levanta
    :class:`RendimentosIndisponiveis`: isso é dado que não veio, não fundo que
    deixou de pagar.
    """
    linhas = list(linhas)
    inicio, fim = janela_de_renda(hoje)
    tickers = tuple(sorted({_ticker(linha) for linha in universo_leve(linhas)}
                           | {_ticker(linha) for linha in _rigorosos(linhas)[0]}))
    if not tickers:
        return montar_lista(linhas, {})
    eventos = ler_rendimentos(tickers, _recuar(inicio, ATRASO_MAX_MESES), fim)
    if eventos.attrs.get("load_error") or eventos.empty:
        raise RendimentosIndisponiveis("rendimentos dos fundos não lidos")
    periodo = periodo_de_renda(eventos, fim)
    if periodo is None:
        raise RendimentosIndisponiveis("rendimentos dos fundos atrasados")
    precos = {_ticker(linha): linha.get("price") for linha in linhas}
    meses = meses_com_renda(eventos, precos, date.fromisoformat(periodo["inicio"]),
                            date.fromisoformat(periodo["fim"]))
    return {**montar_lista(linhas, meses, periodo=periodo["rotulo"]), "periodo_renda": periodo}


def textos_resultado(resultado: Mapping[str, Any], formacao: date,
                     snapshot_as_of: str) -> dict[str, Any]:
    """As frases do resultado, as mesmas no Streamlit e na web."""
    status = resultado["status"]
    revisao = proxima_revisao(formacao, resultado["regra"]["revisao_meses"])
    return {
        "cabecalho": (f"{resultado['n_elegiveis']} de {resultado['n_universo']} fundos passaram "
                      f"na peneira · montada em {formacao.strftime('%d/%m/%Y')} com os dados de "
                      f"{data_br(snapshot_as_of) if snapshot_as_of else 'data não informada'}"),
        "status": status, "rotulo_status": ROTULO_STATUS[status],
        "texto_status": (f"{len(resultado['pesos'])} fundos com o mesmo peso."
                         if resultado["pesos"] else "Nenhum peso foi gerado."),
        "lista_status": list(resultado["motivos_inviavel"] or resultado["avisos"]),
        "revisao": (f"Próxima revisão da carteira: **{revisao.strftime('%d/%m/%Y')}**. Até lá, a "
                    "carteira não muda; só os aportes reequilibram.") if resultado["pesos"] else None,
    }
