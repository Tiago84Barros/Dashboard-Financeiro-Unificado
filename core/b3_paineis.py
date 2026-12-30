"""Composição e diagnósticos da carteira selecionada, sem interface nem I/O."""
from collections import Counter, defaultdict
from math import isfinite

import numpy as np
import pandas as pd

from core import b3_rota_valor as _rota_valor
from core.b3_aprovacao_segmento import margem_pct
from core.pesos_por_score import rank_ticker as _rank_ticker


def _numero(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if isfinite(n) else None


def _alfa(res, chave):
    valor, base = _numero(res.get("val_est_oos")), _numero(res.get(chave))
    if valor is None or base is None or base <= 0:
        return None
    return margem_pct(valor, base)


def itens_da_revisao(
    proposal: dict,
    proximos_uniq: list[dict],
    resultados: list[dict],
    df_set: pd.DataFrame,
) -> list[dict]:
    """Converte a composição de `b3_review` no formato de `proximos_uniq`.

    Os painéis analíticos leem setor, segmento, alfa e rank de cada ativo. O
    ticker que já era líder aproveita a ficha montada pela rota normal; os
    demais recebem a ficha do segmento em que têm o maior score do próximo
    ano. O peso é sempre o da composição para revisão.
    """
    fichas = {str(p["tk"]).upper().replace(".SA", ""): p for p in proximos_uniq or []}
    por_chave = {(r.get("setor") or "Não classificado", r.get("subsetor"),
                  r.get("segmento")): r for r in resultados or []}
    melhor_seg: dict[str, tuple[float, dict]] = {}
    for res in resultados or []:
        for tk, score in (res.get("score_proximo") or {}).items():
            chave = str(tk).upper().replace(".SA", "")
            try:
                valor = float(score)
            except (TypeError, ValueError):
                continue
            if not np.isfinite(valor):
                continue
            if chave not in melhor_seg or valor > melhor_seg[chave][0]:
                melhor_seg[chave] = (valor, res)

    _ctk = "ticker" if df_set is not None and "ticker" in df_set.columns else None
    itens: list[dict] = []
    for row in proposal.get("items") or []:
        tk = str(row.get("ticker") or "").upper().replace(".SA", "")
        peso = float(row.get("weight") or 0.0)
        if not tk or peso <= 0:
            continue
        if tk in fichas:
            item = dict(fichas[tk])
        else:
            # O segmento de onde a composição tirou o ticker manda; o de maior
            # score só vale para proposta montada sem essa informação.
            res = por_chave.get((row.get("setor"), row.get("subsetor"), row.get("segmento")))
            if res is not None and row.get("score_segmento") is not None:
                score = float(row["score_segmento"])
            else:
                score, res = melhor_seg.get(
                    tk, (float(row.get("score_segmento") or 0.0), {}))
            nome = tk
            if _ctk and "nome_empresa" in df_set.columns:
                _n = df_set.loc[df_set[_ctk] == tk, "nome_empresa"]
                if not _n.empty and isinstance(_n.iloc[0], str):
                    nome = _n.iloc[0][:24]
            item = {
                "tk": tk, "nome": nome, "score": score,
                "score_sem_par": bool(res.get("score_sem_par")) if res else False,
                "setor": res.get("setor") or row.get("setor"),
                "subsetor": res.get("subsetor"),
                "segmento": res.get("segmento"),
                "alpha_selic": _alfa(res, "val_selic_oos"),
                "alpha_ew": _alfa(res, "val_ew_oos"),
                "rank_score": _rank_ticker(res.get("score_proximo") or {}, tk) if res else None,
            }
        item["peso"] = peso
        itens.append(item)
    return itens


def itens_rota_valor(estado: dict | None, resultados: list[dict],
                      df_set: pd.DataFrame) -> list[dict]:
    """A carteira rota de valor de hoje no formato de `proximos_uniq`.

    Setor, segmento, alfa e rank vêm de `itens_da_revisao` (o segmento em
    que o ticker tem o maior score do próximo ano); o peso é o da rota
    (partes iguais). Cada item ganha o motivo da rota, a nota da rota e a
    margem, e a lista sai na ordem da tabela (`tabela_para_exibicao`).
    """
    estado = estado or {}
    pesos = estado.get("pesos") or {}
    exibir = _rota_valor.tabela_para_exibicao(estado.get("tabela"))
    if not pesos or exibir.empty:
        return []
    def _norm(t) -> str:
        return str(t).upper().replace(".SA", "")

    pesos = {_norm(t): p for t, p in pesos.items()}
    exibir = exibir.assign(Ticker=exibir["Ticker"].map(_norm)).drop_duplicates("Ticker")
    # A lista do estudo traz a ordem pronta; a rota inteira segue a tabela.
    ordem = [t for t in (estado.get("ordem") or exibir["Ticker"]) if t in pesos]
    ordem += sorted(t for t in pesos if t not in set(ordem))
    itens = itens_da_revisao(
        {"items": [{"ticker": t, "weight": pesos[t]} for t in ordem]},
        [], resultados, df_set)
    por_tk = exibir.set_index("Ticker")
    for item in itens:
        tk = item["tk"]
        if tk in por_tk.index:
            linha = por_tk.loc[tk]
            item["nota_rota"] = _numero(linha["Nota da rota"])
            if pd.notna(linha["Por quê"]):
                item["motivos"] = [str(linha["Por quê"])]
    return itens


def distribuicao(itens):
    """Soma de pesos fracionários por setor, sem normalizar capital não alocado."""
    setores = defaultdict(float)
    vistos = set()
    for item in itens:
        peso = _numero(item.get("peso"))
        if peso is None or peso < 0 or item["tk"] in vistos:
            return []
        vistos.add(item["tk"])
        if peso:
            setores[item.get("setor") or "Não classificado"] += peso
    total = sum(setores.values())
    if not total or total > 1 + 1e-9:
        return []
    if 1 - total > 1e-3:
        setores["Não alocado"] += 1 - total
    return [{"nome": nome, "valor": peso * 100} for nome, peso in
            sorted(setores.items(), key=lambda x: -x[1])]


def diagnosticos(itens, resultados, rota):
    """Convicção de 0 a 100, dominância em anos distintos e contagens por grupo."""
    selecionados = {p["tk"] for p in itens}
    anos = defaultdict(set)
    scores = {}
    ultimo = None
    for r in resultados:
        for linha in r.get("lideres_rows", []):
            tk, ano = linha.get("ticker"), _numero(linha.get("Ano"))
            if tk in selecionados and ano is not None:
                anos[tk, linha.get("SETOR"), linha.get("SEGMENTO")].add(int(ano))
        if rota:
            continue
        for linha in r.get("score_rows", []):
            ano = _numero(linha.get("Ano"))
            if ano is None or (ultimo is not None and ano < ultimo):
                continue
            if ano != ultimo:
                scores.clear()
                ultimo = ano
            tk, nota = linha.get("ticker"), _numero(linha.get("Score_Ajustado"))
            if tk in selecionados and nota is not None:
                scores[tk] = max(nota, scores.get(tk, nota))
    if rota:
        scores = {p["tk"]: p["nota_rota"] for p in itens if _numero(p.get("nota_rota")) is not None}
    elif scores:
        menor, maior = min(scores.values()), max(scores.values())
        scores = {tk: (v - menor) / (maior - menor + 1e-9) * 100 for tk, v in scores.items()}

    def contagem(chave, limite=None):
        grupos = Counter(p[chave] for p in itens if p.get(chave))
        return [{"nome": k, "valor": v} for k, v in grupos.most_common(limite)]

    return {
        "pizza": distribuicao(itens),
        "conviccao": [{"nome": k, "valor": v} for k, v in
                      sorted(scores.items(), key=lambda x: (-x[1], x[0]))],
        "dominancia": [{"ticker": tk, "setor": setor, "segmento": seg, "anos": sorted(datas)}
                       for (tk, setor, seg), datas in sorted(anos.items(), key=lambda x: -len(x[1]))],
        "setores": contagem("setor"), "segmentos": contagem("segmento", 12),
        "benchmark": [{"ticker": p["tk"], "segmento": p.get("segmento"), "setor": p.get("setor"),
                       "rank": _numero(p.get("rank_score")), "selic": _numero(p.get("alpha_selic")),
                       "iguais": _numero(p.get("alpha_ew"))} for p in itens],
    }
