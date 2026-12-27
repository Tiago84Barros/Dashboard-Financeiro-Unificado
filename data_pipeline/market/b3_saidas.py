"""
data_pipeline/market/b3_saidas.py
Reconstrução point-in-time das empresas que SAÍRAM da B3 — núcleo PURO.

Por que existe: o backtest da seleção B3 partia do universo de hoje. Quem foi
comprada, fechou capital ou quebrou nunca entrava na reconstrução histórica, e
o retorno medido era o de uma amostra 100% sobrevivente (o mesmo defeito que o
módulo dos EUA já corrigiu com o painel PIT). Aqui ficam as funções que
transformam as duas fontes públicas que JÁ estão em disco — o COTAHIST da B3
(preço bruto diário, armazém local) e a DFP da CVM (demonstrações anuais,
cache em data/cache/cvm/dfp) — em preço mensal de retorno total, volume mensal
e múltiplos anuais no mesmo formato do painel das empresas vivas.

Nada aqui acessa rede ou banco. O gerador (scripts/gerar_b3_saidas.py) lê as
fontes e grava data/b3_saidas.json; o leitor (core/b3_saidas.py) injeta no
backtest.

Convenções declaradas (e herdadas pelas limitações do JSON):
  - available_at = DT_RECEB da PRIMEIRA versão da DFP (quando o mercado a viu).
    Os valores, porém, são os da ÚLTIMA versão — o arquivo de dados abertos só
    traz a mais recente. Reapresentação posterior é um look-ahead brando.
  - Ações em circulação por ano = lucro dos controladores / LPA básico. O LPA
    vem com duas casas; abaixo de |0,05| o erro de arredondamento passa de 10%
    e o ano herda a estimativa do vizinho válido mais próximo.
  - LPA informado por LOTE DE MIL ações (DFPs antigas de algumas companhias)
    dá ações mil vezes menores; o ano que fica ~3 décadas abaixo da mediana
    das próprias estimativas é multiplicado por mil (corrigir_lote_de_mil).
  - Desdobramento/grupamento: detectado no salto do preço bruto e confirmado
    pela variação das ações estimadas entre as DFPs vizinhas. A marcação
    "ex" que a B3 imprime na especificação do papel (EG grupamento, EB
    bonificação/desdobramento) basta para aceitar o evento sem DFP — inclusive
    a bonificação de 20%, que mexe no preço menos que a faixa de candidatos.
  - Restituição de capital (ER) e cisão (EC) NÃO são desdobramento: o valor
    saiu para o acionista. Entram no retorno total como distribuição
    reinvestida no fechamento do dia ex, medida pela queda do preço contra o
    fechamento anterior (na mesma unidade). Sem a marcação da B3 não há como
    separar distribuição de perda, e a queda fica como observada.
  - Dividendos: o total pago no ano (DFC) dividido pelas ações do ano, lançado
    em quatro parcelas trimestrais. Dividendo do ano da saída não é capturado.
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from dataclasses import dataclass, field

import pandas as pd

from data_pipeline.market.metrics import compute_snapshot

# Fatores "redondos" de desdobramento/grupamento praticados na B3.
FATORES_REDONDOS = (2, 3, 4, 5, 6, 8, 10, 20, 25, 30, 40, 50, 100, 200, 1000)
# Bonificações (ações novas por antiga) quando a B3 marca EB. Até 50%: acima disso o
# salto se confunde com o desdobramento 1:2 (BRML3 2010 caiu a 0,507 e virava 1,95).
BONIFICACOES = tuple(round(1.0 + 0.05 * i, 2) for i in range(1, 11))
TOL_MARCADOR = 0.10      # distância máxima entre o salto do preço e o fator marcado
QUEDA_MINIMA = 0.03      # queda no dia ex abaixo disso não separa distribuição de ruído
LOTE_DE_MIL = (-2.5, 1.5)  # décadas abaixo da mediana / tolerância após ×1000
_ESCALA = {"MIL": 1000.0, "UNIDADE": 1.0}
LPA_MINIMO = 0.05


# --------------------------------------------------------------------------
# DFP
# --------------------------------------------------------------------------
@dataclass
class DemonstracaoAnual:
    cd_cvm: int
    ano: int
    available_at: pd.Timestamp
    consolidado: bool
    # (CD_CONTA) -> (DS_CONTA, valor em R$)
    contas: dict[str, tuple[str, float]] = field(default_factory=dict)


def _ler_csv(z: zipfile.ZipFile, nome: str) -> pd.DataFrame | None:
    if nome not in z.namelist():
        return None
    return pd.read_csv(z.open(nome), sep=";", encoding="latin1", dtype=str)


def ler_dfp(zip_bytes: bytes, ano: int, cds: set[int]) -> dict[int, DemonstracaoAnual]:
    """Extrai BPA/BPP/DRE/DFC do exercício ``ano`` para os códigos CVM pedidos.

    Prefere o consolidado quando a companhia publicou DRE consolidada.
    """
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    cab = _ler_csv(z, f"dfp_cia_aberta_{ano}.csv")
    if cab is None:
        return {}
    cab["cd"] = pd.to_numeric(cab["CD_CVM"], errors="coerce")
    cab = cab[cab["cd"].isin(cds)].copy()
    if cab.empty:
        return {}
    cab["versao"] = pd.to_numeric(cab["VERSAO"], errors="coerce")
    cab["receb"] = pd.to_datetime(cab["DT_RECEB"], errors="coerce")
    primeira = cab.sort_values("versao").groupby("cd")["receb"].first()

    out: dict[int, DemonstracaoAnual] = {}
    for escopo in ("con", "ind"):
        dre = _ler_csv(z, f"dfp_cia_aberta_DRE_{escopo}_{ano}.csv")
        if dre is None:
            continue
        dre["cd"] = pd.to_numeric(dre["CD_CVM"], errors="coerce")
        com_dre = set(dre.loc[dre["cd"].isin(cds), "cd"].dropna().astype(int)) - set(out)
        if not com_dre:
            continue
        for cd in com_dre:
            out[cd] = DemonstracaoAnual(
                cd_cvm=cd, ano=ano, available_at=primeira.get(cd, pd.NaT),
                consolidado=(escopo == "con"))
        partes = [dre]
        for dem in ("BPA", "BPP", "DFC_MD", "DFC_MI"):
            df = _ler_csv(z, f"dfp_cia_aberta_{dem}_{escopo}_{ano}.csv")
            if df is not None:
                df["cd"] = pd.to_numeric(df["CD_CVM"], errors="coerce")
                partes.append(df)
        for df in partes:
            df = df[df["cd"].isin(com_dre) & (df["ORDEM_EXERC"].str.upper() == "ÚLTIMO")]
            for r in df.itertuples(index=False):
                conta = str(r.CD_CONTA)
                try:
                    v = float(r.VL_CONTA)
                except (TypeError, ValueError):
                    continue
                # LPA (3.99.x) é por ação: a escala da planilha não se aplica.
                if not conta.startswith("3.99"):
                    v *= _ESCALA.get(str(r.ESCALA_MOEDA).upper(), 1.0)
                out[int(r.cd)].contas.setdefault(conta, (str(r.DS_CONTA), v))
    return out


def _v(contas: dict, codigo: str) -> float | None:
    x = contas.get(codigo)
    return None if x is None else x[1]


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return s


def _eh_divida(ds: str) -> bool:
    d = _norm(ds)
    return "emprestimo" in d or "financiamento" in d or "debenture" in d


def dividendos_pagos(contas: dict) -> float | None:
    """Dividendos + JCP pagos no ano (valor positivo), das linhas 6.03.xx.

    Só as linhas mais rasas que casam: a subconta de uma linha já contada não
    entra de novo. Recebidos, a pagar, de não controladores e empréstimos
    ficam fora.
    """
    casam = []
    for cod, (ds, v) in contas.items():
        if not cod.startswith("6.03.") or v is None or v >= 0:
            continue
        d = _norm(ds)
        if not ("dividend" in d or "juros sobre" in d or "jcp" in d):
            continue
        if any(x in d for x in ("recebid", "a pagar", "nao controlador", "emprestimo")):
            continue
        casam.append(cod)
    rasas = [c for c in casam if not any(c != o and c.startswith(o + ".") for o in casam)]
    if not rasas:
        return None
    return float(-sum(contas[c][1] for c in rasas))


# Sufixo do código de negociação -> rótulos da classe no LPA da DFP, em ordem de preferência.
_CLASSE_LPA = {"3": ("ON",), "4": ("PN", "PNA"), "5": ("PNA", "PN"), "6": ("PNB", "PN")}


def lpa_da_classe(contas: dict, classe: str, *, manter_zero: bool = False) -> float | None:
    """LPA básico da classe negociada (3.99.01.xx).

    Tem de ser a classe do código: com direitos econômicos desiguais o lucro
    dividido pelo LPA de OUTRA classe conta ações na unidade errada. A GOL
    paga à PN 35 vezes o que paga à ON; lucro/LPA_ON dava um valor de mercado
    de R$ 265 bi em 2010. Lucro/LPA_PN dá as ações em "equivalentes PN", que
    é exatamente a unidade do preço de GOLL4.

    Por padrão um LPA zero conta como ausente: quem usa o LPA para derivar
    ações (lucro/LPA) não pode dividir por zero. ``manter_zero=True`` devolve o
    zero informado, para quem compara o número em si (a medição brapi x CVM).
    """
    rotulos = _CLASSE_LPA.get(classe)
    if not rotulos:
        return None
    por_rotulo = {}
    for cod, (ds, v) in contas.items():
        if cod.startswith("3.99.01.") and (v is not None if manter_zero else v):
            por_rotulo.setdefault(ds.strip().upper(), v)
    for r in rotulos:
        if r in por_rotulo:
            return por_rotulo[r]
    return None


# --------------------------------------------------------------------------
# Plano de contas: comercial, bancos e seguradoras
# --------------------------------------------------------------------------
# Os códigos mudam com o plano. Nas empresas comerciais o PL é o 2.03, o EBIT
# o 3.05 e o lucro o 3.11. Nos bancos, o PL fica em 2.07 (plano do Banco do
# Brasil) ou 2.08 (plano do Itaú), o 3.05 já é o resultado antes dos tributos
# e o lucro fica em 3.11 ou 3.09; no plano antigo das financeiras, o PL fica
# em 2.05, o resultado antes da tributação em 3.07 e o lucro em 3.13. Nas seguradoras, o EBIT fica em 3.07 e o
# lucro em 3.13. Por isso as contas são achadas pela descrição, no primeiro
# nível, e o código fixo só vale na falta dela.
def _conta_de_topo(contas: dict, grupo: str, casa) -> str | None:
    """Primeira conta de primeiro nível do grupo ("2" ou "3"), na ordem dos
    códigos, cuja descrição normalizada satisfaz ``casa``."""
    topo = sorted((cod for cod in contas
                   if cod.startswith(grupo + ".") and cod.count(".") == 1 and cod != "3.99"),
                  key=lambda cod: int(cod.split(".")[1]))
    return next((cod for cod in topo if casa(_norm(contas[cod][0]))), None)


def _filha(contas: dict, pai: str, casa) -> str | None:
    """Subconta direta de ``pai`` cuja descrição normalizada satisfaz ``casa``."""
    return next((cod for cod in sorted(contas)
                 if cod.startswith(pai + ".") and cod.count(".") == pai.count(".") + 1
                 and casa(_norm(contas[cod][0]))), None)


def _do_controlador(ds: str) -> bool:
    return "controlador" in ds and "nao controlador" not in ds


def _parcela_da_controladora(contas: dict, total: str) -> float | None:
    """A subconta dos controladores de ``total``, com o sinal que fecha a conta.

    Há companhia que preenche a subconta com o sinal contrário ao do total
    (prejuízo de 100 com +100 atribuído aos controladores). O sinal só é
    invertido quando controladores e não controladores não somam o total como
    vieram e somam com os controladores invertidos; a parcela dos não
    controladores também pode ter vindo trocada. Lucro dos controladores com
    prejuízo total é legítimo quando os não controladores explicam a
    diferença, e o que não fecha de jeito nenhum fica como veio."""
    ctrl = _v(contas, _filha(contas, total, _do_controlador))
    ni = _v(contas, total)
    if not ctrl or not ni:
        return ctrl
    nao = _v(contas, _filha(contas, total, lambda d: "nao controlador" in d)) or 0.0
    folga = abs(ni) * 1e-4      # arredondamento da companhia

    def fecha(x: float) -> bool:
        return min(abs(x + nao - ni), abs(x - nao - ni)) <= folga

    return -ctrl if fecha(-ctrl) and not fecha(ctrl) else ctrl


def _lucro_dos_controladores(dem: DemonstracaoAnual) -> float | None:
    """Lucro do exercício atribuído aos controladores (3.11.01 no plano
    comercial, 3.09.01 nos bancos do plano do Itaú, 3.13.01 nas seguradoras).
    Na demonstração individual, ou com a subconta em 0 (conta não informada,
    não lucro zero), vale o lucro do período inteiro. O sinal da subconta é
    conferido com o total (``_parcela_da_controladora``)."""
    c = dem.contas
    total = _conta_de_topo(c, "3", lambda d: "do periodo" in d and ("lucro" in d or "prejuizo" in d)
                           and "antes" not in d) or "3.11"
    ni_total = _v(c, total)
    ni_ctrl = _parcela_da_controladora(c, total) if dem.consolidado else None
    return ni_ctrl if ni_ctrl else ni_total


def _pl_dos_controladores(dem: DemonstracaoAnual) -> float | None:
    """PL dos controladores: o PL consolidado (2.03, 2.07 ou 2.08, conforme o
    plano) menos a participação dos não controladores, ou a subconta do
    controlador quando a DFP a traz (plano do Banco do Brasil)."""
    c = dem.contas
    pl = _conta_de_topo(c, "2", lambda d: "patrimonio liquido" in d) or "2.03"
    eq = _v(c, pl)
    if eq is None or not dem.consolidado:
        return eq
    ctrl = _parcela_da_controladora(c, pl)
    if ctrl:
        return ctrl
    nao = _filha(c, pl, lambda d: "nao controlador" in d)
    return eq - _v(c, nao) if nao else eq


def _conta_do_ebit(contas: dict) -> str:
    """O resultado antes do resultado financeiro e dos tributos (3.05 no plano
    comercial, 3.07 nas seguradoras). Banco não tem essa linha: o EBIT dele é
    o resultado antes dos tributos, a convenção dos sites e da brapi."""
    return (_conta_de_topo(contas, "3", lambda d: "antes do resultado financeiro" in d)
            or _conta_de_topo(contas, "3", lambda d: "antes dos tributos" in d or "antes tributacao" in d)
            or "3.05")


def _circulante(contas: dict, cod: str) -> bool:
    x = contas.get(cod)
    return x is not None and "circulante" in _norm(x[0])


def fundamentos(dem: DemonstracaoAnual, classe: str = "3") -> dict:
    """Insumos anuais no vocabulário de ``compute_snapshot`` (valores em R$).

    ``classe`` é o sufixo do código negociado ("3" ON, "4" PN, ...).
    """
    c = dem.contas
    ni = _lucro_dos_controladores(dem)
    eq = _pl_dos_controladores(dem)

    cash = sum(x for x in (_v(c, "1.01.01"), _v(c, "1.01.02")) if x is not None) \
        if (_v(c, "1.01.01") is not None or _v(c, "1.01.02") is not None) else None
    gd = None
    for cod in ("2.01.04", "2.02.01"):
        x = c.get(cod)
        if x is not None and _eh_divida(x[0]):
            gd = (gd or 0.0) + x[1]

    eps = lpa_da_classe(c, classe)

    return {
        "net_income": ni,
        "revenue": _v(c, "3.01"),
        "ebit": _v(c, _conta_do_ebit(c)),
        "total_assets": _v(c, "1"),
        "equity": eq,
        "cash": cash,
        "gross_debt": gd,
        "net_debt": (gd - (cash or 0.0)) if gd is not None else None,
        "fco": _v(c, "6.01"),
        # banco não tem circulante: 1.01 é caixa e 2.01, passivos a valor justo
        "current_assets": _v(c, "1.01") if _circulante(c, "1.01") else None,
        "current_liabilities": _v(c, "2.01") if _circulante(c, "2.01") else None,
        "dividendos_pagos": dividendos_pagos(c),
        "lpa": eps,
    }


# --------------------------------------------------------------------------
# Ações em circulação e eventos de capital
# --------------------------------------------------------------------------
def corrigir_lote_de_mil(acoes: dict[int, float]) -> tuple[dict[int, float], list[int]]:
    """Desfaz o LPA informado por lote de mil ações.

    A ENBR3 reportou o LPA de 2010–2011 em R$ por mil ações: lucro/LPA dava
    6 milhões de ações em vez de 6 bilhões e o DPS saía mil vezes maior — o
    índice de retorno total multiplicava por 17 a cada trimestre. Um ano a
    2,5 décadas ou mais abaixo da mediana, que volta para perto dela (±1,5
    década) quando multiplicado por mil, é corrigido. Uma queda de 100× (um
    grupamento 100:1 de verdade) fica a 2 décadas e não é tocada.
    """
    if len(acoes) < 3:
        return dict(acoes), []
    med = float(pd.Series(list(acoes.values())).median())
    out, anos = dict(acoes), []
    for ano, n in sorted(acoes.items()):
        if math.log10(n / med) <= LOTE_DE_MIL[0] and abs(math.log10(n * 1000 / med)) <= LOTE_DE_MIL[1]:
            out[ano] = n * 1000
            anos.append(ano)
    return out, anos


def acoes_estimadas(fund_por_ano: dict[int, dict]) -> dict[int, float]:
    """Ações por ano = lucro/LPA, na unidade vigente na data da DFP do ano.

    Anos com |LPA| < 0,05 não estimam (erro de arredondamento > 10%).
    """
    out = {}
    for ano, f in fund_por_ano.items():
        ni, lpa = f.get("net_income"), f.get("lpa")
        if ni is None or lpa is None or abs(lpa) < LPA_MINIMO:
            continue
        n = ni / lpa
        if n > 0:
            out[ano] = n
    return out


def _fator_redondo(k: float, tol: float) -> float | None:
    for f in FATORES_REDONDOS:
        for alvo in (float(f), 1.0 / f):
            if abs(k / alvo - 1.0) <= tol:
                return alvo
    return None


_MARCA_EX = re.compile(r"^\*?E([A-Z]{1,3})$")


def marcador_b3(especificacao: str | None) -> str:
    """Letras da marcação "ex" na especificação do COTAHIST ("ON  ERC NM" -> "RC").

    D dividendo, J juros sobre capital, S subscrição, B bonificação ou
    desdobramento, G grupamento, R restituição de capital, C cisão.
    """
    if not especificacao:
        return ""
    for tok in str(especificacao).split():
        m = _MARCA_EX.match(tok)
        if m:
            return m.group(1)
    return ""


@dataclass
class EventoCapital:
    data: pd.Timestamp      # primeiro pregão na nova base
    fator: float            # ações novas por ação antiga (2 = desdobra 1:2; 0.1 = grupa 10:1)
    status: str             # "confirmado" | "marcador_b3" | "so_preco"


@dataclass
class Distribuicao:
    data: pd.Timestamp      # dia ex
    valor: float            # R$ por ação na unidade do próprio dia ex
    fracao: float           # valor / fechamento do dia ex (reinvestido nele)
    tipo: str               # "restituicao" | "cisao"


def _primeiros_dias_de_marca(p: pd.Series, marcadores: pd.Series | None) -> pd.Series:
    """Marca alinhada ao pregão, só no primeiro dia de cada sequência ("" no resto)."""
    if marcadores is None:
        return pd.Series("", index=p.index)
    m = marcadores.reindex(p.index).fillna("").astype(str)
    return m.where(m != m.shift(1).fillna(""), "")


def _candidatos(marca: str) -> list[float]:
    if "G" in marca:
        return [1.0 / f for f in FATORES_REDONDOS]
    return [float(f) for f in FATORES_REDONDOS] + list(BONIFICACOES)


def detectar_eventos(precos: pd.Series, acoes: dict[int, float],
                     available_at: dict[int, pd.Timestamp],
                     marcadores: pd.Series | None = None) -> list[EventoCapital]:
    """Desdobramentos/grupamentos no preço bruto diário (índice = pregão).

    Candidato: variação diária fora de [0,6; 1,7] que persiste (mediana dos 5
    pregões seguintes contra a dos 5 anteriores dentro de 20% do salto) e cujo
    fator fica a 12% de um fator redondo. Confirmado quando as ações estimadas
    nas DFPs que cercam o evento variam pelo mesmo fator (±25%). Sem DFP para
    confirmar, só aceita o fator a 3% de um redondo.

    ``marcadores`` (letras de ``marcador_b3`` por pregão) muda duas coisas:
      - dia marcado G ou B entra mesmo dentro da faixa (bonificação de 20%) e
        mesmo longe de 3% do redondo: o fator é o candidato mais próximo do
        salto (a 10%) — ou, havendo DFP dos dois lados, o que as ações da DFP
        mostram (status "confirmado"); sem candidato, o próprio salto;
      - dia marcado R ou C sem G/B nunca é desdobramento: é distribuição
        (ver ``detectar_distribuicoes``). A ERC da BRPR3 caiu a 0,27× — a 9%
        de 1/4, que passaria por desdobramento.
    """
    p = precos.dropna().sort_index()
    p = p[p > 0]
    if len(p) < 12:
        return []
    marca = _primeiros_dias_de_marca(p, marcadores)
    r = p / p.shift(1)

    def razao_dfp(data):
        # ações da DFP publicada logo depois do evento / logo antes
        antes_dfp = [a for a, d in available_at.items() if a in acoes and pd.notna(d) and d < data]
        depois_dfp = [a for a, d in available_at.items() if a in acoes and pd.notna(d) and d >= data]
        if not (antes_dfp and depois_dfp):
            return None
        return acoes[min(depois_dfp)] / acoes[max(antes_dfp)]

    ev = []
    for i in range(5, len(p) - 5):
        ri = r.iloc[i]
        mi = marca.iloc[i]
        tem_split = "G" in mi or "B" in mi
        if not tem_split and ("R" in mi or "C" in mi):
            continue
        if not tem_split and not (ri < 0.6 or ri > 1.7):
            continue
        antes = p.iloc[i - 5:i].median()
        depois = p.iloc[i:i + 5].median()
        persist = depois / antes
        if abs(persist / ri - 1.0) > 0.20:
            continue
        data = p.index[i]
        rz = razao_dfp(data)
        if tem_split:
            # o salto do dia e o persistente erram por lados diferentes (pregão
            # ralo logo após o grupamento): candidato perto de qualquer um vale,
            # e sem DFP vence o mais perto da média dos dois.
            k_dia, k_pers = 1.0 / ri, 1.0 / persist
            k_preco = math.sqrt(k_dia * k_pers)
            if abs(k_preco - 1.0) < 0.04:
                continue
            cands = sorted((c for c in _candidatos(mi)
                            if min(abs(math.log(c / k_dia)), abs(math.log(c / k_pers))) <= TOL_MARCADOR),
                           key=lambda c: abs(math.log(c / k_preco)))
            k, status = None, "marcador_b3"
            if cands and rz is not None:
                c = min(cands, key=lambda c: abs(math.log(rz / c)))
                if abs(rz / c - 1.0) <= (0.05 if 0.5 < c < 2.0 else 0.25):
                    k, status = c, "confirmado"
            if k is None:
                k = cands[0] if cands else round(k_preco, 4)
            ev.append(EventoCapital(pd.Timestamp(data), float(k), status))
            continue
        k_bruto = 1.0 / persist
        k = _fator_redondo(k_bruto, 0.12)
        if k is None:
            continue
        status = None
        if rz is not None and abs(rz / k - 1.0) <= 0.25:
            status = "confirmado"
        if status is None and _fator_redondo(k_bruto, 0.03) is not None:
            status = "so_preco"
        if status:
            ev.append(EventoCapital(pd.Timestamp(data), float(k), status))
    return ev


def detectar_distribuicoes(precos: pd.Series, marcadores: pd.Series | None,
                           eventos: list[EventoCapital]) -> list[Distribuicao]:
    """Restituições de capital (R) e cisões (C) no primeiro dia da marcação.

    Referência = fechamento anterior levado à unidade do dia (÷ fator do
    desdobramento/grupamento do mesmo dia). A distribuição é a queda contra
    a referência, desde que passe de 3% no dia e na mediana dos 5 pregões
    seguintes (um fechamento errado isolado não vira provento).
    """
    p = precos.dropna().sort_index()
    p = p[p > 0]
    if p.empty or marcadores is None:
        return []
    marca = _primeiros_dias_de_marca(p, marcadores)
    out = []
    for i in range(1, len(p)):
        mi = marca.iloc[i]
        if not ("R" in mi or "C" in mi):
            continue
        data = p.index[i]
        f = 1.0
        for e in eventos:
            if e.data == data:
                f *= e.fator
        ref = float(p.iloc[i - 1]) / f
        pt = float(p.iloc[i])
        depois = float(p.iloc[i:i + 5].median())
        if 1.0 - pt / ref < QUEDA_MINIMA or 1.0 - depois / ref < QUEDA_MINIMA:
            continue
        out.append(Distribuicao(pd.Timestamp(data), ref - pt, (ref - pt) / pt,
                                "restituicao" if "R" in mi else "cisao"))
    return out


def fator_acumulado(eventos: list[EventoCapital], depois_de: pd.Timestamp,
                    ate: pd.Timestamp | None = None) -> float:
    """Π fatores dos eventos com data em (depois_de, ate]."""
    f = 1.0
    for e in eventos:
        if e.data > depois_de and (ate is None or e.data <= ate):
            f *= e.fator
    return f


def preco_ajustado(precos: pd.Series, eventos: list[EventoCapital]) -> pd.Series:
    """Preço bruto na unidade FINAL (a do último pregão)."""
    p = precos.dropna().sort_index().astype(float)
    if not eventos:
        return p
    div = pd.Series(1.0, index=p.index)
    for e in eventos:
        div[p.index < e.data] *= e.fator
    return p / div


# --------------------------------------------------------------------------
# Séries mensais
# --------------------------------------------------------------------------
def retorno_total_mensal(precos: pd.Series, eventos: list[EventoCapital],
                         dps_final_por_ano: dict[int, float],
                         distribuicoes: list[Distribuicao] = ()) -> pd.Series:
    """Série mensal (fim de mês) de retorno total na unidade final.

    TR_m = TR_{m-1} × (P_m + D_m) / P_{m-1} × Π(1 + fração), com D_m = DPS do
    ano / 4 lançado em mar/jun/set/dez até o mês do último pregão e uma
    fração por restituição/cisão do mês (reinvestida no fechamento do dia ex,
    o que dispensa converter a unidade).
    """
    adj = preco_ajustado(precos, eventos)
    if adj.empty:
        return adj
    mensal = adj.groupby(adj.index.to_period("M")).last()
    tr = []
    ant_p = None
    ant_tr = None
    for per, p in mensal.items():
        if ant_p is None:
            ant_tr = float(p)
        else:
            d = 0.0
            if per.month in (3, 6, 9, 12):
                d = dps_final_por_ano.get(per.year, 0.0) / 4.0
            ant_tr = ant_tr * (float(p) + d) / ant_p
            for x in distribuicoes:
                if x.data.to_period("M") == per:
                    ant_tr *= 1.0 + x.fracao
        ant_p = float(p)
        tr.append(ant_tr)
    return pd.Series(tr, index=mensal.index)


def saltos_residuais(tr: pd.Series, limite: float = 3.0) -> list[dict]:
    """Meses em que o índice multiplica por mais de ``limite`` ou divide por mais."""
    r = (tr / tr.shift(1)).dropna()
    return [{"mes": str(per), "razao": float(v)} for per, v in r.items()
            if v > limite or v < 1.0 / limite]


def volume_mensal(volume_diario: pd.Series) -> pd.Series:
    v = volume_diario.dropna().sort_index()
    return v.groupby(v.index.to_period("M")).sum()


# --------------------------------------------------------------------------
# Múltiplos anuais
# --------------------------------------------------------------------------
def multiplos_anuais(precos: pd.Series, eventos: list[EventoCapital],
                     fund_por_ano: dict[int, dict], acoes: dict[int, float],
                     available_at: dict[int, pd.Timestamp]) -> list[dict]:
    """Uma linha por ano com DFP: múltiplos de ``compute_snapshot`` + valor de mercado.

    Valor de mercado em 31/12 = preço bruto de fechamento × ações naquela
    data. As ações da DFP estão na unidade da data de entrega; eventos entre
    31/12 e a entrega são desfeitos. Ano sem estimativa própria herda a do
    vizinho válido mais próximo, convertida pelos eventos no intervalo.
    """
    p = precos.dropna().sort_index()
    if p.empty:
        return []
    ultimo = p.index.max()
    anos_validos = sorted(acoes)
    linhas = []
    for ano in sorted(fund_por_ano):
        f = fund_por_ano[ano]
        fim = pd.Timestamp(ano, 12, 31)
        janela = p[(p.index <= fim) & (p.index > fim - pd.Timedelta(days=10))]
        if janela.empty or ultimo < fim - pd.Timedelta(days=10):
            continue
        preco = float(janela.iloc[-1])
        n_dec = None
        if anos_validos:
            base = min(anos_validos, key=lambda a: (abs(a - ano), a))
            d_base = available_at.get(base)
            if d_base is not None and pd.notna(d_base):
                n = acoes[base]
                if d_base > fim:
                    n /= fator_acumulado(eventos, fim, d_base)
                else:
                    n *= fator_acumulado(eventos, d_base, fim)
                n_dec = n
        mc = preco * n_dec if n_dec else None
        insumos = {k: f.get(k) for k in (
            "net_income", "revenue", "ebit", "total_assets", "equity", "cash",
            "gross_debt", "net_debt", "fco", "current_assets", "current_liabilities")}
        insumos["market_cap"] = mc
        # DY = dividendos/valor de mercado e Payout = dividendos/lucro, em
        # totais: o quociente é o mesmo da base por ação e dispensa a conversão.
        dv = f.get("dividendos_pagos")
        insumos["div_ttm"] = dv if dv is not None else (0.0 if mc else None)
        insumos["price"] = mc
        insumos["eps"] = f.get("net_income")
        snap = compute_snapshot(insumos)
        linha = {"ano": ano,
                 "available_at": (available_at.get(ano).date().isoformat()
                                  if available_at.get(ano) is not None and pd.notna(available_at.get(ano))
                                  else None),
                 "valor_mercado": None if mc is None or not math.isfinite(mc) else round(mc, 0)}
        linha.update({k: v for k, (v, _m) in snap.items()})
        linhas.append(linha)
    return linhas


def dps_final_por_ano(fund_por_ano: dict[int, dict], acoes: dict[int, float],
                      available_at: dict[int, pd.Timestamp],
                      eventos: list[EventoCapital]) -> dict[int, float]:
    """Dividendo por ação do ano na unidade FINAL (a do preço ajustado)."""
    out = {}
    validos = sorted(acoes)
    if not validos:
        return out
    for ano, f in fund_por_ano.items():
        dv = f.get("dividendos_pagos")
        if not dv:
            continue
        base = min(validos, key=lambda a: (abs(a - ano), a))
        d = available_at.get(base)
        if d is None or pd.isna(d):
            continue
        n_final = acoes[base] * fator_acumulado(eventos, d)
        if n_final > 0:
            out[ano] = dv / n_final
    return out
