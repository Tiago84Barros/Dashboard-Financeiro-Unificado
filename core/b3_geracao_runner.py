"""Executor da Criação de Portfólio B3, sem tela.

A tela ``views/portfolio_b3.py`` e a web (FastAPI) geram a mesma carteira. Para
isso a sequência que o botão "Gerar portfólio B3" disparava saiu da tela e mora
aqui, sem mudar regra nenhuma:

1. ``preparar_universo`` lê o cadastro, aplica os pisos de tamanho e liquidez
   de HOJE (só para a carteira atual) e monta o universo por época da
   reconstrução (volume, tamanho e empresas que saíram da bolsa).
2. ``gerar`` reconcilia os fundamentos, carrega os preços e processa cada
   segmento.

Quem chama injeta o que é de tela: as cargas com cache, os avisos de lacuna
(``aviso_lacuna`` e ``detalhe_tecnico``), as etapas com spinner e a barra de
progresso. Este módulo não importa ``views``/``design`` e não chama a interface.
"""
from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, ContextManager

import numpy as np
import pandas as pd

import core.b3_data as _db
import core.b3_saidas as _saidas
import core.b3_troca_codigo as _troca
import core.b3_universo_pit as _upit
import core.data_reconciliacao as _recon
from core.b3_geracao_carga import (
    _MIN_ADTV_COVERAGE,
    _MIN_MARKET_CAP_COVERAGE,
    LiquidezDataError,
    MarketCapDataError,
    _market_cap_coverage,
    _overlay_current_reconciled_row,
    _prepare_entry_guard,
)
from core.b3_geracao_segmento import _processar_segmento, _ticker_key
from core.b3_renda_sustentavel import (
    enrich_decision_universe as _enrich_decision_universe,
)
from core.b3_safras import selic_sem_futuro as _selic_sem_futuro
from core.b3_score_entrada import _CAP_DEF, _GAMMA_DEF, _SOFT_DEF
from core.b3_vigencia import REBAL_MONTH as _REBAL_MONTH
from core.empresas_b3_setores import so_acoes as _so_acoes

Aviso = Callable[..., Any]


def _sem_aviso(*_a: Any, **_k: Any) -> None:
    return None


def _etapa_muda(_texto: str) -> ContextManager[Any]:
    return contextlib.nullcontext()


@dataclass(frozen=True)
class Interrupcao:
    """Por que a geração parou antes de rodar.

    ``tipo``: ``"aviso"`` (análise indisponível), ``"erro"`` (piso não
    validado ou universo vazio) ou ``"falha"`` (consulta que levantou erro,
    em ``exc``). ``mensagem`` é o texto curto da tela.
    """

    tipo: str
    mensagem: str
    exc: BaseException | None = None


@dataclass
class UniversoB3:
    """Dados base da Criação B3: o que a tela lê a cada rerun."""

    df_set: pd.DataFrame = field(default_factory=pd.DataFrame)
    df_set_hist: pd.DataFrame = field(default_factory=pd.DataFrame)
    mapa_troca: dict[str, str] = field(default_factory=dict)
    trocas: tuple = ()
    anos_hist: dict | None = None
    df_mult_todos: pd.DataFrame = field(default_factory=pd.DataFrame)
    selic_macro: dict = field(default_factory=dict)
    macro_history: Any = None
    mcaps: dict[str, float] = field(default_factory=dict)
    fora_hoje: set[str] = field(default_factory=set)
    doc_saidas: dict = field(default_factory=dict)
    saidas_eleg: dict[str, set[int]] = field(default_factory=dict)
    saidas_ult: dict[str, pd.Timestamp] = field(default_factory=dict)
    elegib_pit: dict[int, dict] | None = None
    parados_hoje: set[str] = field(default_factory=set)
    #: Volume diário típico por ticker; vazio com o piso de liquidez desligado.
    adtvs: dict[str, float] = field(default_factory=dict)
    taxa_selic_aa: float = 0.1075
    selic_hist: dict = field(default_factory=dict)
    interrupcao: Interrupcao | None = None


@dataclass
class GeracaoB3:
    """Resultado de uma rodada: o que a tela guardava na sessão."""

    resultados: list[dict]
    df_set_atual: pd.DataFrame
    df_precos_all: pd.DataFrame
    hist_batch: dict
    df_mult_todos: pd.DataFrame
    quality_summary: dict
    audit_recon: Any
    hist_audit: Any
    entry_guard: Any
    df_entry_guard: Any
    classificacao_hist: pd.DataFrame
    anos_hist_rec: dict


def _interromper(
    universo: UniversoB3,
    interrupcao: Interrupcao,
    ao_interromper: Callable[[Interrupcao], None] | None,
) -> UniversoB3:
    universo.interrupcao = interrupcao
    if ao_interromper is not None:
        ao_interromper(interrupcao)
    return universo


def preparar_universo(
    *,
    min_mcap: float,
    min_adtv: float,
    ano_inicio: int,
    incluir_saidas: bool,
    liq_label: str,
    adtv_label: str,
    carregar_market_caps: Callable[[], dict[str, float]],
    carregar_adtv: Callable[..., dict[str, float]],
    carregar_volume: Callable[..., pd.DataFrame],
    aviso_lacuna: Aviso = _sem_aviso,
    detalhe_tecnico: Aviso = _sem_aviso,
    ao_interromper: Callable[[Interrupcao], None] | None = None,
) -> UniversoB3:
    """Lê o cadastro e monta o universo de hoje e o da reconstrução.

    Se a geração não pode seguir, ``interrupcao`` vem preenchida e
    ``ao_interromper`` é chamado antes do aviso de lacuna (a ordem da tela).
    """
    _liq_label = liq_label
    _adtv_label = adtv_label
    u = UniversoB3()

    df_set        = _so_acoes(_db.load_setores())
    selic_macro   = _db.load_selic_macro()
    macro_history = _db.load_macro_history()
    df_mult_todos = _db.load_multiplos_todos()
    # Troca de código (ELET3 -> AXIA3): a mesma companhia e classe sob dois
    # códigos ativos disputava a liderança do segmento consigo mesma e
    # contava duas vezes no benchmark. A unidade aqui é companhia + classe:
    # fica o código atual, e o dado que ainda mora no antigo (o preço de
    # antes da troca) é dobrado nele. ON/PN/Unit da mesma empresa seguem
    # separadas — não são troca (core.b3_troca_codigo). O que é estatística
    # da fita (anos de balanço, mediana de giro, volume do mês) recebe as trocas e une as
    # duas fitas no SQL: dobrar o número pronto contaria max(8, 3) anos.
    df_set, _mapa_troca = _troca.deduplicar_por_empresa(df_set)
    _trocas       = tuple(sorted(_mapa_troca.items()))
    anos_hist     = _db.load_historico_anos(trocas=_trocas)
    df_mult_todos = _troca.dobrar_linhas(df_mult_todos, _mapa_troca,
                                         col_ticker="Ticker", chaves=())
    u.df_set = df_set
    u.mapa_troca = _mapa_troca
    u.trocas = _trocas
    u.anos_hist = anos_hist
    u.df_mult_todos = df_mult_todos
    u.selic_macro = selic_macro
    u.macro_history = macro_history

    if df_set.empty:
        _interromper(u, Interrupcao(
            "aviso", "Esta análise não está disponível no momento."), ao_interromper)
        aviso_lacuna(
            "O cadastro de setores voltou vazio — sem ele não há universo para "
            "montar carteira. Confira `SUPABASE_UNIFICADO_URL` (ou "
            "`DATABASE_URL` / `SUPABASE_DB_URL`) no `.env` ou nos secrets do "
            "Streamlit Cloud.",
            codigo="tela.portfolio_b3.cadastro_setores_vazio")
        return u

    # Filtro de LIQUIDEZ (negociabilidade): remove micro-caps e nomes sem valor de
    # mercado (deslistados/dado velho) da carteira ATUAL — senão o modelo coroa
    # empresas boas no papel mas intocáveis na prática (BALM3, CAMB3, EKTR3).
    # Look-ahead (auditoria app4): os dois pisos abaixo usam a foto de HOJE e
    # valiam para todos os anos da reconstrução — quem encolheu sumia do
    # passado, e o Pesos Iguais perdia justamente as quedas. Agora eles só
    # tiram nomes da carteira atual; cada ano da reconstrução usa o volume e o
    # valor de mercado da época (bloco "Universo por época", mais abaixo).
    _fora_tamanho_hoje: set[str] = set()
    _fora_liquidez_hoje: set[str] = set()
    _mcaps: dict[str, float] = {}
    if min_mcap > 0:
        try:
            _mcaps = _troca.dobrar_escalares(carregar_market_caps(), _mapa_troca)
        except MarketCapDataError as exc:
            return _interromper(u, Interrupcao(
                "falha",
                "Não foi possível validar o piso de liquidez. A seleção foi "
                "interrompida.", exc), ao_interromper)

        _n_antes = df_set["ticker"].nunique()
        _n_cobertos, _n_universo, _cobertura_mcap = _market_cap_coverage(
            df_set["ticker"], _mcaps
        )
        if _n_universo and _cobertura_mcap < _MIN_MARKET_CAP_COVERAGE:
            _interromper(u, Interrupcao(
                "erro",
                "Não foi possível validar o piso de liquidez. A seleção "
                "foi interrompida."), ao_interromper)
            aviso_lacuna(
                "Cobertura de valor de mercado insuficiente para aplicar o piso "
                f"de {_liq_label}: {_n_cobertos}/{_n_universo} empresas "
                f"({_cobertura_mcap:.1%}). A seleção foi interrompida; atualize "
                "a ingestão de `marketCap` antes de continuar.",
                codigo="tela.portfolio_b3.cobertura_marketcap_insuficiente")
            return u

        _fora_tamanho_hoje = {
            str(t) for t in df_set["ticker"].unique()
            if _mcaps.get(_ticker_key(t), 0.0) < min_mcap
        }
        if _fora_tamanho_hoje:
            detalhe_tecnico(
                f"Filtro de tamanho ({_liq_label}): {len(_fora_tamanho_hoje)} "
                f"de {_n_antes} empresa(s) fora da carteira atual por valor de "
                "mercado de hoje abaixo do piso ou ausente. Na reconstrução "
                "histórica vale o valor de mercado de cada época.",
                codigo="portfolio_b3.filtro_tamanho")
    u.mcaps = _mcaps

    # Filtro de NEGOCIABILIDADE (volume financeiro mediano diário). Distinto do
    # filtro de tamanho acima: valor de mercado alto com free-float mínimo
    # continua intocável na prática. Falha de consulta NUNCA é tratada como
    # iliquidez — o filtro é pulado com aviso explícito, porque classificar dado
    # ausente como "ilíquido" derrubaria o universo inteiro em silêncio.
    if min_adtv > 0:
        try:
            _adtvs = carregar_adtv(trocas=_trocas)
        except LiquidezDataError as exc:
            _adtvs = {}
            aviso_lacuna(
                f"Filtro de liquidez ({_adtv_label}) não aplicado: não foi "
                f"possível consultar o volume negociado ({exc}). A seleção seguiu "
                "sem esse piso — trate os nomes finais como não verificados quanto "
                "à negociabilidade.",
                codigo="tela.portfolio_b3.filtro_liquidez_sem_volume")
        u.adtvs = _adtvs
        if _adtvs:
            # Cobertura medida em quem passou no tamanho, como antes: o volume
            # das micro-caps falta mais, e contá-las desligaria o piso.
            _tks_adtv = df_set["ticker"][
                ~df_set["ticker"].astype(str).isin(_fora_tamanho_hoje)
            ]
            _n_antes_adtv = _tks_adtv.nunique()
            _cob_adtv, _tot_adtv, _ratio_adtv = _market_cap_coverage(
                _tks_adtv, _adtvs
            )
            if _tot_adtv and _ratio_adtv < _MIN_ADTV_COVERAGE:
                aviso_lacuna(
                    f"Filtro de liquidez ({_adtv_label}) não aplicado: "
                    f"cobertura de volume insuficiente ({_cob_adtv}/{_tot_adtv} = "
                    f"{_ratio_adtv:.1%}). Atualize a ingestão de `volume` em "
                    "`market.historical_prices`.",
                    codigo="tela.portfolio_b3.filtro_liquidez_cobertura")
            else:
                _fora_liquidez_hoje = {
                    str(t) for t in df_set["ticker"].unique()
                    if _adtvs.get(_ticker_key(t), 0.0) < min_adtv
                }
                _novos_adtv = sorted(_fora_liquidez_hoje - _fora_tamanho_hoje)
                if _novos_adtv:
                    _amostra = ", ".join(_novos_adtv[:12])
                    _reticencias = "…" if len(_novos_adtv) > 12 else ""
                    detalhe_tecnico(
                        f"Filtro de liquidez ({_adtv_label}): {len(_novos_adtv)} "
                        f"de {_n_antes_adtv} empresa(s) fora da carteira atual por "
                        "volume negociado de hoje abaixo do piso ou sem série de "
                        f"volume — {_amostra}{_reticencias}. Na reconstrução vale "
                        "o volume de cada época.",
                        codigo="portfolio_b3.filtro_liquidez")

    # df_set_hist: universo da reconstrução (todas as listadas; a época filtra
    # ano a ano). df_set: o que pode entrar na carteira de hoje.
    _fora_hoje = _fora_tamanho_hoje | _fora_liquidez_hoje
    df_set_hist = df_set
    df_set = df_set[~df_set["ticker"].astype(str).isin(_fora_hoje)].copy()
    u.fora_hoje = _fora_hoje
    u.df_set = df_set
    u.df_set_hist = df_set_hist
    if df_set.empty:
        return _interromper(u, Interrupcao(
            "erro",
            "Nenhuma empresa sobreviveu aos filtros de tamanho e liquidez. "
            "Afrouxe os pisos acima."), ao_interromper)

    # Liquidez por ÉPOCA: o filtro acima usa o volume de hoje. Na reconstrução,
    # cada ano de decisão só aceita quem negociava acima do piso nos 6 meses
    # anteriores ao rebalanceamento DAQUELE ano. Falha de consulta não filtra
    # (mesma regra do piso corrente) e fica declarada.
    # Empresas que saíram da bolsa (decisão AUD-2): entram só na reconstrução,
    # e só nos anos de decisão em que estavam listadas. O piso de tamanho delas
    # é o valor de mercado DA ÉPOCA (não existe "hoje" para quem saiu).
    _doc_saidas = _saidas.carregar() if incluir_saidas else {}
    _anos_recon = list(range(int(ano_inicio), pd.Timestamp.now().year))
    _saidas_eleg: dict[str, set[int]] = {}
    _saidas_ult: dict[str, pd.Timestamp] = {}
    if _doc_saidas:
        _saidas_eleg = _saidas.elegibilidade(_doc_saidas, _anos_recon, float(min_mcap))
        _saidas_ult = {tk: fim for tk, (_ini, fim) in _saidas.periodo_listado(_doc_saidas).items()}
    elif incluir_saidas:
        aviso_lacuna(
            "Arquivo das empresas que saíram da bolsa indisponível: a "
            "reconstrução histórica usa só as listadas hoje (viés de sobrevivência).",
            codigo="tela.portfolio_b3.saidas_bolsa_indisponivel")

    # Papel PARADO (auditoria app4, B3-06/07): roda mesmo sem piso de volume.
    # Com "Sem filtro" a elegibilidade por época não era calculada, e um papel
    # sem negócio havia anos concorria à liderança de qualquer safra. Com piso
    # 0 a mesma chamada só retira os parados (core.b3_universo_pit.parados_em).
    _elegib_pit: dict[int, dict] | None = None
    _parados_hoje: set[str] = set()
    try:
        _vol_hist = carregar_volume(int(ano_inicio), trocas=_trocas)
        # Só o universo desta tela: a referência do "parado" é o último mês com
        # negócio no quadro, e market.historical_prices também traz FII. Se a
        # ingestão de ações atrasar enquanto a de FII segue em dia, a régua
        # viria dos FIIs e toda ação viraria "parada" (no armazém local, em
        # 04/10, a última ação negociada é de agosto e 334 FIIs vão até outubro).
        _vol_hist = _vol_hist[_vol_hist["ticker"].isin(
            {_ticker_key(t) for t in df_set_hist["ticker"].unique()}
        )]
        _parados_hoje = _upit.parados_em(_vol_hist, pd.Timestamp.now().date())
        # Tamanho por época dos vivos; o de quem saiu já veio em _saidas_eleg.
        _abaixo_tam = _upit.abaixo_do_tamanho_por_ano(
            _vol_hist, _mcaps, _anos_recon, float(min_mcap)
        )
        if _doc_saidas:
            _vol_hist = pd.concat(
                [_vol_hist, _saidas.volume_mensal(_doc_saidas)], ignore_index=True
            )
        _elegib_pit = _upit.incorporar_tamanho(
            _upit.elegiveis_por_ano(
                _vol_hist, _anos_recon,
                float(min_adtv), rebal_month=int(_REBAL_MONTH),
            ),
            _abaixo_tam,
        )
    except LiquidezDataError as exc:
        if _fora_hoje:
            # Sem a série da época, o conservador é o filtro de hoje em todos
            # os anos (o look-ahead antigo, declarado), não universo sem piso.
            df_set_hist = df_set
            aviso_lacuna(
                f"Tamanho e liquidez por época não aplicados ({exc}): a "
                "reconstrução histórica usa o universo filtrado pela foto de "
                "HOJE em todos os anos — quem encolheu sumiu do passado e o "
                "resultado histórico fica otimista.",
                codigo="tela.portfolio_b3.universo_epoca_nao_aplicado")
        else:
            aviso_lacuna(
                f"Filtro de papel parado não aplicado ({exc}): papéis sem "
                "negócio podem concorrer na reconstrução e na carteira atual.",
                codigo="tela.portfolio_b3.filtro_papel_parado")
    if _elegib_pit:
        _anos_med = [a for a, v in _elegib_pit.items() if v["medido"]]
        _tks_set = {_ticker_key(t) for t in df_set_hist["ticker"].unique()}
        _pares = sum(len(v["abaixo"] & _tks_set) for v in _elegib_pit.values())
        _pares_parados = sum(
            len((v.get("parados") or set()) & _tks_set) for v in _elegib_pit.values()
        )
        _pares_tam = sum(
            len((v.get("abaixo_tamanho") or set()) & _tks_set)
            for v in _elegib_pit.values()
        )
        _parados_hoje_set = sorted(
            _parados_hoje & {_ticker_key(t) for t in df_set["ticker"].unique()}
        )
        _txt_piso = (
            f"{_pares} combinação(ões) papel-ano ficaram fora da disputa por "
            "estarem abaixo do piso naquela época (piso nominal, não "
            "deflacionado — mais brando nos anos antigos); "
            if min_adtv > 0 else ""
        )
        _txt_tam = (
            f"{_pares_tam} combinação(ões) papel-ano ficaram fora por valor de "
            f"mercado da época abaixo de {_liq_label} (estimado em 31/12 do "
            "exercício lido: valor de hoje × razão de preços sem dividendos — "
            "emissões e recompras posteriores não entram); "
            if min_mcap > 0 else ""
        )
        _amostra_par = ", ".join(_parados_hoje_set[:12])
        _txt_hoje = (
            f" Fora da carteira atual por estarem parados hoje: "
            f"{len(_parados_hoje_set)} ({_amostra_par}"
            f"{'…' if len(_parados_hoje_set) > 12 else ''})."
            if _parados_hoje_set else ""
        )
        detalhe_tecnico(
            f"Universo por época: em {len(_anos_med)} de {len(_elegib_pit)} "
            f"anos da reconstrução havia volume para medir; {_txt_piso}{_txt_tam}"
            f"{_pares_parados} combinação(ões) papel-ano ficaram fora por papel "
            f"parado (sem negócio há mais de {_upit.DIAS_PARADO} dias na data da "
            "decisão; quem já estava na carteira segue contando o retorno)."
            f"{_txt_hoje}",
            codigo="portfolio_b3.universo_por_epoca")
    if _saidas_eleg:
        _n_conc = sum(1 for v in _saidas_eleg.values() if v)
        _pares_s = sum(len(v) for v in _saidas_eleg.values())
        detalhe_tecnico(
            f"Sobrevivência: {_n_conc} de {len(_saidas_eleg)} empresas que saíram "
            f"da bolsa concorrem na reconstrução ({_pares_s} combinações empresa-ano, "
            "só nos anos em que estavam listadas). Nenhuma concorre à carteira "
            "atual. Saídas antes de 2016 e instituições financeiras ficam fora.",
            codigo="portfolio_b3.sobrevivencia_saidas")

    taxa_selic_aa = (
        float(np.mean(list(selic_macro.values()))) if selic_macro else 0.1075
    )
    # Selic do backtest sem futuro: a média da série inteira entrava como
    # caixa de anos sem observação (look-ahead, auditoria app4). taxa_selic_aa
    # segue para o valuation de HOJE, onde a média é premissa declarada.
    selic_hist = _selic_sem_futuro(selic_macro, pd.Timestamp.now().year)

    u.df_set_hist = df_set_hist
    u.doc_saidas = _doc_saidas
    u.saidas_eleg = _saidas_eleg
    u.saidas_ult = _saidas_ult
    u.elegib_pit = _elegib_pit
    u.parados_hoje = _parados_hoje
    u.taxa_selic_aa = taxa_selic_aa
    u.selic_hist = selic_hist
    return u


def gerar(
    universo: UniversoB3,
    *,
    aporte: float,
    ano_inicio: int,
    min_anos_dre: int,
    min_empresas_grupo: int,
    janela_val_anos: int,
    cheapness_weight: float,
    walk_forward: bool,
    cap_adaptativo: bool,
    carregar_precos: Callable[..., pd.DataFrame],
    avisar_fonte_precos: Callable[[pd.DataFrame, str], None] = _sem_aviso,
    etapa: Callable[[str], ContextManager[Any]] = _etapa_muda,
    progresso: Callable[[float, str], None] | None = None,
) -> GeracaoB3:
    """Roda a seleção sobre um universo já preparado.

    ``etapa(texto)`` embrulha cada fase (a tela passa o spinner);
    ``progresso(fração, texto)`` recebe o avanço por segmento, a partir de 0.
    """
    if universo.interrupcao is not None:
        raise ValueError("universo interrompido: a geração não pode rodar")
    df_set = universo.df_set
    df_set_hist = universo.df_set_hist
    _mapa_troca = universo.mapa_troca
    _trocas = universo.trocas
    anos_hist = universo.anos_hist
    df_mult_todos = universo.df_mult_todos
    macro_history = universo.macro_history
    _fora_hoje = universo.fora_hoje
    _doc_saidas = universo.doc_saidas
    _saidas_eleg = universo.saidas_eleg
    _saidas_ult = universo.saidas_ult
    _elegib_pit = universo.elegib_pit
    _parados_hoje = universo.parados_hoje
    taxa_selic_aa = universo.taxa_selic_aa
    selic_hist = universo.selic_hist
    # Gamma/cap/soft são os padrões do motor. Até 30/10/2026 a calibração
    # walk-forward da Análise Avançada os gravava na sessão; a aba saiu e a
    # herança com ela (ver views/portfolio_b3.py).
    gamma = _GAMMA_DEF
    cap   = _CAP_DEF
    soft  = _SOFT_DEF

    # Reconstrução sobre TODAS as listadas: os pisos de hoje só decidem a
    # carteira atual (fora_hoje, abaixo); a época filtra ano a ano.
    all_tickers = tuple(sorted(df_set_hist["ticker"].unique()))

    with etapa("Carregando histórico de múltiplos de todos os tickers…"):
        # + os códigos substituídos, dobrados no atual: os anos de antes
        # da troca moram no código antigo.
        hist_batch_raw = _troca.dobrar_historico(
            _db.load_multiplos_historico_batch(all_tickers + tuple(sorted(_mapa_troca))),
            _mapa_troca)
        if _saidas_eleg:
            # Só quem não está no market.*: um ticker vivo homônimo manda.
            hist_batch_raw = dict(hist_batch_raw)
            for _tk, _h in _saidas.historico_multiplos(_doc_saidas).items():
                if _tk not in hist_batch_raw and _saidas_eleg.get(_tk):
                    hist_batch_raw[_tk] = _h

    with etapa("Saneando fundamentos com ranges, outliers e fallback web..."):
        # Política única de fontes (fix auditoria 2026-07): com market.*
        # ativo a fonte é limpa — web (Fundamentus/Status Invest) NÃO
        # sobrescreve o banco; passar fund_data={} faz a reconciliação
        # virar apenas saneamento por ranges (nulo fica nulo): vazio fica
        # vazio.
        # Scraping descontinuado (2026-07): fonte única = market.* (brapi).
        # include_status=False e fund_data={} fazem a reconciliação virar só
        # saneamento por faixas canônicas (nulo fica nulo).
        df_mult_recon, audit_recon, quality_summary = _recon.batch_multiplos_reconciliados(
            all_tickers,
            df_base=df_mult_todos,
            include_status=False,
            fund_data={},
        )
        zero_invalid = set(quality_summary.get("campos_zero_suspeito", []))
        hist_clean, hist_audit = _recon.clean_multiplos_history_batch(
            hist_batch_raw,
            zero_invalid_fields=zero_invalid,
        )
        # Fix auditoria 2026-07: o overlay do snapshot ATUAL sobre a
        # última linha histórica vale só para o ENTRY GUARD (decisão de
        # hoje). O backtest usa o histórico limpo SEM overlay — antes,
        # tickers com histórico desatualizado recebiam dados de hoje em
        # anos alcançáveis pelos cutoffs (look-ahead).
        hist_batch_guard = _overlay_current_reconciled_row(hist_clean, df_mult_recon)
        hist_batch = hist_clean
        entry_guard, df_entry_guard = _prepare_entry_guard(
            df_mult_recon, df_set, hist_batch_guard, anos_hist, all_tickers
        )

    # Sobre df_mult_todos, não df_mult_recon — ver o porquê no docstring
    # de core.b3_renda_sustentavel.enrich_decision_universe.
    with etapa("Calculando sustentabilidade histórica da seleção…"):
        df_mult_todos = _enrich_decision_universe(
            df_mult_todos, hist_batch, all_tickers
        )

    with etapa("Carregando preços mensais ajustados…"):
        # O código novo só tem preço desde a troca; o antigo completa a
        # série. Do banco a fita vem unida no diário, com a base da
        # migração (market_read.load_precos_mensais); do yfinance, mensal,
        # a coluna antiga preenche a atual (core.b3_troca_codigo.dobrar_colunas).
        df_precos_all = _troca.dobrar_colunas(
            carregar_precos(all_tickers + tuple(sorted(_mapa_troca)),
                            period="10y", trocas=_trocas),
            _mapa_troca)
        avisar_fonte_precos(df_precos_all, "a seleção histórica")
        if _saidas_eleg and not df_precos_all.empty:
            _p_s = _saidas.precos_mensais(_doc_saidas)
            _p_s = _p_s[[c for c in _p_s.columns
                         if c not in df_precos_all.columns and _saidas_eleg.get(c)]]
            _p_s = _p_s[_p_s.index >= df_precos_all.index.min()]
            if not _p_s.empty:
                df_precos_all = df_precos_all.join(_p_s, how="outer").sort_index()

    resultados: list[dict] = []
    # O df_set persistido segue só com as listadas: as telas seguintes
    # (próximo ano, carteira atual) falam da decisão de hoje.
    df_set_vivas = df_set
    df_set = df_set_hist
    anos_hist_rec = dict(anos_hist or {})
    if _saidas_eleg:
        _set_s = _saidas.setores(_doc_saidas)
        _set_s = _set_s[_set_s["ticker"].map(
            lambda t: bool(_saidas_eleg.get(t)) and t in hist_batch
            and t not in set(df_set["ticker"])
        )]
        df_set = pd.concat([df_set, _set_s], ignore_index=True)
        if anos_hist:
            for _tk, _n in _saidas.anos_de_historico(
                _doc_saidas, pd.Timestamp.now().year
            ).items():
                anos_hist_rec.setdefault(_tk, _n)
    # Fallback de granularidade: segmentos com poucas empresas ELEGÍVEIS
    # (< min_empresas_grupo) são agrupados no subsetor, para haver massa para
    # medir o poder preditivo (Rank-IC). min_empresas_grupo=1 desativa.
    df_set = df_set.copy()
    df_set["_elig"] = df_set["ticker"].map(
        lambda tk: 1 if (tk in hist_batch and (not anos_hist or anos_hist_rec.get(tk, 0) >= int(min_anos_dre))) else 0
    )
    if int(min_empresas_grupo) > 1:
        _elig_por_seg = df_set.groupby(["SETOR", "SUBSETOR", "SEGMENTO"])["_elig"].transform("sum")
        df_set["_SEG_EFF"] = df_set["SEGMENTO"].where(
            _elig_por_seg >= int(min_empresas_grupo),
            df_set["SUBSETOR"].astype(str) + " (agrupado)",
        )
    else:
        df_set["_SEG_EFF"] = df_set["SEGMENTO"]
    grupos = list(df_set.groupby(["SETOR", "SUBSETOR", "_SEG_EFF"]))
    if progresso is not None:
        progresso(0.0, "Processando segmentos…")

    for i, ((setor, subsetor, segmento), grupo) in enumerate(grupos):
        tickers_seg = [
            tk for tk in grupo["ticker"].tolist()
            if tk in hist_batch and (not anos_hist or anos_hist_rec.get(tk, 0) >= int(min_anos_dre))
        ]
        if tickers_seg:
            # adjusted_close já é retorno total → dividendos=None (sem dupla contagem)
            res = _processar_segmento(
                tickers_seg, hist_batch, df_precos_all,
                str(setor), str(subsetor), str(segmento),
                taxa_selic_aa, selic_hist, macro_history, float(aporte),
                int(ano_inicio), gamma, cap, soft,
                dividendos=None,
                janela_val_anos=int(janela_val_anos),
                cheapness_weight=float(cheapness_weight),
                walk_forward=bool(walk_forward),
                cap_adaptativo=bool(cap_adaptativo),
                elegibilidade_pit=_elegib_pit,
                saidas_elegiveis=_saidas_eleg,
                saidas_ultimo_pregao=_saidas_ult,
                parados_hoje=_parados_hoje,
                fora_hoje={_ticker_key(t) for t in _fora_hoje},
            )
            if res:
                resultados.append(res)
        if progresso is not None:
            progresso((i + 1) / max(len(grupos), 1),
                      f"Segmento {i+1}/{len(grupos)}: {segmento}")

    return GeracaoB3(
        resultados=resultados,
        df_set_atual=df_set[
            df_set["ticker"].isin(set(df_set_vivas["ticker"]))
        ].copy(),
        df_precos_all=df_precos_all,
        hist_batch=hist_batch,
        df_mult_todos=df_mult_todos,
        quality_summary=quality_summary,
        audit_recon=audit_recon,
        hist_audit=hist_audit,
        entry_guard=entry_guard,
        df_entry_guard=df_entry_guard,
        # Classificação e contagem de exercícios de TODA a reconstrução
        # (vivas e saídas). A tela só usa as de hoje; a medição fora da
        # amostra (scripts/medir_oos_carteira_b3.py) refaz com elas o Score
        # de Entrada de cada safra passada, agrupado pelo segmento real.
        classificacao_hist=df_set[["ticker", "SETOR", "SUBSETOR", "SEGMENTO"]].copy(),
        anos_hist_rec=dict(anos_hist_rec),
    )


__all__: Iterable[str] = (
    "GeracaoB3",
    "Interrupcao",
    "UniversoB3",
    "gerar",
    "preparar_universo",
)
