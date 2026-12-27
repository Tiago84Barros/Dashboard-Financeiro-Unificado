"""Regras do acompanhamento em papel (sem I/O).

Protocolo no vault (``metodologia_estudo_portfolios.md``, §10 item 5d, registrado
em 21/12/2026). As regras são as do estudo do item 5, sem mudança: mudar uma
constante daqui muda a ideia e invalida o acompanhamento.

* **D1** — dividendo + qualidade; **C3** — qualidade + ações calmas. Formadas no
  último pregão de abril, 12 meses, pesos iguais na entrada, sem rebalancear.
* **C5** — CDI + opções de compra no dinheiro, de vencimento a vencimento.

A **Rota de valor** e a **Nota por fatores** (acrescentadas em 27/12/2026) são
modelos do app: a lista vem pronta do motor da tela e aqui só é medida, com o
mesmo ``retornos_da_safra``. Todas as carteiras de ações medem também a renda em
dinheiro, porque o objetivo é valorização **e** dividendo que cresce sem falhar.

Tudo o que forma carteira em ``t`` só usa dado até ``t``.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PAPEL_OK = re.compile(r"^[A-Z][A-Z0-9]{3}(3|4|5|6|11)$")
MES_FORMACAO = 4
CUSTO = 0.001               # entrada e saída, D1 e C3
DIAS_SEM_PRECO = 31         # depois disso, o papel que sumiu rende CDI
PREGOES_SEM_PRECO_C5 = 10   # preço mais velho que isso não escolhe nem liquida opção
PISO_LIQUIDEZ = 2e6         # mediana de 60 pregões do volume no lote padrão
MAX_SETOR = 5
N_D1, N_C3 = 25, 20

FRACAO_C5 = 0.5
AGIO_C5 = 1.05              # paga 5% acima do preço médio do dia
CUSTO_EXERCICIO = 0.002
IR_C5 = 0.15
N_C5, MIN_C5, DY_C5 = 10, 3, 0.03
MIN_NEGOCIOS = 5
SALTO_SUSPEITO = 0.40


@dataclass
class Dados:
    """Painel diário (data × id) e cadastros, já prontos."""
    r: pd.DataFrame          # retorno total do pregão
    p: pd.DataFrame          # preço bruto
    renda: pd.DataFrame      # provento por ação no dia ex
    k: pd.DataFrame          # fator de ações do dia (1 = sem evento)
    vol: pd.DataFrame        # volume do lote padrão
    cdi: Callable            # (ini, fim) -> fator do período ou None
    ids: dict = field(default_factory=dict)        # código -> id atual
    # código CVM do dono, ou [(desde, até, código)] quando o código trocou de empresa
    cvm: dict = field(default_factory=dict)        # por id
    raiz: dict = field(default_factory=dict)       # pelas 4 letras
    balancos: pd.DataFrame | None = None
    setores: dict = field(default_factory=dict)    # código CVM -> SETOR_ATIV

    def __post_init__(self):
        cols = self.r.columns
        for nome, vazio in (("p", None), ("renda", 0.0), ("k", 1.0)):
            x = getattr(self, nome).reindex(index=self.r.index, columns=cols)
            setattr(self, nome, x if vazio is None else x.fillna(vazio))
        # a mediana conta zero no pregão sem negócio, por isso o fillna antes
        self.liq = (self.vol.reindex(self.r.index).fillna(0).rolling(60).median()
                    .reindex(columns=cols))
        self.K = self.k.cumprod()

    def codigo_cvm(self, i: str, t: pd.Timestamp):
        """A empresa dona do papel em ``t``; com dois donos possíveis, nenhuma."""
        dono = self.cvm.get(i) or self.raiz.get(i[:4])
        if not isinstance(dono, list):
            return dono
        na_data = {c for desde, ate, c in dono if desde <= t and (ate is None or t <= ate)}
        return na_data.pop() if len(na_data) == 1 else None

    def setor(self, c) -> str:
        return re.sub(r"^Emp\. Adm\. Part\. ?-? ?", "", self.setores.get(float(c), "")) or "sem"

    def financeira(self, c) -> bool:
        s = self.setores.get(float(c), "")
        return any(x in s for x in ("Banc", "Seguradora", "Intermedia", "Crédito",
                                    "Arrendamento", "Bolsas"))


def fins_de_mes(indice: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Último pregão de cada mês **encerrado**: o mês do último dado fica de fora."""
    s = pd.Series(indice, index=indice).groupby(indice.to_period("M")).last()
    return pd.DatetimeIndex(s.iloc[:-1])


def terceira_sexta(ano: int, mes: int) -> pd.Timestamp:
    d = pd.Timestamp(ano, mes, 1)
    return d + pd.Timedelta(days=(4 - d.dayofweek) % 7 + 14)


# ── D1 e C3 ──────────────────────────────────────────────────────────────────

def _papel_por_empresa(d: Dados, t: pd.Timestamp, grupos) -> dict:
    """O papel mais negociado de cada empresa que passa no piso de liquidez."""
    lt = d.liq.loc[t]
    melhor: dict = {}
    for i in lt.index[lt >= PISO_LIQUIDEZ]:
        if not PAPEL_OK.match(i):
            continue
        c = d.codigo_cvm(i, t)
        if c in grupos and (c not in melhor or lt[i] > lt[melhor[c]]):
            melhor[c] = i
    return melhor


def reapresentados(d: Dados, t: pd.Timestamp) -> list[str]:
    """Papéis líquidos cujo balanço usado em ``t`` foi reapresentado depois de ``t``.

    O armazém guarda só os números da última versão entregue à CVM (``ult``), e a
    primeira não está em lugar nenhum. Trocar ``disp`` pela última data não
    resolve: o balanço some, a empresa passa a ser julgada por anos mais velhos e
    a carteira muda por isso. Fica a regra do estudo, e quem está nessa situação
    é nomeado no registro.
    """
    grupos = {c: g for c, g in d.balancos.groupby("cd_cvm")}
    return sorted(i for c, i in _papel_por_empresa(d, t, grupos).items()
                  if (grupos[c][grupos[c]["disp"] < t].tail(3)["ult"] >= t).any())


def qualidade(d: Dados, t: pd.Timestamp) -> pd.DataFrame:
    """Papéis aprovados no teste de qualidade em ``t``: índice id; roe, setor."""
    grupos = {c: g for c, g in d.balancos.groupby("cd_cvm")}
    saida = {}
    for c, i in _papel_por_empresa(d, t, grupos).items():
        g = grupos[c]
        g = g[g["disp"] < t].tail(3)
        if len(g) < 3 or g["year"].iloc[-1] < t.year - 2 \
                or g["year"].iloc[-1] - g["year"].iloc[0] != 2:
            continue
        roe = g["net_income"] / g["equity"]
        if not ((g["net_income"] > 0).all() and (g["equity"] > 0).all() and roe.mean() >= 0.12):
            continue
        if not d.financeira(c) and not (
                g["operating_cash_flow"].sum(min_count=3) > 0   # faltou um ano: não aprova
                and g["total_liabilities"].iloc[-1] / g["total_assets"].iloc[-1] <= 0.70):
            continue
        saida[i] = (roe.mean(), d.setor(c))
    return pd.DataFrame.from_dict(saida, orient="index", columns=["roe", "setor"])


def balanco_do_ano_carregado(balancos: pd.DataFrame, t: pd.Timestamp) -> bool:
    """O armazém já tem os balanços do ano anterior a ``t``?

    Compara quantas empresas entregaram até ``t`` com o ano de antes. Tabela
    parada não dá erro: formaria a carteira com o balanço de dois anos atrás.
    """
    g = balancos[balancos["disp"] < t].groupby("year")["cd_cvm"].nunique()
    antes = g.get(t.year - 2, 0)
    return bool(antes and g.get(t.year - 1, 0) >= 0.7 * antes)


def _com_teto(ordem, setor: pd.Series, n: int) -> list[str]:
    esc, por = [], {}
    for i in ordem:
        if por.get(setor[i], 0) < MAX_SETOR:
            esc.append(i)
            por[setor[i]] = por.get(setor[i], 0) + 1
        if len(esc) == n:
            break
    return esc


def dy_12m(d: Dados, minimo: int, limite: int | None, defasado: bool) -> pd.DataFrame:
    """Proventos de 250 pregões sobre o preço, na base de ações de hoje.

    D1 e C5 usam variantes ligeiramente diferentes no estudo; as duas ficam.
    """
    K = d.K.shift(1).fillna(1) if defasado else d.K
    return (d.renda * K).rolling(250, min_periods=minimo).sum() / (d.p.ffill(limit=limite) * d.K)


def formar_d1(d: Dados, t: pd.Timestamp) -> list[str]:
    q = qualidade(d, t)
    if q.empty:
        return []
    q["dy"] = dy_12m(d, 1, None, False).loc[t, q.index]
    q = q[q["dy"] > 0]
    z = q["dy"].rank() + q["roe"].rank()
    return _com_teto(z.sort_values(ascending=False).index, q["setor"], N_D1)


def formar_c3(d: Dados, t: pd.Timestamp) -> list[str]:
    q = qualidade(d, t)
    if q.empty:
        return []
    ate = d.r.loc[:t].tail(250)
    v = np.log1p(ate.clip(-0.9, 5)).rolling(250, min_periods=200).std().loc[t, q.index]
    return _com_teto(v.dropna().sort_values().index, q["setor"], N_C3)


def retornos_da_safra(d: Dados, papeis: list[str], t: pd.Timestamp,
                      fins: pd.DatetimeIndex, meses: int = 12) -> pd.DataFrame:
    """Retorno mensal da carteira formada em ``t`` e guardada ``meses`` meses.

    O papel sem preço há mais de 31 dias no fim do mês rende CDI naquele mês; só
    conta o preço visto até ali, para a volta do papel não mudar mês já medido.
    Carteira vazia fica toda no CDI, sem custo. Mês sem CDI publicado encerra a
    série: não se inventa taxa. ``pesos`` do último mês sai em ``attrs``.

    ``renda`` e ``cap`` são de quem **gasta** o provento, e por isso seguem uma
    carteira própria: ``ret`` reaplica o provento no papel, e subtrair a renda dele
    deixaria no capital o ganho sobre o dinheiro já gasto. ``renda`` é o provento do
    mês sobre o valor dessa carteira no começo do mês; ``cap``, a variação dela só
    pelo preço (fechamento × ações, como o ``preco`` de
    `core.b3_comparacao_estrategias.rendimentos_do_pregao`). O provento é o da tabela,
    zera nos dias que o motor de preços parou e conta na data do direito (data ex), não
    na do pagamento. O que falta na tabela não entra na renda nem volta ao capital:
    a queda de preço dele fica em ``cap``.
    """
    fs = fins[fins >= t][:meses + 1]
    if not len(fs) or fs[0] != t:
        raise ValueError(f"{t.date()} não é último pregão de mês encerrado")
    papeis = [d.ids.get(i, i) for i in papeis]
    faltam = [i for i in papeis if i not in d.r.columns]
    if faltam:
        raise ValueError(f"papel da carteira fora do painel: {faltam}")
    T = (1 + d.r[papeis].fillna(0)).cumprod().reindex(fs)
    rm = T / T.shift(1) - 1
    # quem gasta: a posição vale preço × ações, e o provento cai sobre as ações da véspera.
    # Sai do preço, não de ``r``: ``r`` traz também o provento estimado e a cisão.
    K = d.K[papeis]
    so_preco = (d.p[papeis] * K).ffill()
    provento = (d.renda[papeis] * K.shift(1)).where(d.r[papeis].notna()).fillna(0.0)
    G = so_preco.reindex(fs)
    custo = CUSTO if papeis else 0.0
    v = np.full(len(papeis), 1 / len(papeis)) * (1 - custo) if papeis else np.ones(1)
    g = v.copy()                                # a carteira de quem gasta
    antes, antes_g, linhas = 1.0, 1.0, []
    for h in range(1, len(fs)):
        cdi = d.cdi(fs[h - 1], fs[h])
        if cdi is None:
            break
        vistos = d.p.loc[(d.p.index >= fs[h] - pd.Timedelta(days=DIAS_SEM_PRECO))
                         & (d.p.index <= fs[h]), papeis].notna().any().to_numpy()
        x = np.where(vistos, rm.iloc[h].to_numpy(dtype=float), cdi) if papeis else np.array([cdi])
        no_mes = (provento.index > fs[h - 1]) & (provento.index <= fs[h])
        renda, xg = 0.0, x
        if papeis:
            pago = (provento.loc[no_mes].sum() / G.iloc[h - 1]).to_numpy(dtype=float)
            renda = float((g * np.where(vistos, np.nan_to_num(pago), 0.0)).sum()) / antes_g
            xg = np.where(vistos, (G.iloc[h] / G.iloc[h - 1] - 1).to_numpy(dtype=float), cdi)
        v, g = v * (1 + np.nan_to_num(x)), g * (1 + np.nan_to_num(xg))
        saida_custo = 1 - custo if h == meses else 1
        total, total_g = v.sum() * saida_custo, g.sum() * saida_custo
        linhas.append({"ini": fs[h - 1], "fim": fs[h], "ret": total / antes - 1, "cdi": cdi,
                       "renda": renda, "cap": total_g / antes_g - 1})
        antes, antes_g = total, total_g
    saida = pd.DataFrame(linhas, columns=["ini", "fim", "ret", "cdi", "renda", "cap"])
    saida.attrs["pesos"] = dict(zip(papeis, (v / v.sum()).tolist()))
    return saida


def renda_gasta(meses: list[dict], inicial: float) -> dict | None:
    """Quem gasta os proventos: quanto teve de provento, por ano, e com que capital ficou.

    ``por_ano`` só traz ano com os 12 meses medidos, e ``quedas`` conta os anos
    fechados que pagaram menos que o anterior. Mês sem renda medida: ``None``.
    """
    if not meses or any(m.get("renda") is None or m.get("cap") is None for m in meses):
        return None
    capital, total, anos = float(inicial), 0.0, {}
    for m in meses:
        pago = capital * m["renda"]
        capital *= 1 + m["cap"]
        total += pago
        anos.setdefault(int(str(m["fim"])[:4]), []).append(pago)
    por_ano = {a: sum(v) for a, v in sorted(anos.items()) if len(v) == 12}
    v = list(por_ano.values())
    return {"total": total, "capital": capital, "por_ano": por_ano,
            "quedas": sum(b < a for a, b in zip(v, v[1:]))}


# ── C5 ───────────────────────────────────────────────────────────────────────

@dataclass
class Opcoes:
    """Pregões de opções de ações: data, opcao, u (id), call, med, neg, vol, strike, venc."""
    df: pd.DataFrame

    def __post_init__(self):
        self.df = self.df[self.df["call"] & self.df["u"].notna()]

    def vencimentos(self, t: pd.Timestamp) -> pd.Series:
        """Vencimento mensal de maior giro até ``t``, por mês, até o mês seguinte."""
        x = self.df[self.df["data"] <= t]
        g = x.groupby("venc")["vol"].sum()
        g = g[g.index.to_period("M") <= t.to_period("M") + 1]
        return g.groupby(g.index.to_period("M")).idxmax()

    def giro(self, t: pd.Timestamp, dias: pd.DatetimeIndex) -> pd.Series:
        """Volume em 60 pregões, só dos vencimentos mensais."""
        dd = dias[dias <= t][-60:]
        x = self.df[self.df["data"].isin(dd) & self.df["venc"].isin(self.vencimentos(t))]
        return x.groupby("u")["vol"].sum().sort_values(ascending=False)


def pregao(dias: pd.DatetimeIndex, t) -> pd.Timestamp:
    return dias[dias <= pd.Timestamp(t)][-1]


def formar_c5(d: Dados, o: Opcoes, t0: pd.Timestamp) -> dict | None:
    """Cesta e opções compradas em ``t0``. None: não há vencimento do mês seguinte."""
    mes = t0.to_period("M") + 1
    v = o.vencimentos(t0)
    if mes not in v.index:
        return None
    venc = v[mes]
    pf = d.p.loc[:t0].ffill(limit=PREGOES_SEM_PRECO_C5).loc[t0]
    dy = dy_12m(d, 200, 10, True).loc[t0]
    giro = o.giro(t0, d.r.index)
    cesta = [u for u in giro.index if giro[u] > 0 and u in dy.index and dy[u] >= DY_C5
             and pd.notna(pf[u])][:N_C5]
    x = o.df[(o.df["data"] == t0) & (o.df["venc"] == venc) & (o.df["neg"] >= MIN_NEGOCIOS)]
    itens = []
    for u in cesta:
        g = x[x["u"] == u]
        m = g["strike"] / pf[u]
        g = g[(m >= 0.97) & (m <= 1.03)]
        item = {"papel": u, "preco": float(pf[u]), "opcao": None}
        if len(g):
            e = g.iloc[int(np.argmin(np.abs(g["strike"] / pf[u] - 1.0)))]
            item |= {"opcao": str(e["opcao"]), "strike": float(e["strike"]),
                     "premio": float(e["med"]) * AGIO_C5}
        itens.append(item)
    return {"venc": venc, "itens": itens if len(cesta) >= MIN_C5 else []}


def saltos_sem_evento(d: Dados) -> pd.DataFrame:
    """Dias em que o motor de preços parou a posição por não explicar o salto.

    Neles o retorno é vazio e ``k`` é só preço anterior ÷ preço do dia. Não é
    desdobramento nem bonificação.
    """
    return d.r.isna() & ((d.k - 1.0).abs() > 1e-9)


def liquidar_c5(d: Dados, o: Opcoes, itens: list[dict], t0: pd.Timestamp,
                t1: pd.Timestamp, venc: pd.Timestamp) -> tuple[float, list[dict]]:
    """Ganho bruto das opções sobre o valor da carteira, e o detalhe por papel.

    Papel com salto de preço sem evento no ciclo, ou sem preço recente no
    vencimento, não tem como ser apurado: conta o prêmio perdido (a leitura mais
    severa) e sai marcado para conferência.
    """
    det, soma = [], 0.0
    parado = saltos_sem_evento(d)
    parado = parado.loc[(parado.index > t0) & (parado.index <= t1)].any()
    pf = d.p.loc[:t1].ffill(limit=PREGOES_SEM_PRECO_C5).loc[t1]
    for it in itens:
        if not it["opcao"]:
            continue
        u = d.ids.get(it["papel"], it["papel"])
        marcas = {k: True for k, sim in (("salto_sem_evento", parado[u]),
                                         ("sem_preco_no_vencimento", pd.isna(pf[u]))) if sim}
        if marcas:
            g = -it["premio"] / it["preco"]
            soma += g
            det.append({"papel": it["papel"], "opcao": it["opcao"],
                        "preco_fim": None if pd.isna(pf[u]) else float(pf[u]),
                        "strike_fim": None, "ganho": g, **marcas})
            continue
        x = o.df[(o.df["opcao"] == it["opcao"]) & (o.df["venc"] == venc) & (o.df["data"] <= t1)]
        # o preço de exercício do arquivo já vem ajustado até o último negócio;
        # dali ao vencimento, desconta os proventos e eventos de ações
        if len(x):
            e = x.sort_values("data").iloc[-1]
            a, ks = e["data"], float(e["strike"])
        else:
            a, ks = t0, it["strike"]
        for t in d.r.index[(d.r.index > a) & (d.r.index <= t1)]:
            ks = (ks - d.renda.at[t, u]) / d.k.at[t, u]
        s1 = float(pf[u])
        kk = float(d.k.loc[(d.k.index > t0) & (d.k.index <= t1), u].prod())
        pago = max(0.0, s1 - ks) * kk
        exercicio = s1 * kk * CUSTO_EXERCICIO if pago > 0 else 0.0   # nas ações de depois do evento
        g = (pago - it["premio"] - exercicio) / it["preco"]
        soma += g
        det.append({"papel": it["papel"], "opcao": it["opcao"], "preco_fim": s1,
                    "strike_fim": ks, "ganho": g})
    return (soma / len(itens) * FRACAO_C5 if itens else 0.0), det


def imposto_c5(brutos: list[float], cdis: list[float]) -> list[float]:
    """Ganho líquido de 15%, compensando prejuízo de ciclos anteriores.

    ``brutos`` e ``cdis`` são frações da carteira no começo de cada ciclo. O
    prejuízo é levado adiante em dinheiro, porque a carteira muda de tamanho.
    """
    capital, saldo, out = 1.0, 0.0, []
    for z, cdi in zip(brutos, cdis, strict=True):
        saldo += capital * z
        liq = z - IR_C5 * max(saldo, 0.0) / capital
        saldo = min(saldo, 0.0)
        capital *= 1 + cdi + liq
        out.append(liq)
    return out


def saltos(d: Dados, papeis, desde, ate=None) -> list[dict]:
    """Movimento diário grande demais em papel da carteira: conferir antes de crer.

    Olha de ``desde`` (exclusivo) a ``ate`` (inclusivo), o tempo em que a
    carteira ficou guardada; sem ``ate``, vai até o último pregão.
    """
    cols = [i for i in dict.fromkeys(d.ids.get(p, p) for p in papeis) if i in d.r.columns]
    r = d.r.mask(saltos_sem_evento(d), 1.0 / d.k - 1.0)     # o salto que o motor parou
    na_carteira = r.index > pd.Timestamp(desde)
    if ate is not None:
        na_carteira &= r.index <= pd.Timestamp(ate)
    x = r.loc[na_carteira, cols].stack()
    x = x[x.abs() > SALTO_SUSPEITO]
    return [{"papel": i, "data": str(t.date()), "ret": round(float(v), 4)} for (t, i), v in x.items()]
