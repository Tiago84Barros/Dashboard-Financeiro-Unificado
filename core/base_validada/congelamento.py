"""Do relatório de validação ao plano da versão congelada (sem banco).

O passo que grava mora em ``scripts/validar_base.py --congelar``; aqui fica
só a regra, testada no CI com dado sintético:

* cada checagem que tira ativo ou dia diz em que tabela(s) a decisão vale
  (``DESTINO_EXCLUSOES``). Checagem que exclui algo e não está no mapa faz o
  congelamento FALHAR: exclusão que não chega à versão é defeito silencioso;
* ``SO_REGISTRO``: exclusões cuja chave não é um ativo (ficam só no
  relatório, com o motivo);
* ``plano``: para cada tabela do inventário, de onde a versão lê (a tabela
  viva ou a cópia no esquema ``base_validada``) e o filtro (corte + exclusões);
* ``impressoes`` / ``conferir_impressoes``: a validação grava a impressão
  (linhas, soma) de cada tabela até o corte, no início e no fim da rodada; o
  congelamento mede de novo, no mesmo retrato em que copia, e recusa se algo
  mudou. Sem isso, um preço gravado entre a validação e o congelamento
  entraria na versão aprovada sem ter sido checado.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import text

from core.base_validada import inventario
from core.base_validada import versao as V

# nome da checagem -> tabelas em que o ativo/dia excluído sai
DESTINO_EXCLUSOES: dict[str, tuple[str, ...]] = {
    # brapi e COTAHIST discordam e não se sabe qual erra: o ativo sai das
    # tabelas que dependem da brapi
    "Cruzamento B3: brapi × COTAHIST": ("market.historical_prices",
                                        "market.price_adjustment_factor"),
    "Saltos: ações B3 (COTAHIST)": ("market.b3_security_history",),
    "Saltos: FIIs B3 (COTAHIST)": ("market.fii_b3_security_history",),
    "Saltos: fundos B3 BDI 13/14 (COTAHIST)": ("market.fundos_b3_security_history",),
    "Saltos: EUA (yfinance)": ("market_us.prices_daily",),
    "Saltos: EUA ajustado (yfinance)": ("market_us.prices_daily",),
    "Preço inválido: ações B3 (COTAHIST)": ("market.b3_security_history",),
    "Preço inválido: FIIs B3 (COTAHIST)": ("market.fii_b3_security_history",),
    "Preço inválido: fundos B3 BDI 13/14 (COTAHIST)": ("market.fundos_b3_security_history",),
    "Preço inválido: EUA diário (yfinance)": ("market_us.prices_daily",),
    "Preço inválido: EUA mensal": ("market_us.prices_monthly",),
    "Desdobramentos B3 × COTAHIST bruto": ("market.b3_security_history",),
    "Desdobramentos EUA × yfinance ajustado": ("market_us.prices_daily",
                                               "market_us.prices_monthly"),
    "Proventos B3 × preço da véspera": ("market.dividends",),
    "Proventos EUA × preço da véspera": ("market_us.dividends",),
}

# exclusões que não são de ativo: ficam registradas no relatório, não no filtro
SO_REGISTRO: dict[str, str] = {
    "Datas: velas mensais da brapi carimbadas no dia 1":
        "a chave é um grupo de linhas (fonte + dia 1), não um ativo; o estudo "
        "diário já filtra a fonte e o dia",
}


def exclusoes_por_tabela(checagens: list[dict]) -> dict[str, list[dict]]:
    """Junta ``excluidos`` e ``dias`` do relatório por tabela de destino.

    ``checagens``: os itens de ``grupos`` do JSON do relatório.
    """
    out: dict[str, list[dict]] = {}
    sem_destino = []
    for c in checagens:
        itens = [{"chave": e["chave"], "motivo": f"{c['nome']}: {e['motivo']}"}
                 for e in c.get("excluidos", [])]
        itens += [{"chave": d["chave"], "data": d["data"], "acao": d["acao"],
                   "motivo": f"{c['nome']}: {d['motivo']}"} for d in c.get("dias", [])]
        if not itens or c["nome"] in SO_REGISTRO:
            continue
        destinos = DESTINO_EXCLUSOES.get(c["nome"])
        if destinos is None:
            sem_destino.append(c["nome"])
            continue
        for t in destinos:
            if t not in inventario.POR_NOME:
                raise V.BaseNaoValidada(f"destino {t} de {c['nome']} fora do inventário")
            out.setdefault(t, []).extend(itens)
    if sem_destino:
        raise V.BaseNaoValidada(
            "checagens que excluem ativo ou dia sem tabela de destino definida "
            "(core/base_validada/congelamento.py::DESTINO_EXCLUSOES): "
            + "; ".join(sem_destino))
    return out


def _existe(con, tabela: str) -> bool:
    return con.execute(text("select to_regclass(:t) is not null"), {"t": tabela}).scalar()


def impressoes(con, data_corte: date) -> dict[str, list | None]:
    """{tabela: [linhas, soma]} de cada tabela do inventário até o corte, sem exclusões.

    Tabela que ainda não existe (a busca lenta das saídas EUA cria as dela)
    fica ``None``: a validação segue e aponta a lacuna; o congelamento recusa.
    """
    return {t.nome: (list(V.medir(con, t.nome, V.filtro_de(t, data_corte, [])))
                     if _existe(con, t.nome) else None)
            for t in inventario.TABELAS}


def conferir_impressoes(relatorio: dict, agora: dict[str, list]) -> None:
    """Recusa se a base de agora não é a que a validação viu."""
    imp = relatorio.get("impressoes") or {}
    if not imp.get("inicio") or not imp.get("fim"):
        raise V.BaseNaoValidada("o relatório não guarda a impressão da base validada: "
                                "rode a validação completa do corte de novo")
    durante = sorted(t for t in imp["inicio"] if imp["inicio"][t] != imp["fim"].get(t))
    if durante:
        raise V.BaseNaoValidada("a base mudou durante a validação (" + ", ".join(durante)
                                + "): rode a validação de novo com a rotina parada")
    faltam = sorted(t for t in agora if agora[t] is None)
    if faltam:
        raise V.BaseNaoValidada("tabela(s) do inventário inexistente(s) no banco: "
                                + ", ".join(faltam))
    depois = sorted(t for t in agora if [*agora[t]] != imp["fim"].get(t))
    if depois:
        raise V.BaseNaoValidada("a base mudou desde a validação (" + ", ".join(depois)
                                + "): valide de novo antes de congelar")


DIARIO_EUA, MENSAL_EUA = "market_us.prices_daily", "market_us.prices_monthly"


def propagar_ao_mensal(dias_diarios: list[dict], mensal: pd.DataFrame) -> list[dict]:
    """Leva ao mensal EUA os dias com defeito do diário.

    ``prices_monthly`` é derivada do último pregão de cada mês do diário e
    guarda ``total_return`` calculado dele; a cópia congelada não é
    recalculada. Em quarentena, por isso:

    * dia tirado que é o fim de mês do mensal: o mês sai ("tirar") e o mês
      seguinte vira "quebra" (o retorno dele partia do preço errado);
    * quebra de nível no diário: o primeiro mês que a contém vira "quebra".

    ``mensal``: ``symbol``, ``month_end`` dos ativos afetados.
    """
    if not dias_diarios or mensal.empty:
        return []
    m = mensal.assign(month_end=pd.to_datetime(mensal["month_end"]))
    por = {s: g["month_end"].sort_values().reset_index(drop=True) for s, g in m.groupby("symbol")}
    out, vistos = [], set()

    def add(chave, data, acao, motivo):
        k = (chave, data, acao)
        if k not in vistos:
            vistos.add(k)
            out.append({"chave": chave, "data": str(data.date()), "acao": acao,
                        "motivo": f"do diário: {motivo}"})
    for d in dias_diarios:
        datas = por.get(d["chave"])
        if datas is None or not d.get("data"):
            continue
        dia = pd.Timestamp(d["data"])
        if d["acao"] == "tirar":
            i = datas[datas == dia].index
            if len(i):
                add(d["chave"], dia, "tirar", d["motivo"])
                if i[0] + 1 < len(datas):
                    add(d["chave"], datas[i[0] + 1], "quebra",
                        f"retorno a partir de mês tirado ({d['motivo']})")
        elif d["acao"] == "quebra":
            depois = datas[datas >= dia]
            if len(depois):
                add(d["chave"], depois.iloc[0], "quebra", d["motivo"])
    return out


def com_mensal_propagado(con, exclusoes: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """``exclusoes`` com os dias do diário EUA levados ao mensal (consulta o banco)."""
    dias = [e for e in exclusoes.get(DIARIO_EUA, []) if e.get("data")]
    if not dias:
        return exclusoes
    simbolos = sorted({e["chave"] for e in dias})
    r = con.execute(text(f"select symbol, month_end from {MENSAL_EUA} "
                         "where symbol = any(:s)"), {"s": simbolos})
    mensal = pd.DataFrame(r.fetchall(), columns=["symbol", "month_end"])
    extra = propagar_ao_mensal(dias, mensal)
    if not extra:
        return exclusoes
    out = dict(exclusoes)
    out[MENSAL_EUA] = list(exclusoes.get(MENSAL_EUA, [])) + extra
    return out


def plano(nome: str, data_corte: date, exclusoes: dict[str, list[dict]]) -> dict[str, dict]:
    """{tabela: {fisica, filtro, copia, fonte}} para todas as tabelas do inventário."""
    V.caminho(nome)  # valida o nome
    out = {}
    for t in inventario.TABELAS:
        out[t.nome] = {
            "fisica": V.nome_copia(nome, t.nome) if t.copiar else t.nome,
            "filtro": V.filtro_de(t, data_corte, exclusoes.get(t.nome, [])),
            "copia": t.copiar,
            "fonte": t.fonte,
        }
    return out


# --- Reaproveitar a cópia de uma versão anterior ---------------------------------
#
# Copiar de novo uma tabela que não mudou dobra o disco sem ganho: a
# fii_metric_observations sozinha ocupa ~500 MB e o C: tem pouca folga. A
# versão nova lê a cópia da versão anterior quando ela, sob o filtro NOVO,
# tem as mesmas linhas e a mesma soma que a tabela viva. A conferência do
# leitor (linhas e soma) continua valendo: se alguém apagar a cópia antiga,
# as duas versões falham, nunca leem outro dado.

def copias_anteriores(tabela: str, versoes: list[dict] | None = None) -> list[tuple[str, str]]:
    """[(versão, tabela física)] das cópias de ``tabela``, versão mais nova primeiro.

    ``versoes``: manifestos (padrão: os gravados em ``data/base_validada``).
    Uma física repetida (versão que já reaproveitava) entra uma vez só.
    """
    if versoes is None:
        import json
        versoes = [json.loads(p.read_text(encoding="utf-8"))
                   for p in sorted(V.DIR_VERSOES.glob("base_*.json"))]
    out, vistas = [], set()
    for m in sorted(versoes, key=lambda m: m.get("nome", ""), reverse=True):
        t = (m.get("tabelas") or {}).get(tabela)
        if not m.get("aprovada") or not t or not t.get("copia"):
            continue
        if t["fisica"] not in vistas:
            vistas.add(t["fisica"])
            out.append((m["nome"], t["fisica"]))
    return out


def copia_reaproveitavel(con, filtro: str, medida: tuple[int, str],
                         anteriores: list[tuple[str, str]]) -> tuple[str, str] | None:
    """A primeira cópia anterior igual à tabela viva sob ``filtro``, ou None."""
    for versao, fisica in anteriores:
        if not _existe(con, fisica):
            continue
        if V.medir(con, fisica, filtro) == tuple(medida):
            return versao, fisica
    return None
