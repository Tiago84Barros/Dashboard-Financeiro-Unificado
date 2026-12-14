"""Geração da carteira B3 por segmento: reconstrução histórica, backtest e pesos.

Movido de ``views/portfolio_b3.py`` sem mudança de regra, para que a geração da
carteira B3 rode fora do Streamlit (a API da web não importa ``views/``). A tela
reimporta estes nomes; os números são os mesmos.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import core.b3_selecao as _selecao
import core.b3_universo_pit as _upit
from core.b3_evidence import teste_t_unilateral
from core.b3_score_universo import (
    PITCoverage,
    _aplicar_cheapness,
    _apply_cap_soft,
    _apply_decay_penalty,
    _div_mes_sanitizado,
    _get_pesos_setor,
    _mapa_sem_resiliencia,
    _score_historico_ano_com_cobertura,
    _select_n_heuristica,
    _weights_from_scores,
)
from core.b3_vigencia import REBAL_MONTH as _REBAL_MONTH


def _ticker_key(value: object) -> str:
    return str(value or "").upper().replace(".SA", "").strip()


def _simular_seg_backtest(
    df_prec_seg: pd.DataFrame,
    lids_por_ano: dict[int, list[str]],
    pesos_por_ano: dict[int, dict[str, float]],
    aporte: float,
    taxa_selic_aa: float,
    selic_macro: dict[int, float],
    dividendos: dict[str, pd.Series] | None = None,
    cost_cfg=None,
    details_out: dict | None = None,
) -> tuple[float, float, float, dict[str, float]]:
    """
    Reconstrói a carteira por segmento usando líderes identificados por ano.
    Reinveste dividendos mensais por ação quando dividendos != None.
    Retorna (valor_estrategia, valor_selic, valor_ew).
    """
    if df_prec_seg.empty:
        return 0.0, 0.0, 0.0, {}
    from core.transaction_costs import CostConfig, custo_compra
    # B3-08 (auditoria app4, item 19): custo LIGADO por padrao. As duas
    # chamadas da tela ja passavam `brasil_pf_default()`; o default
    # desligado so servia a quem esquecesse o argumento -- e quem esquece
    # publica retorno bruto como se fosse o do investidor. Quem quer o
    # bruto (teste de contabilidade, comparacao) pede
    # `CostConfig.desligado()` explicitamente.
    if cost_cfg is None:
        cost_cfg = CostConfig.brasil_pf_default()

    all_tks = list(df_prec_seg.columns)
    cotas_est: dict[str, float] = {tk: 0.0 for tk in all_tks}
    cotas_ew:  dict[str, float] = {tk: 0.0 for tk in all_tks}
    selic_acum = 0.0
    ultimo_ano = -1
    pesos_est: dict[str, float] = {}
    last_prices: dict[str, float] = {}
    caixa_est = 0.0
    caixa_ew = 0.0
    prev_est = prev_ew = prev_selic = None
    monthly_returns: list[dict] = []
    # Último mês com preço de cada papel. Depois dele o papel não existe mais
    # (saiu da bolsa): a posição vira caixa pelo último preço e volta a ser
    # investida. Sem isso o valor ficava congelado no último preço para
    # sempre, rendendo zero — nem a perda seguia, nem o dinheiro trabalhava.
    ultimo_preco_em = {tk: df_prec_seg[tk].last_valid_index() for tk in all_tks}

    for dt, row in df_prec_seg.iterrows():
        ano = dt.year
        mes = dt.month
        selic_aa_ano = selic_macro.get(ano, taxa_selic_aa)
        taxa_m = (1 + selic_aa_ano) ** (1 / 12) - 1
        selic_acum = selic_acum * (1 + taxa_m) + aporte

        # Rebalance realista (auditoria 2026-07): líderes do ano N assumem a
        # partir de ABRIL (FY N−1 publicado até 31/03). Jan–mar mantêm a
        # carteira do ano anterior.
        if ano != ultimo_ano and mes >= _REBAL_MONTH:
            ultimo_ano = ano
            lids = lids_por_ano.get(ano, [])
            if lids:
                pesos_est = pesos_por_ano.get(
                    ano, {tk: 1.0 / len(lids) for tk in lids})
            # sem líderes p/ o ano (ex.: ano corrente, fora do loop de
            # scoring): mantém a carteira vigente — antes a estratégia
            # parava de aportar enquanto Selic/EW seguiam (viés contra a
            # estratégia no ano corrente).

        for tk in all_tks:
            fim_tk = ultimo_preco_em.get(tk)
            if fim_tk is None or dt <= fim_tk or tk not in last_prices:
                continue
            if cotas_est[tk] > 0:
                caixa_est += cotas_est[tk] * last_prices[tk]
                cotas_est[tk] = 0.0
            if cotas_ew[tk] > 0:
                caixa_ew += cotas_ew[tk] * last_prices[tk]
                cotas_ew[tk] = 0.0

        # Reinvestimento de dividendos
        if dividendos:
            for tk in all_tks:
                px_tk = float(row.get(tk, 0) or 0)
                if px_tk <= 0:
                    continue
                div = _div_mes_sanitizado(dividendos.get(tk), ano, mes, tk, px_tk)
                if div > 0:
                    if cotas_est[tk] > 0:
                        cotas_est[tk] += div * cotas_est[tk] / px_tk
                    if cotas_ew[tk] > 0:
                        cotas_ew[tk] += div * cotas_ew[tk] / px_tk

        # Estratégia
        est_disp = [tk for tk in pesos_est if pd.notna(row.get(tk)) and float(row.get(tk, 0) or 0) > 0]
        caixa_est += aporte
        if est_disp:
            tw = sum(pesos_est.get(tk, 0.0) for tk in est_disp) or 1.0
            for tk in est_disp:
                gross = caixa_est * pesos_est.get(tk, 0.0) / tw
                net = max(gross - custo_compra(tk, gross, cost_cfg), 0.0)
                cotas_est[tk] += net / float(row[tk])
            caixa_est = 0.0

        # EW benchmark
        ew_disp = [tk for tk in all_tks if pd.notna(row.get(tk)) and float(row.get(tk, 0) or 0) > 0]
        caixa_ew += aporte
        for tk in ew_disp:
            last_prices[tk] = float(row[tk])
        if ew_disp:
            for tk in ew_disp:
                gross = caixa_ew / len(ew_disp)
                net = max(gross - custo_compra(tk, gross, cost_cfg), 0.0)
                cotas_ew[tk] += net / float(row[tk])
            caixa_ew = 0.0

        current_est = caixa_est + sum(
            cotas_est[tk] * last_prices[tk]
            for tk in all_tks if tk in last_prices
        )
        current_ew = caixa_ew + sum(
            cotas_ew[tk] * last_prices[tk]
            for tk in all_tks if tk in last_prices
        )
        if prev_est and prev_ew and prev_selic:
            monthly_returns.append({
                "Data": dt,
                "strategy": (current_est - aporte) / prev_est - 1.0,
                "selic": (selic_acum - aporte) / prev_selic - 1.0,
                "equal_weight": (current_ew - aporte) / prev_ew - 1.0,
            })
        prev_est, prev_ew, prev_selic = current_est, current_ew, selic_acum

    def _val(cotas: dict[str, float]) -> float:
        cash = caixa_est if cotas is cotas_est else caixa_ew
        return cash + sum(
            cotas[tk] * last_prices[tk]
            for tk in all_tks
            if tk in cotas and tk in last_prices
        )

    contrib_est = {
        tk: cotas_est[tk] * last_prices[tk]
        for tk in all_tks
        if tk in cotas_est and tk in last_prices
    }
    if details_out is not None:
        details_out["monthly_returns"] = monthly_returns
        details_out["pending_cash_strategy"] = float(caixa_est)
        details_out["pending_cash_equal_weight"] = float(caixa_ew)
    return _val(cotas_est), selic_acum, _val(cotas_ew), contrib_est


def _processar_segmento(
    tickers: list[str],
    hist_batch: dict[str, pd.DataFrame],
    df_precos_all: pd.DataFrame,
    setor: str,
    subsetor: str,
    segmento: str,
    taxa_selic_aa: float,
    selic_macro: dict[int, float],
    macro_history: dict[int, dict[str, float]],
    aporte: float,
    ano_inicio: int,
    gamma: float,
    cap: float,
    soft: float,
    dividendos: dict[str, pd.Series] | None = None,
    janela_val_anos: int = 2,
    cheapness_weight: float = 0.0,
    walk_forward: bool = False,
    cap_adaptativo: bool = False,
    elegibilidade_pit: dict[int, dict] | None = None,
    saidas_elegiveis: dict[str, set[int]] | None = None,
    saidas_ultimo_pregao: dict[str, pd.Timestamp] | None = None,
    parados_hoje: set[str] | None = None,
    fora_hoje: set[str] | None = None,
) -> dict | None:
    """
    Roda o engine de scoring ano-a-ano para um segmento.

    ``saidas_elegiveis`` (core.b3_saidas): empresas que SAÍRAM da bolsa e os
    anos de decisão em que podiam concorrer (listadas no rebalanceamento e,
    com piso de tamanho, grandes o bastante na época). Entram só na
    reconstrução histórica — nunca na carteira do próximo ano (AUD-2).

    ``elegibilidade_pit`` (core.b3_universo_pit): por ano de decisão, quem
    estava abaixo do piso de liquidez COM O VOLUME DA ÉPOCA. Esses nomes não
    concorrem à liderança naquele ano. Também traz os PARADOS da época
    (sem negócio há mais de ``core.b3_universo_pit.DIAS_PARADO`` dias).

    ``parados_hoje``: tickers parados na data de HOJE. Não concorrem à carteira
    do próximo ano — não dá para comprá-los —, mas seguem na reconstrução nos
    anos em que negociavam (tirá-los do segmento inteiro seria sobrevivência).

    ``fora_hoje``: tickers abaixo dos pisos de tamanho/liquidez com a foto de
    HOJE. Mesma regra dos parados: fora da carteira do próximo ano, dentro da
    reconstrução nos anos em que a época os aceitava (look-ahead, auditoria
    app4 — antes o filtro de hoje apagava o passado de quem encolheu).
    Retorna dict com líderes, backtest e score para o próximo ano, ou None.
    """
    if len(tickers) < 1:
        return None
    saidas_elegiveis = saidas_elegiveis or {}
    tickers_vivos = [tk for tk in tickers if tk not in saidas_elegiveis]
    tickers_saidos = [tk for tk in tickers if tk in saidas_elegiveis]
    tickers_saidos_por_ano: dict[int, list[str]] = {}
    # Score para o próximo ano (dados até ano_atual - 1). Só empresas listadas
    # hoje: quem saiu da bolsa não é comprável (AUD-2). Pelo mesmo motivo sai
    # quem está listado mas parado hoje (B3-06/07) e quem está abaixo dos
    # pisos de hoje. Segmento sem nenhum comprável sai antes da reconstrução.
    _nao_compraveis = (parados_hoje or set()) | (fora_hoje or set())
    tickers_compraveis = [tk for tk in tickers_vivos
                          if _ticker_key(tk) not in _nao_compraveis]
    if not tickers_compraveis:
        return None

    pesos = _aplicar_cheapness(_get_pesos_setor(setor), cheapness_weight)
    tk_grupos = {tk: {"SETOR": setor, "SUBSETOR": subsetor, "SEGMENTO": segmento}
                 for tk in tickers}

    ano_atual = pd.Timestamp.now().year
    anos_lideranca: dict[str, int] = {}
    liderancas_hist: dict[str, list[int]] = {tk: [] for tk in tickers}
    lids_por_ano: dict[int, list[str]]    = {}
    pesos_por_ano: dict[int, dict[str, float]] = {}
    anos_com_score: list[int]              = []
    score_rows: list[dict]                 = []
    lideres_rows: list[dict]               = []
    constraint_warnings: list[str]         = []
    pit_por_ano: dict[int, PITCoverage]    = {}
    pit_historico = PITCoverage()
    universo_excluidos: dict[int, list[str]] = {}
    # Anos cujo score saiu sem os ajustes de resiliência (INF-M4). Lido
    # ANTES do _apply_decay_penalty, que devolve dict puro sem a marca.
    anos_sem_resiliencia: list[int] = []

    for ano in range(ano_inicio, ano_atual):
        # Quem saiu da bolsa só concorre nos anos em que estava listado; fora
        # deles não é "excluído por liquidez", simplesmente não existia.
        tickers_existentes = tickers_vivos + [
            tk for tk in tickers_saidos if ano in saidas_elegiveis[tk]]
        tickers_ano = _upit.filtrar(tickers_existentes, elegibilidade_pit, ano,
                                    chave=_ticker_key)
        _saidos_ano = [tk for tk in tickers_saidos if tk in tickers_ano]
        if _saidos_ano:
            tickers_saidos_por_ano[ano] = _saidos_ano
        if len(tickers_ano) < len(tickers_existentes):
            universo_excluidos[ano] = sorted(set(tickers_existentes) - set(tickers_ano))
        if not tickers_ano:
            continue
        score_map, pit_ano = _score_historico_ano_com_cobertura(
            hist_batch, tickers_ano, ano, pesos, tk_grupos, lag=1,
            macro_by_year=macro_history or None,
        )
        if not score_map:
            continue
        if _mapa_sem_resiliencia(score_map):
            anos_sem_resiliencia.append(ano)
        pit_por_ano[ano] = pit_ano
        pit_historico = pit_historico + pit_ano
        score_map = _apply_decay_penalty(score_map, anos_lideranca)
        anos_com_score.append(ano)
        for tk, score in score_map.items():
            score_rows.append({
                "Ano": ano, "ticker": tk, "Score_Ajustado": float(score),
                "SETOR": setor, "SUBSETOR": subsetor, "SEGMENTO": segmento,
            })

        ranked = sorted(score_map.items(),
                     key=lambda x: (-float(x[1]), str(x[0])))
        scores_desc = [s for _, s in ranked[:3]]
        from core.portfolio_constraints import minimum_assets_for_cap
        n = _select_n_heuristica(scores_desc) if len(ranked) >= 2 else 1
        # Cap adaptativo (mercado B3, raso): não força um mínimo de ativos que o
        # segmento não tem — relaxa o teto por ativo até ficar viável.
        _min_n = 1 if cap_adaptativo else minimum_assets_for_cap(cap)
        n = min(len(ranked), max(n, _min_n))
        lids = [tk for tk, _ in ranked[:n] if tk in tickers_ano]

        lids_por_ano[ano] = lids
        for tk in lids:
            lideres_rows.append({
                "Ano": ano, "ticker": tk,
                "SETOR": setor, "SUBSETOR": subsetor, "SEGMENTO": segmento,
            })
        if lids and len(lids) >= 2:
            _cap_ef = max(cap, 1.0 / len(lids)) if cap_adaptativo else cap
            try:
                w = _apply_cap_soft(_weights_from_scores(lids, score_map, gamma), _cap_ef, soft)
            except ValueError as exc:
                w = {tk: 1.0 / len(lids) for tk in lids}
                constraint_warnings.append(f"{ano}: {exc}")
        elif lids:
            w = {lids[0]: 1.0}
        else:
            w = {}
        pesos_por_ano[ano] = w

        novos = set(lids)
        for tk in list(anos_lideranca):
            if tk not in novos:
                del anos_lideranca[tk]
        # Itera a LISTA (ordenada por score), não o set: iteração de conjunto
        # varia entre processos. Aqui os valores não dependem da ordem, mas a
        # ordem de inserção do dict sim — e dicts alimentam outras estruturas.
        for tk in dict.fromkeys(lids):
            anos_lideranca[tk] = anos_lideranca.get(tk, 0) + 1
            liderancas_hist[tk].append(ano)

    if not anos_com_score:
        return None

    score_proximo, pit_proximo = _score_historico_ano_com_cobertura(
        hist_batch, tickers_compraveis, ano_atual, pesos, tk_grupos, lag=1,
        macro_by_year=macro_history or None,
    )
    if not score_proximo:
        return None
    # A nota é percentil DENTRO do grupo; com uma só comprável não há par e
    # ela não mede nada (caso WEGE3, 16/11/2026; até a 2.32.0 saía 0,0, desde
    # a 2.33.0 sai no neutro -- achado D2). A régua continua
    # sendo a das compráveis de hoje, análoga às elegíveis da época que o laço
    # acima usa: alargá-la faria a carteira de hoje seguir uma regra que o
    # backtest e a medição OOS não mediram. Na seleção nada muda (sozinha, ela
    # lidera com peso 1); muda a leitura: a tela diz "sem par comparável" e a
    # nota sai da média do score.
    score_sem_par = len(score_proximo) < 2
    ano_ref_score = ano_atual - 1
    # A carteira do próximo ano sai deste score: degradado aqui, a decisão
    # corrente não segue a metodologia declarada.
    decisao_sem_resiliencia = _mapa_sem_resiliencia(score_proximo)
    # Mesma regra de decaimento da reconstrução (2.32.0): a sequência de
    # liderança que chega aqui é a de ano_atual-1, a mesma que o laço usaria
    # para decidir ano_atual. Antes a carteira de hoje saía sem a penalidade
    # e a evidência (Rank-IC, safras, OOS) media uma regra que a tela não
    # aplicava. Lido DEPOIS da marca de resiliência: o decaimento devolve
    # dict puro.
    score_proximo = _apply_decay_penalty(score_proximo, anos_lideranca)

    # Líderes para próximo ano
    # Ordenação TOTAL (score desc, ticker asc): empate não pode ser resolvido
    # pela ordem de inserção do dict — ela varia entre processos.
    ranked_prox = sorted(score_proximo.items(),
                         key=lambda x: (-float(x[1]), str(x[0])))
    scores_prox = [s for _, s in ranked_prox[:3]]
    from core.portfolio_constraints import minimum_assets_for_cap
    n_prox      = _select_n_heuristica(scores_prox) if len(ranked_prox) >= 2 else 1
    _min_n_prox = 1 if cap_adaptativo else minimum_assets_for_cap(cap)
    n_prox      = min(len(ranked_prox), max(n_prox, _min_n_prox))
    lids_prox   = [tk for tk, _ in ranked_prox[:n_prox] if tk in tickers_compraveis]

    if lids_prox and len(lids_prox) >= 2:
        _cap_ef_prox = max(cap, 1.0 / len(lids_prox)) if cap_adaptativo else cap
        try:
            pesos_prox = _apply_cap_soft(
                _weights_from_scores(lids_prox, score_proximo, gamma), _cap_ef_prox, soft
            )
        except ValueError as exc:
            pesos_prox = {tk: 1.0 / len(lids_prox) for tk in lids_prox}
            constraint_warnings.append(f"{ano_atual}: {exc}")
    elif lids_prox:
        pesos_prox = {lids_prox[0]: 1.0}
    else:
        pesos_prox = {}

    # Reconstrução histórica
    tks_disp = [tk for tk in tickers if tk in df_precos_all.columns]
    val_est = val_selic = val_ew = 0.0
    val_est_oos = val_selic_oos = val_ew_oos = 0.0
    p_value_oos = 1.0
    n_months_oos = 0
    selecao_excesso = _selecao.intervalo_excesso([])
    rank_ic_mean = float("nan")
    rank_ic_years = 0
    rank_ic_tstat = float("nan")
    # `None` = o teste do sinal NAO foi feito, que e diferente de "foi feito
    # e nao deu significancia" (p = 1,0). Quem le trata a ausencia por
    # `core.b3_evidence.sinal_significante` -- sem inventar aprovacao nem
    # reprovacao por evidencia contra.
    p_value_ic: float | None = None
    wf_hit_rate = float("nan")
    contrib_est: dict[str, float] = {}
    pit_validacao = PITCoverage()
    if tks_disp and not df_precos_all.empty:
        df_prec_seg = df_precos_all[tks_disp].dropna(how="all")
        # Fix auditoria 2026-07: corta a série pelo ano_inicio. Sem o corte,
        # Selic e equal-weight recebiam aportes desde o início da janela de
        # preços (10 anos) enquanto a estratégia só começa em ano_inicio —
        # margens distorcidas e segmentos reprovados indevidamente.
        # Início em ABRIL do ano_inicio: mesma regra de publicação dos
        # balanços aplicada a TODAS as séries (janela justa).
        df_prec_seg = df_prec_seg[
            (df_prec_seg.index.year > int(ano_inicio)) |
            ((df_prec_seg.index.year == int(ano_inicio)) &
             (df_prec_seg.index.month >= _REBAL_MONTH))
        ]
        from core.transaction_costs import CostConfig
        _segment_costs = CostConfig.brasil_pf_default()
        val_est, val_selic, val_ew, contrib_est = _simular_seg_backtest(
            df_prec_seg, lids_por_ano, pesos_por_ano,
            aporte, taxa_selic_aa, selic_macro,
            dividendos=dividendos,
            cost_cfg=_segment_costs,
        )
        # Aprovação usa somente a janela final, não o mesmo histórico inteiro
        # usado para observar/desenvolver a estratégia. Início em abril e pelo
        # menos 18 meses úteis para evitar um holdout episódico.
        # Segmentos cujos tickers não têm preços na janela ficam com df_prec_seg
        # vazio (index.max() = NaT) — sem holdout OOS, mantém os defaults (não
        # aprova). Sem este guard, int(NaT.year) quebra com "float NaN to integer".
        _ultimo_dt = df_prec_seg.index.max()
        if df_prec_seg.empty or pd.isna(_ultimo_dt):
            df_validation = df_prec_seg.iloc[0:0]
        elif walk_forward:
            # Walk-forward: a validação é o HISTÓRICO INTEIRO point-in-time. Como
            # os líderes de cada ano usam só dados anteriores, os retornos ao longo
            # de todo o período já são out-of-sample — e cobrem VÁRIOS regimes, não
            # só os últimos 24m. Mais amplitude e robustez (menos dependente de uma
            # janela recente atípica).
            df_validation = df_prec_seg
        else:
            validation_start_year = int(_ultimo_dt.year) - int(janela_val_anos)
            df_validation = df_prec_seg[
                (df_prec_seg.index.year > validation_start_year)
                | (
                    (df_prec_seg.index.year == validation_start_year)
                    & (df_prec_seg.index.month >= _REBAL_MONTH)
                )
            ]
        if len(df_validation) >= 18:
            # A validação só é chamada PIT se cada decisão que alimentou os
            # retornos exibidos tiver vintage real. A cobertura é reconstituída
            # por ano de decisão, não inferida da cobertura do segmento inteiro.
            anos_validacao = set(pd.DatetimeIndex(df_validation.index).year)
            if walk_forward:
                pit_validacao = pit_historico
            else:
                for ano, cobertura in pit_por_ano.items():
                    if ano in anos_validacao:
                        pit_validacao = pit_validacao + cobertura
            validation_details: dict = {}
            val_est_oos, val_selic_oos, val_ew_oos, _ = _simular_seg_backtest(
                df_validation, lids_por_ano, pesos_por_ano,
                aporte, taxa_selic_aa, selic_macro,
                dividendos=dividendos,
                cost_cfg=_segment_costs,
                details_out=validation_details,
            )
            monthly = pd.DataFrame(validation_details.get("monthly_returns") or [])
            if len(monthly) >= 12:
                # Habilidade de SELEÇÃO: excesso da estratégia sobre o Equal-Weight
                # do próprio segmento — NÃO sobre a Selic. Isso neutraliza o regime
                # macro: se o cenário derrubou o segmento inteiro, o EW caiu junto,
                # então só sobra o que a escolha dos líderes acrescentou. Bater a
                # Selic é decisão de timing do investidor, não de habilidade.
                excess = (
                    pd.to_numeric(monthly["strategy"], errors="coerce")
                    - pd.to_numeric(monthly["equal_weight"], errors="coerce")
                ).replace([np.inf, -np.inf], np.nan).dropna()
                n_months_oos = int(len(excess))
                # Mesma série, lida como intervalo: o valor-p unilateral só diz
                # "há vantagem?"; o intervalo diz também "há evidência CONTRA?"
                # e de que tamanho — é ele que o portão de seleção usa.
                selecao_excesso = _selecao.intervalo_excesso(excess.tolist())
                if len(excess) >= 12 and float(excess.std(ddof=1) or 0.0) > 0:
                    from scipy.stats import ttest_1samp
                    test = ttest_1samp(excess, popmean=0.0, alternative="greater")
                    p_value_oos = (
                        float(test.pvalue) if np.isfinite(test.pvalue) else 1.0
                    )
                # Robustez multi-regime (walk-forward): em quantos ANOS a estratégia
                # bateu os pares (retorno composto do ano vs Equal-Weight)? Mostra se
                # a vantagem se repete em vários ciclos, nao so no agregado.
                if walk_forward and "Data" in monthly.columns:
                    _m = monthly.copy()
                    _m["_ano"] = pd.to_datetime(_m["Data"], errors="coerce").dt.year
                    _s = pd.to_numeric(_m["strategy"], errors="coerce")
                    _e = pd.to_numeric(_m["equal_weight"], errors="coerce")
                    _wins = _tot = 0
                    for _yr, _idx in _m.groupby("_ano").groups.items():
                        _rs = float((1.0 + _s.loc[_idx]).prod())
                        _re = float((1.0 + _e.loc[_idx]).prod())
                        if np.isfinite(_rs) and np.isfinite(_re):
                            _tot += 1
                            _wins += 1 if _rs > _re else 0
                    if _tot > 0:
                        wf_hit_rate = _wins / _tot

        # Evidência preditiva independente do patrimônio acumulado: score de
        # abril/N versus retorno abril/N→março/N+1. Segmentos pequenos demais
        # não recebem aprovação por ausência de poder estatístico.
        score_frame = pd.DataFrame(score_rows)
        ic_values: list[float] = []
        # Pares (ano, score, retorno) preservados para o teste no nível do
        # UNIVERSO — onde há amplitude real (N>300) em vez de 78 testes com
        # mediana de 3 empresas. Ver core/b3_pooled_evidence.py e auditoria §16.
        ic_pairs: list[tuple[int, float, float]] = []
        # Os mesmos pares com o ticker, numa chave A PARTE: os consumidores de
        # `ic_pairs` desempacotam tres campos (core.b3_oos_carteira._ic_medio).
        # A previsao de lucros (core.b3_previsao_lucros.efeito_rank_ic) precisa
        # saber DE QUEM e cada par para combinar o score com a previsao.
        ic_pairs_tk: list[tuple[int, str, float, float]] = []
        if not score_frame.empty:
            for year in sorted(score_frame["Ano"].unique()):
                scores_year = score_frame[score_frame["Ano"] == year].set_index(
                    "ticker"
                )["Score_Ajustado"]
                start_rows = df_prec_seg[
                    (df_prec_seg.index.year == int(year))
                    & (df_prec_seg.index.month >= _REBAL_MONTH)
                ]
                end_rows = df_prec_seg[
                    (df_prec_seg.index.year == int(year) + 1)
                    & (df_prec_seg.index.month < _REBAL_MONTH)
                ]
                if start_rows.empty or end_rows.empty:
                    continue
                # A-119: primeira/ultima cotacao NEGOCIADA de cada empresa,
                # nao o preco de uma data fixa -- ver core.b3_pooled_evidence.
                from core.b3_pooled_evidence import retornos_da_janela
                returns_year = retornos_da_janela(start_rows, end_rows)
                aligned = pd.concat(
                    [scores_year.rename("score"), returns_year.rename("return")],
                    axis=1,
                ).dropna()
                # O universo aproveita TODAS as empresas alinhadas, inclusive as
                # dos anos que o segmento sozinho descarta por amplitude.
                ic_pairs.extend(
                    (int(year), float(s), float(r))
                    for s, r in zip(aligned["score"], aligned["return"]))
                ic_pairs_tk.extend(
                    (int(year), str(tk), float(s), float(r))
                    for tk, s, r in zip(aligned.index, aligned["score"],
                                        aligned["return"]))
                if len(aligned) < 5:
                    continue
                ic = aligned["score"].corr(aligned["return"], method="spearman")
                if pd.notna(ic) and np.isfinite(ic):
                    ic_values.append(float(ic))
        rank_ic_years = len(ic_values)
        if ic_values:
            rank_ic_mean = float(np.mean(ic_values))
            # Significância do SINAL (Rank-IC), não do retorno: t-test unilateral
            # sobre os ICs anuais (H0: IC médio = 0). É macro-neutro e de alta
            # amplitude (Grinold-Kahn) — muito mais robusto que o p-value do
            # retorno de 24m. p_value_ic é a chance de o poder preditivo ser sorte.
            # A conta mora em `core.b3_evidence.teste_t_unilateral` -- a MESMA
            # que o Bloco 3 das safras e o bloco "Evidencia no universo"
            # chamam. Esta era a QUARTA copia dela, e a unica que DECIDE: ela
            # ficou com a guarda ABSOLUTA (`sd > 0`) que as outras tres
            # abandonaram e gravava `p_value_ic = 0.0` com `t = inf` quando
            # dois anos davam Rank-IC identico e positivo -- certeza absoluta
            # onde nao ha grau de liberdade para afirmar nada. Sem dispersao
            # real nao ha p-valor, e o caminho passa a dizer isso (`None`).
            _t_ic, _p_ic = teste_t_unilateral(ic_values)
            if _t_ic is not None and _p_ic is not None:
                rank_ic_tstat, p_value_ic = float(_t_ic), float(_p_ic)

    total_lids = sum(len(v) for v in liderancas_hist.values())
    participacao = {
        tk: len(v) / total_lids
        for tk, v in liderancas_hist.items() if v
    } if total_lids > 0 else {}

    # Último ano que cada ticker liderou
    ultimo_lid: dict[str, int] = {
        tk: max(anos) for tk, anos in liderancas_hist.items() if anos
    }

    # Resiliência estrutural (Damodaran): a empresa gera ROIC acima do risco-livre
    # (Selic = piso do custo de capital) de forma CONSISTENTE através dos ciclos?
    # Mede o spread ROIC − Selic ano a ano nas empresas que lideraram o segmento.
    # roic_spread_mean = média do spread; roic_hit_rate = fração de anos com ROIC>Selic.
    roic_spread_mean = float("nan")
    roic_hit_rate = float("nan")
    _lideres_res = [tk for tk, anos in liderancas_hist.items() if anos] or list(tickers)
    _spreads: list[float] = []
    for tk in _lideres_res:
        df_h = hist_batch.get(tk)
        if df_h is None or df_h.empty or "ROIC" not in df_h.columns or "Data" not in df_h.columns:
            continue
        _yr = pd.to_datetime(df_h["Data"], errors="coerce").dt.year
        _rc = pd.to_numeric(df_h["ROIC"], errors="coerce")
        for _y, _r in zip(_yr, _rc):
            if pd.notna(_y) and pd.notna(_r):
                _sel = selic_macro.get(int(_y))
                if _sel is not None and np.isfinite(_r):
                    _spreads.append(float(_r) - float(_sel))
    if _spreads:
        _sp = np.asarray(_spreads, dtype=float)
        roic_spread_mean = float(_sp.mean())
        roic_hit_rate = float((_sp > 0).mean())

    return {
        "setor": setor, "subsetor": subsetor, "segmento": segmento,
        # `tickers` é o universo de HOJE (consumido como "considerados na
        # decisão"); quem saiu da bolsa vem à parte, por safra.
        "tickers": tickers_vivos,
        "tickers_saidos_por_ano": tickers_saidos_por_ano,
        "saidas": {
            tk: (saidas_ultimo_pregao or {}).get(tk)
            for tk in tickers_saidos
            if (saidas_ultimo_pregao or {}).get(tk) is not None
        },
        "liderancas_hist": liderancas_hist,
        "participacao": participacao,
        "ultimo_lid": ultimo_lid,
        "score_proximo": score_proximo,
        # Menos de duas compráveis com score: a nota não compara ninguém e a
        # tela mostra "sem par comparável".
        "score_sem_par": score_sem_par,
        "ano_ref_score": ano_ref_score,
        "lids_prox": lids_prox,
        "pesos_prox": pesos_prox,
        # Carteira historica por safra. Ja eram PIT (score com lag=1, dados
        # ate N-1) mas morriam dentro desta funcao -- por isso nunca houve
        # tela mostrando quem entrou na carteira de cada ano.
        "lids_por_ano": lids_por_ano,
        "pesos_por_ano": pesos_por_ano,
        "contrib_est": contrib_est,
        "ticker_maior_part": max(contrib_est, key=contrib_est.get) if contrib_est else None,
        "score_rows": score_rows,
        "lideres_rows": lideres_rows,
        "val_est": val_est,
        "val_selic": val_selic,
        "val_ew": val_ew,
        "val_est_oos": val_est_oos,
        "val_selic_oos": val_selic_oos,
        "val_ew_oos": val_ew_oos,
        "p_value_oos": p_value_oos,
        "n_months_oos": n_months_oos,
        "selecao_excesso": selecao_excesso,
        "universo_excluidos": universo_excluidos,
        "rank_ic_mean": rank_ic_mean,
        "rank_ic_years": rank_ic_years,
        "rank_ic_tstat": rank_ic_tstat,
        "p_value_ic": p_value_ic,
        # ICs anuais preservados para classificar o ESTADO DA EVIDÊNCIA
        # (a favor / contra / inconclusivo) e calcular o efeito mínimo
        # detectável — ver core/b3_evidence.py e auditoria §16.
        "rank_ic_values": list(ic_values),
        "ic_pairs": ic_pairs,
        "ic_pairs_tk": ic_pairs_tk,
        "n_empresas_medio": (
            float(score_frame.groupby("Ano")["ticker"].nunique().mean())
            if not score_frame.empty and "Ano" in score_frame.columns else 0.0
        ),
        "roic_spread_mean": roic_spread_mean,
        "roic_hit_rate": roic_hit_rate,
        "wf_hit_rate": wf_hit_rate,
        "n_anos": len(anos_com_score),
        "ano_inicio": min(anos_com_score),
        "ano_fim": max(anos_com_score),
        # Proveniência da decisão corrente, da reconstrução e da janela que
        # alimenta a aprovação. Nenhuma dessas três é deduzida de outra.
        "pit_coverage": pit_historico + pit_proximo,
        "pit_coverage_historico": pit_historico,
        "pit_coverage_validacao": pit_validacao,
        "pit_coverage_decisao": pit_proximo,
        "pit_coverage_por_ano": dict(pit_por_ano),
        "constraint_warnings": sorted(set(constraint_warnings)),
        "anos_sem_resiliencia": sorted(set(anos_sem_resiliencia)),
        "decisao_sem_resiliencia": decisao_sem_resiliencia,
    }
