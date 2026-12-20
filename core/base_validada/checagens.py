"""Checagens puras da base dos estudos.

Cada função recebe DataFrames já lidos e devolve um ``Resultado``. Nenhuma
abre conexão: quem lê o banco é ``scripts/validar_base.py``. Assim o CI testa
a lógica com dado sintético e o roteiro local roda a mesma lógica no dado real.

Status possíveis:

* ``passou``       -- dentro da margem de ``limites``.
* ``reprovou``     -- fora da margem. Bloqueia o congelamento da versão.
* ``inconclusivo`` -- dado insuficiente para decidir (ex.: poucos pares).
  Também bloqueia: "não deu para olhar" não é "está certo".
* ``aviso``        -- passou, mas com exclusões que o relatório lista.

``excluidos`` lista (chave, motivo) dos ativos que ficam fora da versão.
``dias`` lista (chave, data, ação, motivo) do que sai dia a dia, sem tirar o
ativo (decisão do Tiago de 19/12/2026 para os saltos):

* ``tirar``  -- o preço daquele dia está errado; a linha sai da versão;
* ``quebra`` -- o nível do preço muda e fica (desdobramento não registrado,
  fator de cotação); nenhum dia está errado, mas o retorno do dia é falso.
  A linha fica e o leitor a marca, para o retorno daquele dia não entrar.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from core.base_validada import limites as L

PASSOU, REPROVOU, INCONCLUSIVO, AVISO = "passou", "reprovou", "inconclusivo", "aviso"
BLOQUEIAM = {REPROVOU, INCONCLUSIVO}


@dataclass
class Resultado:
    nome: str
    status: str
    resumo: str
    detalhes: dict = field(default_factory=dict)
    excluidos: list[tuple[str, str]] = field(default_factory=list)
    dias: list[tuple[str, date, str, str]] = field(default_factory=list)

    @property
    def bloqueia(self) -> bool:
        return self.status in BLOQUEIAM

    def como_dict(self) -> dict:
        return {
            "nome": self.nome, "status": self.status, "resumo": self.resumo,
            "detalhes": _json_seguro(self.detalhes),
            "excluidos": [{"chave": c, "motivo": m} for c, m in self.excluidos],
            "dias": [{"chave": c, "data": str(d)[:10], "acao": a, "motivo": m}
                     for c, d, a, m in self.dias],
        }


def _json_seguro(v):
    if isinstance(v, dict):
        return {str(k): _json_seguro(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_json_seguro(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else round(f, 6)
    if isinstance(v, (pd.Timestamp, date)):
        return str(v)[:10]
    return v


def _pct(x: float) -> str:
    return f"{x * 100:.2f}%".replace(".", ",")


# --- 1. Cruzamento entre fontes ---------------------------------------------

def cruzar_fontes(a: pd.DataFrame, b: pd.DataFrame, *, nome: str,
                  eventos: pd.DataFrame | None = None) -> Resultado:
    """Compara o retorno diário de duas fontes no mesmo ativo e dia.

    ``a`` e ``b``: colunas ``ticker``, ``date``, ``close``. ``eventos``
    (``ticker``, ``date``): dias de desdobramento/grupamento, que saem da conta
    porque uma fonte ajusta e a outra não.

    O retorno é calculado DENTRO de cada fonte, entre pregões consecutivos que
    as duas têm. Assim a brapi retroajustada e o COTAHIST bruto concordam fora
    do dia do evento, e a data "carimbada no dia 1" de uma vela mensal não vira
    um par (só entra o dia que as duas fontes têm).
    """
    m = a.merge(b, on=["ticker", "date"], suffixes=("_a", "_b"))
    m = m[(m["close_a"] > 0) & (m["close_b"] > 0)].sort_values(["ticker", "date"]).copy()
    if m.empty:
        return Resultado(nome, INCONCLUSIVO, "nenhum par ativo-dia em comum")
    g = m.groupby("ticker", sort=False)
    m["ra"] = g["close_a"].pct_change(fill_method=None)
    m["rb"] = g["close_b"].pct_change(fill_method=None)
    # retorno DIÁRIO: só par cuja data anterior em comum está a até
    # CRUZAMENTO_MAX_INTERVALO_DIAS (fim de semana + feriado). Com fonte
    # esparsa, o par seguinte pode estar meses adiante, e aí a fonte que
    # retroajusta proventos diverge da bruta sem haver erro algum: medido em
    # 19/12/2026, B3 brapi × COTAHIST concorda 98,9% com intervalo de até 3
    # dias e 13% com intervalo de 8 a 31.
    m["dt"] = pd.to_datetime(m["date"])
    intervalo = (m["dt"] - m.groupby("ticker", sort=False)["dt"].shift(1)).dt.days
    longe = int((intervalo > L.CRUZAMENTO_MAX_INTERVALO_DIAS).sum())
    m = m[intervalo <= L.CRUZAMENTO_MAX_INTERVALO_DIAS].drop(columns="dt")
    m = m.dropna(subset=["ra", "rb"]).copy()
    if eventos is not None and not eventos.empty:
        ev = eventos[["ticker", "date"]].assign(_ev=True)
        m = m.merge(ev, on=["ticker", "date"], how="left")
        m = m[m["_ev"].isna()].drop(columns="_ev")
    n = len(m)
    if n < L.CRUZAMENTO_MIN_PARES:
        return Resultado(nome, INCONCLUSIVO,
                         f"só {n} pares (mínimo {L.CRUZAMENTO_MIN_PARES})",
                         {"pares": n})
    m["dif"] = (m["ra"] - m["rb"]).abs()
    dentro = float((m["dif"] <= L.CRUZAMENTO_TOL_RETORNO).mean())
    por_ticker = m.groupby("ticker")["dif"].apply(
        lambda s: float((s <= L.CRUZAMENTO_TOL_RETORNO).mean()))
    ruins = por_ticker[por_ticker < L.CRUZAMENTO_MIN_CONCORDANCIA].sort_values()
    excl = [(t, f"retorno diário concorda em {_pct(v)} dos pregões entre as "
                f"fontes (mínimo {_pct(L.CRUZAMENTO_MIN_CONCORDANCIA)})")
            for t, v in ruins.items()]
    det = {"pares": n, "pares_fora_por_intervalo_longo": longe,
           "ativos": int(m["ticker"].nunique()),
           "concordancia": dentro, "ativos_abaixo": int(len(ruins)),
           "piores": {t: float(v) for t, v in ruins.head(15).items()}}
    if dentro < L.CRUZAMENTO_MIN_CONCORDANCIA:
        return Resultado(nome, REPROVOU,
                         f"concordância geral {_pct(dentro)} em {n} pares, abaixo "
                         f"de {_pct(L.CRUZAMENTO_MIN_CONCORDANCIA)}", det, excl)
    status = AVISO if excl else PASSOU
    return Resultado(nome, status, f"concordância {_pct(dentro)} em {n} pares; "
                     f"{len(excl)} ativo(s) abaixo da margem", det, excl)


# --- 2. ETF × índice oficial --------------------------------------------------

def retorno_total_mensal(precos: pd.DataFrame,
                         proventos: pd.DataFrame | None = None) -> pd.Series:
    """Retorno mensal de fim de mês a fim de mês, com proventos somados.

    ``precos``: ``date``, ``close`` (diário ou mensal). ``proventos``:
    ``date`` (data ex), ``valor`` por cota. O provento entra no mês da data ex,
    sem reinvestimento intramês (diferença de segunda ordem perto da folga).

    Mês sem nenhum preço não vira passo: a série é reindexada mês a mês, e o
    retorno que atravessa o buraco (o do mês vazio e o do mês seguinte) fica
    de fora. Sem isso, janeiro a 100 e março a 121 dariam um "retorno de
    março" de 21% que é de dois meses.
    """
    p = precos.assign(date=pd.to_datetime(precos["date"])).sort_values("date")
    p["mes"] = p["date"].dt.to_period("M")
    fim = p.groupby("mes")["close"].last()
    if fim.empty:
        return fim.astype(float)
    fim = fim.reindex(pd.period_range(fim.index.min(), fim.index.max(), freq="M"))
    ret = fim.pct_change(fill_method=None)
    if proventos is not None and not proventos.empty:
        pv = proventos.assign(mes=pd.to_datetime(proventos["date"]).dt.to_period("M"))
        soma = pv.groupby("mes")["valor"].sum()
        # sem fill_value: mês sem preço (ou sem a véspera) continua NaN
        ret = ret + soma.reindex(fim.index).fillna(0.0) / fim.shift(1)
    return ret.dropna()


def comparar_etf_indice(etf_mensal: pd.Series, indice_mensal: pd.Series,
                        margem: L.MargemIndice) -> Resultado:
    """Rastreio anualizado e correlação dos retornos mensais ETF × índice.

    Sem os pesos históricos do índice não dá para recalculá-lo ação por ação.
    O teste equivalente: o ETF, que é a carteira do índice comprada de
    verdade, tem de render o índice menos a taxa, dentro da folga. Se a base
    tivesse escala errada, mês faltando ou provento perdido, o rastreio sai
    da folga ou a correlação cai.
    """
    nome = f"{margem.etf} × {margem.indice}"
    j = pd.concat({"etf": etf_mensal, "idx": indice_mensal}, axis=1, join="inner").dropna()
    n = len(j)
    if n < L.INDICE_MIN_MESES:
        return Resultado(nome, INCONCLUSIVO,
                         f"só {n} meses em comum (mínimo {L.INDICE_MIN_MESES})",
                         {"meses": n})
    anos = n / 12.0
    cagr_etf = float((1 + j["etf"]).prod() ** (1 / anos) - 1)
    cagr_idx = float((1 + j["idx"]).prod() ** (1 / anos) - 1)
    rastreio = cagr_etf - (cagr_idx - margem.taxa_aa)
    corr = float(j["etf"].corr(j["idx"]))
    if not all(np.isfinite(x) for x in (cagr_etf, cagr_idx, corr)):
        # série parada (variância zero) dá correlação indefinida: não é
        # evidência de rastreio, e NaN < limite seria falso -- passaria
        return Resultado(nome, INCONCLUSIVO,
                         f"estatística indefinida em {n} meses (correlação {corr}, "
                         f"retornos {cagr_etf} e {cagr_idx}): série parada ou vazia",
                         {"meses": n, "correlacao": corr})
    det = {"meses": n, "de": str(j.index.min()), "ate": str(j.index.max()),
           "retorno_etf_aa": cagr_etf, "retorno_indice_aa": cagr_idx,
           "taxa_aa": margem.taxa_aa, "rastreio_aa": rastreio,
           "folga_aa": margem.tol_aa, "correlacao": corr,
           "correlacao_min": margem.corr_min,
           "pior_mes": str((j["etf"] - j["idx"]).abs().idxmax())}
    falhas = []
    if abs(rastreio) > margem.tol_aa:
        falhas.append(f"rastreio {_pct(rastreio)} a.a. fora da folga ±{_pct(margem.tol_aa)}")
    if corr < margem.corr_min:
        falhas.append(f"correlação {corr:.3f} abaixo de {margem.corr_min:.3f}")
    if falhas:
        return Resultado(nome, REPROVOU, "; ".join(falhas) + f" ({n} meses)", det)
    return Resultado(nome, PASSOU, f"rastreio {_pct(rastreio)} a.a., correlação "
                     f"{corr:.3f} em {n} meses", det)


# --- 3. Datas: formato, fuso e lacunas ---------------------------------------

def checar_datas(df: pd.DataFrame, *, nome: str, data_corte: date,
                 feriados: set[date] | None = None, coluna: str = "date") -> Resultado:
    """Data sem hora, sem fuso, dentro do período e em dia de pregão.

    Data em sábado ou domingo é o sintoma típico de fuso: um fechamento às
    21h de sexta em UTC-3 vira sábado em UTC. Data em feriado conhecido também.
    """
    s = df[coluna]
    if hasattr(s.dtype, "tz") and s.dt.tz is not None:
        return Resultado(nome, REPROVOU, "coluna de data carrega fuso horário",
                         {"dtype": str(s.dtype)})
    t = pd.to_datetime(s, errors="coerce")
    invalidas = int(t.isna().sum())
    com_hora = int((t.dropna() != t.dropna().dt.normalize()).sum())
    d = t.dropna().dt.date
    antes = int((d < L.DATA_MINIMA_PLAUSIVEL).sum())
    futuro = int((d > data_corte).sum())
    fds = t.dropna().dt.dayofweek >= 5
    n_fds = int(fds.sum())
    n_fer = int(d.isin(feriados).sum()) if feriados else 0
    det = {"linhas": len(df), "invalidas": invalidas, "com_hora": com_hora,
           "antes_de_1960": antes, "depois_do_corte": futuro,
           "fim_de_semana": n_fds, "feriado": n_fer,
           "exemplos_fim_de_semana": sorted({str(x) for x in d[fds.values].head(10)})}
    graves = invalidas + com_hora + antes + futuro
    if graves:
        return Resultado(nome, REPROVOU,
                         f"{graves} data(s) inválida(s), com hora ou fora do período", det)
    if n_fds or n_fer:
        frac = (n_fds + n_fer) / max(len(df), 1)
        st = REPROVOU if frac > L.LACUNA_MAX_FRACAO else AVISO
        return Resultado(nome, st, f"{n_fds} em fim de semana e {n_fer} em feriado "
                         f"({_pct(frac)} das linhas)", det)
    return Resultado(nome, PASSOU, f"{len(df)} datas sem hora, sem fuso, em dia útil", det)


def checar_lacunas(datas_ativo: pd.Series, dias_uteis: pd.Series, *, nome: str,
                   fim: date | None = None) -> Resultado:
    """Pregões do calendário que o ativo de referência não tem.

    ``fim``: até onde a série deveria ir (o corte). Sem ele, o calendário para
    no último dia que o ativo tem, e uma ingestão que parou cedo some da conta.
    """
    tem = set(pd.to_datetime(datas_ativo).dt.date)
    cal = pd.to_datetime(dias_uteis).dt.date
    ate = fim if fim is not None else (max(tem) if tem else None)
    cal = cal[(cal >= min(tem)) & (cal <= ate)] if tem else cal.iloc[:0]
    faltam = sorted(set(cal) - tem)
    frac = len(faltam) / max(len(cal), 1)
    det = {"pregoes_calendario": len(cal), "faltam": len(faltam),
           "exemplos": [str(x) for x in faltam[:15]]}
    if not len(cal):
        return Resultado(nome, INCONCLUSIVO, "sem calendário no período", det)
    if frac > L.LACUNA_MAX_FRACAO:
        return Resultado(nome, REPROVOU, f"faltam {len(faltam)} pregões ({_pct(frac)})", det)
    st = AVISO if faltam else PASSOU
    return Resultado(nome, st, f"faltam {len(faltam)} de {len(cal)} pregões", det)


# --- 4. Saltos impossíveis ---------------------------------------------------

def checar_saltos(precos: pd.DataFrame, eventos: pd.DataFrame | None, *,
                  nome: str) -> Resultado:
    """Retorno diário fora de [SALTO_BAIXA_MAX, SALTO_ALTA_MAX] sem evento perto.

    ``precos``: ``ticker``, ``date``, ``close``. ``eventos``: ``ticker``,
    ``date`` (desdobramento, grupamento, bonificação). O ativo com salto sem
    explicação sai da versão, com o dia e o tamanho do salto como motivo.
    """
    p = precos[precos["close"] > 0].copy()
    p["date"] = pd.to_datetime(p["date"])
    p = p.sort_values(["ticker", "date"])
    g = p.groupby("ticker")["close"]
    p["r"] = g.pct_change(fill_method=None)
    p["r_seguinte"] = g.shift(-1) / p["close"] - 1  # o mesmo LEAD do roteiro
    s = p[(p["r"] > L.SALTO_ALTA_MAX) | (p["r"] < L.SALTO_BAIXA_MAX)][
        ["ticker", "date", "r", "r_seguinte"]]
    return julgar_saltos(s, eventos, int(p["ticker"].nunique()), nome=nome)


def tipo_salto(r: pd.Series, r_seguinte: pd.Series | None) -> pd.Series:
    """Classifica o salto para o relatório (não muda o julgamento).

    - "vai e volta": o pregão seguinte desfaz o salto (cotação errada);
    - "escala 10^n": o nível muda por potência de 10 e fica (fator de
      cotação ou desdobramento não registrado);
    - "possível desdobramento": razão perto de um fator usual (2, 3, 5, 8...);
    - "salto grosseiro": o preço muda mais de ``SALTO_GROSSEIRO_FATOR`` vezes
      num pregão; nenhum ativo real faz isso;
    - "movimento extremo": nenhum dos outros; pode ser real (empresa em crise,
      ativo sem liquidez) ou desdobramento com fator não redondo.
    """
    tipo = pd.Series("movimento extremo", index=r.index)
    lf = np.log10(1 + r).abs()
    razao = (1 + r).where(r > 0, 1 / (1 + r))  # sempre >= 1
    comum = pd.Series(False, index=r.index)
    for f in L.FATORES_DESDOBRAMENTO:
        comum |= (razao / f - 1).abs() < 0.03
    tipo[comum] = "possível desdobramento"
    tipo[razao > L.SALTO_GROSSEIRO_FATOR] = "salto grosseiro"
    tipo[(lf > 0.9) & ((lf - lf.round()).abs() < 0.05)] = "escala 10^n"
    if r_seguinte is not None:
        volta = (np.sign(r) != np.sign(r_seguinte)) & ((1 + r) * (1 + r_seguinte)).between(0.5, 2)
        tipo[volta.fillna(False)] = "vai e volta"
    return tipo


def julgar_saltos(saltos: pd.DataFrame, eventos: pd.DataFrame | None, n_ativos: int, *,
                  nome: str) -> Resultado:
    """Julga saltos já achados (``ticker``, ``date``, ``r``).

    Existe para a tabela grande demais para a memória: o banco acha os saltos
    (LAG) e devolve só eles. ``checar_saltos`` passa por aqui também, para
    que as duas entradas julguem igual.
    """
    s = saltos[[c for c in ("ticker", "date", "r", "r_seguinte") if c in saltos]].copy()
    s["date"] = pd.to_datetime(s["date"])
    if eventos is not None and not eventos.empty and not s.empty:
        ev = eventos.assign(date=pd.to_datetime(eventos["date"]))[["ticker", "date"]]
        j = s.merge(ev, on="ticker", how="left", suffixes=("", "_ev"))
        perto = (j["date"] - j["date_ev"]).abs().dt.days <= L.SALTO_JANELA_EVENTO_DIAS * 7 / 5
        explicados = j[perto][["ticker", "date"]].drop_duplicates()
        s = s.merge(explicados.assign(_x=1), on=["ticker", "date"], how="left")
        s = s[s["_x"].isna()].drop(columns="_x")
    s["tipo"] = tipo_salto(s["r"], s["r_seguinte"] if "r_seguinte" in s else None)
    s = s.sort_values(["ticker", "date"]).reset_index(drop=True)
    # a volta de um "vai e volta" também é salto; tirado o dia errado, o
    # retorno da véspera ao dia seguinte é normal, e a volta não é quebra
    # Em sequência: só a volta de um salto que ficou é suprimida. Em
    # [10, 100, 10, 100, 10] a primeira volta sai; o segundo 100 é outro
    # dia errado e fica, porque a volta que o "explicaria" já saiu.
    if "r_seguinte" in s:
        manter, ant = [], None
        for row in s.itertuples():
            volta = (ant is not None and ant.ticker == row.ticker
                     and ant.tipo == "vai e volta" and pd.notna(ant.r_seguinte)
                     and abs(ant.r_seguinte - row.r) < 1e-9)
            manter.append(not volta)
            ant = None if volta else row
        s = s[pd.Series(manter, index=s.index, dtype=bool)]
    det = {"ativos": n_ativos, "saltos": int(len(s)),
           "por_tipo": {k: int(v) for k, v in s["tipo"].value_counts().items()}}
    # Movimento extremo pode ser real (empresa em crise): mexer nele criaria
    # viés de sobrevivência. Fica, e vai listado. Só o defeito de dado é
    # tratado, e só no dia dele: o resto da série do ativo fica na versão.
    defeito = s[s["tipo"] != "movimento extremo"]
    dias = [(r.ticker, r.date.date(), "tirar" if r.tipo == "vai e volta" else "quebra",
             f"salto de {_pct(r.r)} sem evento societário a até "
             f"{L.SALTO_JANELA_EVENTO_DIAS} pregões ({r.tipo})")
            for r in defeito.itertuples()]
    real = s[s["tipo"] == "movimento extremo"]
    mantidos = real.sort_values("r", key=abs, ascending=False).groupby("ticker").head(1)
    n_tirar = sum(a == "tirar" for _, _, a, _ in dias)
    det.update({"ativos_com_defeito": int(defeito["ticker"].nunique()),
                "dias_tirados": n_tirar, "quebras": len(dias) - n_tirar,
                "ativos_com_movimento_extremo_mantidos": int(len(mantidos)),
                "exemplos_mantidos": {r.ticker: f"{_pct(r.r)} em {r.date.date()}"
                                      for r in mantidos.head(15).itertuples()}})
    st = AVISO if (dias or len(mantidos)) else PASSOU
    return Resultado(nome, st,
                     f"{det['ativos_com_defeito']} de {n_ativos} ativos com defeito de preço: "
                     f"{n_tirar} dia(s) tirado(s) e {len(dias) - n_tirar} quebra(s) marcada(s); "
                     f"{len(mantidos)} com movimento extremo plausível ficam como estão",
                     det, dias=dias)


def checar_precos_invalidos(ruins: pd.DataFrame, n_ativos: int, *, nome: str) -> Resultado:
    """Preço vazio, zero ou negativo até o corte (``ticker``, ``date``, ``close``).

    A busca de saltos só olha preço positivo; sem esta checagem, o dia
    inválido sumiria dela calado e entraria na versão (retorno de -100% e
    depois infinito). O dia sai da versão, como o dia errado de um salto.
    """
    if ruins.empty:
        return Resultado(nome, PASSOU, f"nenhum preço vazio, zero ou negativo em {n_ativos} ativos")
    r = ruins.assign(date=pd.to_datetime(ruins["date"]))
    dias = [(x.ticker, x.date.date(), "tirar",
             "preço vazio" if pd.isna(x.close) else f"preço não positivo ({x.close})")
            for x in r.itertuples()]
    det = {"ativos": n_ativos, "dias": len(dias), "ativos_afetados": int(r["ticker"].nunique()),
           "vazios": int(r["close"].isna().sum())}
    return Resultado(nome, AVISO, f"{len(dias)} dia(s) com preço vazio, zero ou negativo em "
                     f"{det['ativos_afetados']} ativo(s): tirados da versão", det, dias=dias)


# --- 5. Desdobramentos e proventos -------------------------------------------

def checar_desdobramentos(precos: pd.DataFrame, eventos: pd.DataFrame, *, nome: str,
                          serie_ajustada: bool) -> Resultado:
    """O preço no dia do evento se comporta como a série diz que se comporta?

    ``eventos``: ``ticker``, ``date``, ``fator`` (novas ações por antiga; 2 =
    desdobramento 1:2, 0,1 = grupamento 10:1). Série ajustada: o salto do dia
    tem de ser pequeno. Série bruta: o preço tem de cair para ~1/fator.
    Evento sem preço em volta é ignorado (não dá para olhar).
    """
    p = precos.assign(date=pd.to_datetime(precos["date"])).sort_values(["ticker", "date"])
    ruins, olhados = [], 0
    por_ticker = dict(tuple(p.groupby("ticker")))
    for ev in eventos.itertuples():
        g = por_ticker.get(ev.ticker)
        if g is None or not ev.fator or ev.fator <= 0 or abs(ev.fator - 1) < 0.05:
            continue
        d = pd.Timestamp(ev.date)
        antes = g[g["date"] < d].tail(1)
        depois = g[g["date"] >= d].head(1)
        if antes.empty or depois.empty or (depois["date"].iloc[0] - d).days > 7:
            continue
        olhados += 1
        razao = float(depois["close"].iloc[0] / antes["close"].iloc[0])
        esperado = 1.0 if serie_ajustada else 1.0 / ev.fator
        # folga de 35%: cobre o movimento normal do dia sem confundir com o fator
        if not (esperado / 1.35 <= razao <= esperado * 1.35):
            ruins.append((ev.ticker, f"em {d.date()} (fator {ev.fator:g}) o preço "
                          f"andou ×{razao:.3f}; esperado ×{esperado:.3f} numa série "
                          f"{'ajustada' if serie_ajustada else 'bruta'}"))
    det = {"eventos": len(eventos), "olhados": olhados, "incoerentes": len(ruins)}
    if olhados == 0:
        return Resultado(nome, INCONCLUSIVO, "nenhum evento com preço em volta", det)
    frac = len(ruins) / olhados
    if frac > 0.05:
        return Resultado(nome, REPROVOU, f"{len(ruins)} de {olhados} eventos incoerentes "
                         f"com a série ({_pct(frac)})", det, ruins)
    st = AVISO if ruins else PASSOU
    return Resultado(nome, st, f"{len(ruins)} de {olhados} eventos incoerentes", det, ruins)


def precos_com_codigo_antigo(precos: pd.DataFrame, mapa: dict[str, str]) -> pd.DataFrame:
    """Série de preço com o pregão do código antigo copiado para o atual.

    ``mapa``: {código antigo: código atual} (``core.b3_troca_codigo``). Na
    troca de código o COTAHIST deixa o passado no código velho, e a brapi
    regrava os proventos antigos no novo: sem a cópia, o provento de antes
    da troca não acha véspera. O código antigo continua com os pregões dele
    (os proventos gravados nele também precisam). No dia que os dois têm,
    vale o do código atual.
    """
    if not mapa or precos.empty:
        return precos
    velhos = precos[precos["ticker"].isin(set(mapa))]
    copia = velhos.assign(ticker=velhos["ticker"].map(mapa))
    return (pd.concat([precos, copia], ignore_index=True)
              .assign(date=lambda d: pd.to_datetime(d["date"]))
              .drop_duplicates(["ticker", "date"], keep="first")
              .reset_index(drop=True))


def checar_proventos(proventos: pd.DataFrame, precos: pd.DataFrame, *, nome: str,
                     alcance: pd.DataFrame | None = None) -> Resultado:
    """Provento positivo e menor que metade do preço da véspera.

    ``proventos``: ``ticker``, ``date`` (ex), ``valor``. ``precos``:
    ``ticker``, ``date``, ``close``. Valor acima de metade do preço quase
    sempre é escala trocada (centavos × reais), valor total em vez de por
    ação ou provento não ajustado por desdobramento posterior.

    ``alcance``: ``ticker``, ``primeiro``, ``ultimo`` — o período em que o
    ativo tem preço na série dos estudos. Sem ele, sai de ``precos``.

    Só se checa o provento que um estudo consegue juntar a um preço. Fica
    FORA DO ALCANCE, contado à parte e nunca como aprovado:

    * ativo sem preço algum na série;
    * provento na data do primeiro preço ou antes (não há véspera);
    * provento depois do último preço, a mais de ``L.MORTO_SEM_PRECO_DIAS``
      dele (ativo que saiu da bolsa).

    Dentro do alcance, provento sem preço nos ``L.MORTO_SEM_PRECO_DIAS``
    anteriores (buraco na série) não foi checado: conta contra a margem de
    ``L.PROVENTO_SEM_PRECO_MAX_FRACAO``.

    O provento implausível sai da versão pelo dia (ticker, data ex), não
    pelo ativo: tirar todos os proventos de um papel por causa de um zeraria
    o retorno total dele.
    """
    pv = proventos.assign(date=pd.to_datetime(proventos["date"])).sort_values("date")
    pr = precos.assign(date=pd.to_datetime(precos["date"])).sort_values("date")
    if alcance is None:
        alcance = pr.groupby("ticker")["date"].agg(primeiro="min", ultimo="max").reset_index()
    alc = alcance.assign(primeiro=pd.to_datetime(alcance["primeiro"]),
                         ultimo=pd.to_datetime(alcance["ultimo"])).set_index("ticker")
    neg = pv[pv["valor"] <= 0]
    vesp = pr[["ticker", "date", "close"]].assign(vespera=pr["date"])
    j = pd.merge_asof(pv[pv["valor"] > 0], vesp, on="date", by="ticker",
                      allow_exact_matches=False)
    j = j.join(alc[["primeiro", "ultimo"]], on="ticker")
    gap = (j["date"] - j["vespera"]).dt.days
    sem_serie = j["primeiro"].isna()
    antes = ~sem_serie & (j["date"] <= j["primeiro"])
    depois = (~sem_serie & ~antes & (j["date"] > j["ultimo"])
              & ~(gap <= L.MORTO_SEM_PRECO_DIAS))
    fora = sem_serie | antes | depois
    sem = ~fora & (j["close"].isna() | (gap > L.MORTO_SEM_PRECO_DIAS))
    ok = ~fora & ~sem
    alto = j[ok & (j["valor"] > L.PROVENTO_MAX_FRACAO_PRECO * j["close"])]
    dias = [(r.ticker, r.date, "tirar",
             f"provento de {r.valor:g} em {r.date.date()} é {r.valor / r.close:.0%} "
             f"do preço da véspera ({r.close:g})") for r in alto.itertuples()]
    dias += [(r.ticker, pd.Timestamp(r.date), "tirar",
              f"provento não positivo ({r.valor:g}) em {pd.Timestamp(r.date).date()}")
             for r in neg.itertuples()]
    vistos, unicos = set(), []
    for d in dias:  # dois proventos no mesmo dia: o dia sai uma vez
        if (d[0], d[1]) not in vistos:
            vistos.add((d[0], d[1]))
            unicos.append(d)
    checados, sem_preco = int(ok.sum()), int(sem.sum())
    det = {"proventos": len(pv), "checados": checados, "sem_preco_na_vespera": sem_preco,
           "fora_do_alcance": {"ativo_sem_preco": int(sem_serie.sum()),
                               "ativos_sem_preco": int(j.loc[sem_serie, "ticker"].nunique()),
                               "antes_do_primeiro_preco": int(antes.sum()),
                               "depois_do_ultimo_preco": int(depois.sum())},
           "acima_de_metade_do_preco": len(alto), "nao_positivos": len(neg),
           "dias_tirados": len(unicos)}
    n_fora = int(fora.sum())
    no_alcance = checados + sem_preco + len(neg)
    implaus = len(alto) + len(neg)
    frac = implaus / max(no_alcance, 1)
    txt_fora = f"; {n_fora} fora do alcance da série de preço" if n_fora else ""
    if frac > 0.01:
        return Resultado(nome, REPROVOU, f"{implaus} de {no_alcance} proventos implausíveis "
                         f"({_pct(frac)}){txt_fora}", det, dias=unicos)
    # provento sem preço na véspera não foi checado: não conta como aprovado
    frac_sem = sem_preco / max(checados + sem_preco, 1)
    if frac_sem > L.PROVENTO_SEM_PRECO_MAX_FRACAO:
        return Resultado(nome, INCONCLUSIVO, f"{sem_preco} de {checados + sem_preco} "
                         f"proventos sem preço na véspera ({_pct(frac_sem)}): plausibilidade "
                         f"não checada; {implaus} implausíveis entre os demais{txt_fora}",
                         det, dias=unicos)
    st = AVISO if unicos or sem_preco or n_fora else PASSOU
    return Resultado(nome, st, f"{implaus} de {no_alcance} proventos implausíveis (dia "
                     f"tirado); {sem_preco} sem preço na véspera{txt_fora}", det, dias=unicos)


# --- 6. Sobrevivência ----------------------------------------------------------

def checar_sobrevivencia(saidas: pd.DataFrame, ultimo_preco: pd.DataFrame, *,
                         nome: str, antes_dias: int | None = None,
                         depois_dias: int | None = None) -> Resultado:
    """Ativo que saiu da bolsa continua na base até perto da saída.

    ``saidas``: ``ticker``, ``data_saida``. ``ultimo_preco``: ``ticker``,
    ``ultima_data`` (último pregão com preço na base). Base que perdeu os
    mortos mede só vencedores: viés de sobrevivência.

    A janela é ``antes_dias`` antes da saída e ``depois_dias`` depois; por
    padrão ``L.SAIDAS_JANELA_DIAS`` dos dois lados (saída com data exata).
    """
    antes = L.SAIDAS_JANELA_DIAS if antes_dias is None else antes_dias
    depois = L.SAIDAS_JANELA_DIAS if depois_dias is None else depois_dias
    if saidas.empty:
        return Resultado(nome, REPROVOU, "nenhuma saída de bolsa registrada: sem como "
                         "provar que a base tem os mortos")
    j = saidas.merge(ultimo_preco, on="ticker", how="left")
    j["data_saida"] = pd.to_datetime(j["data_saida"])
    j["ultima_data"] = pd.to_datetime(j["ultima_data"])
    gap = (j["data_saida"] - j["ultima_data"]).dt.days
    ok = j["ultima_data"].notna() & (gap <= antes) & (-gap <= depois)
    frac = float(ok.mean())
    sem = j[j["ultima_data"].isna()]
    det = {"saidas": len(j), "com_preco_ate_a_saida": int(ok.sum()),
           "sem_preco_algum": len(sem), "fracao": frac}
    if frac < L.SAIDAS_MIN_FRACAO_COM_PRECO:
        return Resultado(nome, REPROVOU, f"só {_pct(frac)} dos {len(j)} ativos que saíram "
                         f"têm preço até a saída (mínimo "
                         f"{_pct(L.SAIDAS_MIN_FRACAO_COM_PRECO)})", det)
    return Resultado(nome, PASSOU, f"{_pct(frac)} dos {len(j)} ativos que saíram têm "
                     "preço até a saída", det)


def checar_mortos_presentes(ultimo_preco: pd.DataFrame, data_corte: date, *,
                            nome: str, min_mortos: int = 1) -> Resultado:
    """Sem registro de saída (B3): a base tem de ter ativos que pararam de negociar.

    "Parou" é ficar sem preço há mais de ``L.MORTO_SEM_PRECO_DIAS``. Com 90
    dias, uma carga atrasada de preços contava como morte: na medição de
    19/12/2026, 3.602 ações dos EUA sem preço desde setembro "morreram" assim,
    todas com pregão em 2026.
    """
    u = pd.to_datetime(ultimo_preco["ultima_data"]).dt.date
    limite = (pd.Timestamp(data_corte) - pd.Timedelta(days=L.MORTO_SEM_PRECO_DIAS)).date()
    mortos = int((u < limite).sum())
    det = {"ativos": len(ultimo_preco), "pararam_de_negociar": mortos}
    if mortos < min_mortos:
        return Resultado(nome, REPROVOU, "nenhum ativo parou de negociar: a base parece "
                         "ter só sobreviventes", det)
    return Resultado(nome, PASSOU, f"{mortos} de {len(ultimo_preco)} ativos pararam de "
                     "negociar e seguem na base", det)


# --- 7. Eventos conhecidos ------------------------------------------------------

def checar_evento(mensal: pd.Series, ev: L.EventoConhecido) -> Resultado:
    """O mês de um evento conhecido aparece na base com o tamanho publicado."""
    nome = f"{ev.serie} em {ev.mes}"
    per = pd.Period(ev.mes, "M")
    if per not in mensal.index:
        return Resultado(nome, INCONCLUSIVO, f"o mês {ev.mes} não está na série")
    r = float(mensal.loc[per])
    det = {"retorno": r, "faixa": [ev.retorno_min, ev.retorno_max], "fonte": ev.fonte}
    if ev.retorno_min <= r <= ev.retorno_max:
        return Resultado(nome, PASSOU, f"{_pct(r)} (faixa {_pct(ev.retorno_min)} a "
                         f"{_pct(ev.retorno_max)})", det)
    return Resultado(nome, REPROVOU, f"{_pct(r)} fora da faixa {_pct(ev.retorno_min)} a "
                     f"{_pct(ev.retorno_max)}; {ev.fonte}", det)


# --- 8. Horizonte do painel anual EUA ------------------------------------------

def meses_entre(a: pd.Timestamp, b: pd.Timestamp) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def checar_horizonte(pares: pd.DataFrame, *, nome: str) -> Resultado:
    """Cada retorno "de 12 meses" mede 12 meses de calendário.

    ``pares``: ``inicio`` e ``fim``, os meses de preço que o painel usou como
    pontas (ver ``pontas_do_painel``). O painel pega o primeiro fim de mês >= alvo; quando o
    último pregão de junho cai antes do dia 30, isso pula para julho e o
    retorno passa a medir 13 meses. A correção mora em outra sessão; aqui só
    se mede.
    """
    if pares.empty:
        return Resultado(nome, INCONCLUSIVO, "nenhum par foto → ponta")
    a = pd.to_datetime(pares["inicio"])
    f = pd.to_datetime(pares["fim"])
    m = pd.Series([meses_entre(x, y) for x, y in zip(a, f)])
    fora = m != L.HORIZONTE_MESES
    frac = float(fora.mean())
    det = {"linhas": len(m), "fora_de_12": int(fora.sum()), "fracao": frac,
           "distribuicao": {int(k): int(v) for k, v in m.value_counts().sort_index().items()}}
    if frac > L.HORIZONTE_MAX_FRACAO_FORA:
        return Resultado(nome, REPROVOU, f"{_pct(frac)} das linhas medem outro horizonte "
                         f"que não {L.HORIZONTE_MESES} meses", det)
    return Resultado(nome, PASSOU, f"todas as {len(m)} linhas medem "
                     f"{L.HORIZONTE_MESES} meses", det)


def pontas_do_painel(vintages: pd.DataFrame, mensal: pd.DataFrame,
                     horizonte: int = L.HORIZONTE_MESES,
                     tolerancia_meses: int | None = None) -> pd.DataFrame:
    """Reproduz a escolha das pontas de ``build_annual_panel`` (só as datas).

    ``vintages``: ``symbol``, ``as_of_date``. ``mensal``: ``symbol``,
    ``month_end``. Início: último ``month_end`` <= foto. Fim: primeiro
    ``month_end`` >= foto + horizonte, até a tolerância. Fica aqui, e não
    importado do painel, para que a checagem continue medindo a regra de
    datas mesmo se o painel mudar de forma errada.
    """
    if tolerancia_meses is None:
        # a tolerância é parâmetro do painel (não regra de data): segue a dele
        from data_pipeline.us.scoring_history import TOLERANCIA_HORIZONTE_MESES
        tolerancia_meses = TOLERANCIA_HORIZONTE_MESES
    m = mensal.assign(month_end=pd.to_datetime(mensal["month_end"]))
    por = {s: g["month_end"].sort_values().to_numpy() for s, g in m.groupby("symbol")}
    linhas = []
    for v in vintages.itertuples():
        datas = por.get(v.symbol)
        if datas is None:
            continue
        as_of = pd.Timestamp(v.as_of_date)
        alvo = as_of + pd.DateOffset(months=horizonte)
        lim = alvo + pd.DateOffset(months=tolerancia_meses)
        i0 = datas[datas <= np.datetime64(as_of)]
        i1 = datas[(datas >= np.datetime64(alvo)) & (datas <= np.datetime64(lim))]
        if len(i0) and len(i1):
            linhas.append({"symbol": v.symbol, "as_of": as_of,
                           "inicio": pd.Timestamp(i0[-1]), "fim": pd.Timestamp(i1[0])})
    return pd.DataFrame(linhas, columns=["symbol", "as_of", "inicio", "fim"])


# --- tabelas de fundamentos e de FII (incluídas na base de 20/12) -------------------

def checar_contagens_zero(contagens: pd.DataFrame, *, nome: str, o_que: str) -> Resultado:
    """Cada linha de ``contagens`` (tabela, total, ruins) tem de ter zero ``ruins``.

    Serve às regras sem margem: linha publicada antes da data a que se refere
    (impossível; sinal de data trocada) e chave natural duplicada (o estudo
    escolheria uma das duas ao acaso). Tabela vazia ou ausente é inconclusiva:
    regra que não viu dado não aprova nada.
    """
    if contagens.empty:
        return Resultado(nome, INCONCLUSIVO, "nenhuma tabela medida")
    por_tabela = {str(r.tabela): {"total": int(r.total), "ruins": int(r.ruins)}
                  for r in contagens.itertuples()}
    vazias = sorted(t for t, v in por_tabela.items() if v["total"] == 0)
    ruins = {t: v["ruins"] for t, v in por_tabela.items() if v["ruins"] > 0}
    if ruins:
        lista = "; ".join(f"{t}: {n:,}" for t, n in sorted(ruins.items()))
        return Resultado(nome, REPROVOU, f"{o_que} em {lista}", {"tabelas": por_tabela})
    if vazias:
        return Resultado(nome, INCONCLUSIVO, "tabela(s) vazia(s): " + ", ".join(vazias),
                         {"tabelas": por_tabela})
    total = sum(v["total"] for v in por_tabela.values())
    return Resultado(nome, PASSOU, f"nenhuma linha com {o_que} em {len(por_tabela)} "
                     f"tabela(s), {total:,} linhas", {"tabelas": por_tabela})
