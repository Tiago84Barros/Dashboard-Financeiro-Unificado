"""Aprovação de um segmento na Criação de Portfólio B3.

Saiu de `views/portfolio_b3.py` (a função `_aprovado`, que era um fecho
sobre os controles da tela) para que a API da web escolha a mesma base das
safras -- os segmentos aprovados, ou todos quando nenhum passa -- sem
importar a tela. A tela chama esta função com os mesmos controles.

`core.b3_oos_carteira.aprova_economico` é o espelho PIT do modo Econômico,
com as métricas de cada safra e os motivos da reprovação; continua à parte
porque mede outra coisa (a safra passada, não o histórico cheio de hoje).
"""
from __future__ import annotations

import numpy as np

from core import b3_selecao as _selecao

#: q-valor máximo para o teste de retorno com correção FDR.
LIMITE_FDR = 0.10


def margem_pct(val: float, ref: float) -> float:
    """Quanto `val` supera `ref`, em %; 0 quando não há base."""
    # NaN/inf em val/ref (NaN não satisfaz ref<=0) propagaria p/ alpha_selic_medio
    if not (np.isfinite(val) and np.isfinite(ref)) or ref <= 0:
        return 0.0
    return (val / ref - 1) * 100


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    """Q-values BH para controlar falsos positivos entre segmentos."""
    if not p_values:
        return []
    clean = np.asarray([
        min(max(float(value), 0.0), 1.0) if np.isfinite(value) else 1.0
        for value in p_values
    ])
    order = np.argsort(clean)
    ranked = clean[order]
    m = len(clean)
    adjusted = ranked * m / np.arange(1, m + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1].clip(0.0, 1.0)
    out = np.empty(m, dtype=float)
    out[order] = adjusted
    return out.tolist()


def marcar_fdr(resultados: list[dict]) -> None:
    """Grava `q_value_oos` e `fdr_pass` em cada segmento (Benjamini-Hochberg)."""
    q_values = benjamini_hochberg([
        float(result.get("p_value_oos", 1.0)) for result in resultados
    ])
    for result, q_value in zip(resultados, q_values):
        result["q_value_oos"] = q_value
        result["fdr_pass"] = q_value <= LIMITE_FDR


def aprovado(res: dict, *, ano_atual: int, criterio_modo: str, usar_gate_sinal: bool,
             thr_selic: float, thr_ew: float, usar_ew_como_criterio: bool,
             exigir_vantagem_selecao: bool, max_anos_lid: int,
             exigir_resiliencia: bool, thr_roic_spread: float) -> bool:
    """O segmento passa nos portões do modo escolhido? `thr_selic` e `thr_ew`
    em %, `thr_roic_spread` em fração. Os modos estatísticos leem
    `fdr_pass`: chame `marcar_fdr` antes."""
    ultimo_lid_seg = max(res["ultimo_lid"].values()) if res["ultimo_lid"] else 0
    recente = (ano_atual - 1 - ultimo_lid_seg) <= max_anos_lid

    if criterio_modo == "economico":
        # ── MODO BRASIL: critério ECONÔMICO primário, estatística como
        # guarda-corpo. Calibrado para mercado instável e pobre em dados,
        # onde exigir significância estatística reprova quase tudo (amplitude
        # escassa) e o quant perde a vantagem de "tempos normais" (Abis).
        if res.get("val_est", 0.0) <= 0:
            return False
        # Primário: bater a Selic no HISTÓRICO cheio pela margem (thr_selic).
        m_selic_full = margem_pct(res.get("val_est", 0.0), res.get("val_selic", 0.0))
        if m_selic_full < thr_selic:
            return False
        # Segundo portão: bater também o ingênuo 1/N (Pesos Iguais). O
        # Livro do Sistema Quant (cap. 9) define a aprovação como DOIS
        # exames — "se a estratégia não bate a renda fixa por uma margem,
        # não vale o risco; se toda a inteligência não supera dividir
        # igualmente, a inteligência é decorativa" — e só aprova quem passa
        # nos dois. O modo econômico lia apenas o primeiro: o controle
        # "Margem mín. vs Pesos Iguais" ficava INERTE na tela, dando ao
        # usuário a impressão de um piso que nunca era testado. Usa a janela
        # cheia para casar com o teste vs Selic acima (mesma janela).
        if usar_ew_como_criterio and res.get("val_ew", 0.0) > 0:
            if margem_pct(res.get("val_est", 0.0), res.get("val_ew", 0.0)) < thr_ew:
                return False
        # Guarda-corpo estatístico: reprova só EVIDÊNCIA CONTRA — sinal
        # claramente anti-preditivo. NÃO exige prova positiva de significância.
        _ic = float(res.get("rank_ic_mean", float("nan")))
        if np.isfinite(_ic) and _ic < -0.05:
            return False
    else:
        # ── MODOS ESTATÍSTICOS: exigem poder preditivo POSITIVO + significância.
        if res.get("val_est_oos", 0.0) <= 0:
            return False
        if int(res.get("rank_ic_years", 0)) < 2:
            return False
        if not np.isfinite(float(res.get("rank_ic_mean", float("nan")))):
            return False
        if float(res.get("rank_ic_mean")) <= 0:
            return False
        if usar_gate_sinal:
            # Significância do SINAL (Rank-IC) — Grinold-Kahn, macro-neutra.
            # Regra compartilhada: ausência de p-valor (sem dispersão entre
            # os Rank-ICs anuais) NÃO aprova — num modo que exige prova
            # positiva, "não deu para testar" não é prova — e também não é
            # evidência contra: o segmento fica "🟡 Inconclusivo",
            # nunca "❌ Reprovado (evidência contra)".
            # Import tardio: `core.b3_evidence` traz o scipy, e
            # `core.b3_oos_carteira` importa este módulo só pela margem.
            from core.b3_evidence import sinal_significante
            if not sinal_significante(res.get("p_value_ic")):
                return False
        else:
            # Significância do RETORNO de 24m + correção FDR.
            if not res.get("fdr_pass", False):
                return False
        # Consistência vs pares (Equal-Weight), piso opcional thr_ew.
        m_ew = margem_pct(res["val_est_oos"], res["val_ew_oos"])
        if usar_ew_como_criterio and res["val_ew_oos"] > 0 and m_ew < thr_ew:
            return False

    # Teste de seleção (todos os modos): o excesso mensal sobre Pesos
    # Iguais na validação, com intervalo. Antes o modo econômico podia
    # aprovar segmento cuja escolha de líderes perdia do 1/N fora da
    # amostra, porque só olhava a margem acumulada no histórico cheio.
    if _selecao.reprova(res.get("selecao_excesso"), exigir_vantagem_selecao):
        return False
    if not recente:
        return False
    # Trilha de resiliência estrutural (Damodaran, opcional em qualquer modo):
    # ROIC acima do risco-livre na média E na maioria dos anos.
    if exigir_resiliencia:
        _rs = float(res.get("roic_spread_mean", float("nan")))
        _hr = float(res.get("roic_hit_rate", float("nan")))
        if not np.isfinite(_rs) or _rs < thr_roic_spread:
            return False
        if np.isfinite(_hr) and _hr < 0.5:
            return False
    return True


def aprovado_pelos_params(res: dict, params: dict, ano_atual: int) -> bool:
    """`aprovado` com os parâmetros de `criacao_portfolio_b3.params_de_valores`."""
    return aprovado(
        res, ano_atual=ano_atual, criterio_modo=params["criterio_modo"],
        usar_gate_sinal=bool(params["usar_gate_sinal"]),
        thr_selic=float(params["thr_selic_pct"]), thr_ew=float(params["thr_ew_pct"]),
        usar_ew_como_criterio=bool(params["usar_ew_como_criterio"]),
        exigir_vantagem_selecao=bool(params["exigir_vantagem_selecao"]),
        max_anos_lid=int(params["max_anos_lideranca"]),
        exigir_resiliencia=bool(params["exigir_resiliencia"]),
        thr_roic_spread=float(params["thr_roic_spread"]))


#: O aviso da tela quando nenhum segmento passa e as safras usam todos.
AVISO_SAFRAS_SEM_APROVADOS = (
    "Nenhum segmento foi aprovado nesta execução. As safras ano a ano "
    "abaixo reconstroem os líderes de todos os segmentos analisados, o "
    "mesmo conjunto de onde sai a composição para revisão.")


def base_das_safras(resultados: list[dict], params: dict,
                    ano_atual: int) -> tuple[list[dict], bool]:
    """(base, sem aprovados): os segmentos aprovados, ou todos quando nenhum
    passa -- a base que a tela entrega às safras (`aprovados or resultados`).
    O segundo item diz se a base caiu para todos os analisados."""
    marcar_fdr(resultados)
    aprovados = [r for r in resultados if aprovado_pelos_params(r, params, ano_atual)]
    if aprovados:
        return aprovados, False
    return resultados, bool(resultados)
