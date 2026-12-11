# -*- coding: utf-8 -*-
"""Mede a carteira de safras FII (estrutura B3) no armazém local.

Reconstrói os snapshots PIT só em 31/03 de cada ano, aplica a elegibilidade
integrada estrita da data, e entrega a `core.fii_safras_carteira.medir_safras`:
score de 31/03/N decide a carteira de abril/N a março/N+1, portão Econômico
por tipo, líder + maior participação, orçamento igual por tipo, cap 0,25,
regra D1 (caixa à Selic), custos de giro e IR de 20% sobre ganho.

Não grava nada por padrão. ``--gravar`` escreve
``data/fii_safras_carteira.json``. As opções aceitam listas e o script mede
todas as combinações -- o default de cada uma é a regra da B3:

- ``--portao selic,selic_liquida,ifix``: a referência da margem do portão
  (Selic bruta, Selic líquida de IR, IFIX);
- ``--thr-selic 15,5,0``: margem mínima das duas variantes de Selic;
- ``--thr-ifix 0,2``: margem mínima sobre o IFIX;
- ``--nomes-por-tipo b3,3,5``: ``b3`` é líder + maior participação; um
  número N leva os N primeiros do score de cada tipo aprovado;
- ``--segmento tipo,cadastral``: o grupo da carteira -- o tipo do FII, ou o
  tipo partido pelo segmento do cadastro CVM (logística, lajes, shoppings).
  ``universo`` de cada ano traz quantos elegíveis tinham segmento cadastral;
- ``--decaimento on,off``: o desconto de 7% a.a. por ano consecutivo de
  liderança (teto 30%) da B3 ligado (default) ou desligado. Desligado, o
  líder de score estável nunca sai; a comparação mede se a rotação forçada
  paga o giro e o IR que gera;
- ``--universo estrito,leve``: a elegibilidade integrada estrita (default)
  ou o universo leve da hipótese 2 (`universo_leve`, v1.3.0);
- ``--min-fundos-grupo 0,5``: grupo com menos fundos não concorre;
- ``--primeira-safra 2019``: safras antes dela só servem de histórico.

``--hipotese2`` mede a hipótese 2 como a metodologia a registrou antes de
medir (``docs/metodologia_fii_safras_carteira.md``, "Hipótese 2 com o
universo leve"): a variante principal decide, e a grade pedida nas outras
opções, nos dois universos, sai como informativa.

    python scripts/medir_safras_fii.py
    python scripts/medir_safras_fii.py --thr-selic 15,5,0 --gravar
    python scripts/medir_safras_fii.py --portao selic,selic_liquida,ifix \
        --thr-selic 15,0 --nomes-por-tipo b3,3,5
    python scripts/medir_safras_fii.py --portao ifix --segmento tipo,cadastral
    python scripts/medir_safras_fii.py --decaimento on,off --nomes-por-tipo b3,4
    python scripts/medir_safras_fii.py --hipotese2 --portao selic,ifix \
        --nomes-por-tipo b3,2,4,6 --decaimento on,off
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from core.fii_integrated_model import (  # noqa: E402
    ColunasDeElegibilidadeAusentes,
    IntegratedEligibilityPolicy,
    _number,
    apply_integrated_eligibility,
)
from core.fii_piso_renda import (  # noqa: E402
    PisoPelaSelic,
    descricao_do_piso,
    politica_com_piso,
)
from core.fii_safras_carteira import (  # noqa: E402
    PORTOES,
    SEGMENTACOES,
    VERSAO,
    chave_do_segmento,
    cobertura_do_segmento,
    medir_safras,
)
from core.fii_validation import (  # noqa: E402
    linhas_pit_na_data,
    preparar_snapshots,
    ultimo_snapshot_na_data,
)
from data_pipeline.market.fii_pit import (  # noqa: E402
    _load_dividendos_gravados,
    _load_fita_diaria,
    _load_fita_mensal,
    _load_frames,
    _macro_scenarios,
    _monthly_returns,
    _resumo_escala,
    _vpa_mensal,
    aviso_gravacao_tardia,
    carregar_benchmark_fii,
    reconstruct_snapshots,
)
from scripts.publish_fii_selection_from_local import _warehouse_url  # noqa: E402

CAMINHO = ROOT / "data" / "fii_safras_carteira.json"

#: Universo leve da hipótese 2 (regra registrada em 29/11/2026, antes de medir).
LEVE_LIQUIDEZ_MIN = 300_000.0
LEVE_HISTORICO_MIN = 24

#: Variante principal da hipótese 2, fixada antes de medir.
HIPOTESE2_PRINCIPAL = {"portao": "ifix", "thr_ifix": 0.0, "nomes_por_tipo": 4,
                       "min_fundos_grupo": 5, "primeira_safra_contada": 2019}
HIPOTESE2_ROTULO = "universo=leve|portao=ifix|thr_ifix=0|nomes_por_tipo=4|min_fundos_grupo=5"
UNIVERSOS = ("estrito", "leve")


def universo_leve(linhas) -> list[dict]:
    """Fundos do snapshot de 31/03/N no universo leve da hipótese 2.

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


def _selic_mensal(conn) -> pd.Series:
    """Selic a.a. (fração) por mês, do último mês observável -- DCA do portão."""
    macro = pd.read_sql(text(
        'SELECT data, "Selic_Final" AS selic FROM public.info_economica_mensal ORDER BY data'),
        conn)
    if macro.empty:
        return pd.Series(dtype=float)
    macro["data"] = pd.to_datetime(macro["data"], utc=True).dt.tz_localize(None)
    serie = pd.to_numeric(macro["selic"], errors="coerce") / 100.0
    serie.index = macro["data"] + pd.offsets.MonthEnd(0)
    # o mês M só é conhecido depois de fechar: vale para o retorno de M+1
    return serie.dropna().shift(1, freq="ME")


def coletar(conn, piso_selic=None) -> dict:
    """Coleta as safras de 31/03. ``piso_selic`` liga a opção do piso de renda
    pela Selic (``core.fii_piso_renda``); sem ela, os 8% fixos da casa."""
    prices, dividends, observations, exposures, funds = _load_frames(conn)
    # Provento da epoca sobre preco da epoca: a mesma escala da validacao PIT.
    fita = _load_fita_mensal(conn)
    returns = _monthly_returns(prices, dividends, fita=fita, vpa=_vpa_mensal(observations))
    escala_proventos = _resumo_escala(returns)
    if returns.empty:
        return {"status": "blocked", "blockers": ["retornos mensais ausentes"]}
    returns["date"] = pd.to_datetime(returns["date"]).dt.normalize()
    primeiro = int(returns["date"].min().year) + 1
    ultimo = int(returns["date"].max().year)
    datas = [pd.Timestamp(year=a, month=3, day=31) for a in range(primeiro, ultimo + 1)
             if pd.Timestamp(year=a, month=3, day=31) <= returns["date"].max()]
    gravados = _load_dividendos_gravados(conn)
    snaps = pd.DataFrame(reconstruct_snapshots(
        prices, dividends, observations, exposures, funds, decision_dates=datas,
        fita=fita, fita_diaria=_load_fita_diaria(conn),
        # H6b-2: cada 31/03 só vê o provento gravado até ali, como a validação PIT.
        dividendos_gravados=gravados))
    if snaps.empty:
        return {"status": "blocked", "blockers": ["nenhum snapshot em 31/03"]}
    universo = prices["ticker"].unique()
    aviso = aviso_gravacao_tardia(gravados, max(datas), universo)
    aviso_parcial = aviso_gravacao_tardia(gravados, min(datas), universo)
    if aviso:
        # Vazio por data de carga nao e achado: bloqueia com a causa escrita.
        return {"status": "blocked", "blockers": [aviso]}
    s = preparar_snapshots(snaps)
    # A Selic da data (a mesma do cenário macro da validação PIT) vem ANTES da
    # elegibilidade: o piso de renda pela Selic precisa dela em cada 31/03.
    cen = _macro_scenarios(conn, datas)
    elegiveis: dict[int, list[dict]] = {}
    leve: dict[int, list[dict]] = {}
    falhas: dict[int, str] = {}
    contagem: dict[int, dict] = {}
    for d in datas:
        # snapshots só em 31/03: o de outro ano é de fundo que saiu da bolsa
        linhas = linhas_pit_na_data(ultimo_snapshot_na_data(s, d, idade_max_dias=0))
        leve[d.year] = universo_leve(linhas)
        try:
            eleg, info = apply_integrated_eligibility(linhas, politica_com_piso(
                IntegratedEligibilityPolicy(),
                (cen.get(d.date().isoformat()) or {}).get("selic"), piso_selic))
        except ColunasDeElegibilidadeAusentes as exc:
            falhas[d.year] = str(exc)
            continue
        elegiveis[d.year] = list(eleg)
        contagem[d.year] = {"com_dado": len(linhas), "elegiveis": len(eleg),
                            "candidatos_concessao_ignorados":
                                len(info.get("concession_candidates") or ()),
                            "elegiveis_com_segmento_cadastral":
                                cobertura_do_segmento(eleg)["com_segmento"],
                            "universo_leve": len(leve[d.year]),
                            "universo_leve_por_tipo": _por_tipo(leve[d.year])}
    selic_decisao = {d.year: cen[d.date().isoformat()]["selic"] / 100.0
                     for d in datas if d.date().isoformat() in cen}
    ifix, nome_bench = carregar_benchmark_fii(conn, returns)
    return {"status": "ok", "elegiveis": elegiveis, "leve": leve,
            "returns": returns, "ifix": ifix,
            "benchmark": nome_bench, "selic_decisao": selic_decisao,
            "selic_mensal": _selic_mensal(conn), "falhas": falhas, "contagem": contagem,
            "escala_proventos": escala_proventos,
            "aviso_gravacao": aviso_parcial,
            "piso_renda": descricao_do_piso(piso_selic)}


def _por_tipo(linhas) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in linhas or []:
        chave = chave_do_segmento(row)
        if chave is not None:
            out[chave] = out.get(chave, 0) + 1
    return out


def _renda_enxuta(t: dict | None) -> dict:
    t = t or {}
    out = {k: t.get(k) for k in ("insuficiente", "safras_sem_rendimento",
                                 "capital_final", "renda_total",
                                 "crescimento_renda_aa", "quedas_de_renda",
                                 "safras_em_caixa")}
    out["anos"] = [{k: a.get(k) for k in ("safra", "capital_inicio", "renda",
                                          "renda_caixa", "valorizacao", "fator_custo",
                                          "caixa")}
                   for a in t.get("anos") or []]
    return out


def _enxuto(res: dict) -> dict:
    out = {k: res.get(k) for k in ("versao", "status", "ir_calculado", "ifix_fonte",
                                   "ifix_no_portao", "leitura", "resumo", "decisao",
                                   "fora_do_porte", "blockers")}
    renda = res.get("renda_gasta") or {}
    out["renda_gasta"] = {"estrategia": _renda_enxuta(renda.get("estrategia")),
                          "pesos_iguais": _renda_enxuta(renda.get("pesos_iguais"))}
    out["safras"] = [{
        "safra": r["safra"], "contada": r.get("contada"), "caixa": r.get("caixa"),
        "n_elegiveis": r.get("n_elegiveis"), "n_nomes": len(r.get("pesos") or {}),
        "cobertura_segmento": r.get("cobertura_segmento"),
        "pesos": {k: round(v, 4) for k, v in (r.get("pesos") or {}).items()},
        "aprovados": [g["segmento"] for g in r.get("segmentos", []) if g["aprovado"]],
        "reprovados": {g["segmento"]: g["motivo"] for g in r.get("segmentos", [])
                       if not g["aprovado"]},
        "margens_pct": {g["segmento"]: {k: (None if g.get(f"margem_{k}_pct") is None
                                        else round(float(g[f"margem_{k}_pct"]), 2))
                                    for k in ("selic", "selic_liquida", "ifix")}
                        for g in r.get("segmentos", [])},
        **{k: (None if r.get(k) is None else round(float(r[k]), 4))
           for k in ("bruto", "giro", "custo", "ir", "liquido", "ifix", "ew", "selic",
                     "excesso_liquido_ifix", "excesso_liquido_ew")},
        "motivo_fora": r.get("motivo_fora"),
    } for r in res.get("safras", [])]
    return out


def _lista(texto: str) -> list[str]:
    return [x.strip() for x in str(texto).split(",") if x.strip()]


_DECAIMENTO = {"on": True, "off": False}


def variantes(portoes: str, thr_selic: str, thr_ifix: str,
              nomes_por_tipo: str, segmento: str = "tipo",
              decaimento: str = "on", min_fundos_grupo: str = "0"
              ) -> list[tuple[str, dict]]:
    """(rótulo, params) de cada combinação; o limiar acompanha o portão.

    Com ``segmento`` só ``tipo``, ``decaimento`` só ``on`` e
    ``min_fundos_grupo`` só 0 (os defaults), o rótulo é o da v1.1.0.
    """
    minimos = [int(x) for x in _lista(min_fundos_grupo)]
    nomes = [None if n.lower() == "b3" else int(n) for n in _lista(nomes_por_tipo)]
    decaimentos = [d.lower() for d in _lista(decaimento)]
    for dec in decaimentos:
        if dec not in _DECAIMENTO:
            raise SystemExit(f"--decaimento desconhecido: {dec} (use on, off)")
    segmentos = _lista(segmento)
    for seg in segmentos:
        if seg not in SEGMENTACOES:
            raise SystemExit(f"--segmento desconhecido: {seg} (use {', '.join(SEGMENTACOES)})")
    out: list[tuple[str, dict]] = []
    for portao in _lista(portoes):
        if portao not in PORTOES:
            raise SystemExit(f"--portao desconhecido: {portao} (use {', '.join(PORTOES)})")
        chave = PORTOES[portao][1]
        limiares = [float(x) for x in _lista(thr_ifix if chave == "thr_ifix" else thr_selic)]
        for thr, n, seg, dec, mn in itertools.product(limiares, nomes, segmentos,
                                                      decaimentos, minimos):
            rotulo = (f"portao={portao}|{chave}={thr:g}|nomes_por_tipo="
                      f"{'b3' if n is None else n}")
            params = {"portao": portao, chave: thr, "nomes_por_tipo": n}
            if seg != "tipo":
                rotulo += f"|segmento={seg}"
                params["segmento"] = seg
            if dec != "on":
                rotulo += f"|decaimento={dec}"
                params["decaimento"] = _DECAIMENTO[dec]
            if mn:
                rotulo += f"|min_fundos_grupo={mn}"
                params["min_fundos_grupo"] = mn
            out.append((rotulo, params))
    return out


def plano(args) -> list[tuple[str, str, dict]]:
    """(rótulo, universo, params) de cada medição pedida.

    Sem ``--hipotese2``: a grade das opções em cada universo pedido (o
    rótulo do universo estrito é o da v1.2.0). Com ela: a variante principal
    no universo leve primeiro; depois a grade pedida nos dois universos,
    informativa, todas com o mínimo de 5 fundos por grupo e contando a
    partir de 2019, para a regra estrita ser comparável.
    """
    universos = _lista(args.universo)
    for u in universos:
        if u not in UNIVERSOS:
            raise SystemExit(f"--universo desconhecido: {u} (use {', '.join(UNIVERSOS)})")
    primeira = args.primeira_safra
    minimos = args.min_fundos_grupo
    out: list[tuple[str, str, dict]] = []
    if args.hipotese2:
        universos, primeira, minimos = list(UNIVERSOS), 2019, "5"
        out.append((HIPOTESE2_ROTULO, "leve", dict(HIPOTESE2_PRINCIPAL)))
    grade = variantes(args.portao, args.thr_selic, args.thr_ifix, args.nomes_por_tipo,
                      args.segmento, args.decaimento, minimos)
    for u in universos:
        for rotulo, params in grade:
            rot = rotulo if u == "estrito" and not args.hipotese2 else f"universo={u}|{rotulo}"
            if any(r == rot for r, _, _ in out):
                continue
            if primeira is not None:
                params = {**params, "primeira_safra_contada": int(primeira)}
            out.append((rot, u, params))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--portao", default="selic",
                    help="referência do portão: selic, selic_liquida, ifix (lista)")
    ap.add_argument("--thr-selic", default="15",
                    help="margem mínima sobre a Selic (%%), lista separada por vírgula")
    ap.add_argument("--thr-ifix", default="0",
                    help="margem mínima sobre o IFIX (%%), lista separada por vírgula")
    ap.add_argument("--nomes-por-tipo", default="b3",
                    help="b3 (líder + maior participação) ou N fundos por tipo (lista)")
    ap.add_argument("--segmento", default="tipo",
                    help="grupo da carteira: tipo, cadastral (lista)")
    ap.add_argument("--decaimento", default="on",
                    help="desconto do líder consecutivo: on, off (lista)")
    ap.add_argument("--universo", default="estrito",
                    help="estrito (elegibilidade integrada) ou leve (lista)")
    ap.add_argument("--min-fundos-grupo", default="0",
                    help="grupo com menos fundos não concorre (lista)")
    ap.add_argument("--primeira-safra", type=int, default=None,
                    help="safras antes desta só servem de histórico")
    ap.add_argument("--hipotese2", action="store_true",
                    help="variante principal da hipótese 2 decide; o resto informa")
    ap.add_argument("--piso-selic-margem", type=float, default=None,
                    help="OPÇÃO DESLIGADA: piso de renda = max(4%%, Selic − margem), "
                         "margem em p.p.; sem ela valem os 8%% fixos. Não grava.")
    ap.add_argument("--gravar", action="store_true")
    args = ap.parse_args()
    piso_selic = (None if args.piso_selic_margem is None
                  else PisoPelaSelic(margem=args.piso_selic_margem / 100.0))
    if piso_selic is not None and args.gravar:
        ap.error("--gravar não vale com o piso pela Selic: o arquivo gravado "
                 "é o de produção, que usa os 8% fixos")
    grade = plano(args)
    engine = create_engine(
        _warehouse_url().replace("postgresql://", "postgresql+psycopg2://"))
    try:
        with engine.connect() as conn:
            dados = coletar(conn, piso_selic)
    finally:
        engine.dispose()
    if dados["status"] != "ok":
        print(json.dumps(dados, indent=2, ensure_ascii=False))
        return 1
    saida = {"versao": VERSAO, "benchmark": dados["benchmark"],
             "falhas_de_insumo": dados["falhas"], "universo": dados["contagem"],
             "escala_proventos": dados.get("escala_proventos"),
             "aviso_gravacao": dados.get("aviso_gravacao"),
             "piso_renda": descricao_do_piso(piso_selic),
             "variantes": {}}
    for rotulo, universo, params in grade:
        base = dados["leve"] if universo == "leve" else dados["elegiveis"]
        res = medir_safras(base, dados["returns"], dados["ifix"],
                           selic_decisao=dados["selic_decisao"],
                           selic_mensal=dados["selic_mensal"], params=params,
                           ifix_fonte=dados["benchmark"])
        saida["variantes"][rotulo] = _enxuto(res)
    if args.hipotese2:
        principal = saida["variantes"].get(HIPOTESE2_ROTULO) or {}
        saida["hipotese2"] = {"variante_principal": HIPOTESE2_ROTULO,
                              "decisao": principal.get("decisao"),
                              "o_resto_e_informativo": True}
    texto = json.dumps(saida, indent=2, ensure_ascii=False, default=str)
    print(texto)
    if args.gravar:
        CAMINHO.write_text(texto, encoding="utf-8")
        print("gravado em", CAMINHO)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
