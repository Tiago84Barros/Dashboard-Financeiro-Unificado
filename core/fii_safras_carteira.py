"""Carteira de FIIs em safras anuais, com a estrutura da Criação de Portfólio B3.

Pedido do usuário de 21/11/2026: aplicar aos FIIs a mesma abordagem da
Empresas B3 -- score por ativo, carteira por segmento, e os scores do ano
anterior decidindo quem entra na carteira do ano seguinte. Este módulo é o
porte. É puro (sem banco nem Streamlit); quem o alimenta é
``scripts/medir_safras_fii.py``, com os snapshots PIT do warehouse.

Correspondência com a B3 (``views/portfolio_b3.py`` e ``core/b3_oos_carteira.py``):

=============================  ==============================================
B3                              FIIs (aqui)
=============================  ==============================================
segmento CVM                    tipo do FII (``VALID_TYPES``: tijolo, papel,
                                fof, hibrido), o da reconstrução PIT; com
                                ``segmento="cadastral"``, tipo/segmento do
                                cadastro CVM
score do ano N (FY N−1)         ``type_score`` do snapshot de 31/03/N, com o
                                que era público até essa data
universo PIT do ano             elegibilidade integrada ESTRITA na data
                                (``apply_integrated_eligibility``, sem
                                concessão)
``_processar_segmento``         `historico_do_segmento`: decaimento de
                                liderança, n pela heurística, mínimo de nomes
                                do cap, pesos por score com cap suave
``_simular_seg_backtest``       `simular_segmento`: DCA mensal sobre retorno
                                total (o FII reinveste o provento no próprio
                                retorno), estratégia × Pesos Iguais × Selic
``metricas_pit``                `metricas_pit`: tudo cortado em março/N
``aprova_economico``            o MESMO (importado), modo Econômico, via
                                `aprova_fii`: o parâmetro ``portao`` escolhe a
                                referência da margem (Selic bruta, Selic
                                líquida de IR ou IFIX)
``selecao_do_segmento``         o MESMO (importado) no default: líder + maior
                                participação, com a regra de recência. Com
                                ``nomes_por_tipo`` = N, os N primeiros do
                                score do tipo (`selecao_fii`)
``montar_carteira``             o MESMO: orçamento igual por segmento, cap
``itens_da_cadeia``             o MESMO: aquecimento e regra D1 (sem carteira
                                salvável, CAIXA à Selic)
custos/IR                       giro × (corretagem + slippage) e IR de 20%
                                sobre ganho de capital (``RastreadorIR``), o
                                provento isento -- a contabilidade do backtest
                                FII, não a de ações (``simular_custos`` é de
                                ações: 15% e isenção de R$ 20 mil)
Ibovespa                        IFIX oficial (bruto: é o índice)
=============================  ==============================================

O que da B3 NÃO entrou, e por quê:

- resiliência ROIC − Selic: FII não tem ROIC; o critério fica desligado
  (``exigir_resiliencia=False``), declarado aqui e no resultado;
- tetos de setor e de ciclo: o grupo (tipo, ou tipo/segmento) já é o
  segmento e o orçamento já é igual por grupo; os tetos ficam em 1,0 (sem
  efeito);
- cap adaptativo: a B3 relaxa o cap porque muitos segmentos têm 2 ou 3
  empresas. Tipo de FII tem dezenas de fundos elegíveis; o default é o cap
  estrito (``cap_adaptativo=False``), que força o mínimo de nomes do cap
  entre os líderes;
- portão qualitativo (LLM), piso de qualidade e Score de Entrada: são da
  tela de ações e não têm equivalente medido para FII.

Adaptações ao contexto FII (pedido do usuário de 22/11/2026: portar o
algoritmo de decisão, não os números da B3). Cada uma é um parâmetro, e o
default reproduz a regra da B3, para a medição comparar as duas:

- ``portao``: a referência da margem do portão.
  ``"selic"`` (default, a B3): DCA na Selic bruta, margem ``thr_selic``.
  ``"selic_liquida"``: o ganho do DCA na Selic paga ``ir_renda_fixa`` (15%,
  a menor alíquota da tabela regressiva -- a Selic líquida mais alta, ou
  seja, o portão mais exigente para o FII), margem ``thr_selic``. O
  provento do FII é isento para a pessoa física; a B3 compara com a Selic
  bruta porque o dividendo de ação também é isento, mas a renda do FII é
  quase todo o seu retorno. O DCA da estratégia segue bruto do IR de 20%
  sobre ganho de capital (o portão só tem o retorno total), o que favorece
  o FII nessa comparação -- declarado.
  ``"ifix"``: DCA no IFIX oficial nos mesmos meses, margem ``thr_ifix``
  (default 0: ganhar do índice). Mês sem IFIX reprova o tipo ("IFIX ausente
  no período do portão"), como a Selic ausente. Só a série oficial decide
  (`FONTE_IFIX_OFICIAL`): com XFIX11 ou a mediana do universo no lugar, o
  tipo reprova com "IFIX oficial ausente (fonte: ...)".
- ``nomes_por_tipo``: ``None`` (default, a B3) é líder + maior
  participação, no máximo 2 nomes por tipo -- regra pensada para segmento
  CVM de 2 ou 3 empresas. Com N, os líderes do ano são os N primeiros do
  score ajustado do tipo, todos entram na carteira, e o cap por tipo vira
  ``max(cap, 1/N)`` (o cap da carteira continua valendo na montagem).
- ``segmento``: a chave do agrupamento (v1.2.0). ``"tipo"`` (default) é o
  tipo do FII, como até a v1.1.0. ``"cadastral"`` parte o tipo pelo
  ``Segmento_Atuacao`` que o administrador declara no informe mensal da CVM
  (exposição ``segment`` de ``market.fii_exposures``, com o ``knowledge_at``
  do próprio informe: o que era público em 31/03/N). A chave é
  ``tipo/segmento`` -- o segmento parte o tipo, não o atravessa, porque o
  ``type_score`` é medido contra os pares do tipo e só compara dentro dele.
  Fundo sem segmento informativo (a ingestão descarta "Híbrido", "Outros",
  "Multicategoria" e "Títulos e Val. Mob.", ou seja, quase todo o papel)
  fica no grupo do próprio tipo. A liderança é contada por grupo: fundo que
  muda de segmento recomeça a contagem no grupo novo. ``cobertura_segmento``
  de cada safra diz quantos elegíveis tinham segmento cadastral.

- ``min_fundos_grupo`` (v1.3.0, default 0 = sem mínimo): grupo com menos
  fundos no universo da safra não compete ("grupo com menos de N fundos").
  O histórico de liderança dele segue sendo contado.
- ``primeira_safra_contada`` (v1.3.0, default None = todas): safras antes
  dela só servem de histórico do portão e não entram no resumo nem na
  trajetória de renda.

Trajetória de quem gasta a renda (v1.3.0, R2 e R3 da hipótese 2 em
``docs/metodologia_fii_safras_carteira.md``): R$ 100 mil na primeira safra
contada, o provento gasto e o capital crescendo só pelo preço
(`core.backtest_liquido.renda_gasta`, fundo a fundo, ponderado pelos pesos).
A winsorização corta a valorização, nunca o provento. O fator de custo é
``(1 + liquido) / (1 + bruto)``: giro e IR da safra. Safra em caixa é
`core.b3_comparacao_estrategias.linha_de_caixa`. Pesos Iguais são o universo
da safra, sem custo, como na B3. A decisão é `decidir_padrao` da B3 com o
excesso líquido sobre o IFIX no lugar do R1, e o R3 exige também o capital
final >= o inicial (`decidir_hipotese`).

Regras herdadas do pipeline FII que continuam valendo:

- mês sem retorno rende 0 (A-118), na safra e no DCA;
- winsorização do retorno da safra pelos percentis do universo elegível
  (os mesmos limites da B3, ``core.b3_safras``);
- IFIX oficial bruto como referência principal; Pesos Iguais do universo
  elegível e Selic como as outras duas.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np
import pandas as pd

from core import b3_comparacao_estrategias as _cmp
from core import b3_oos_carteira as _oos
from core import b3_selecao as _selecao
from core import pesos_por_score as _pps
from core.b3_precos_saneamento import limites_winsor
from core.b3_safras import WINSOR_MIN_PAPEIS, WINSOR_PCT_ALTO, WINSOR_PCT_BAIXO
from core.b3_vigencia import REBAL_MONTH
from core.backtest_liquido import (
    IR_FII_GANHO,
    RastreadorIR,
    renda_gasta,
    renda_reinvestida,
)
from core.busca_empresa import normalizar
from core.fii_methodology import VALID_TYPES
from core.fii_validation import portfolio_turnover

VERSAO = "fii-safras-1.3.0"

#: Parâmetros default: os da B3 (gamma, cap, soft, preset recomendado de
#: aprovação) com as exceções declaradas no docstring do módulo.
PARAMS_DEFAULT: dict[str, Any] = {
    "gamma": 0.90,
    "cap": 0.25,
    "soft": 0.05,
    "cap_adaptativo": False,
    "decaimento": True,
    "aporte": 1000.0,
    "janela_val_anos": 2,
    "transaction_cost": 0.0015,
    "slippage": 0.0010,
    # aprovação (aprova_economico)
    "criterio_modo": "economico",
    "thr_selic": 15.0,
    "usar_ew": False,
    "thr_ew": 0.0,
    "exigir_vantagem_selecao": False,
    "max_anos_lid": 5,
    "exigir_resiliencia": False,
    # adaptações FII (ver docstring do módulo); defaults = regra da B3
    "portao": "selic",
    "ir_renda_fixa": 0.15,
    "thr_ifix": 0.0,
    "nomes_por_tipo": None,
    "segmento": "tipo",
    # v1.3.0 (hipótese 2 no universo leve, ver docstring)
    "min_fundos_grupo": 0,
    "primeira_safra_contada": None,
    # montagem
    "teto_setor": 1.0,
    "teto_ciclico": 1.0,
}

def ano_da_safra(data: pd.Timestamp) -> int:
    """A safra em vigor num mês: abril/N a março/N+1 é a safra N."""
    data = pd.Timestamp(data)
    return int(data.year) if data.month >= REBAL_MONTH else int(data.year) - 1


def janela_da_safra(safra: int) -> tuple[pd.Timestamp, pd.Timestamp]:
    """[início, fim) da vigência: 1º de abril de N a 1º de abril de N+1."""
    return (pd.Timestamp(year=int(safra), month=REBAL_MONTH, day=1),
            pd.Timestamp(year=int(safra) + 1, month=REBAL_MONTH, day=1))


def matriz_de_retornos(retornos: pd.DataFrame, coluna: str = "total_return") -> pd.DataFrame:
    """Long (date, ticker, coluna) -> matriz mês × fundo, NaN onde falta."""
    if retornos is None or retornos.empty:
        return pd.DataFrame()
    r = retornos[["date", "ticker", coluna]].copy()
    r["date"] = pd.to_datetime(r["date"]).dt.normalize()
    r[coluna] = pd.to_numeric(r[coluna], errors="coerce")
    return (r.pivot_table(index="date", columns="ticker", values=coluna, aggfunc="last")
            .sort_index())


#: Referências do portão (`aprova_fii`): parâmetro -> (chave da métrica PIT,
#: parâmetro do limiar, nome no motivo).
PORTOES: dict[str, tuple[str, str, str]] = {
    "selic": ("val_selic", "thr_selic", "a Selic"),
    "selic_liquida": ("val_selic_liquida", "thr_selic", "a Selic líquida de IR"),
    "ifix": ("val_ifix", "thr_ifix", "o IFIX"),
}

#: Fonte que o portão IFIX aceita (``carregar_benchmark_fii``). XFIX11 e a
#: mediana do universo servem de referência do resultado, rotulada, mas não
#: decidem carteira: o portão IFIX com um substituto mede outra coisa
#: (AGENTS.md: dado ausente permanece ausente).
FONTE_IFIX_OFICIAL = "IFIX_official"


#: Chaves de agrupamento aceitas pelo parâmetro ``segmento``.
SEGMENTACOES = ("tipo", "cadastral")


def chave_do_segmento(row: Mapping[str, Any], segmentacao: str = "tipo") -> str | None:
    """Grupo do fundo: o tipo, ou ``tipo/segmento cadastral`` com ``"cadastral"``.

    ``None`` para tipo fora de ``VALID_TYPES``. O rótulo da CVM vem escrito
    de mais de um jeito ("Logística", "LOGISTICA"); a chave sai sem acento,
    sem pontuação e em caixa baixa (`core.busca_empresa.normalizar`). Sem
    segmento informativo, o fundo fica no grupo do tipo.
    """
    if segmentacao not in SEGMENTACOES:
        raise ValueError(f"segmento desconhecido: {segmentacao!r}; use um de {SEGMENTACOES}")
    tipo = str(row.get("tipo") or "").lower()
    if tipo not in VALID_TYPES:
        return None
    if segmentacao == "tipo":
        return tipo
    rotulo = normalizar(row.get("segment")).lower()
    return f"{tipo}/{rotulo}" if rotulo else tipo


def _validar_nomes_por_tipo(valor: Any) -> int | None:
    """``None`` (regra da B3) ou inteiro >= 1; o resto levanta."""
    if valor is None:
        return None
    if isinstance(valor, bool) or int(valor) != valor or int(valor) < 1:
        raise ValueError(f"nomes_por_tipo precisa ser None ou inteiro >= 1: {valor!r}")
    return int(valor)


# ── histórico de liderança (espelho de `_processar_segmento`) ──────────────

def historico_do_segmento(scores_por_ano: Mapping[int, Mapping[str, float]], *,
                          gamma: float, cap: float, soft: float,
                          cap_adaptativo: bool = False,
                          decaimento: bool = True,
                          nomes_por_tipo: int | None = None) -> dict:
    """Líderes e pesos por ano de um segmento, como a B3 faz.

    ``scores_por_ano``: {ano N: {ticker: type_score}} dos fundos do segmento
    elegíveis em 31/03/N. O laço é o de ``core.b3_geracao_segmento._processar_segmento``:
    decaimento pelos anos consecutivos de liderança, ranking total (score
    desc, ticker asc), n pela heurística dos três primeiros, no mínimo os
    nomes que o cap exige, pesos por score com cap suave.

    Com ``nomes_por_tipo`` = N (adaptação FII), n = N (limitado ao universo),
    sem heurística, e o cap do tipo vira ``max(cap, 1/n)``: o cap da carteira
    é aplicado depois, na montagem, sobre todos os tipos juntos.
    """
    from core.portfolio_constraints import minimum_assets_for_cap

    nomes_por_tipo = _validar_nomes_por_tipo(nomes_por_tipo)

    anos_lideranca: dict[str, int] = {}
    lids_por_ano: dict[int, list[str]] = {}
    pesos_por_ano: dict[int, dict[str, float]] = {}
    score_rows: list[dict] = []
    avisos: list[str] = []
    for ano in sorted(int(a) for a in scores_por_ano):
        bruto = {str(tk): float(s) for tk, s in (scores_por_ano[ano] or {}).items()
                 if s is not None and math.isfinite(float(s))}
        if not bruto:
            continue
        score_map = (_pps.apply_decay_penalty(bruto, anos_lideranca)
                     if decaimento else dict(bruto))
        for tk, s in score_map.items():
            score_rows.append({"Ano": ano, "ticker": tk, "Score_Ajustado": float(s),
                               "Score_Bruto": bruto[tk]})
        ranked = sorted(score_map.items(), key=lambda x: (-float(x[1]), str(x[0])))
        if nomes_por_tipo is not None:
            n = min(len(ranked), nomes_por_tipo)
        else:
            n = (_pps.select_n_heuristica([s for _, s in ranked[:3]])
                 if len(ranked) >= 2 else 1)
            min_n = 1 if cap_adaptativo else minimum_assets_for_cap(cap)
            n = min(len(ranked), max(n, min_n))
        lids = [tk for tk, _ in ranked[:n]]
        lids_por_ano[ano] = lids
        if len(lids) >= 2:
            cap_ef = (max(cap, 1.0 / len(lids))
                      if cap_adaptativo or nomes_por_tipo is not None else cap)
            try:
                w = _pps.apply_cap_soft(_pps.weights_from_scores(lids, score_map, gamma),
                                        cap_ef, soft)
            except ValueError as exc:
                w = {tk: 1.0 / len(lids) for tk in lids}
                avisos.append(f"{ano}: {exc}")
        elif lids:
            w = {lids[0]: 1.0}
        else:
            w = {}
        pesos_por_ano[ano] = w
        novos = set(lids)
        for tk in list(anos_lideranca):
            if tk not in novos:
                del anos_lideranca[tk]
        for tk in dict.fromkeys(lids):
            anos_lideranca[tk] = anos_lideranca.get(tk, 0) + 1
    return {"lids_por_ano": lids_por_ano, "pesos_por_ano": pesos_por_ano,
            "score_rows": score_rows, "avisos": avisos}


# ── DCA mensal (espelho de `_simular_seg_backtest`) ────────────────────────

def _selic_do_mes(selic_mensal: pd.Series | None, data: pd.Timestamp) -> float | None:
    """Selic a.a. observável no mês, ou None. Sem default: dado ausente
    continua ausente (AGENTS.md), e o portão que dependeria dela reprova."""
    if selic_mensal is None or selic_mensal.empty:
        return None
    anteriores = selic_mensal[selic_mensal.index <= data].dropna()
    if anteriores.empty:
        return None
    return float(anteriores.iloc[-1])


def _serie_mensal(serie: pd.Series | None) -> pd.Series | None:
    """Série mensal com índice de data normalizado e sem duplicatas, ou None."""
    if serie is None or serie.empty:
        return None
    s = pd.to_numeric(serie, errors="coerce").copy()
    s.index = pd.to_datetime(s.index).normalize()
    return s[~s.index.duplicated(keep="last")]


def simular_segmento(matriz: pd.DataFrame, lids_por_ano: Mapping[int, list[str]],
                     pesos_por_ano: Mapping[int, Mapping[str, float]],
                     universo_por_ano: Mapping[int, Iterable[str]], *,
                     aporte: float, custo_compra: float,
                     selic_mensal: pd.Series | None = None,
                     ifix_mensal: pd.Series | None = None,
                     details_out: dict | None = None
                     ) -> tuple[float, float | None, float, dict[str, float]]:
    """DCA mensal do segmento: estratégia, Selic e Pesos Iguais.

    O DCA na Selic volta None se algum mês da janela não tem Selic observável:
    uma taxa suposta decidiria o portão sem ser histórica.

    ``ifix_mensal`` (retorno mensal do IFIX): o mesmo aporte no índice, mês a
    mês. Vai em ``details_out["ifix"]`` -- None se faltar o IFIX de algum mês
    da janela ou se a série não vier -- com ``details_out["aportado"]``, a
    soma dos aportes (a base do IR da Selic líquida).

    ``matriz``: retorno total mensal (mês × fundo), NaN onde falta. Diferença
    para a B3, que simula com PREÇO: aqui o valor de cada posição cresce pelo
    retorno total, que já reinveste o provento.

    Por mês, nesta ordem: (1) o retorno do mês nas posições abertas -- NaN
    rende 0 (A-118); (2) fundo depois do seu último retorno válido saiu da
    bolsa: a posição vira caixa e é reinvestida, como a B3 faz com o papel
    deslistado; (3) a partir de abril, os pesos da safra do ano; ano sem
    líderes mantém os pesos vigentes; (4) caixa + aporte compram os fundos
    da estratégia vivos no mês, pagando ``custo_compra`` (fração).

    Pesos Iguais: o aporte vai em partes iguais aos fundos do segmento
    ELEGÍVEIS na safra em vigor (``universo_por_ano``) e vivos no mês. A B3
    usa todo o segmento de todos os anos; aqui o universo é PIT.
    """
    if matriz is None or matriz.empty:
        if details_out is not None:
            details_out.update(monthly_returns=[], ifix=None, aportado=0.0)
        return 0.0, 0.0, 0.0, {}
    tickers = list(matriz.columns)
    ifix_s = _serie_mensal(ifix_mensal)
    ifix_acum = 0.0
    ifix_completo = ifix_s is not None
    aportado = 0.0
    primeiro = {tk: matriz[tk].first_valid_index() for tk in tickers}
    ultimo = {tk: matriz[tk].last_valid_index() for tk in tickers}

    def vivo(tk: str, dt: pd.Timestamp) -> bool:
        ini, fim = primeiro.get(tk), ultimo.get(tk)
        return ini is not None and fim is not None and ini <= dt <= fim

    val_est: dict[str, float] = {}
    val_ew: dict[str, float] = {}
    caixa_est = caixa_ew = 0.0
    selic_acum = 0.0
    selic_completa = True
    pesos_est: dict[str, float] = {}
    ultimo_ano = None
    prev_est = prev_ew = prev_sel = None
    mensal: list[dict] = []
    for dt, linha in matriz.iterrows():
        dt = pd.Timestamp(dt)
        taxa_aa = _selic_do_mes(selic_mensal, dt)
        if taxa_aa is None:
            selic_completa = False
            taxa_aa = 0.0
        taxa_m = (1.0 + taxa_aa) ** (1.0 / 12.0) - 1.0
        selic_acum = selic_acum * (1.0 + taxa_m) + aporte
        aportado += aporte
        r_ifix = ifix_s.get(dt.normalize()) if ifix_s is not None else None
        if r_ifix is None or not np.isfinite(r_ifix):
            ifix_completo = False
            r_ifix = 0.0
        ifix_acum = ifix_acum * (1.0 + float(r_ifix)) + aporte

        for carteira in (val_est, val_ew):
            for tk in list(carteira):
                r = linha.get(tk)
                r = float(r) if r is not None and np.isfinite(r) else 0.0
                carteira[tk] *= 1.0 + r
        for tk in list(val_est):
            if ultimo.get(tk) is not None and dt > ultimo[tk]:
                caixa_est += val_est.pop(tk)
        for tk in list(val_ew):
            if ultimo.get(tk) is not None and dt > ultimo[tk]:
                caixa_ew += val_ew.pop(tk)

        ano = int(dt.year)
        if ano != ultimo_ano and dt.month >= REBAL_MONTH:
            ultimo_ano = ano
            lids = list(lids_por_ano.get(ano) or [])
            if lids:
                pesos_est = dict(pesos_por_ano.get(ano) or
                                 {tk: 1.0 / len(lids) for tk in lids})

        caixa_est += aporte
        disp = [tk for tk, w in pesos_est.items() if w > 0 and vivo(tk, dt)]
        if disp:
            tw = sum(pesos_est[tk] for tk in disp) or 1.0
            for tk in disp:
                bruto = caixa_est * pesos_est[tk] / tw
                val_est[tk] = val_est.get(tk, 0.0) + bruto * (1.0 - custo_compra)
            caixa_est = 0.0

        caixa_ew += aporte
        universo = list(dict.fromkeys(universo_por_ano.get(ano_da_safra(dt)) or []))
        disp_ew = [tk for tk in universo if tk in primeiro and vivo(tk, dt)]
        if disp_ew:
            for tk in disp_ew:
                bruto = caixa_ew / len(disp_ew)
                val_ew[tk] = val_ew.get(tk, 0.0) + bruto * (1.0 - custo_compra)
            caixa_ew = 0.0

        cur_est = caixa_est + sum(val_est.values())
        cur_ew = caixa_ew + sum(val_ew.values())
        if prev_est and prev_ew and prev_sel:
            mensal.append({"Data": dt,
                           "strategy": (cur_est - aporte) / prev_est - 1.0,
                           "selic": (selic_acum - aporte) / prev_sel - 1.0,
                           "equal_weight": (cur_ew - aporte) / prev_ew - 1.0})
        prev_est, prev_ew, prev_sel = cur_est, cur_ew, selic_acum

    if details_out is not None:
        details_out["monthly_returns"] = mensal
        details_out["pending_cash_strategy"] = float(caixa_est)
        details_out["pending_cash_equal_weight"] = float(caixa_ew)
        details_out["ifix"] = float(ifix_acum) if ifix_completo else None
        details_out["aportado"] = float(aportado)
    total_est = caixa_est + sum(val_est.values())
    total_ew = caixa_ew + sum(val_ew.values())
    return (total_est, selic_acum if selic_completa else None, total_ew,
            dict(val_est))


# ── retorno de uma safra por fundo ─────────────────────────────────────────

def retorno_composto(matriz: pd.DataFrame, safra: int) -> dict[str, float]:
    """Retorno composto de cada fundo na vigência; mês ausente vale 0 (A-118).

    Fundo sem nenhum retorno válido na janela fica de fora (None no chamador):
    não há mercado observado para ele.
    """
    if matriz is None or matriz.empty:
        return {}
    ini, fim = janela_da_safra(safra)
    bloco = matriz[(matriz.index >= ini) & (matriz.index < fim)]
    out: dict[str, float] = {}
    for tk in bloco.columns:
        serie = bloco[tk]
        if serie.notna().any():
            out[str(tk)] = float((1.0 + serie.fillna(0.0)).prod() - 1.0)
    return out


def meses_da_safra(matriz: pd.DataFrame, safra: int) -> int:
    ini, fim = janela_da_safra(safra)
    return int(((matriz.index >= ini) & (matriz.index < fim)).sum()) if not matriz.empty else 0


def meses_observados(matriz: pd.DataFrame, safra: int) -> list[pd.Timestamp]:
    """Os meses da vigência presentes na matriz de retornos dos fundos."""
    if matriz.empty:
        return []
    ini, fim = janela_da_safra(safra)
    idx = pd.DatetimeIndex(matriz.index)
    return [pd.Timestamp(d) for d in idx[(idx >= ini) & (idx < fim)]]


def retorno_do_benchmark(serie: pd.Series | None, safra: int,
                         meses: Iterable[pd.Timestamp] | None = None) -> float | None:
    """IFIX composto nos meses da vigência (bruto, é o índice).

    Com ``meses`` (os da carteira), exige o IFIX em CADA um deles: doze meses
    de carteira contra nove de IFIX não são comparáveis, e o excesso fica
    indisponível (None) em vez de entrar na média.
    """
    if serie is None or serie.empty:
        return None
    s = serie.copy()
    s.index = pd.to_datetime(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")]
    if meses is not None:
        alvo = pd.DatetimeIndex([pd.Timestamp(m).normalize() for m in meses])
        if alvo.empty:
            return None
        bloco = pd.to_numeric(s.reindex(alvo), errors="coerce")
        if bloco.isna().any():
            return None
        return float((1.0 + bloco).prod() - 1.0)
    ini, fim = janela_da_safra(safra)
    bloco = s[(s.index >= ini) & (s.index < fim)].dropna()
    return float((1.0 + bloco).prod() - 1.0) if len(bloco) else None


def renda_da_safra(total: pd.DataFrame, preco: pd.DataFrame,
                   safra: int) -> dict[str, float]:
    """Provento reinvestido de cada fundo na vigência (`renda_reinvestida`)."""
    if total.empty or preco.empty:
        return {}
    ini, fim = janela_da_safra(safra)
    bt = total[(total.index >= ini) & (total.index < fim)]
    bp = preco.reindex(index=bt.index)
    out: dict[str, float] = {}
    for tk in bt.columns:
        if tk not in bp.columns:
            continue
        r = renda_reinvestida(bt[tk].tolist(), bp[tk].tolist())
        if r is not None:
            out[str(tk)] = float(r)
    return out


def renda_gasta_da_safra(total: pd.DataFrame, preco: pd.DataFrame,
                         safra: int) -> dict[str, tuple[float, float]]:
    """(provento gasto, valorização só pelo preço) de cada fundo na vigência."""
    if total.empty or preco.empty:
        return {}
    ini, fim = janela_da_safra(safra)
    bt = total[(total.index >= ini) & (total.index < fim)]
    bp = preco.reindex(index=bt.index)
    out: dict[str, tuple[float, float]] = {}
    for tk in bt.columns:
        if tk not in bp.columns:
            continue
        r = renda_gasta(bt[tk].tolist(), bp[tk].tolist())
        if r is not None:
            out[str(tk)] = (float(r[0]), float(r[1]))
    return out


def trajetoria_da_carteira(pesos: Mapping[str, float], brutos: Mapping[str, float],
                           winsor: Mapping[str, float],
                           gasta: Mapping[str, tuple[float, float]]) -> dict:
    """Provento e valorização ponderados de quem gasta a renda numa safra.

    Fundo sem retorno na vigência rende 0 (A-118): provento e valorização 0.
    Fundo com retorno e sem preço separável fica de fora, e os pesos são
    renormalizados sobre os que têm (``cobertura``). O corte da winsorização
    (bruto − winsorizado) sai da valorização. Nenhum fundo com o dado: None.
    """
    rc = vp = soma = total = 0.0
    for tk, w in pesos.items():
        w = float(w)
        total += w
        if tk not in brutos:
            soma += w
            continue
        if tk not in gasta:
            continue
        renda, valor = gasta[tk]
        rc += w * renda
        vp += w * (valor - (float(brutos[tk]) - float(winsor[tk])))
        soma += w
    if soma <= 0:
        return {"renda_caixa": None, "valorizacao": None, "cobertura": 0.0}
    return {"renda_caixa": rc / soma, "valorizacao": vp / soma,
            "cobertura": soma / total if total > 0 else 0.0}


def linhas_de_trajetoria(contadas: list[dict], chave: str) -> list[dict]:
    """As linhas de `trajetoria_de_renda` da estratégia (``"est"``) ou dos
    Pesos Iguais (``"ew"``), das safras contadas."""
    out: list[dict] = []
    for r in contadas:
        t = r.get(f"trajetoria_{chave}") or {}
        if chave == "est" and r.get("caixa"):
            out.append(_cmp.linha_de_caixa(r["safra"], liquido=r.get("liquido"),
                                           bruto=r.get("bruto")))
            continue
        liq = r.get("liquido") if chave == "est" else r.get("ew")
        bru = r.get("bruto") if chave == "est" else r.get("ew")
        custo = 1.0
        if chave == "est" and liq is not None and bru is not None and 1.0 + float(bru) > 0:
            custo = (1.0 + float(liq)) / (1.0 + float(bru))
        out.append({"safra": int(r["safra"]), "retorno": liq, "rendimento": bru,
                    "renda_caixa": t.get("renda_caixa"), "valorizacao": t.get("valorizacao"),
                    "fator_custo": custo, "cobertura": t.get("cobertura")})
    return out


def decidir_hipotese(resumo_ifix: Mapping[str, Any], renda: Mapping[str, Any],
                     renda_ew: Mapping[str, Any],
                     capital_inicial: float = _cmp.CAPITAL_INICIAL) -> dict:
    """R1, R2 e R3 da hipótese 2 (``docs/metodologia_fii_safras_carteira.md``).

    `decidir_padrao` da B3, com o excesso líquido sobre o IFIX no R1; o R3
    exige também o capital final >= o inicial (bater Pesos Iguais perdendo
    dinheiro não é valorização).
    """
    d = _cmp.decidir_padrao(dict(resumo_ifix), dict(renda), dict(renda_ew))
    k = renda.get("capital_final")
    if d["testes"]["r3_valorizacao"] and not (k is not None and k >= capital_inicial):
        d["testes"]["r3_valorizacao"] = False
    d["candidata"] = all(d["testes"].values())
    d["falhou"] = [nome for nome, ok in d["testes"].items() if not ok]
    return d


def renda_winsorizada(bruto: float, winsorizado: float, renda: float) -> float:
    """Provento coerente com o retorno winsorizado da safra.

    O razão de IR recebe o retorno cortado; com o provento do caminho
    original, o ganho de preço (retorno − provento) ganharia uma perda que
    não existiu e abateria IR das safras seguintes. O corte para baixo sai
    primeiro do ganho de preço positivo e só depois do provento; o corte para
    cima vai todo para o ganho de preço. Assim provento + ganho = retorno
    winsorizado e o razão nunca vê uma perda de capital que o caminho
    original não teve.
    """
    corte = bruto - winsorizado
    if corte <= 0:
        return renda
    ganho = bruto - renda
    do_ganho = min(corte, max(ganho, 0.0))
    return renda - (corte - do_ganho)


# ── métricas PIT de um segmento na safra N (espelho de `metricas_pit`) ─────

def metricas_pit(hist: dict, safra: int, matriz: pd.DataFrame,
                 universo_por_ano: Mapping[int, Iterable[str]], *, ano_inicio: int,
                 params: Mapping[str, Any], selic_mensal: pd.Series | None = None,
                 ifix_mensal: pd.Series | None = None) -> dict:
    """O que `aprova_economico` lê, só com dados até março/N.

    Usa os líderes dos anos < N, a matriz de retornos de abril/``ano_inicio``
    a março/N, o Rank-IC dos anos <= N−1 (cujo retorno termina em março/N) e
    o último ano de liderança de cada fundo. Além do que a B3 lê, traz as
    referências das adaptações FII, nos mesmos meses do DCA: ``val_ifix``
    (None sem IFIX em algum mês) e ``val_selic_liquida`` (ganho da Selic
    menos ``ir_renda_fixa``; None sem Selic).
    """
    janela_val = int(params.get("janela_val_anos", 2))
    aporte = float(params.get("aporte", 1000.0))
    custo = float(params.get("transaction_cost", 0.0)) + float(params.get("slippage", 0.0))
    lids = {a: v for a, v in hist["lids_por_ano"].items() if int(a) < safra}
    pesos = {a: v for a, v in hist["pesos_por_ano"].items() if int(a) < safra}
    tks = sorted({tk for nomes in lids.values() for tk in nomes}
                 | {tk for a, u in universo_por_ano.items() if int(a) < safra for tk in u})
    ir_rf = float(params.get("ir_renda_fixa", PARAMS_DEFAULT["ir_renda_fixa"]))
    out: dict[str, Any] = {"val_est": 0.0, "val_selic": 0.0, "val_ew": 0.0, "maior": None,
                           "val_selic_liquida": 0.0, "val_ifix": None,
                           "selecao_excesso": _selecao.intervalo_excesso([]), "n_linhas": 0}
    tks = [tk for tk in tks if tk in matriz.columns]
    if tks and not matriz.empty:
        df_seg = _oos._corte_ate_safra(matriz[tks], ano_inicio, safra)
        out["n_linhas"] = int(len(df_seg))
        if not df_seg.empty:
            det_dca: dict = {}
            v_est, v_sel, v_ew, contrib = simular_segmento(
                df_seg, lids, pesos, universo_por_ano, aporte=aporte,
                custo_compra=custo, selic_mensal=selic_mensal,
                ifix_mensal=ifix_mensal, details_out=det_dca)
            positivos = {tk: v for tk, v in contrib.items() if v > 0}
            out.update(val_est=float(v_est),
                       val_selic=None if v_sel is None else float(v_sel),
                       val_selic_liquida=(None if v_sel is None else
                                          selic_liquida(float(v_sel),
                                                        det_dca["aportado"], ir_rf)),
                       val_ifix=det_dca.get("ifix"),
                       val_ew=float(v_ew),
                       maior=max(positivos, key=positivos.get) if positivos else None)
            fim = pd.Timestamp(df_seg.index.max())
            ini_val = pd.Timestamp(year=int(fim.year) - janela_val, month=REBAL_MONTH, day=1)
            df_val = df_seg[pd.DatetimeIndex(df_seg.index) >= ini_val]
            if len(df_val) >= _oos.MIN_LINHAS_VALIDACAO:
                det: dict = {}
                simular_segmento(df_val, lids, pesos, universo_por_ano, aporte=aporte,
                                 custo_compra=custo, selic_mensal=selic_mensal,
                                 details_out=det)
                mensal = pd.DataFrame(det.get("monthly_returns") or [])
                if len(mensal) >= 12:
                    exc = (pd.to_numeric(mensal["strategy"], errors="coerce")
                           - pd.to_numeric(mensal["equal_weight"], errors="coerce")
                           ).replace([np.inf, -np.inf], np.nan).dropna()
                    out["selecao_excesso"] = _selecao.intervalo_excesso(exc.tolist())

    ic_pairs: list[tuple[int, float, float]] = []
    for row in hist["score_rows"]:
        ano = int(row["Ano"])
        if ano > safra - 1:
            continue
        ret = _retornos_cache(matriz, ano).get(str(row["ticker"]))
        if ret is not None:
            ic_pairs.append((ano, float(row["Score_Ajustado"]), float(ret)))
    out["rank_ic_mean"] = _oos._ic_medio(ic_pairs, safra - 1)

    historico: dict[str, list[int]] = {}
    for ano, nomes in lids.items():
        for tk in nomes:
            historico.setdefault(tk, []).append(int(ano))
    out["ultimo_lid"] = {tk: max(anos) for tk, anos in historico.items()}
    return out


def selic_liquida(valor: float, aportado: float, ir: float) -> float:
    """DCA na Selic depois do IR sobre o ganho (``valor`` − ``aportado``).

    Perda não gera crédito: a Selic não tem perda nominal, e o valor menor
    que o aportado só aparece em janela vazia."""
    ganho = float(valor) - float(aportado)
    return float(valor) - max(ganho, 0.0) * float(ir)


def aprova_fii(m: Mapping[str, Any], params: Mapping[str, Any],
               safra: int) -> tuple[bool, str]:
    """`aprova_economico` da B3 com a referência que ``portao`` escolhe.

    Ponto único do portão FII. A margem é medida contra a métrica PIT da
    referência e o limiar dela (`PORTOES`); o resto do critério (Rank-IC,
    seleção, liderança antiga) é o da B3, sem mudança. Referência ausente
    com patrimônio no DCA reprova com o motivo -- nunca se supõe uma taxa ou
    um índice.
    """
    modo = str(params.get("portao", "selic"))
    if modo not in PORTOES:
        raise ValueError(f"portao desconhecido: {modo!r}; use um de {sorted(PORTOES)}")
    chave, limiar, nome = PORTOES[modo]
    ref = m.get(chave)
    if ref is None and m.get("val_est", 0.0) > 0:
        rotulo = nome.split(" ", 1)[1]
        return False, f"{rotulo[0].upper() + rotulo[1:]} ausente no período do portão"
    m_gate = {**m, "val_selic": 0.0 if ref is None else float(ref)}
    p_gate = {**params, "thr_selic": float(params.get(limiar, 0.0))}
    aprovado, motivo = _oos.aprova_economico(m_gate, p_gate, safra)
    if motivo == "margem sobre a Selic":
        motivo = f"margem sobre {nome}"
    return aprovado, motivo


def selecao_fii(hist: dict, m: dict, safra: int,
                params: Mapping[str, Any]) -> tuple[list[str], dict, list]:
    """Quem do tipo aprovado entra: a regra da B3 ou os N primeiros.

    ``nomes_por_tipo`` None: `selecao_do_segmento` (líder + maior
    participação, com a regra de recência). Com N: todos os líderes do ano,
    que `historico_do_segmento` já cortou nos N primeiros do score ajustado,
    com os pesos por score dele.
    """
    n = _validar_nomes_por_tipo(params.get("nomes_por_tipo"))
    if n is None:
        return _oos.selecao_do_segmento(
            hist, m, safra, max_anos_lid=int(params["max_anos_lid"]),
            pode_incluir_maior=_pps.pode_incluir_maior_participacao)
    lids = list((hist.get("lids_por_ano") or {}).get(safra) or [])
    pesos = dict((hist.get("pesos_por_ano") or {}).get(safra) or {})
    scores = _oos._scores_do_ano(hist, safra)
    ranking = sorted(scores.items(), key=lambda x: (-float(x[1]), str(x[0])))
    return lids, pesos, ranking


_CACHE_RET: dict[tuple[int, int], dict[str, float]] = {}


def _retornos_cache(matriz: pd.DataFrame, ano: int) -> dict[str, float]:
    chave = (id(matriz), int(ano))
    if chave not in _CACHE_RET:
        _CACHE_RET[chave] = retorno_composto(matriz, ano)
    return _CACHE_RET[chave]


# ── a medição inteira ──────────────────────────────────────────────────────

def _scores_por_segmento(elegiveis_por_safra: Mapping[int, list[dict]],
                         segmentacao: str = "tipo"
                         ) -> dict[str, dict[int, dict[str, float]]]:
    """{grupo: {safra: {ticker: type_score}}}, na ordem de ``VALID_TYPES``.

    A ordem é a dos tipos e, dentro do tipo, o próprio tipo antes dos
    segmentos em ordem alfabética: estável entre execuções, e no default
    igual à da v1.1.0.
    """
    out: dict[str, dict[int, dict[str, float]]] = {}
    for safra, linhas in elegiveis_por_safra.items():
        for row in linhas or []:
            chave = chave_do_segmento(row, segmentacao)
            if chave is None:
                continue
            score = row.get("type_score")
            if score is None or not math.isfinite(float(score)):
                continue
            out.setdefault(chave, {}).setdefault(int(safra), {})[str(row["ticker"])] = float(score)

    def _ordem(chave: str) -> tuple[int, int, str]:
        tipo, _, seg = chave.partition("/")
        return VALID_TYPES.index(tipo), int(bool(seg)), seg
    return {chave: out[chave] for chave in sorted(out, key=_ordem)}


def cobertura_do_segmento(linhas: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Quantos elegíveis da safra têm segmento cadastral informativo."""
    linhas = [r for r in linhas or [] if chave_do_segmento(r) is not None]
    com = sum(1 for r in linhas if "/" in str(chave_do_segmento(r, "cadastral")))
    return {"com_segmento": com, "elegiveis": len(linhas)}


def medir_safras(elegiveis_por_safra: Mapping[int, list[dict]], retornos: pd.DataFrame,
                 ifix: pd.Series | None, *, selic_decisao: Mapping[int, float],
                 selic_mensal: pd.Series | None = None,
                 params: Mapping[str, Any] | None = None,
                 ifix_fonte: str | None = None) -> dict:
    """Carteira de safras FII, líquida de custo e IR, contra IFIX, EW e Selic.

    ``elegiveis_por_safra``: {N: linhas elegíveis em 31/03/N}, cada uma com
    ``ticker``, ``tipo`` e ``type_score``. ``retornos``: long com ``date``,
    ``ticker``, ``total_return`` e ``price_return`` (sem ``price_return`` o IR
    não é calculado e o resultado diz isso). ``selic_decisao``: Selic a.a.
    (fração) observável em 31/03/N -- o rendimento da safra em caixa.
    ``selic_mensal``: Selic a.a. (fração) por mês, para o DCA do portão.
    ``ifix``: retorno mensal do IFIX -- a referência da safra e, com
    ``portao="ifix"``, a do portão (só os meses até março/N).
    ``ifix_fonte``: de onde veio ``ifix`` (o nome que `carregar_benchmark_fii`
    devolve). Só com `FONTE_IFIX_OFICIAL` a série entra no portão e na
    ``margem_ifix_pct``; com um substituto (XFIX11, mediana do universo) ou
    sem fonte declarada, o portão IFIX reprova com "IFIX oficial ausente" e a
    série fica só como referência do resultado.
    """
    p = {**PARAMS_DEFAULT, **(params or {})}
    if str(p["portao"]) not in PORTOES:
        raise ValueError(f"portao desconhecido: {p['portao']!r}; use um de {sorted(PORTOES)}")
    p["nomes_por_tipo"] = _validar_nomes_por_tipo(p.get("nomes_por_tipo"))
    if p["segmento"] not in SEGMENTACOES:
        raise ValueError(f"segmento desconhecido: {p['segmento']!r}; use um de {SEGMENTACOES}")
    _CACHE_RET.clear()
    total = matriz_de_retornos(retornos, "total_return")
    ir_calculado = retornos is not None and "price_return" in retornos.columns
    preco = matriz_de_retornos(retornos, "price_return") if ir_calculado else pd.DataFrame()
    # Anos iniciais sem nenhum fundo não são safras: o histórico do portão
    # começa no primeiro ano com universo. Antes, um ano vazio de 2001 puxava
    # o DCA do portão para antes do IFIX existir, e todo grupo reprovava com
    # "IFIX ausente no período do portão".
    com_fundos = sorted(int(a) for a, linhas in elegiveis_por_safra.items() if linhas)
    if not com_fundos or total.empty:
        return {"versao": VERSAO, "status": "blocked",
                "blockers": ["sem safras elegíveis ou sem retornos"], "params": p}
    safras = sorted(int(a) for a in elegiveis_por_safra if int(a) >= com_fundos[0])
    ano_inicio = safras[0]
    ifix_oficial = ifix_fonte == FONTE_IFIX_OFICIAL
    ifix_portao = ifix if ifix_oficial else None
    por_seg = _scores_por_segmento(elegiveis_por_safra, p["segmento"])
    historicos = {
        tipo: historico_do_segmento(
            scores, gamma=p["gamma"], cap=p["cap"], soft=p["soft"],
            cap_adaptativo=bool(p["cap_adaptativo"]), decaimento=bool(p["decaimento"]),
            nomes_por_tipo=p.get("nomes_por_tipo"))
        for tipo, scores in por_seg.items() if scores}
    universo_seg = {tipo: {a: list(s) for a, s in scores.items()}
                    for tipo, scores in por_seg.items()}

    linhas: list[dict] = []
    for safra in safras:
        segmentos: list[dict] = []
        itens: list[tuple[str, list[str], dict]] = []
        for grupo, hist in historicos.items():
            if safra not in hist["lids_por_ano"]:
                continue
            m = metricas_pit(hist, safra, total, universo_seg[grupo], ano_inicio=ano_inicio,
                             params=p, selic_mensal=selic_mensal, ifix_mensal=ifix_portao)
            aprovado, motivo = aprova_fii(m, p, safra)
            if (ifix is not None and not ifix_oficial and p["portao"] == "ifix"
                    and motivo == "IFIX ausente no período do portão"):
                motivo = f"IFIX oficial ausente (fonte: {ifix_fonte or 'não informada'})"
            n_universo = len(universo_seg[grupo].get(safra) or [])
            if n_universo < int(p["min_fundos_grupo"] or 0):
                aprovado, motivo = False, f"grupo com menos de {int(p['min_fundos_grupo'])} fundos"
            sel, pesos_seg, _ranking = selecao_fii(hist, m, safra, p)
            segmentos.append({
                "segmento": grupo, "tipo": grupo.partition("/")[0],
                "aprovado": bool(aprovado), "motivo": motivo,
                "n_lideres": len(hist["lids_por_ano"][safra]),
                "n_universo": n_universo,
                "selecionados": sel, "maior": m.get("maior"),
                "margem_selic_pct": (None if m.get("val_selic") is None
                                     else _oos._margem_pct(m["val_est"], m["val_selic"])),
                "margem_selic_liquida_pct": (
                    None if m.get("val_selic_liquida") is None
                    else _oos._margem_pct(m["val_est"], m["val_selic_liquida"])),
                "margem_ifix_pct": (None if m.get("val_ifix") is None
                                    else _oos._margem_pct(m["val_est"], m["val_ifix"])),
                "margem_ew_pct": _oos._margem_pct(m["val_est"], m["val_ew"]),
                "rank_ic_mean": m.get("rank_ic_mean"),
                "selecao": (m.get("selecao_excesso") or {}).get("veredito"),
            })
            if aprovado:
                itens.append((grupo, sel, pesos_seg))
        carteira = _oos.montar_carteira(itens, cap=float(p["cap"]),
                                        teto_setor=float(p["teto_setor"]),
                                        teto_ciclico=float(p["teto_ciclico"]))
        universo = [str(r["ticker"]) for r in elegiveis_por_safra.get(safra) or []]
        brutos = retorno_composto(total, safra)
        limites = limites_winsor([brutos[tk] for tk in universo if tk in brutos],
                                 pct_baixo=WINSOR_PCT_BAIXO, pct_alto=WINSOR_PCT_ALTO,
                                 minimo=WINSOR_MIN_PAPEIS)

        def _w(r: float) -> float:
            return min(max(r, limites[0]), limites[1]) if limites is not None else r

        retornos_cart = {tk: _w(brutos[tk]) if tk in brutos else 0.0
                         for tk in carteira["pesos"]}
        renda_safra = renda_da_safra(total, preco, safra) if ir_calculado else {}
        renda = {tk: renda_winsorizada(brutos[tk], retornos_cart[tk], renda_safra[tk])
                 for tk in carteira["pesos"] if tk in brutos and tk in renda_safra}
        ew_vals = [_w(brutos[tk]) for tk in universo if tk in brutos]
        gasta = renda_gasta_da_safra(total, preco, safra) if ir_calculado else {}
        winsor = {tk: _w(v) for tk, v in brutos.items()}
        com_ret = [tk for tk in dict.fromkeys(universo) if tk in brutos]
        trajetoria_est = trajetoria_da_carteira(carteira["pesos"], brutos, winsor, gasta)
        trajetoria_ew = trajetoria_da_carteira({tk: 1.0 for tk in com_ret}, brutos,
                                               winsor, gasta)
        meses = meses_da_safra(total, safra)
        selic = selic_decisao.get(safra)
        linhas.append({
            "safra": safra, "segmentos": segmentos,
            "pesos": carteira["pesos"], "retornos": retornos_cart, "renda": renda,
            "inviavel_no_cap": bool(carteira["inviavel"]),
            "exige_revisao": bool(carteira["exige_revisao"]),
            "mensuravel": meses > 0 and bool(brutos),
            "completa": meses >= 12,
            "meses": meses,
            "selic": None if selic is None else float(selic),
            "ifix": retorno_do_benchmark(ifix, safra, meses_observados(total, safra)),
            "ew": float(np.mean(ew_vals)) if ew_vals else None,
            "trajetoria_est": trajetoria_est, "trajetoria_ew": trajetoria_ew,
            "n_elegiveis": len(universo),
            "cobertura_segmento": cobertura_do_segmento(elegiveis_por_safra.get(safra) or []),
        })

    cadeia = _oos.itens_da_cadeia(linhas)
    resultado = _contabilizar(linhas, cadeia, p, ir_calculado=ir_calculado)
    contadas = [r for r in resultado if r.get("contada")]
    resumos = {chave: _oos.resumir(contadas, chave)
               for chave in ("excesso_liquido_ifix", "excesso_bruto_ifix",
                             "excesso_liquido_ew", "excesso_liquido_selic")}
    renda = (_cmp.trajetoria_de_renda(linhas_de_trajetoria(contadas, "est"))
             if contadas else {"insuficiente": True})
    renda_ew = (_cmp.trajetoria_de_renda(linhas_de_trajetoria(contadas, "ew"))
                if contadas else {"insuficiente": True})
    if not ir_calculado:
        renda = {**renda, "insuficiente": True, "motivo": "sem price_return"}
    return {
        "versao": VERSAO, "status": "ok", "params": p,
        "ir_calculado": ir_calculado,
        "ifix_fonte": ifix_fonte, "ifix_no_portao": ifix_oficial,
        "fora_do_porte": ["resiliência ROIC − Selic (FII não tem ROIC)",
                          "tetos de setor e de ciclo (o grupo já é o segmento, "
                          "com orçamento igual)",
                          "portão qualitativo LLM, piso de qualidade, Score de Entrada"],
        "safras": resultado,
        "resumo": resumos,
        "renda_gasta": {"estrategia": renda, "pesos_iguais": renda_ew,
                        "capital_inicial": _cmp.CAPITAL_INICIAL},
        "decisao": decidir_hipotese(resumos["excesso_liquido_ifix"], renda, renda_ew),
        "leitura": _oos.leitura_honesta(resumos["excesso_liquido_ifix"], "IFIX",
                                        alternativa="comprar o IFIX"),
    }


def _contabilizar(linhas: list[dict], cadeia: list[dict], p: Mapping[str, Any], *,
                  ir_calculado: bool) -> list[dict]:
    """Bruto, custo de giro, IR e líquido de cada safra, em cadeia.

    A contabilidade é a do backtest FII (``core.fii_validation``): giro =
    metade da soma das diferenças de peso, entre a carteira anterior JÁ
    DERIVADA pelo retorno e o alvo; giro cheio (1,0) na entrada; ``RastreadorIR``
    com 20% sobre o ganho de capital, provento isento; caixa paga o giro e o
    IR de zerar a posição anterior. Safra incompleta (vigência em curso) é
    contabilizada mas não conta no resumo.
    """
    custo_unit = float(p["transaction_cost"]) + float(p["slippage"])
    rastreador = RastreadorIR(IR_FII_GANHO)
    anterior = pd.Series(dtype=float)
    out: list[dict] = []
    for linha, item in zip(linhas, cadeia):
        base = {k: v for k, v in linha.items() if k not in ("retornos", "renda")}
        base["retornos"] = linha["retornos"]
        if "retornos" in item:
            alvo = pd.Series(item["pesos"], dtype=float)
            giro = portfolio_turnover(anterior, alvo) if not anterior.empty else 1.0
            custo = giro * custo_unit
            ir = rastreador.rebalancear(item["pesos"]) if ir_calculado else 0.0
            bruto = float(sum(w * float(item["retornos"].get(tk, 0.0))
                              for tk, w in item["pesos"].items()))
            if ir_calculado:
                rastreador.evoluir(item["retornos"], linha.get("renda") or {})
            derivada = {tk: w * (1.0 + float(item["retornos"].get(tk, 0.0)))
                        for tk, w in item["pesos"].items()}
            soma = sum(derivada.values())
            anterior = (pd.Series({tk: v / soma for tk, v in derivada.items()})
                        if soma > 0 else pd.Series(dtype=float))
            base.update(caixa=False, bruto=bruto, giro=giro, custo=custo, ir=ir)
        elif "rendimento_caixa" in item:
            giro = portfolio_turnover(anterior, pd.Series(dtype=float)) if not anterior.empty else 0.0
            custo = giro * custo_unit
            ir = rastreador.rebalancear({}) if ir_calculado else 0.0
            bruto = float(item["rendimento_caixa"]) * min(linha["meses"], 12) / 12.0
            anterior = pd.Series(dtype=float)
            base.update(caixa=True, bruto=bruto, giro=giro, custo=custo, ir=ir)
        else:
            base.update(caixa=False, bruto=None, giro=None, custo=None, ir=None,
                        contada=False, motivo_fora="aquecimento ou sem mercado observado")
            out.append(base)
            continue
        liquido = base["bruto"] - base["custo"] - base["ir"]
        base["liquido"] = liquido
        for nome, ref in (("ifix", linha.get("ifix")), ("ew", linha.get("ew")),
                          ("selic", linha.get("selic"))):
            if ref is None:
                base[f"excesso_liquido_{nome}"] = None
                continue
            ref_v = float(ref) * (min(linha["meses"], 12) / 12.0 if nome == "selic" else 1.0)
            base[f"excesso_liquido_{nome}"] = liquido - ref_v
            if nome == "ifix":
                base["excesso_bruto_ifix"] = base["bruto"] - ref_v
        base.setdefault("excesso_bruto_ifix", None)
        primeira = p.get("primeira_safra_contada")
        if primeira is not None and int(linha["safra"]) < int(primeira):
            base["contada"] = False
            base["motivo_fora"] = f"histórico do portão (conta a partir de {int(primeira)})"
            out.append(base)
            continue
        base["contada"] = bool(linha.get("completa"))
        if not base["contada"]:
            base["motivo_fora"] = f"vigência em curso ({linha['meses']} de 12 meses)"
        out.append(base)
    return out
