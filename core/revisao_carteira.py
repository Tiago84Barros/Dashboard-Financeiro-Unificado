"""Leitura da composição de revisão ("Composição possível com proteção ao
investidor"): categoria, score observado, situação do grupo, ordem e KPIs.

Regra única para ``design.portfolio_review`` (Streamlit) e para a API web.
Nenhuma conta de alocação mora aqui: pesos, saldo e motivos vêm prontos de
``core.portfolio_best_effort``/``core.portfolio_review_routes``.
"""
from __future__ import annotations

import math

TEXTO_SEM_ATIVO = ("O capital permanece 100% não alocado: não há candidato com evidência "
                   "suficiente que comporte os limites de proteção nesta execução.")
TITULO = "Composição possível com proteção ao investidor"
LEGENDA = ("Proposta para revisão. Os pesos se referem ao capital total; "
           "a parcela não alocada não representa um investimento ou retorno presumido.")


def numero(valor: object) -> float | None:
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def categoria(row: dict) -> str:
    return row.get("tipo") or row.get("sector_group") or row.get("setor") or "Não classificado"


def score(row: dict) -> object:
    # B3 traz o score do segmento à parte: ali ``quality`` é só a prioridade
    # interna do otimizador (posição na fila), não um score 0–100.
    # Grupo de uma empresa só: o percentil não compara ninguém (saía 0,0 até a
    # 2.32.0, sai no neutro desde a 2.33.0), e mostrar o número leria como
    # posição no grupo (caso WEGE3, 16/11/2026).
    if row.get("score_sem_par"):
        return None
    if "score_segmento" in row:
        return row["score_segmento"]
    return row.get("type_score", row.get("entry_score", row.get("quality")))


def texto_score(row: dict) -> str:
    if row.get("score_sem_par"):
        return "sem par comparável"
    valor = numero(score(row))
    return f"{valor:.1f}" if valor is not None else "—"


def backtest(row: dict) -> str | None:
    """Situação do grupo de origem, quando a rota informa.

    Na B3 é o segmento no backtest; nos EUA a rota manda o texto pronto em
    ``situacao_grupo`` (indústria aprovada, em observação com a margem, ou de
    amostra abaixo do mínimo), porque lá não há backtest por indústria."""
    if "situacao_grupo" in row:
        return str(row["situacao_grupo"])
    if "aprovado" not in row:
        return None
    if row["aprovado"]:
        return "Segmento aprovado no backtest"
    margem = numero(row.get("evidencia_segmento"))
    if margem is None:
        return "Segmento não aprovado · sem medição"
    return f"Segmento não aprovado · margem {margem:+.1f}%"


def prioridade(row: dict) -> float:
    """Desempate dos cards de mesmo peso: a prioridade de alocação.

    O score exibido não compara grupos: na B3 é do segmento, nos FIIs é
    percentil dentro do tipo. A ordem vem de ``quality``, o critério que a
    rota de revisão maximizou (na B3 já põe aprovados à frente; nos FIIs é a
    utilidade da carteira normal). Nos EUA é a posição na fila da revisão:
    líderes por indústria, indústrias aprovadas antes das demais.
    """
    valor = numero(row.get("quality") if "quality" in row else score(row))
    return -math.inf if valor is None else valor


def tom_score(valor: float | None) -> str:
    """Faixa só para leitura visual do score 0–100; não reclassifica o ativo."""
    if valor is None:
        return "neutro"
    if valor >= 60:
        return "positivo"
    if valor >= 45:
        return "info"
    return "alerta"


def ordenados(itens: list[dict]) -> list[dict]:
    return sorted(itens, key=lambda row: (-float(row["weight"]), -prioridade(row),
                                          str(row["ticker"])))


def kpis(result: dict) -> list[dict]:
    """Os indicadores do topo, com rótulo, valor e linha de apoio prontos."""
    alocado = float(result.get("allocated_weight") or 0.0)
    livre = float(result.get("unallocated_weight") or 0.0)
    itens = result.get("items") or []
    pesos = [float(row["weight"]) for row in itens]
    scores = [s for s in (numero(score(row)) for row in itens) if s is not None]
    n = len(itens)
    sub_alocado = (f"{n} ativo{'s' if n != 1 else ''} · maior peso {max(pesos):.2%}"
                   if pesos else "nenhum ativo comporta os limites")
    saida = [
        {"id": "alocado", "rotulo": "Alocado em ativos", "valor": f"{alocado:.1%}",
         "detalhe": sub_alocado, "tom": "positivo"},
        {"id": "livre", "rotulo": "Capital não alocado", "valor": f"{livre:.1%}",
         "detalhe": "não presume investimento nem retorno", "tom": "neutro"},
    ]
    if scores:
        saida.append({
            "id": "score", "rotulo": "Score médio observado",
            "valor": f"{sum(scores) / len(scores):.1f}",
            "detalhe": f"de {min(scores):.1f} a {max(scores):.1f}", "tom": "info"})
    return saida


def linha_tabela(row: dict) -> dict:
    """Uma linha de "Ver composição em tabela"."""
    return {"Ativo": row["ticker"], "Peso do capital total": f"{row['weight']:.2%}",
            "Categoria / setor": categoria(row), "Score observado": score(row),
            **({"Indústria": row.get("industry_group") or "—",
                "Situação da indústria": backtest(row)}
               if "situacao_grupo" in row else
               {"Segmento": row.get("segmento") or "—",
                "Backtest do segmento": backtest(row)}
               if "aprovado" in row else {})}


def linhas_metas(targets: dict) -> list[dict]:
    """"Metas por categoria e composição obtida"."""
    return [{"Categoria": kind, "Meta mínima": f"{values['minimum']:.0%}",
             "Meta máxima": f"{values['maximum']:.0%}",
             "Alocação obtida": f"{values['actual']:.1%}"}
            for kind, values in (targets or {}).items()]


ROTULO_EXPORTACAO = "Baixar composição para revisão"


def exportacao(result: dict, *, chave: str) -> dict:
    """O arquivo de "Baixar composição para revisão": nome e conteúdo.

    Só a composição visível e as ressalvas, nenhum dado bruto. ``can_publish``
    é sempre False: o arquivo é proposta para revisão, não carteira publicada.
    A mesma regra serve ao Streamlit e à API web.
    """
    targets = {str(tipo): {campo: numero(valor) for campo, valor in dict(faixa).items()}
               for tipo, faixa in (result.get("category_targets") or {}).items()}
    # Números viram float comum (ou None, se NaN): o mesmo arquivo serve ao
    # json.dumps do Streamlit e à resposta JSON da API, que recusa NaN e numpy.
    conteudo = {"status": "proposta_para_revisao", "can_publish": False,
                "items": [{"ticker": str(row["ticker"]), "weight": numero(row["weight"])}
                          for row in result.get("items") or []],
                "unallocated_weight": numero(result.get("unallocated_weight")),
                "reasons": [str(m) for m in result.get("reasons") or []],
                "category_targets": targets}
    return {"rotulo": ROTULO_EXPORTACAO, "arquivo": f"{chave}_composicao.json",
            "conteudo": conteudo}
