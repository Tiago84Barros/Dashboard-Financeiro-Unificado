"""Do relatório de validação ao plano da versão congelada (sem banco).

O passo que grava mora em ``scripts/validar_base.py --congelar``; aqui fica
só a regra, testada no CI com dado sintético:

* cada checagem que tira ativo ou dia diz em que tabela(s) a decisão vale
  (``DESTINO_EXCLUSOES``). Checagem que exclui algo e não está no mapa faz o
  congelamento FALHAR: exclusão que não chega à versão é defeito silencioso;
* ``SO_REGISTRO``: exclusões cuja chave não é um ativo (ficam só no
  relatório, com o motivo);
* ``plano``: para cada tabela do inventário, de onde a versão lê (a tabela
  viva ou a cópia no esquema ``base_validada``) e o filtro (corte + exclusões).
"""
from __future__ import annotations

from datetime import date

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
    "Saltos: EUA (yfinance)": ("market_us.prices_daily",),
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
