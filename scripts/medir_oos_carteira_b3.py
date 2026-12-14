# -*- coding: utf-8 -*-
"""Mede o fora da amostra da CARTEIRA montada da B3, por perfil (B3-03/B3-09).

`data/vantagem_oos.json` responde "o score ordena?" (Rank-IC do ranking, bruto,
sem portões). Este script responde a pergunta que o investidor faz: a carteira
que a aba entregaria a cada perfil, safra a safra, teria batido dividir
igualmente entre as empresas -- depois de pagar o giro?

Como no `medir_vantagem_oos.py`, a medição roda o MESMO código da tela: a aba
de Criação de Portfólio B3 é executada sem cabeça (`AppTest`) uma vez por
perfil, e o backtest por segmento que ela monta é a matéria-prima. A parte
point-in-time (aprovar o segmento só com o que se sabia em março/N, montar a
carteira com os tetos do perfil, descontar custo) mora em
`core/b3_oos_carteira.py`, pura e testada.

Os três perfis rodam no MESMO processo: os fundamentos vêm do banco que
`core.b3_db` resolver (hoje o publicado), e o `st.cache_data` compartilhado faz
a segunda e a terceira rodada não lerem de novo -- o Supabase está com egress
acima da cota (restrição em 14/10/2026).

Uso::

    python scripts/medir_oos_carteira_b3.py            # mede e grava
    python scripts/medir_oos_carteira_b3.py --dry-run  # mede e imprime

A mesma rodada compara também, safra a safra, os pesos do motor com pesos
iguais nos MESMOS nomes (puro e com os tetos do perfil): a chave
``pesos_do_motor_vs_iguais_mesmos_nomes`` de cada perfil diz se a regra de
peso acrescenta algo além da escolha dos nomes. Safra em que o motor não tem
carteira salvável fica em caixa a Selic nos dois lados (a regra D1 da
manchete) e sai do resumo; safra em que os pesos iguais não cabem nos tetos
do perfil sai marcada, e ``resumo_dentro_dos_limites`` refaz a conta sem ela.

Com ``--cache-dir`` o pickle da rodada da aba leva ao lado um selo
(``<pickle>.selo.json``: versão da nota, versão dos presets e o carimbo mais
novo das tabelas de métricas e de preço). Selo que não bate com o de hoje faz
a rodada ser refeita; cache sem selo (as rodadas congeladas de antes de
07/12/2026) vale, com aviso.

O armazém local precisa estar de pé (`docker ps --filter name=dfu_warehouse`):
preços saem de lá. Nada é gravado em banco nenhum -- só o JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import pickle
import sys
from datetime import datetime
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.medir_vantagem_oos import (  # noqa: E402
    _apontar_para_armazem_local,
    _desligar_llm,
    _fonte_efetiva_b3,
)

_SCRIPT_B3 = """
import views.portfolio_b3 as view
view.render(show_header=False)
"""

# Mapas da tela (views/portfolio_b3.py, expander de parâmetros). Duplicados
# aqui só para ler a configuração da rodada; se a tela mudar o rótulo, o
# `KeyError` derruba a medição em vez de gravar parâmetro errado.
_JANELA_ANOS = {"~24 meses": 2, "~36 meses": 3}

#: O histórico saneado de múltiplos que a tela passou aos segmentos da rodada
#: corrente (o mesmo objeto em todos). Fica fora de cada resultado para o
#: pickle do --cache-dir não repeti-lo por segmento.
_DECISAO: dict = {}


#: Selo do que a rodada em cache usou. O pickle do --cache-dir tem o nome do
#: perfil e nada mais: sem o selo, a rodada de ontem seguia sendo lida depois
#: de os dados ou a metodologia mudarem, e o §29 "não se reproduzia" sem que
#: ninguém soubesse por quê (07/12/2026).
_SELO_DO_CACHE = ".selo.json"

#: Tabelas cujo carimbo mais novo diz "os dados mudaram": (tabela, coluna).
_CARIMBOS_DE_DADOS = (
    ("market.calculated_metric_vintages", "recorded_at"),
    ("market.calculated_metrics", "updated_at"),
    ("market.historical_prices", "updated_at"),
)


def selo_da_rodada(engine=None) -> dict:
    """Versões e carimbos de dado de agora. Carimbo que não se consegue ler
    fica ``None``: o selo diz o que não sabe, não o inventa."""
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    dados: dict = {}
    if engine is not None:
        from sqlalchemy import text
        for tabela, coluna in _CARIMBOS_DE_DADOS:
            try:
                with engine.connect() as con:
                    v = con.execute(text(f"SELECT max({coluna}) FROM {tabela}")).scalar()
                dados[f"{tabela}.{coluna}"] = None if v is None else str(v)
            except Exception:  # noqa: BLE001 -- tabela ausente no ambiente
                dados[f"{tabela}.{coluna}"] = None
    return {"score_version": SCORE_VERSION, "presets_version": PRESETS_VERSION,
            "dados": dados}


def selo_compativel(guardado, atual: dict) -> tuple[bool, str]:
    """(vale, motivo). ``guardado`` ausente (cache de antes do selo) vale com
    aviso: as rodadas congeladas de propósito (§31) não têm selo. Selo com
    versão ou carimbo de dado diferente não vale. Carimbo ``None`` de um dos
    lados não compara: não há o que dizer."""
    if not guardado:
        return True, "cache sem selo (anterior à regra de 07/12/2026): dado e versão não conferidos"
    for chave in ("score_version", "presets_version"):
        if guardado.get(chave) != atual.get(chave):
            return False, f"{chave}: cache {guardado.get(chave)} ≠ hoje {atual.get(chave)}"
    antigos, novos = guardado.get("dados") or {}, atual.get("dados") or {}
    for chave, novo in novos.items():
        velho = antigos.get(chave)
        if novo is not None and velho is not None and velho != novo:
            return False, f"{chave}: cache {velho} ≠ hoje {novo}"
    return True, "selo confere"


def _arquivo_do_selo(cache: Path) -> Path:
    return cache.with_name(cache.name + _SELO_DO_CACHE)


def ler_rodada_em_cache(cache: Path | None, atual: dict):
    """A rodada do pickle, ou ``None`` quando não há ou o selo não confere
    (quem chama refaz). O selo é um JSON ao lado de cada pickle: o pickle segue com o nome
    de sempre, e as medições que o leem não mudam de caminho."""
    if cache is None or not cache.exists():
        return None
    selo_arq = _arquivo_do_selo(cache)
    guardado = None
    if selo_arq.exists():
        guardado = json.loads(selo_arq.read_text(encoding="utf-8"))
    ok, motivo = selo_compativel(guardado, atual)
    print(f"  cache {cache.name}: {motivo}", flush=True)
    if not ok:
        print("  cache de outra rodada de dados/versão: refazendo", flush=True)
        return None
    with cache.open("rb") as fh:
        return pickle.load(fh)


def gravar_rodada_em_cache(cache: Path | None, rodada, atual: dict) -> None:
    if cache is None:
        return
    cache.parent.mkdir(parents=True, exist_ok=True)
    with cache.open("wb") as fh:
        pickle.dump(rodada, fh)
    _arquivo_do_selo(cache).write_text(
        json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")


def _instrumentar_view(view) -> None:
    """Guarda em cada resultado os argumentos com que a tela o calculou.

    `_processar_segmento` devolve o backtest pronto, mas a medição PIT precisa
    refazê-lo cortado em cada março -- e para isso precisa do universo de
    entrada, do ROIC por exercício e da Selic que a tela usou. Embrulhar a
    função (e não reimplementá-la) mantém um só caminho de cálculo.

    `view` é o módulo que CHAMA `_processar_segmento`: desde que a geração
    saiu da tela, é `core.b3_geracao_runner` (a tela chama o executor). Trocar
    o nome em `views.portfolio_b3` não alcançaria a chamada.
    """
    original = getattr(view._processar_segmento, "__wrapped_oos__", None) \
        or view._processar_segmento
    assinatura = inspect.signature(original)

    def _embrulho(*args, **kwargs):
        res = original(*args, **kwargs)
        if not res:
            return res
        b = assinatura.bind(*args, **kwargs)
        b.apply_defaults()
        a = b.arguments
        import pandas as pd
        roic: dict[str, list[tuple[int, float]]] = {}
        for tk in a["tickers"]:
            df_h = (a["hist_batch"] or {}).get(tk)
            if df_h is None or df_h.empty or "ROIC" not in df_h.columns \
                    or "Data" not in df_h.columns:
                continue
            anos = pd.to_datetime(df_h["Data"], errors="coerce").dt.year
            valores = pd.to_numeric(df_h["ROIC"], errors="coerce")
            roic[tk] = [(int(y), float(v)) for y, v in zip(anos, valores)
                        if pd.notna(y) and pd.notna(v)]
        _DECISAO["hist_batch"] = a["hist_batch"]
        res["_oos_ctx"] = {
            "tickers_entrada": list(a["tickers"]),
            "roic": roic,
            "aporte": float(a["aporte"]),
            "ano_inicio": int(a["ano_inicio"]),
            "taxa_selic_aa": float(a["taxa_selic_aa"]),
            "selic_macro": {int(k): float(v) for k, v in (a["selic_macro"] or {}).items()},
            "cap": float(a["cap"]), "gamma": float(a["gamma"]), "soft": float(a["soft"]),
            "janela_val_anos": int(a["janela_val_anos"]),
            "walk_forward": bool(a["walk_forward"]),
        }
        return res

    _embrulho.__wrapped_oos__ = original
    view._processar_segmento = _embrulho


def _rodar_perfil(nome: str, valores: dict, timeout: int = 1800):
    from streamlit.testing.v1 import AppTest

    from core.b3_portfolio_presets import identificar_perfil

    _DECISAO.clear()
    app = AppTest.from_string(_SCRIPT_B3)
    for chave, valor in valores.items():
        app.session_state[chave] = valor
    app.run(timeout=timeout)
    lidos = {k: app.session_state[k] for k in valores}
    perfil = identificar_perfil(lidos)
    if perfil != nome:
        raise SystemExit(f"perfil {nome!r} nao foi aplicado (a tela leu {perfil!r})")
    app.button(key="pb3_rodar").click().run(timeout=timeout)
    if app.exception:
        raise SystemExit(f"aba da B3 lancou excecao em {nome}: {app.exception[0].value}")
    try:
        resultados = list(app.session_state["pb3_resultados"] or [])
        precos = app.session_state["pb3_precos_all"]
    except (KeyError, AttributeError) as exc:
        raise SystemExit(f"aba da B3 nao concluiu em {nome}: nada gravado") from exc

    def _ss(chave, padrao):
        try:
            return app.session_state[chave]
        except KeyError:
            return padrao

    janela_label = _ss("pb3_janela_val", "~24 meses")
    if "Walk-forward" in str(janela_label):
        raise SystemExit("medição PIT não implementa a validação walk-forward")
    criterio = str(_ss("pb3_criterio_aprov2", "Econômico (Brasil)"))
    params = {
        "criterio_modo": "economico" if criterio.startswith("Econômico") else criterio,
        "thr_selic": float(_ss("pb3_thr_selic_hist", 0.0)),
        "thr_ew": float(_ss("pb3_thr_ew_oos24", 0.0)),
        "usar_ew": _ss("pb3_ew_floor_mode2", "") == "Exigir margem mínima",
        "max_anos_lid": int(_ss("pb3_max_anos", 5)),
        "exigir_resiliencia": bool(_ss("pb3_resiliencia", False)),
        "thr_roic_spread": float(_ss("pb3_roic_spread", 0.0)) / 100.0,
        "exigir_vantagem_selecao": bool(_ss("pb3_exigir_vantagem_sel", False)),
        "teto_setor": float(_ss("pb3_teto_setor", 100)) / 100.0,
        "teto_ciclico": float(_ss("pb3_teto_ciclico", 100)) / 100.0,
        "janela_val_anos": _JANELA_ANOS[str(janela_label)],
        "piso_qualidade": bool(_ss("pb3_piso_qualidade", True)),
    }
    classificacao = _ss("pb3_classificacao_hist", None)
    if classificacao is None or not _DECISAO.get("hist_batch"):
        raise SystemExit(f"aba da B3 nao expôs o insumo da guarda PIT em {nome}")
    decisao = {
        "hist_batch": _DECISAO["hist_batch"],
        "classificacao": classificacao,
        "anos_hist": dict(_ss("pb3_anos_hist_rec", {}) or {}),
    }
    return resultados, precos, params, decisao


def _aceita_da_safra(safra: int):
    """Regra de vintage do motor na decisão de abril/``safra``.

    Ponto único: o retrato do piso e da guarda (`_portoes_da_safra`) e as
    carteiras fundamentalistas (`scripts/medir_estrategias_fundamentalistas_b3.py`)
    recortam o histórico com a mesma regra.
    """
    import pandas as pd

    import views.empresas_b3 as emp
    from core.b3_vigencia import REBAL_MONTH

    decisao_em = pd.Timestamp(int(safra), int(REBAL_MONTH), 1)

    def aceita(recorte):
        return emp._classificar_disponibilidade_pit(recorte, decisao_em)[1]

    return aceita


def _portoes_da_safra(view, decisao: dict, universo: list[str], safra: int,
                      series_pl: dict):
    """O retrato e a guarda de entrada que a decisão da safra teria lido.

    Mesma função da tela (`_build_entry_guard`), agrupada pelo segmento real,
    sobre o universo elegível da safra -- mas com os múltiplos cortados em
    N-1 pela regra de vintage do motor de score e a contagem de exercícios
    sem os posteriores. Devolve (retrato enriquecido, guarda).
    """
    from core.b3_retrato_pit import anos_hist_ate, historico_ate, quadro_decisao_pit
    from core.b3_vigencia import ano_base_do_score

    ano_max = ano_base_do_score(safra)
    aceita = _aceita_da_safra(safra)
    alvos = set(universo)
    hist = {tk: df for tk, df in (decisao["hist_batch"] or {}).items() if tk in alvos}
    df_pit = quadro_decisao_pit(hist, series_pl, ano_max, aceita)
    cls = decisao["classificacao"]
    cls = cls[cls["ticker"].astype(str).isin(alvos)]
    guarda, _ = view._build_entry_guard(
        df_pit, cls, historico_ate(hist, ano_max, aceita),
        anos_hist_ate(decisao["anos_hist"], hist, ano_max) or None)
    return df_pit, guarda


def _segmentos_por_safra(resultados, precos, params, decisao, cost_cfg, hoje, *,
                         primeira: int | None = None):
    """Aprovação PIT e seleção de cada segmento, safra a safra.

    Devolve ``(contexto, safras)``: o contexto da rodada (cap e Selic que a tela
    usou) e, por safra, os segmentos aprovados no formato de
    ``core.b3_oos_carteira.Segmento``, o universo e as saídas. O portão de
    LLM medido (`core.b3_portao_pit`) lê o mesmo: os nomes que a carteira
    mediria são os que o LLM avalia. Cada safra leva também a guarda de
    entrada da época (``exclui``) e o que o piso fez (2.32.0).

    ``primeira``: a primeira safra, no lugar de ``ano_inicio`` + a janela de
    validação. Só a medição do dividendo em outra janela (§24 do guia) a
    antecipa; o score de cada safra continua o da rodada.
    """
    import pandas as pd

    import core.b3_oos_carteira as oos
    import views.portfolio_b3 as view
    from core.b3_vigencia import safra_completa

    resultados = [r for r in resultados if r.get("_oos_ctx")]
    if not resultados:
        raise SystemExit("nenhum resultado instrumentado: o embrulho nao pegou")
    ctx0 = resultados[0]["_oos_ctx"]
    contexto = {
        "cap": float(ctx0["cap"]),
        "selic_macro": ctx0["selic_macro"],
        "taxa_selic_aa": float(ctx0["taxa_selic_aa"]),
        "n_resultados": len(resultados),
    }
    if primeira is None:
        primeira = int(ctx0["ano_inicio"]) + int(params["janela_val_anos"])
    anos = sorted({int(a) for r in resultados for a in (r.get("lids_por_ano") or {})})
    safras = [s for s in anos if s >= primeira and safra_completa(s, hoje=hoje)]

    from core.b3_retrato_pit import MAX_ANOS_PL
    from core.dossie_b3 import load_pl_lucro_anual_batch

    # Série inteira de PL e lucro, uma leitura por perfil; cada safra corta a
    # sua em N-1 e só então aplica o teto de anos do loader.
    series_pl = load_pl_lucro_anual_batch(
        tuple(sorted(decisao["hist_batch"])), max_anos=10 * MAX_ANOS_PL)
    # Exposta para quem mede outra regra sobre a mesma rodada (não vai ao JSON).
    contexto["series_pl"] = series_pl

    saida = []
    for safra in safras:
        aprovados = []
        motivos: dict[str, int] = {}
        for res in resultados:
            m = oos.metricas_pit(res, safra, precos,
                                 simular=view._simular_seg_backtest, cost_cfg=cost_cfg)
            ok, motivo = oos.aprova_economico(m, params, safra)
            if ok:
                aprovados.append((res, m))
            else:
                motivos[motivo] = motivos.get(motivo, 0) + 1

        universo: list[str] = []
        saidas: dict = {}
        for res in resultados:
            universo.extend(str(r["ticker"]) for r in (res.get("score_rows") or [])
                            if int(r["Ano"]) == safra)
            universo.extend((res.get("tickers_saidos_por_ano") or {}).get(safra) or [])
            for tk, d in (res.get("saidas") or {}).items():
                if d is not None:
                    saidas[str(tk)] = pd.Timestamp(d)
        universo = list(dict.fromkeys(universo))

        # Piso de qualidade e Score de Entrada com o retrato da SAFRA (2.32.0):
        # antes ficavam fora da medição, e a evidência cobria uma regra que a
        # tela não entrega.
        df_pit, guarda = _portoes_da_safra(view, decisao, universo, safra, series_pl)

        def exclui(tk, _g=guarda):
            return view._entry_guard_exclui(_g, tk)

        selic_n = float(contexto["selic_macro"].get(safra - 1, contexto["taxa_selic_aa"]))
        piso_log: dict = {}
        vagas_piso = 0
        segmentos: list = []
        for res, m in aprovados:
            sel, pesos, ranking = oos.selecao_do_segmento(
                res, m, safra, max_anos_lid=params["max_anos_lid"],
                pode_incluir_maior=view._pode_incluir_maior_participacao)
            antes = len(sel)
            sel = oos.aplicar_piso(
                sel, ranking, pesos, df_decisao=df_pit,
                piso_ativo=params["piso_qualidade"],
                seg_label=f"{res.get('setor')} > {res.get('segmento')}",
                selic=selic_n, log=piso_log)
            vagas_piso += max(0, antes - len(sel))
            if sel:
                segmentos.append((str(res.get("setor") or ""), sel, pesos, ranking))
        # Quem a guarda tira no laço final da carteira sem portão.
        excluidos = sorted({str(tk) for _st, sel, _p, _rk in segmentos for tk in sel
                            if exclui(str(tk))})
        saida.append({"safra": safra, "segmentos": segmentos, "universo": universo,
                      "saidas": saidas, "n_aprovados": len(aprovados),
                      "motivos": motivos, "exclui": exclui,
                      # O retrato PIT da safra: os sinais de balanço dos piores
                      # nomes (core.b3_sinais_piores) leem o mesmo do piso.
                      "df_pit": df_pit,
                      "piso_reprovados": len(piso_log.get("reprovados", [])),
                      "piso_substituicoes": len(piso_log.get("substituicoes", [])),
                      "vagas_perdidas_piso": vagas_piso,
                      "excluidos_guarda": excluidos})
    return contexto, saida


def _selic_mensal() -> dict:
    """Selic realizada mês a mês (achado D13): a mesma série que a tela usa.

    Vazia derruba a medição. Cair em silêncio na meta do fim do ano gravaria
    no JSON um "vs Selic" e um caixa (D1) medidos com outra régua, que em ano
    de ciclo erra por pontos percentuais.
    """
    from core.b3_data import load_selic_mensal

    serie = load_selic_mensal()
    if not serie:
        raise SystemExit("Selic mensal (public.info_economica_mensal) vazia: "
                         "a medição não cai na meta anual em silêncio")
    return serie


def _medir_perfil(resultados, precos, params, decisao, ibov, cost_cfg, hoje, portao=None,
                  sinais_piores=False, comeca_em=None):
    """Mede as variantes de `oos.VARIANTES` e, com ``portao``, a do portão real.

    ``portao(segmentos, safra, exclui)`` devolve ``(itens, log)`` no formato de
    ``oos.aplicar_portao_medido``: os vereditos do LLM sobre o dossiê da
    época. Sem ele, só a banda (o comportamento até a 2.1.0).

    ``sinais_piores``: mede também, sobre a carteira sem portão, se algum
    sinal da data da decisão apontava o pior nome (`core.b3_sinais_piores`);
    sai em ``"sinais_dos_piores"``.

    ``comeca_em``: fixa por fora o fim do aquecimento (a safra devolvida em
    ``"comeca_em"`` por outra medição). Serve para comparar duas versões da
    estratégia na mesma janela: um filtro que esvazia a primeira safra do
    controle a converte em caixa (D1) em vez de adiar o começo e tirar da
    conta justamente os anos que ele piorou. Sem ele, o começo é a primeira
    resposta da carteira sem portão.
    """
    import numpy as np

    import core.b3_oos_carteira as oos
    from core.b3_safras import SafraCarteira, retorno_da_safra
    from core.b3_vigencia import ano_base_do_score, janela_de_vigencia

    contexto, por_safra = _segmentos_por_safra(resultados, precos, params, decisao,
                                               cost_cfg, hoje)
    if portao is not None and hasattr(portao, "preparar"):
        # Busca na rede, em paralelo, todos os pareceres que o portão vai
        # pedir; o laço abaixo só lê o cache.
        portao.preparar(por_safra)
    cap = contexto["cap"]
    selic_macro = contexto["selic_macro"]
    taxa_selic_aa = contexto["taxa_selic_aa"]
    selic_mensal = _selic_mensal()
    safras = [p["safra"] for p in por_safra]
    variantes = oos.VARIANTES + ((oos.PORTAO_LLM_MEDIDO,) if portao else ())

    linhas_por_variante = {v: [] for v in variantes}
    linhas_sinais: list = []
    for p in por_safra:
        safra, segmentos = p["safra"], p["segmentos"]
        universo, saidas, motivos = p["universo"], p["saidas"], p["motivos"]
        exclui = p["exclui"]
        rets = oos.retornos_por_ticker(oos.tickers_da_banda(segmentos, exclui), universo,
                                       precos, safra, saidas)
        tetos = {"cap": cap, "teto_setor": params["teto_setor"],
                 "teto_ciclico": params["teto_ciclico"]}

        inicio, fim = janela_de_vigencia(safra)
        # A Selic da vigência não depende dos pesos: é o caixa da safra que
        # não monta (D1), e a banda escolhe o veto já com essa conversão.
        medida_caixa = retorno_da_safra(
            SafraCarteira(safra=safra, ano_base=ano_base_do_score(safra),
                          inicio=inicio, fim=fim, completa=True, pesos={},
                          universo=tuple(universo), segmentos=0, saidas=saidas),
            precos, selic_por_ano=selic_macro, taxa_selic_aa=taxa_selic_aa,
            selic_mensal=selic_mensal)
        caixa = medida_caixa["retorno_selic"]
        # Safra sem preço nenhum no universo não é mensurável: as variantes a
        # deixam fora em `itens_da_cadeia`, e os sinais também (senão o
        # retorno ausente viraria zero inventado). A mensurabilidade só
        # depende do universo, então a medida do caixa já a responde.
        if sinais_piores and medida_caixa["mensuravel"]:
            import core.b3_sinais_piores as sp
            # Mesmos retornos, segmentos, guarda e caixa da banda: o veto pelo
            # sinal é mais uma opção dentro dela. Fica fora a safra que só
            # existe depois do aquecimento (sem segmento, nada a vetar).
            banda = oos.tickers_da_banda(segmentos, exclui)
            sinais = sp.sinais_da_carteira(banda, segmentos, precos, p["df_pit"],
                                           safra, exclui)
            linhas_sinais.append(sp.medir_safra(safra, segmentos, rets, sinais, **tetos,
                                                exclui=exclui, caixa=caixa))
        contados: dict[str, float] = {}
        portao_log = None
        for variante in variantes:
            veto = None
            if variante == oos.SEM_PORTAO:
                itens, _ = oos.vetar_na_carteira(segmentos, None, exclui)
                cart = oos.montar_carteira(itens, **tetos, exclui=exclui)
            elif variante == oos.PORTAO_LLM_MEDIDO:
                # O portão de verdade: o parecer do LLM sobre o dossiê da
                # época decide quem sai e quem entra, como na tela.
                itens, portao_log = portao(segmentos, safra, exclui)
                cart = oos.montar_carteira(itens, **tetos, exclui=exclui)
                trocas = [f"{t['sai']} → {t['entra'] or 'ninguém'}"
                          for t in portao_log["trocas"]]
                veto = "; ".join(trocas) or None
            else:
                # Banda: o veto ÚNICO da safra que mais derruba (adversário)
                # ou mais sobe (favorável) a carteira -- ver PORTAO_LLM.
                esc = oos.escolher_veto(
                    segmentos, rets, **tetos, exclui=exclui, caixa=caixa,
                    veta="melhor" if variante == oos.PORTAO_VETA_O_MELHOR else "pior")
                itens, cart = esc["itens"], esc["carteira"]
                if esc["vetado"] is not None:
                    entra = sorted({str(t["entra"]) for t in esc["trocas"] if t["entra"]})
                    veto = f"{esc['vetado']} → {', '.join(entra) or 'ninguém'}"
            pesos_fin = cart["pesos"]
            base = retorno_da_safra(
                SafraCarteira(safra=safra, ano_base=ano_base_do_score(safra),
                              inicio=inicio, fim=fim, completa=True,
                              pesos=pesos_fin, universo=tuple(universo),
                              segmentos=len(itens), saidas=saidas),
                precos, selic_por_ano=selic_macro, taxa_selic_aa=taxa_selic_aa,
                selic_mensal=selic_mensal)
            rets_cart = oos.retornos_por_ticker(list(pesos_fin), universo, precos,
                                                safra, saidas)
            bruto = sum(w * float(rets_cart[tk] or 0.0) for tk, w in pesos_fin.items())
            if pesos_fin and base["retorno_estrategia"] is not None:
                # Mesma conta por dois caminhos: se divergirem, a carteira
                # medida não é a que `core.b3_safras` mediria.
                assert abs(bruto - base["retorno_estrategia"]) < 1e-9, (safra, variante)
            if variante in (oos.PORTAO_VETA_O_MELHOR, oos.PORTAO_VETA_O_PIOR):
                # O veto foi escolhido com os mesmos retornos que a carteira mede.
                assert abs(bruto - esc["bruto"]) < 1e-9, (safra, variante)
            contados[variante] = oos.rendimento_contado(cart, bruto, caixa)
            if variante in (oos.PORTAO_VETA_O_MELHOR, oos.PORTAO_VETA_O_PIOR):
                assert abs(contados[variante] - esc["efetivo"]) < 1e-9, (safra, variante)
            linhas_por_variante[variante].append({
                "safra": safra,
                "pesos": pesos_fin,
                # O setor que cada nome levou aos tetos: a comparação com
                # pesos iguais nos mesmos nomes refaz a mesma projeção.
                "setor_de": cart.get("setor_de", {}),
                "retornos": rets_cart,
                "segmentos_avaliados": contexto["n_resultados"],
                "segmentos_aprovados": p["n_aprovados"],
                "reprovacoes": motivos,
                "piso_reprovados": p["piso_reprovados"],
                "piso_substituicoes": p["piso_substituicoes"],
                "vagas_perdidas_piso": p["vagas_perdidas_piso"],
                "excluidos_guarda": p["excluidos_guarda"],
                "n_ativos": len(pesos_fin),
                "inviavel_no_cap": bool(cart["inviavel"]),
                "exige_revisao": bool(cart["exige_revisao"]),
                "ew": base["retorno_equal_weight"],
                "selic": base["retorno_selic"],
                # D13: mês sem Selic realizada caiu na meta -- nomeado no JSON.
                "selic_meses_pela_meta": list(base.get("selic_meses_pela_meta") or []),
                "ibov": oos.retorno_benchmark(ibov, precos, safra),
                "mensuravel": bool(base["mensuravel"]),
                "veto": veto,
            })
        # "Não vetar" é opção das duas pontas: no rendimento contado -- depois
        # da conversão em caixa (D1) -- a banda contém o sem-portão.
        assert (contados[oos.PORTAO_VETA_O_MELHOR] - 1e-9 <= contados[oos.SEM_PORTAO]
                <= contados[oos.PORTAO_VETA_O_PIOR] + 1e-9), (safra, contados)

    perfis_var = {}
    # O aquecimento é da estratégia, não do veto: todas as variantes começam
    # onde o sem-portão começa.
    if comeca_em is None:
        comeca_em = oos.primeira_resposta(linhas_por_variante[oos.SEM_PORTAO])
    for variante, linhas in linhas_por_variante.items():
        # Achado D1 (2.4.0, tetos desde a 2.6.0): depois do aquecimento, safra
        # sem carteira salvável -- inviável no cap, tetos que não fecham ou sem
        # segmento -- vira caixa a Selic e conta na média; a não mensurável e
        # as de aquecimento ficam de fora.
        cadeia = oos.simular_custos(oos.itens_da_cadeia(linhas, comeca_em=comeca_em),
                                    cost_cfg)
        # Sensibilidade: os pesos relaxados que a tela mostra com o salvar
        # desligado, medidos como se fossem a estratégia. Nunca a manchete.
        cadeia_tela = oos.simular_custos(
            oos.itens_da_cadeia(linhas, comeca_em=comeca_em, pesos_da_tela=True),
            cost_cfg)
        sens_tabela = [
            {"safra": r["safra"],
             "excesso_ew": (c["liquido"] - r["ew"]
                            if c.get("medida") and r["ew"] is not None else None)}
            for r, c in zip(linhas, cadeia_tela)]
        sensibilidade = {
            "vs_equal_weight": oos.resumir(sens_tabela, "excesso_ew"),
            "safras_com_pesos_relaxados": [
                r["safra"] for r, c, ct in zip(linhas, cadeia, cadeia_tela)
                if c.get("caixa") and not ct.get("caixa") and ct.get("medida")],
        }
        tabela = []
        for r, c in zip(linhas, cadeia):
            linha = {k: r[k] for k in ("safra", "n_ativos", "segmentos_avaliados",
                                       "segmentos_aprovados", "reprovacoes",
                                       "piso_reprovados", "piso_substituicoes",
                                       "vagas_perdidas_piso", "excluidos_guarda",
                                       "inviavel_no_cap", "exige_revisao", "veto",
                                       "selic_meses_pela_meta")}
            linha["maiores"] = ", ".join(
                f"{tk} {w:.0%}" for tk, w in sorted(r["pesos"].items(),
                                                    key=lambda kv: (-kv[1], kv[0]))[:5])
            if c.get("caixa"):
                linha.update({"caixa": True, "n_ativos": 0,
                              "maiores": "caixa a Selic (sem carteira-modelo salvável)"})
            if c.get("medida"):
                liq = c["liquido"]
                linha.update({
                    "bruto": c["bruto"], "liquido": liq,
                    "liquido_com_ir": c["liquido_com_ir"],
                    "custo": c["custo_pct"], "giro": c["giro"],
                    "ew": r["ew"], "selic": r["selic"], "ibov": r["ibov"],
                    "excesso_ew": liq - r["ew"] if r["ew"] is not None else None,
                    "excesso_ew_bruto": c["bruto"] - r["ew"] if r["ew"] is not None else None,
                    "excesso_ew_com_ir": (c["liquido_com_ir"] - r["ew"]
                                          if r["ew"] is not None else None),
                    "excesso_selic": liq - r["selic"] if r["selic"] is not None else None,
                    "excesso_ibov": liq - r["ibov"] if r["ibov"] is not None else None,
                })
            else:
                linha["sem_carteira"] = True
            tabela.append(linha)
        giros = [t["giro"] for t in tabela if t.get("giro") is not None]
        custos = [t["custo"] for t in tabela if t.get("custo") is not None]
        perfis_var[variante] = {
            "vs_equal_weight": oos.resumir(tabela, "excesso_ew"),
            "vs_equal_weight_bruto": oos.resumir(tabela, "excesso_ew_bruto"),
            "vs_equal_weight_com_ir": oos.resumir(tabela, "excesso_ew_com_ir"),
            "vs_selic": oos.resumir(tabela, "excesso_selic"),
            "vs_ibovespa": oos.resumir(tabela, "excesso_ibov"),
            "giro_medio": float(np.mean(giros)) if giros else None,
            "custo_medio": float(np.mean(custos)) if custos else None,
            "safras_inviaveis_no_cap": [t["safra"] for t in tabela if t["inviavel_no_cap"]],
            "safras_com_revisao": [t["safra"] for t in tabela if t["exige_revisao"]],
            "safras_sem_carteira": [t["safra"] for t in tabela if t.get("sem_carteira")],
            "safras_em_caixa": [t["safra"] for t in tabela if t.get("caixa")],
            "sensibilidade_pesos_da_tela": sensibilidade,
            "safras": tabela,
        }
    principal = perfis_var[oos.SEM_PORTAO]["vs_equal_weight"]
    # Mesmos nomes da carteira sem portão, só o peso muda: separa a regra de
    # peso (orçamento por segmento + score + tetos) da escolha dos nomes.
    linhas_sem = linhas_por_variante[oos.SEM_PORTAO]
    mesmos_nomes = {
        oos.MESMOS_NOMES_IGUAIS: oos.comparar_mesmos_nomes(
            linhas_sem, cost_cfg,
            lambda r: oos.pesos_iguais_mesmos_nomes(r["pesos"])),
        oos.MESMOS_NOMES_IGUAIS_TETOS: oos.comparar_mesmos_nomes(
            linhas_sem, cost_cfg,
            lambda r: oos.carteira_iguais_mesmos_nomes(
                r["pesos"], setor_de=r["setor_de"], cap=cap,
                teto_setor=float(params["teto_setor"]),
                teto_ciclico=float(params["teto_ciclico"]))),
    }
    medido = {
        "parametros": params,
        "leitura": oos.leitura_honesta(principal),
        "variantes": perfis_var,
        "pesos_do_motor_vs_iguais_mesmos_nomes": mesmos_nomes,
        "comeca_em": comeca_em,
    }
    if sinais_piores:
        import core.b3_sinais_piores as sp
        # O aquecimento é o do sem-portão, como nas variantes.
        medido["sinais_dos_piores"] = sp.resumir_sinais(
            [r for r in linhas_sinais if r and (comeca_em is None or r["safra"] >= comeca_em)])
    return medido, safras


def _pp(x) -> str:
    return "  n/d " if x is None else f"{x * 100:+5.1f}"


def _ic(r: dict) -> str:
    lo, hi = r.get("ic95") or [None, None]
    return "[  n/d ]" if lo is None else f"[{lo * 100:+.1f}; {hi * 100:+.1f}]"


def _imprimir_sinais(res: dict) -> None:
    """O placar dos sinais no console: uma linha por sinal."""
    print(f"\n  -- sinais dos piores nomes ({res['n_safras']} safras) --", flush=True)
    print(f"  oraculo (veta o pior, sabendo o futuro): {_pp(res['oraculo_pior']['media'])} pp "
          f"{_ic(res['oraculo_pior'])}", flush=True)
    print(f"  veto ao acaso (um nome sorteado):        {_pp(res['veto_ao_acaso']['media'])} pp "
          f"{_ic(res['veto_ao_acaso'])}", flush=True)
    print(f"  {'sinal':<18} {'veto pp':>8} {'sobre acaso pp':>15} {'IC95 sobre acaso':>18} "
          f"{'IC posto':>9} {'acertos':>9}", flush=True)
    for nome, s in res["sinais"].items():
        print(f"  {nome:<18} {_pp(s['veto']['media']):>8} {_pp(s['sobre_acaso']['media']):>15} "
              f"{_ic(s['sobre_acaso']):>18} "
              f"{'n/d' if s['ic']['media'] is None else format(s['ic']['media'], '+.2f'):>9} "
              f"{s['acertos']:>3}/{s['acertos_ao_acaso']:.1f}", flush=True)
    print(f"  IC posto < 0 = o sinal aponta quem rendeu menos. acertos = vezes que "
          f"apontou o pior / esperado ao acaso.\n  {res['aviso']}", flush=True)


def main() -> int:
    # Console do Windows (cp1252) não escreve "→": o --dry-run quebrava no
    # print do JSON depois de medir tudo. Troca o caractere por "?" e segue.
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="mede e imprime sem gravar")
    ap.add_argument("--perfil", action="append",
                    help="mede só este perfil (nome exato; repetível)")
    ap.add_argument("--cache-dir", type=Path, default=None,
                    help="guarda/reaproveita a rodada da aba por perfil (pickle), "
                         "para refazer só a parte PIT sem reler o banco")
    ap.add_argument("--portao-llm", action="store_true",
                    help="mede também o portão de LLM de verdade (parecer sobre o "
                         "dossiê da época, core.b3_portao_pit); chama o LLM")
    ap.add_argument("--portao-cache", type=Path,
                    default=ROOT / "data" / "portao_llm_b3_pareceres.json",
                    help="cache dos pareceres da época (reaproveitado entre rodadas)")
    ap.add_argument("--portao-workers", type=int, default=6)
    ap.add_argument("--sinais-piores", action="store_true",
                    help="mede se algum sinal da data da decisão apontava o pior nome "
                         "de cada safra (core.b3_sinais_piores); grava só "
                         "data/oos_sinais_piores_b3.json, não a medição principal")
    args = ap.parse_args()
    # A lacuna de dado de uma rodada de medição não é lacuna do app.
    os.environ["LACUNAS_DESTINO"] = "desligado"

    url = _apontar_para_armazem_local()
    print(f"armazem local: {url.split('@')[-1]}", flush=True)

    import pandas as pd

    from core.database import get_engine
    host = get_engine().url.host
    if host not in ("localhost", "127.0.0.1"):
        raise SystemExit(f"get_engine() aponta para {host}, não para o armazém local")

    # A aba grava a rodada de validação em `get_engine()` a cada execução;
    # numa medição isso seria escrita colateral. Desligado aqui.
    import core.b3_validation as _val
    _val.persist_validation_run = lambda *a, **k: None
    import core.llm_b3 as _llm
    cadeia_original = _llm._provider_chain
    _desligar_llm()
    if _llm._provider_chain():
        raise SystemExit("LLM continua ligado: a medição travaria na rede")

    import core.b3_geracao_runner as _executor
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import AMPLO, CONSERVADOR, PRESETS, RECOMENDADO
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    from core.market_read import load_precos_mensais
    from core.transaction_costs import CostConfig

    _instrumentar_view(_executor)
    cost_cfg = CostConfig.brasil_pf_default()
    hoje = pd.Timestamp.now().normalize()
    ibov_df = load_precos_mensais(("BOVA11",))
    ibov = ibov_df["BOVA11"].dropna() if "BOVA11" in ibov_df.columns else None

    nomes = args.perfil or [RECOMENDADO, CONSERVADOR, AMPLO]
    selo = selo_da_rodada(get_engine())
    # Fase 1, LLM desligado: a aba roda sem cabeça por perfil (a tese
    # narrativa dela travaria na rede). Fase 2: com o portão medido, a
    # cadeia volta só para os pareceres da época.
    rodadas: dict = {}
    for nome in nomes:
        print(f"\n== perfil {nome}: aba ==", flush=True)
        # hash() de str muda a cada processo; md5 do nome é estável.
        cache = (args.cache_dir / f"oos_{hashlib.md5(nome.encode()).hexdigest()[:10]}.pkl"
                 if args.cache_dir else None)
        rodada = ler_rodada_em_cache(cache, selo)
        if rodada is not None and len(rodada) != 4:
            # Cache de antes da 2.32.0: sem o insumo da guarda PIT.
            print("  cache sem o insumo da guarda PIT: refazendo", flush=True)
            rodada = None
        if rodada is None:
            rodada = _rodar_perfil(nome, dict(PRESETS[nome].valores))
            gravar_rodada_em_cache(cache, rodada, selo)
        rodadas[nome] = rodada

    avaliador = None
    if args.portao_llm:
        import core.b3_portao_pit as pit
        _llm._provider_chain = cadeia_original
        if not _llm._provider_chain():
            raise SystemExit("--portao-llm sem provedor de LLM configurado")
        macro = pit.carregar_macro_por_ano()
        avaliador = pit.AvaliadorPortaoPIT(
            args.portao_cache,
            lambda tk, safra: pit.montar_entrada_pit(tk, safra, macro),
            pit.parecer_pit, pit.sonda_pit, workers=args.portao_workers, tentativas=3)

    perfis: dict = {}
    todas_safras: set[int] = set()
    avaliadas: set[int] = set()
    for nome in nomes:
        print(f"\n== perfil {nome}: medição ==", flush=True)
        resultados, precos, params, decisao = rodadas[nome]
        medido, safras = _medir_perfil(resultados, precos, params, decisao,
                                       ibov, cost_cfg, hoje,
                                       portao=avaliador,
                                       sinais_piores=args.sinais_piores)
        if avaliador is not None:
            medido["portao_llm_medido"] = avaliador.resumo(pares=avaliador.consultados)
        avaliadas.update(safras)
        # A janela declarada é a das safras que tiveram carteira: as primeiras
        # não têm líder anterior a elas (sem backtest, sem aprovação).
        todas_safras.update(t["safra"] for t in medido["variantes"][oos.SEM_PORTAO]["safras"]
                            if not t.get("sem_carteira"))
        perfis[nome] = medido
        print(medido["leitura"], flush=True)
        for v in medido["variantes"]:
            r = medido["variantes"][v]["vs_equal_weight"]
            print(f"  {v}: media={r['media']} ic95={r['ic95']} n={r['n_safras']} "
                  f"neg={r['safras_negativas']}", flush=True)
        for regra, comp in medido["pesos_do_motor_vs_iguais_mesmos_nomes"].items():
            print(f"  motor vs {regra} (mesmos nomes): {comp['leitura']}", flush=True)
            for linha in comp["safras"]:
                if linha.get("motor_em_caixa"):
                    print(f"    {linha['safra']}: motor em caixa a Selic (D1), "
                          f"fora do resumo", flush=True)
                if linha.get("sem_carteira"):
                    continue
                print(f"    {linha['safra']}: n={linha['n_ativos']:>2} "
                      f"motor={linha['motor_liquido']:+.1%} "
                      f"{regra}={linha['alternativa_liquido']:+.1%} "
                      f"excesso={linha['excesso']:+.1%} "
                      f"pesos diferentes={linha['distancia_pesos']:.0%}"
                      f"{' [alternativa fora dos limites]' if linha['alternativa_fora_dos_limites'] else ''}",
                      flush=True)
            dentro = comp["resumo_dentro_dos_limites"]
            if comp["safras_alternativa_fora_dos_limites"] or comp["safras_motor_fora_dos_limites"]:
                print(f"    so safras dentro dos limites: media={dentro['media']} "
                      f"ic95={dentro['ic95']} n={dentro['n_safras']}", flush=True)
        if "sinais_dos_piores" in medido:
            _imprimir_sinais(medido["sinais_dos_piores"])

    if args.sinais_piores:
        import core.b3_sinais_piores as sp
        saida_sinais = {
            "versao_sinais": sp.VERSAO_SINAIS,
            "versao_medicao": oos.VERSAO_MEDICAO,
            "versao_metodologia": SCORE_VERSION,
            "versao_presets": PRESETS_VERSION,
            "medido_em": datetime.now().isoformat(timespec="seconds"),
            "pergunta": ("algum sinal observável em 31/03 da safra apontava o nome "
                         "que mais ia perder na carteira sem portão?"),
            "aviso": sp.AVISO_COMPARACOES,
            "sinais": [{"nome": s.nome, "direcao": s.direcao, "fonte": s.fonte,
                        "descricao": s.descricao} for s in sp.SINAIS],
            "perfis": {nome: perfis[nome]["sinais_dos_piores"] for nome in nomes},
        }
        destino = ROOT / "data" / "oos_sinais_piores_b3.json"
        if args.dry_run:
            print("\n--dry-run: nada gravado", flush=True)
        else:
            destino.write_text(json.dumps(saida_sinais, indent=2, ensure_ascii=False,
                                          default=str) + "\n", encoding="utf-8")
            print(f"\ngravado em {destino} (medição principal intocada)", flush=True)
        return 0

    saida = {
        "versao_medicao": oos.VERSAO_MEDICAO,
        "versao_metodologia": SCORE_VERSION,
        "versao_presets": PRESETS_VERSION,
        "medido_em": datetime.now().isoformat(timespec="seconds"),
        "safras": sorted(todas_safras),
        "safras_avaliadas": sorted(avaliadas),
        "janela": (f"abril/{min(todas_safras)} a março/{max(todas_safras) + 1}"
                   if todas_safras else None),
        "metrica_principal": (
            "excesso por safra (abril/N a março/N+1) da carteira montada, "
            "LÍQUIDA do giro, sobre o equal-weight do universo elegível da safra"),
        "custos": {
            "modelo": "CostConfig.brasil_pf_default()",
            "spread_bps_large_cap": cost_cfg.spread_bps_large,
            "spread_bps_demais": cost_cfg.spread_bps_small,
            "corretagem_fixa": cost_cfg.corretagem_fixa,
            "cobrado": "meia spread + corretagem na compra E na venda do giro de abril",
            "ir": (f"{cost_cfg.ir_rate:.0%} sobre ganho realizado, isenção de "
                   f"R$ {cost_cfg.isencao_mes:,.0f}/mês, carteira nocional de "
                   f"R$ {oos.CAPITAL_NOCIONAL:,.0f} (sensibilidade, não principal)"),
            "benchmarks": "brutos (EW, Selic e BOVA11 não pagam custo): viés contra a carteira",
        },
        "fonte": {
            "precos": "armazém local, market.historical_prices (mensal ajustado)",
            "fundamentos": f"aba de Criação de Portfólio B3 sobre {_fonte_efetiva_b3()}",
            "ibovespa": "BOVA11 (proxy; ETF com taxa de 0,10% a.a.)",
        },
        "portao_llm": oos.PORTAO_LLM,
        "portao_llm_medido": (
            {**avaliador.resumo(), "versao_dossie": pit.VERSAO_DOSSIE_PIT,
             "cache": str(args.portao_cache.relative_to(ROOT)
                          if args.portao_cache.is_relative_to(ROOT) else args.portao_cache)}
            if avaliador is not None else None),
        "fora_do_pit": list(oos.FORA_DO_PIT),
        "perfis": perfis,
    }
    texto = json.dumps(saida, indent=2, ensure_ascii=False, default=str)
    if args.dry_run:
        print(texto)
    else:
        oos.CAMINHO_MEDICAO.write_text(texto + "\n", encoding="utf-8")
        print(f"gravado em {oos.CAMINHO_MEDICAO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
