"""Acompanhamento em papel de sete modelos (sem dinheiro, sem banco, sem tela).

Protocolo registrado antes da primeira leitura no vault
(``metodologia_estudo_portfolios.md``, §10 item 5d, 21/12/2026). As regras moram
em ``core/ideias_papel.py`` e são as do estudo, sem mudança.

D1, C3 e C5 vêm do estudo de portfólios. Rota de valor (RV) e Nota por fatores
(NF) são modelos do app, acrescentados em 27/12/2026: foram os que melhor
juntaram valorização e dividendo crescente na comparação da B3. A lista deles
sai do motor da própria tela, até 10 dias antes da compra, e é gravada uma vez.

Lista do estudo (item 5d-quater, 30/12/2026): LF é a que a tela mostra, com
bancos, seguradoras e holdings; LE é a mesma sem eles. O par mede só essa troca.

Desde 28/12/2026 a página traz também a divisão 30/20/40/10 (item 5d-ter): a
Rota de valor já medida aqui, mais fundos de índice com preço oficial da B3 e a
Selic. A conta mora em ``core/estrategia/divisao_papel.py``.

* Só lê: o armazém local e, para a lista dos modelos do app, o banco da nuvem.
  Não grava em banco nenhum.
* Lê o dado **vivo** com as exclusões da versão congelada vigente: a base
  congelada para em 19/12/2026 e o papel começa depois.
* O registro (``registro.jsonl``) é só de acréscimo. Carteira formada não é
  refeita; resultado que muda por revisão de dado ganha uma linha ``revisao``, e
  o primeiro valor continua lá. Rodar de novo não duplica nada, e rodar depois
  de meses parado recupera o que faltou (com a marca ``atrasada``).

Uso::

    python scripts/acompanhar_ideias_papel.py            # confere, não grava
    python scripts/acompanhar_ideias_papel.py --gravar

O resultado traz números de estudo e vai para fora do repositório (vault).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core import ideias_papel as ip  # noqa: E402
from core.estrategia import divisao_papel as dp  # noqa: E402

LEITURAS = ("desajustar", "bruto")
NOME_LEITURA = {"desajustar": "provento alto", "bruto": "provento baixo"}
INICIO = pd.Timestamp("2026-12-30")       # último pregão de 2026: 1º mês medido é janeiro
ABERTURA = pd.Timestamp("2026-04-30")     # carteiras já em vigor quando o papel começa
MESES_GUARDADA = 12                       # a carteira de abril fica até abril seguinte
FIM_BASE = pd.Timestamp("2026-12-19")     # até aqui a base congelada já foi conferida
FOLGA_REGISTRO = 10                       # dias; depois disso a carteira sai "atrasada"
TOLERANCIA = 1e-4                         # diferença que vira linha de revisão
REFS = ("BOVA11", "DIVO11")
MESES_MINIMOS = 24
ANTECEDENCIA = 10                         # dias antes da compra em que a lista do app já vale
RENDA_BASE = 100_000.0                    # reais no começo, para mostrar a renda em dinheiro

NOMES = {"RV": "Rota de valor", "NF": "Nota por fatores", "D1": "Dividendo + qualidade",
         "C3": "Qualidade + ações calmas", "C5": "CDI + opção de compra",
         "LF": "Lista do estudo com bancos", "LE": "Lista do estudo sem bancos"}
DIVISAO_PAPEL = "DIVISAO"                 # fora de NOMES: não é um modelo de ação
APORTE_DIVISAO = 1_000.0                  # reais no começo de cada mês, sem correção
DO_APP = ("RV", "NF", "LF", "LE")          # listas que saem do motor do app

# Ligações papel -> CVM que as tabelas não trazem (as mesmas do estudo).
LIGACAO_MANUAL = {
    "ABRE11": 22551, "ABRE3": 22551, "AEDU11": 18961, "AEDU3": 18961, "ALLL11": 17450,
    "ALLL3": 17450, "AMAR3": 22055, "AMBV3": 18112, "AMBV4": 18112, "AMIL3": 21172,
    "ARTR3": 19771, "OHLB3": 19771, "AUTM3": 22381, "BBTG11": 22616, "BPAC11": 22616,
    "BEMA3": 20656, "BHGR3": 20907, "BISA3": 20265, "BPNM4": 21199, "BRIN3": 22217,
    "BRPR3": 19925, "CMIN3": 25585, "CNFB4": 4650, "CRUZ3": 4057, "CSNA3": 4030,
    "CTAX4": 19100, "CTIP3": 21792, "DAYC4": 20796, "DROG3": 5258, "GETI3": 18350,
    "GETI4": 18350, "HRTP3": 22187, "IMCH3": 22438, "KROT11": 17973, "LLXL3": 21482,
    "MPXE3": 21237, "NETC4": 14621, "PLAS3": 13471, "PRTX3": 21776, "RDCD3": 20893,
    "RUMO3": 23450, "SMLE3": 23140, "TBLE3": 17329, "TCSL3": 17639, "TCSL4": 17639,
    "TLPP4": 17671, "TMAR5": 11320, "TNLP3": 17655, "TNLP4": 17655, "VAGR3": 20354,
    "ECOD3": 20354, "VIVO3": 17710, "VIVO4": 17710, "FFTL4": 14028, "TAMM4": 16390,
    "BRTO4": 11312,
}


# ── Leitura ──────────────────────────────────────────────────────────────────

class LeitorVivo:
    """Mesma interface de ``LeitorBase`` (``ler``/``quebras``) sobre a tabela viva.

    Aplica as exclusões da versão congelada, sem o corte por data. O que chegou
    depois do corte não passou pela conferência: quem usa marca os saltos.
    """

    def __init__(self, engine=None):
        from sqlalchemy import create_engine, text

        from core.base_validada.versao import carregar
        from scripts.publish_fii_selection_from_local import _warehouse_url
        self.manifesto = carregar()
        self.con = (engine or create_engine(_warehouse_url())).connect().execution_options(
            isolation_level="REPEATABLE READ")
        self.con.execute(text("SET TRANSACTION READ ONLY"))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.con.rollback()
        self.con.close()

    def sql(self, consulta: str, params: dict | None = None) -> pd.DataFrame:
        from sqlalchemy import text
        return pd.read_sql(text(consulta), self.con, params=params or {})

    def ler(self, tabela, colunas=None, onde=None, params=None) -> pd.DataFrame:
        from core.base_validada.inventario import POR_NOME
        from core.base_validada.versao import filtro_de
        filtro = filtro_de(POR_NOME[tabela], dt.date(9999, 12, 30),
                           self.manifesto.get("exclusoes", {}).get(tabela, []))
        cols = ", ".join(f'"{c}"' for c in colunas) if colunas else "*"
        return self.sql(f"SELECT {cols} FROM {tabela} WHERE ({filtro})"
                        + (f" AND ({onde})" if onde else ""), params)

    def quebras(self, tabela) -> pd.DataFrame:
        from core.base_validada.versao import quebras_de
        return quebras_de(self.manifesto.get("exclusoes", {}).get(tabela, []))


def ligacao(ids: dict, atual: pd.DataFrame, historico: pd.DataFrame) -> tuple[dict, dict]:
    """Empresa dona de cada papel (por id e pelas quatro letras).

    Código que só teve um dono vale em qualquer data. Código reaproveitado por
    outra empresa sai com o período de cada uma, para a formação usar a da época;
    a ordem das linhas no banco não decide nada.
    """
    h = historico.assign(id=historico["ticker"].map(lambda k: ids.get(k, k)))
    a = {ids.get(tk, tk): int(c) for tk, c in zip(atual["ticker"], atual["codigo_cvm"])}

    def donos(hist: pd.DataFrame, de_hoje: set):
        codigos = {int(c) for c in hist["codigo_cvm"]} | de_hoje
        if len(codigos) == 1:
            return codigos.pop()
        periodos = []
        for c in sorted(codigos):
            g = hist[hist["codigo_cvm"] == c].sort_values("ano_fca")
            if not len(g):       # só no cadastro atual: não se sabe desde quando
                periodos.append((pd.Timestamp.min, None, c))
                continue
            ini, fim = g["ini"].dropna(), g["fim"].iloc[-1]
            desde = pd.Timestamp(min(ini)) if len(ini) else pd.Timestamp(int(g["ano_fca"].min()), 1, 1)
            if not pd.isna(fim):
                ate = pd.Timestamp(fim)
            else:                # quem saiu do cadastro parou no último formulário entregue
                ate = None if c in de_hoje else pd.Timestamp(int(g["ano_fca"].max()), 12, 31)
            periodos.append((desde, ate, c))
        return periodos

    def por(chave) -> dict:
        hoje: dict = {}
        for i, c in a.items():
            hoje.setdefault(chave(i), set()).add(c)
        grupos = dict(list(h.groupby(h["id"].map(chave)))) if len(h) else {}
        return {k: donos(grupos.get(k, h.iloc[:0]), hoje.get(k, set()))
                for k in sorted(set(hoje) | set(grupos))}

    m, raiz = por(lambda i: i), por(lambda i: i[:4])
    for tk, c in LIGACAO_MANUAL.items():
        m[ids.get(tk, tk)] = m[tk] = c
    return m, raiz


def ler_setores(caminho: Path) -> dict:
    s = pd.read_csv(caminho, sep=";", encoding="latin1", dtype=str)
    return dict(zip(s["CD_CVM"].astype(float), s["SETOR_ATIV"].fillna("")))


def cdi_completo(cdi: pd.Series, pregoes=()):
    """Função (a, z] -> CDI do período, ou None se faltar a taxa de algum dia útil.

    ``fator_cdi`` tolera buracos: no estudo, um dia sem taxa contava como juro
    zero. Aqui o resultado é gravado uma vez, então o período só fecha com a
    série inteira: todo dia útil nacional e todo pregão da B3.
    """
    from core.tesouro_mtm import feriados_nacionais
    from scripts.estudo_remedicao_cotahist_b3_fii import fator_cdi

    pregoes = pd.DatetimeIndex(pregoes)

    def periodo(a, z) -> float | None:
        a, z = pd.Timestamp(a), pd.Timestamp(z)
        uteis = [x for x in pd.bdate_range(a + pd.Timedelta(days=1), z)
                 if x.date() not in feriados_nacionais(x.year)]
        exigidos = pd.DatetimeIndex(uteis).union(pregoes[(pregoes > a) & (pregoes <= z)])
        return fator_cdi(cdi, a, z) if exigidos.isin(cdi.dropna().index).all() else None

    return periodo


def montar_dados(b, safras: list[int], leitura: str, setores: dict) -> tuple[ip.Dados, dict]:
    """Painel e cadastros de uma leitura de proventos; devolve também ISIN -> id."""
    from scripts.estudo_remedicao_cotahist_b3_fii import (
        carregar_cdi,
        painel_b3,
    )

    diario, ids = painel_b3(b, safras, {}, leitura)
    diario["data"] = pd.to_datetime(diario["data"])

    def piv(col, f="last"):
        return diario.pivot_table(index="data", columns="id", values=col, aggfunc=f)

    r = piv("ret")
    fita = b.ler("market.b3_security_history",
                 colunas=["ticker", "trade_date", "isin", "financial_volume"],
                 onde="bdi = '02' AND trade_date >= :i", params={"i": r.index[0].date()})
    fita["id"] = fita["ticker"].map(ids).fillna(fita["ticker"])
    fita["data"] = pd.to_datetime(fita["trade_date"])
    fita["financial_volume"] = fita["financial_volume"].astype(float)
    bal = b.sql("SELECT cd_cvm, year, net_income, equity, operating_cash_flow, "
                "total_liabilities, total_assets, first_delivered_at, last_delivered_at "
                "FROM market.cvm_dfp_anual")
    num = ["net_income", "equity", "operating_cash_flow", "total_liabilities", "total_assets"]
    bal[num] = bal[num].astype(float)
    bal["disp"] = pd.to_datetime(bal["first_delivered_at"], errors="coerce").fillna(
        pd.to_datetime(bal["year"].astype(str) + "-12-31") + pd.Timedelta(days=120))
    bal["ult"] = pd.to_datetime(bal["last_delivered_at"], errors="coerce").fillna(bal["disp"])
    cvm, raiz = ligacao(ids, b.sql("SELECT ticker, codigo_cvm FROM market.ticker_cvm"),
                        b.sql("SELECT ticker, ano_fca, codigo_cvm, data_inicio_negociacao AS ini, "
                              "data_fim_negociacao AS fim FROM market.ticker_cvm_historico"))
    dados = ip.Dados(
        r=r, p=piv("preco"), renda=piv("renda", "sum"), k=piv("k"),
        vol=fita.pivot_table(index="data", columns="id", values="financial_volume", aggfunc="sum"),
        cdi=cdi_completo(carregar_cdi(), r.index),
        ids=ids, cvm=cvm, raiz=raiz, balancos=bal.sort_values(["cd_cvm", "year"]),
        setores=setores)
    return dados, dict(zip(fita["isin"], fita["id"]))


def ler_referencias(b, desde) -> dict[str, pd.Series]:
    x = b.ler("market.fundos_b3_security_history", colunas=["ticker", "trade_date", "close",
                                                            "fator_cotacao"],
              onde="ticker = ANY(:t) AND trade_date >= :i AND close > 0",
              params={"t": list(REFS), "i": pd.Timestamp(desde).date()})
    x["v"] = x["close"].astype(float) / x["fator_cotacao"].astype(float)
    x["data"] = pd.to_datetime(x["trade_date"])
    return {t: g.groupby("data")["v"].last() for t, g in x.groupby("ticker")}


def ret_ref(s: pd.Series | None, ini, fim) -> float | None:
    """Fechamento a fechamento, exigindo negócio nas duas datas (até 5 dias antes)."""
    if s is None:
        return None
    pts = []
    for t in (ini, fim):
        x = s[s.index <= t]
        if x.empty or (t - x.index[-1]).days > 5:
            return None
        pts.append(x.iloc[-1])
    return float(pts[1] / pts[0] - 1)


# ── Fundos de índice da divisão (mesmo arquivo anual da B3) ──────────────────

def ler_fundos_zip(arquivo: Path) -> pd.DataFrame:
    """Fechamento oficial, no mercado à vista, dos fundos que a divisão usa."""
    quero = {t.encode() for t in dp.FONTES.values()}
    recs = []
    with zipfile.ZipFile(arquivo) as z, z.open(z.namelist()[0]) as f:
        for linha in f:
            if linha[0:2] != b"01" or linha[24:27] != b"010":
                continue
            ticker = linha[12:24].strip()
            if ticker in quero:
                recs.append((linha[2:10].decode(), ticker.decode(),
                             int(linha[108:121]) / 100 / (int(linha[210:217]) or 1)))
    df = pd.DataFrame(recs, columns=["data", "ticker", "fecha"])
    df["data"] = pd.to_datetime(df["data"], format="%Y%m%d")
    return df


def ler_fundos_da_divisao(pasta_zip: Path, cache: Path, anos: list[int]) -> dict[str, pd.Series]:
    df = pd.concat([_anual("fundos_divisao", ler_fundos_zip, pasta_zip, cache, ano)
                    for ano in anos], ignore_index=True)
    return {t: g.set_index("data")["fecha"].sort_index() for t, g in df.groupby("ticker")}


def _anual(nome: str, ler, pasta_zip: Path, cache: Path, ano: int) -> pd.DataFrame:
    """O arquivo anual já lido, guardado até o arquivo da B3 mudar."""
    cache.mkdir(parents=True, exist_ok=True)
    z = pasta_zip / f"COTAHIST_A{ano}.ZIP"
    if not z.exists():
        raise FileNotFoundError(f"falta o arquivo da B3 de {ano}: {z}")
    st = z.stat()
    pq = cache / f"{nome}_{ano}_{st.st_size}_{int(st.st_mtime)}.parquet"
    if not pq.exists():
        df = ler(z)
        for velho in cache.glob(f"{nome}_{ano}_*.parquet"):
            velho.unlink()
        tmp = pq.with_suffix(".tmp")       # interrompido no meio não vira cache
        df.to_parquet(tmp)
        tmp.replace(pq)
    return pd.read_parquet(pq)


# ── Opções (COTAHIST anual que a rotina local já mantém) ─────────────────────

def ler_opcoes_zip(arquivo: Path) -> pd.DataFrame:
    """Opções de compra de ações com até 45 dias para vencer, do ZIP anual da B3."""
    recs = []
    with zipfile.ZipFile(arquivo) as z, z.open(z.namelist()[0]) as f:
        for linha in f:
            if linha[0:2] != b"01" or linha[24:27] != b"070":
                continue
            data, venc = linha[2:10].decode(), linha[202:210].decode()
            try:
                dias = (dt.datetime.strptime(venc, "%Y%m%d")
                        - dt.datetime.strptime(data, "%Y%m%d")).days
            except ValueError:
                continue
            if 0 <= dias <= 45:
                recs.append((data, linha[12:24].strip().decode(), linha[230:242].decode(),
                             int(linha[95:108]) / 100, int(linha[147:152]),
                             int(linha[170:188]) / 100, int(linha[188:201]) / 100, venc))
    df = pd.DataFrame(recs, columns=["data", "opcao", "isin", "med", "neg", "vol", "strike", "venc"])
    for c in ("data", "venc"):
        df[c] = pd.to_datetime(df[c], format="%Y%m%d")
    df["call"] = True
    return df


def carregar_opcoes(pasta_zip: Path, cache: Path, anos: list[int], isin_id: dict) -> ip.Opcoes:
    partes = [_anual("opcoes", ler_opcoes_zip, pasta_zip, cache, ano) for ano in anos]
    df = pd.concat(partes, ignore_index=True)
    df["u"] = df["isin"].map(isin_id)
    return ip.Opcoes(df)


# ── Registro só de acréscimo ─────────────────────────────────────────────────

def _difere(a, b) -> bool:
    """Diferença que importa entre dois valores do registro, listas e detalhes inclusive."""
    a, b = (None if isinstance(x, float) and x != x else x for x in (a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return any(_difere(a.get(k), b.get(k)) for k in a.keys() | b.keys())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) != len(b) or any(map(_difere, a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) > TOLERANCIA
    return a != b


class Registro:
    def __init__(self, caminho: Path, gravar: bool, hoje: pd.Timestamp, dado: dict):
        self.caminho, self.gravar, self.hoje, self.dado = caminho, gravar, hoje, dado
        self.linhas = [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines()
                       if x.strip()] if caminho.exists() else []
        self.novas: list[dict] = []

    def _por(self, linha: dict) -> dict:
        linha = {**linha, "registrado_em": str(self.hoje.date()), "dado": self.dado}
        if self.gravar:
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
            with self.caminho.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        self.linhas.append(linha)
        self.novas.append(linha)
        return linha

    def _achar(self, tipo: str, chave: dict) -> list[dict]:
        return [x for x in self.linhas if x["tipo"] == tipo
                and all(x.get(k) == v for k, v in chave.items())]

    def carteira(self, ideia: str, leitura: str, data: pd.Timestamp, formar) -> dict | None:
        """A carteira já gravada, ou a nova, formada por ``formar()`` uma única vez."""
        chave = {"ideia": ideia, "leitura": leitura, "data": str(data.date())}
        ja = self._achar("carteira", chave)
        if ja:
            return ja[0]
        conteudo = formar()
        if conteudo is None:
            return None
        limite = max(data, INICIO) + pd.Timedelta(days=FOLGA_REGISTRO)
        return self._por({"tipo": "carteira", **chave, **conteudo,
                          "atrasada": bool(self.hoje > limite or conteudo.get("atrasada"))})

    def resultado(self, ideia, leitura, ini, fim, valores: dict) -> None:
        chave = {"ideia": ideia, "leitura": leitura, "ini": str(ini.date()), "fim": str(fim.date())}
        ja = self._achar("resultado", chave)
        if not ja:
            self._por({"tipo": "resultado", **chave, **valores})
            return
        atual = (self._achar("revisao", chave) or ja)[-1]
        # valor que some (ou volta) também é revisão: o resumo lê a última linha
        mudou = [k for k, v in valores.items() if _difere(v, atual.get(k))]
        if mudou:
            self._por({"tipo": "revisao", **chave, **valores, "mudou": sorted(mudou)})

    def invalidar(self, ideia, leitura, medidos: set) -> None:
        """Anula o período gravado que esta rodada não conseguiu mais medir.

        Sem isto, o número antigo continuaria no acumulado depois de o dado que o
        sustentava sumir. O valor original fica no registro; se o dado voltar,
        ``resultado`` grava de novo.
        """
        vale = {(str(a.date()), str(z.date())) for a, z in medidos}
        for (ini, fim), x in self.ultimos(ideia, leitura).items():
            if (ini, fim) in vale or x["ret"] is None:
                continue
            nulos = {k: None for k, v in x.items() if isinstance(v, float)}
            self._por({"tipo": "revisao", "ideia": ideia, "leitura": leitura, "ini": ini,
                       "fim": fim, **nulos, "mudou": sorted(nulos)})

    def ultimos(self, ideia, leitura) -> dict:
        """(ini, fim) -> última versão de cada período gravado."""
        return {(x["ini"], x["fim"]): x for x in self.linhas
                if x["tipo"] in ("resultado", "revisao")
                and x["ideia"] == ideia and x["leitura"] == leitura}

    def alerta(self, chave: dict) -> None:
        if not self._achar("alerta", chave):
            self._por({"tipo": "alerta", **chave})


# ── Rodada ───────────────────────────────────────────────────────────────────

def _refs(refs, ini, fim) -> dict:
    return {k.lower(): ret_ref(refs.get(k), ini, fim) for k in REFS}


def _medir(d: ip.Dados, refs, ideia, leitura, reg: Registro, papeis: list[str], t, fins,
           meses: int, medidos: set) -> list[str]:
    """Mede uma carteira formada em ``t`` e guardada ``meses`` meses; devolve pendências."""
    pend = []
    guardada = fins[fins >= t][:meses + 1]
    serie = ip.retornos_da_safra(d, papeis, t, fins, meses)
    if len(serie) < len(guardada) - 1:
        pend.append(f"CDI incompleto: carteiras de {t:%m/%Y} sem medida a partir de "
                    f"{guardada[len(serie) + 1]:%m/%Y}")
    for x in serie.itertuples():
        if x.ini >= INICIO:
            medidos.add((x.ini, x.fim))
            reg.resultado(ideia, leitura, x.ini, x.fim,
                          {"ret": x.ret, "renda": x.renda, "cap": x.cap, "cdi": x.cdi,
                           **_refs(refs, x.ini, x.fim)})
    # toda carteira, até ela sair: quem roda com atraso ainda mede a anterior
    saida = guardada[-1] if len(guardada) > meses else None
    for s in ip.saltos(d, papeis, max(t, FIM_BASE), saida):
        reg.alerta({"ideia": ideia, "leitura": leitura, **s})
    return pend


def rodar_acoes(d: ip.Dados, refs, leitura: str, reg: Registro) -> list[str]:
    """Forma (uma vez) e mede as carteiras de abril; devolve pendências."""
    fins = ip.fins_de_mes(d.r.index)
    formacoes = [t for t in fins if t.month == ip.MES_FORMACAO and t >= ABERTURA]
    pend = []

    def formar(regra, t) -> dict | None:
        # carteira não se refaz: com balanço por carregar, melhor atrasar que gravar errado
        if not ip.balanco_do_ano_carregado(d.balancos, t):
            return None
        return {"papeis": regra(d, t), "reapresentados": ip.reapresentados(d, t)}

    for ideia, regra in (("D1", ip.formar_d1), ("C3", ip.formar_c3)):
        medidos = set()
        for t in formacoes:
            cart = reg.carteira(ideia, leitura, t, lambda t=t, regra=regra: formar(regra, t))
            if cart is None:
                pend.append(f"carteiras de {t:%m/%Y} ({NOME_LEITURA[leitura]}): faltam os balanços "
                            f"de {t.year - 1} no armazém; carregar antes de formar")
                continue
            pend += _medir(d, refs, ideia, leitura, reg, cart["papeis"], t, fins,
                           MESES_GUARDADA, medidos)
        reg.invalidar(ideia, leitura, medidos)
    return list(dict.fromkeys(pend))


def datas_do_app(hoje: pd.Timestamp) -> list[tuple[pd.Timestamp, int]]:
    """(dia da compra, meses guardada) dos modelos do app cuja lista já pode existir.

    A primeira compra é em ``INICIO`` e vai até o fim de abril seguinte; depois é
    todo fim de abril, por 12 meses. O último dia de semana de abril é sempre
    pregão: nenhum feriado da bolsa cai depois do dia 25.
    """
    def fim_de_abril(ano):
        return pd.offsets.BMonthEnd().rollback(pd.Timestamp(ano, 4, 30))

    ano = INICIO.year + (INICIO >= fim_de_abril(INICIO.year))
    datas = [(INICIO, (ano - INICIO.year) * 12 + 4 - INICIO.month)]
    datas += [(fim_de_abril(a), MESES_GUARDADA) for a in range(ano, hoje.year + 1)]
    return [x for x in datas if hoje >= x[0] - pd.Timedelta(days=ANTECEDENCIA)]


def rodar_modelos_app(d: ip.Dados, refs, leitura: str, reg: Registro, listas) -> list[str]:
    """Grava (uma vez) e mede as listas que o app forma; devolve pendências.

    ``listas()`` roda o motor do app e só é chamada quando falta carteira. Lista
    pedida mais de ``FOLGA_REGISTRO`` dias depois da compra não é fabricada: ela
    usaria preço que na data ninguém conhecia.
    """
    fins = ip.fins_de_mes(d.r.index)
    pend: list[str] = []

    def formar(ideia, t) -> dict | None:
        nome = f"{NOMES[ideia]} de {t:%d/%m/%Y}"
        if reg.hoje > t + pd.Timedelta(days=FOLGA_REGISTRO):
            pend.append(f"{nome}: lista não registrada e já passou o prazo; fica sem carteira")
            return None
        if t > INICIO and not ip.balanco_do_ano_carregado(d.balancos, t):
            pend.append(f"{nome}: faltam os balanços de {t.year - 1} no armazém; carregar antes")
            return None
        try:
            x = listas().get(ideia)
        except Exception as e:  # noqa: BLE001 - o papel dos outros modelos segue; o motivo aparece
            pend.append(f"{nome}: o motor do app falhou ({type(e).__name__}: {str(e)[:120]})")
            return None
        if not x or not x.get("papeis"):
            pend.append(f"{nome}: {(x or {}).get('motivo') or 'o app não devolveu lista'}")
            return None
        if x["safra"] != t.year or x["previa"]:
            pend.append(f"{nome}: a lista do app é " + ("prévia" if x["previa"] else
                        f"da safra {x['safra']}") + "; não entra")
            return None
        ate = min(t, d.p.index[-1])
        com_preco = d.p.loc[(d.p.index > ate - pd.Timedelta(days=ip.DIAS_SEM_PRECO))
                            & (d.p.index <= ate)].notna().any()
        fora = [p for p in x["papeis"] if not com_preco.get(d.ids.get(p, p), False)]
        dentro = [p for p in x["papeis"] if p not in fora]
        if not dentro:
            pend.append(f"{nome}: nenhum papel da lista tem preço recente no armazém")
            return None
        return {"papeis": dentro, "fora": fora, "gerada_em": x["gerada_em"],
                "atrasada": bool(reg.hoje > t)}

    for ideia in DO_APP:
        medidos: set = set()
        for t, meses in datas_do_app(reg.hoje):
            cart = reg.carteira(ideia, leitura, t, lambda t=t, i=ideia: formar(i, t))
            if cart is not None and (fins >= t).any():
                pend += _medir(d, refs, ideia, leitura, reg, cart["papeis"], t, fins, meses, medidos)
        reg.invalidar(ideia, leitura, medidos)
    return list(dict.fromkeys(pend))


def rodar_divisao(fundos: dict[str, pd.Series], leitura: str, reg: Registro) -> list[str]:
    """Grava o retorno de cada parte nas datas já medidas da Rota de valor."""
    def formar() -> dict:
        return {"carteiras": dp.CARTEIRAS, "pesos": {k: dp.pesos(k) for k in dp.CARTEIRAS},
                "fontes": dp.FONTES, "inicial": RENDA_BASE, "aporte": APORTE_DIVISAO}

    reg.carteira(DIVISAO_PAPEL, leitura, INICIO, formar)
    pend = []
    for (a, z), rv in sorted(reg.ultimos("RV", leitura).items()):
        ini, fim = pd.Timestamp(a), pd.Timestamp(z)
        partes = {"acoes_br": rv["ret"],
                  **{p: ret_ref(fundos.get(t), ini, fim) for p, t in dp.FONTES.items()},
                  "renda_fixa": dp.selic(rv.get("cdi"), ini, fim)}
        reg.resultado(DIVISAO_PAPEL, leitura, ini, fim, partes)
        falta = [{**dp.FONTES, "acoes_br": "Rota de valor", "renda_fixa": "CDI"}[p]
                 for p, x in partes.items() if x is None]
        if falta:
            pend.append(f"divisão 30/20/40/10 em {fim:%m/%Y}: mês sem medida, "
                        f"falta {', '.join(falta)}")
    return pend


def uma_vez(f):
    """Chama ``f`` uma vez só e guarda o resultado, ou a falha: o motor leva minutos."""
    guardado: list = []

    def chamada():
        if not guardado:
            try:
                guardado.append((f(), None))
            except Exception as e:  # noqa: BLE001 - repassada a quem chamou, agora e depois
                guardado.append((None, e))
        valor, erro = guardado[0]
        if erro is not None:
            raise erro
        return valor

    return chamada


def listas_do_app() -> dict:
    """Roda o motor da tela de criação de portfólio da B3 com os valores padrão (uns 3 min)."""
    from dotenv import load_dotenv

    for p in (RAIZ, *RAIZ.parents):                # num worktree, o .env do checkout principal
        if (p / ".env").is_file():
            load_dotenv(p / ".env")
            break
    from api import empresas_b3_criacao as tela

    return listas_do_estudo(tela.gerar_para_estudo())


def _lista(estado: dict, papeis, vazio: str) -> dict:
    """A lista no formato do registro, ou ``{"motivo"}`` quando não há papel."""
    papeis = [str(t).upper() for t in papeis]
    if not papeis:
        return {"motivo": vazio}
    return {"papeis": papeis, "safra": int(estado["safra"]), "previa": bool(estado.get("previa")),
            "gerada_em": dt.date.today().isoformat()}


def listas_do_estudo(base: dict) -> dict:
    """As quatro listas, dos estados do core sobre a geração da tela.

    RV é a rota inteira, sem o corte de 20 da tela; LF e LE são a lista do
    estudo com e sem bancos, seguradoras e holdings; NF é a nota por fatores.
    Cada uma falha sozinha, com o motivo.
    """
    g, universo = base["geracao"], base["universo"]
    if g is None:
        return {i: {"motivo": base["motivo"]} for i in DO_APP}
    import core.b3_lista_estudo as le
    import core.b3_nota_fatores_tela as nft
    import core.b3_rota_valor as rv

    perfil = base["perfil"] or ""
    out: dict = {}
    try:
        estado = rv.formar_hoje(
            g.resultados or [], g.df_mult_todos,
            selic=rv.selic_da_safra(universo.selic_macro, dt.date.today().year,
                                    universo.taxa_selic_aa),
            perfil=perfil)
        if not estado:
            out.update({i: {"motivo": rv.SEM_LISTA} for i in ("RV", "LF", "LE")})
        else:
            rota = rv.tabela_para_exibicao(estado["tabela"])
            out["RV"] = _lista(estado, [] if rota.empty else rota["Ticker"], rv.SEM_OPORTUNIDADE)
            estudo = le.estado_do_estudo(estado, universo.adtvs, universo.parados_hoje,
                                         g.df_set_atual) or {}
            for i, chave in (("LF", "ordem"), ("LE", "sem_financeiras")):
                out[i] = _lista(estado, estudo.get(chave) or [],
                                "o app não devolveu a lista do estudo")
    except Exception as e:  # noqa: BLE001 - o motivo entra no registro
        falha = {"motivo": f"a carteira rota de valor não pôde ser montada ({type(e).__name__})"}
        for i in ("RV", "LF", "LE"):
            out.setdefault(i, falha)
    try:
        estado = nft.formar_hoje(g.resultados or [], g.df_precos_all, g.hist_batch, perfil=perfil)
        if not estado:
            out["NF"] = {"motivo": nft.SEM_LISTA}
        else:
            tabela = nft.tabela_para_exibicao(estado.get("tabela"))
            out["NF"] = _lista(estado, [] if tabela.empty else tabela["Ticker"], nft.SEM_UNIVERSO)
    except Exception as e:  # noqa: BLE001
        out["NF"] = {"motivo": f"a carteira nota + fatores não pôde ser montada ({type(e).__name__})"}
    return out


def rodar_opcoes(d: ip.Dados, o: ip.Opcoes, refs, leitura: str, reg: Registro,
                 inicio: pd.Timestamp) -> str:
    """Encadeia os ciclos da C5 a partir de ``inicio``; devolve a pendência."""
    dias = d.r.index
    ultimo, alvo, brutos, ciclos = min(dias[-1], o.df["data"].max()), inicio, [], []
    while True:
        if alvo > ultimo:
            pend = f"próximo passo no pregão de {alvo.date()}"
            break
        t0 = ip.pregao(dias, alvo)
        cart = reg.carteira("C5", leitura, t0, lambda t0=t0: _c5_registro(d, o, t0))
        if cart is None:
            pend = f"sem opção do mês seguinte em {t0.date()}"
            break
        venc = pd.Timestamp(cart["venc"])
        for s in ip.saltos(d, [i["papel"] for i in cart["itens"]], max(t0, FIM_BASE), venc):
            reg.alerta({"ideia": "C5", "leitura": leitura, **s})
        if venc > ultimo:
            pend = f"ciclo aberto, vence em {venc.date()}"
            break
        t1 = ip.pregao(dias, venc)
        cdi = d.cdi(t0, t1)
        if cdi is None:
            pend = f"CDI incompleto até {t1.date()}"
            break
        z, det = ip.liquidar_c5(d, o, cart["itens"], t0, t1, venc)
        brutos.append(z)
        ciclos.append((t0, t1, cdi, z, det))
        alvo = venc
    for (t0, t1, cdi, z, det), liq in zip(ciclos, ip.imposto_c5(brutos, [c[2] for c in ciclos])):
        reg.resultado("C5", leitura, t0, t1, {"ret": cdi + liq, "cdi": cdi, "opcoes_bruto": z,
                                              **_refs(refs, t0, t1), "detalhe": det})
    reg.invalidar("C5", leitura, {(c[0], c[1]) for c in ciclos})
    return pend


def _c5_registro(d, o, t0) -> dict | None:
    c = ip.formar_c5(d, o, t0)
    return None if c is None else {"venc": str(c["venc"].date()), "itens": c["itens"]}


def _bloco_divisao(reg: Registro, pct, reais) -> list[str]:
    out = ["", "## A divisão 30/20/40/10", "",
           f"Três carteiras com o mesmo dinheiro: {reais(RENDA_BASE)} em {INICIO:%d/%m/%Y} e "
           f"{reais(APORTE_DIVISAO)} no começo de cada mês seguinte. O aporte vai para o que está "
           "abaixo do alvo, e nada é vendido.", "",
           "| Carteira | Leitura | Meses | Até | Colocado | Valor | Retorno | Maior queda |",
           "|---|---|---|---|---|---|---|---|"]
    meses = 0
    for nome, rotulo in dp.NOMES.items():
        for leitura in LEITURAS:
            combinado = next((x for x in reg.linhas if x["tipo"] == "carteira"
                              and x["ideia"] == DIVISAO_PAPEL and x["leitura"] == leitura), None)
            ult = reg.ultimos(DIVISAO_PAPEL, leitura)
            v, fim = [], str(INICIO.date())
            for k in sorted(ult):              # para no primeiro mês que falta
                if k[0] != fim or any(ult[k].get(p) is None for p in dp.PARTES):
                    break
                v.append(ult[k])
                fim = k[1]
            # os pesos gravados valem, mesmo que a divisão do app mude depois
            x = dp.acompanhar(combinado["pesos"][nome], v, combinado["inicial"],
                              combinado["aporte"]) if combinado else None
            meses = max(meses, len(v))
            out.append(f"| {rotulo} | {NOME_LEITURA[leitura]} | " + (
                "0 | — | — | — | — | — |" if x is None else
                f"{len(v)} | {pd.Timestamp(fim):%d/%m/%Y} | {reais(x['investido'])} | "
                f"{reais(x['valor'])} | {pct(x['retorno'])} | {pct(x['maior_queda'])} |"))
    return out + [
        "", f"Com {meses} mês(es), isto **não prova nada**: a primeira leitura é com "
        f"{MESES_MINIMOS}, e vale a pior das duas leituras de provento.", "",
        "O retorno não conta o aporte como ganho. A queda é medida só no fim de cada mês, então a "
        "pior do meio do mês não aparece. Os fundos de fora são os recibos negociados na B3. "
        "BIEF39 e BIEM39 pagam dividendo em dinheiro, e esse pagamento **não entra na conta**: ele "
        "tira perto de 0,3 ponto por ano da alvo e da mista na comparação com a Selic. Não há "
        "imposto de renda na conta."]


def resumo(reg: Registro, pendencias: list[str]) -> str:
    """Página curta de leitura: a pior leitura manda."""
    pct = lambda x: "—" if x is None else f"{x * 100:+.1f}%".replace(".", ",")  # noqa: E731
    reais = lambda x: f"R$ {x:,.0f}".replace(",", ".")  # noqa: E731
    nomes = NOMES
    renda = []
    out = ["# Acompanhamento em papel dos modelos", "",
           f"Atualizado em {reg.hoje:%d/%m/%Y}. Dado até "
           f"{pd.Timestamp(reg.dado['ultimo_pregao']):%d/%m/%Y}. Sem dinheiro real.", "",
           "Nenhum destes modelos passou no teste completo do estudo. Aqui a regra corre sem "
           "mudança em dado novo.", "",
           "## Resultado acumulado", "",
           "| Ideia | Leitura | Períodos | Retorno | CDI | DIVO11 | BOVA11 |",
           "|---|---|---|---|---|---|---|"]
    meses = 0
    for ideia in nomes:
        for leitura in LEITURAS:
            ult = reg.ultimos(ideia, leitura)
            v = [ult[k] for k in sorted(ult) if ult[k]["ret"] is not None]
            # um período anulado no meio não pode sumir da conta: sem ele não há acumulado
            fins = [min(k[0] for k in ult), *(x["fim"] for x in v)] if ult else []
            buraco = any(x["ini"] != fim for x, fim in zip(v, fins))
            meses = max(meses, len(v))
            if ideia != "C5":                      # opção não paga dividendo
                g = None if buraco else ip.renda_gasta(v, RENDA_BASE)
                renda.append(f"| {nomes[ideia]} | {NOME_LEITURA[leitura]} | " + (
                    "— | — | — | — |" if g is None else
                    f"{reais(g['total'])} | "
                    + (", ".join(f"{a}: {reais(x)}" for a, x in g["por_ano"].items()) or "nenhum")
                    + f" | {g['quedas']} | {reais(g['capital'])} |"))
            ac = []
            for c in ("ret", "cdi", "divo11", "bova11"):
                f = None if buraco else 1.0
                for x in v:
                    f = None if f is None or x.get(c) is None else f * (1 + x[c])
                ac.append(pct(None if f is None or not v else f - 1))
            out.append(f"| {nomes[ideia]} | {NOME_LEITURA[leitura]} | {len(v)} | " + " | ".join(ac) + " |")
    out += ["", f"Com {meses} período(s), isto **não prova nada**. A primeira leitura "
            f"estatística é com {MESES_MINIMOS}, e vale a pior das duas leituras de provento.",
            "", "## Renda em dinheiro", "",
            f"Quem começou com {reais(RENDA_BASE)} e gastou todos os dividendos. O objetivo é a "
            "renda subir todo ano e o capital não encolher.", "",
            "O dividendo conta no dia em que a ação perde o direito a ele, não na data de "
            "pagamento. O dinheiro costuma cair na conta depois, às vezes no ano seguinte.", "",
            "Dividendo que falta na tabela não entra na renda, e a queda de preço que ele causou "
            "fica no capital. Nesses casos a renda e o total saem menores que os reais.", "",
            "| Ideia | Leitura | Renda com direito | Por ano fechado | Anos em que caiu | Capital hoje |",
            "|---|---|---|---|---|---|", *renda,
            *_bloco_divisao(reg, pct, reais), "", "## Carteiras em vigor", ""]
    conferir: list[str] = []
    for ideia in nomes:
        for leitura in LEITURAS:
            cs = [x for x in reg.linhas if x["tipo"] == "carteira" and x["ideia"] == ideia
                  and x["leitura"] == leitura]
            if not cs:
                out.append(f"- **{nomes[ideia]}** ({NOME_LEITURA[leitura]}): ainda não formada.")
                continue
            c = max(cs, key=lambda x: x["data"])
            itens = c["papeis"] if "papeis" in c else [
                i["papel"] + (f" ({i['opcao']})" if i["opcao"] else " (sem opção)") for i in c["itens"]]
            out.append(f"- **{nomes[ideia]}** ({NOME_LEITURA[leitura]}), formada em {c['data']}"
                       + (" — registrada com atraso" if c["atrasada"] else "")
                       + f": {', '.join(itens) or 'tudo no CDI'}.")
            if c.get("fora"):
                conferir.append(f"- {nomes[ideia]} ({NOME_LEITURA[leitura]}), {c['data']}: fora da "
                                f"carteira por falta de preço recente: {', '.join(c['fora'])}.")
            if c.get("reapresentados"):
                conferir.append(
                    f"- {nomes[ideia]} ({NOME_LEITURA[leitura]}), {c['data']}: balanço reapresentado "
                    f"depois da formação em {', '.join(c['reapresentados'])}. A escolha usou os "
                    "números novos.")
    ciclos = {(x["leitura"], x["fim"]): x for x in reg.linhas     # vale a última versão
              if x["tipo"] in ("resultado", "revisao") and x["ideia"] == "C5"}
    for (leitura, fim), x in ciclos.items():
        sem = [i["papel"] for i in x.get("detalhe", []) if i.get("sem_preco_no_vencimento")]
        if sem:
            conferir.append(f"- {nomes['C5']} ({NOME_LEITURA[leitura]}), {fim}: sem preço no "
                            f"vencimento em {', '.join(sem)}. Contou o prêmio perdido.")
    al = [x for x in reg.linhas if x["tipo"] == "alerta"]
    out += ["", "## A conferir", "", *conferir]
    out += [f"- Salto de {pct(x['ret'])} em {x['papel']} no dia {x['data']} ({nomes[x['ideia']]}, "
            f"{NOME_LEITURA[x['leitura']]})." for x in al]
    out += [f"- {p}" for p in pendencias]
    rev = sum(x["tipo"] == "revisao" for x in reg.linhas)
    out.append(f"- Resultados revistos depois de gravados: {rev}.")
    return "\n".join(out) + "\n"


def pasta_padrao(partida: Path = RAIZ) -> Path:
    for p in partida.parents:
        alvo = p / "ProjetoIA" / "04_App_Dashboard_Financeiro_Unificado"
        if alvo.is_dir():
            return alvo / "acompanhamento_papel"
    raise FileNotFoundError("cofre ProjetoIA não encontrado; informe --pasta")


def pasta_cotahist(partida: Path = RAIZ) -> Path:
    """Cache da rotina diária. Num worktree, o do checkout principal."""
    for p in (partida, *partida.parents):
        alvo = p / "local_staging" / "fii_b3_cotahist"
        if any(alvo.glob("COTAHIST_A*.ZIP")):
            return alvo
    raise FileNotFoundError("arquivos anuais da B3 não encontrados; informe --cotahist")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pasta", type=Path, help="onde fica o registro (padrão: vault)")
    ap.add_argument("--cotahist", type=Path, help="pasta com COTAHIST_A{ano}.ZIP")
    ap.add_argument("--gravar", action="store_true", help="sem isto, só mostra o que faria")
    a = ap.parse_args(argv)
    pasta = a.pasta or pasta_padrao()
    setores = ler_setores(pasta / "cad_cia_aberta.csv")
    hoje = pd.Timestamp.now().normalize()
    inicio_c5 = ip.terceira_sexta(INICIO.year + 1, 1)
    pend: list[str] = []
    reg = fundos = None
    listas = uma_vez(listas_do_app)        # as duas leituras usam a mesma lista
    with LeitorVivo() as b:
        safras = list(range(ABERTURA.year - 1, hoje.year + 1))
        for leitura in LEITURAS:
            d, isin_id = montar_dados(b, safras, leitura, setores)
            ultimo = d.r.index[-1]
            if reg is None:
                refs = ler_referencias(b, ABERTURA)
                reg = Registro(pasta / "registro.jsonl", a.gravar, hoje,
                               {"ultimo_pregao": str(ultimo.date()),
                                "exclusoes_da_base": b.manifesto["nome"]})
                if (hoje - ultimo).days > 7:
                    pend.append(f"preços parados em {ultimo.date()}")
                prov = pd.Timestamp(b.sql("SELECT max(updated_at) m FROM market.dividends")["m"][0])
                if (hoje - prov.tz_localize(None)).days > 10:
                    pend.append(f"proventos parados em {prov.date()}")
            pend += rodar_acoes(d, refs, leitura, reg)
            pend += rodar_modelos_app(d, refs, leitura, reg, listas)
            if fundos is None:
                try:
                    fundos = ler_fundos_da_divisao(
                        a.cotahist or pasta_cotahist(), RAIZ / "local_staging" / "ideias_papel",
                        list(range(INICIO.year, ultimo.year + 1)))
                except FileNotFoundError as e:     # os outros modelos seguem sem a divisão
                    pend.append(f"divisão 30/20/40/10: {e}")
            if fundos is not None:                 # sem arquivo, nada é gravado como falta
                pend += rodar_divisao(fundos, leitura, reg)
            if ultimo >= inicio_c5:
                o = carregar_opcoes(a.cotahist or pasta_cotahist(),
                                    RAIZ / "local_staging" / "ideias_papel",
                                    list(range(inicio_c5.year - 1, ultimo.year + 1)), isin_id)
                pend.append(f"CDI + opção ({NOME_LEITURA[leitura]}): "
                            + rodar_opcoes(d, o, refs, leitura, reg, inicio_c5))
            else:
                pend.append(f"CDI + opção ({NOME_LEITURA[leitura]}): começa em {inicio_c5:%d/%m/%Y}")
    pend = list(dict.fromkeys(pend))               # a mesma pendência vale nas duas leituras
    texto = resumo(reg, pend)
    if a.gravar:
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "resumo.md").write_text(texto, encoding="utf-8", newline="\n")
    print(texto)
    print(f"{len(reg.novas)} linha(s) nova(s) {'gravada(s) em' if a.gravar else 'para'} {reg.caminho}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
