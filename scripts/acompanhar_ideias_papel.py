"""Acompanhamento em papel de D1, C3 e C5 (sem dinheiro, sem banco, sem tela).

Protocolo registrado antes da primeira leitura no vault
(``metodologia_estudo_portfolios.md``, §10 item 5d, 21/12/2026). As regras moram
em ``core/ideias_papel.py`` e são as do estudo, sem mudança.

* Só lê o armazém local; não grava em banco nenhum.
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
    partes = []
    cache.mkdir(parents=True, exist_ok=True)
    for ano in anos:
        z = pasta_zip / f"COTAHIST_A{ano}.ZIP"
        if not z.exists():
            raise FileNotFoundError(f"falta o arquivo da B3 de {ano}: {z}")
        st = z.stat()
        pq = cache / f"opcoes_{ano}_{st.st_size}_{int(st.st_mtime)}.parquet"
        if not pq.exists():
            df = ler_opcoes_zip(z)
            for velho in cache.glob(f"opcoes_{ano}_*.parquet"):
                velho.unlink()
            tmp = pq.with_suffix(".tmp")   # interrompido no meio não vira cache
            df.to_parquet(tmp)
            tmp.replace(pq)
        partes.append(pd.read_parquet(pq))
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
                          "atrasada": bool(self.hoje > limite)})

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
            guardada = fins[fins >= t][:MESES_GUARDADA + 1]
            meses = ip.retornos_da_safra(d, cart["papeis"], t, fins, MESES_GUARDADA)
            if len(meses) < len(guardada) - 1:
                pend.append(f"CDI incompleto: carteiras de {t:%m/%Y} sem medida a partir de "
                            f"{guardada[len(meses) + 1]:%m/%Y}")
            for x in meses.itertuples():
                if x.ini >= INICIO:
                    medidos.add((x.ini, x.fim))
                    reg.resultado(ideia, leitura, x.ini, x.fim,
                                  {"ret": x.ret, "cdi": x.cdi, **_refs(refs, x.ini, x.fim)})
            # toda carteira, até ela sair: quem roda com atraso ainda mede a anterior
            saida = guardada[-1] if len(guardada) > MESES_GUARDADA else None
            for s in ip.saltos(d, cart["papeis"], max(t, FIM_BASE), saida):
                reg.alerta({"ideia": ideia, "leitura": leitura, **s})
        reg.invalidar(ideia, leitura, medidos)
    return list(dict.fromkeys(pend))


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


def resumo(reg: Registro, pendencias: list[str]) -> str:
    """Página curta de leitura: a pior leitura manda."""
    pct = lambda x: "—" if x is None else f"{x * 100:+.1f}%".replace(".", ",")  # noqa: E731
    nomes = {"D1": "Dividendo + qualidade", "C3": "Qualidade + ações calmas",
             "C5": "CDI + opção de compra"}
    out = ["# Acompanhamento em papel das três ideias", "",
           f"Atualizado em {reg.hoje:%d/%m/%Y}. Dado até "
           f"{pd.Timestamp(reg.dado['ultimo_pregao']):%d/%m/%Y}. Sem dinheiro real.", "",
           "Nenhuma das três passou no estudo. Aqui a regra corre sem mudança em dado novo.", "",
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
            ac = []
            for c in ("ret", "cdi", "divo11", "bova11"):
                f = None if buraco else 1.0
                for x in v:
                    f = None if f is None or x.get(c) is None else f * (1 + x[c])
                ac.append(pct(None if f is None or not v else f - 1))
            out.append(f"| {nomes[ideia]} | {NOME_LEITURA[leitura]} | {len(v)} | " + " | ".join(ac) + " |")
    out += ["", f"Com {meses} período(s), isto **não prova nada**. A primeira leitura "
            f"estatística é com {MESES_MINIMOS}, e vale a pior das duas leituras de provento.",
            "", "## Carteiras em vigor", ""]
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
    out += [f"- Salto de {pct(x['ret'])} em {x['papel']} no dia {x['data']} ({x['ideia']}, "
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
    reg = None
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
            if ultimo >= inicio_c5:
                o = carregar_opcoes(a.cotahist or pasta_cotahist(),
                                    RAIZ / "local_staging" / "ideias_papel",
                                    list(range(inicio_c5.year - 1, ultimo.year + 1)), isin_id)
                pend.append(f"CDI + opção ({NOME_LEITURA[leitura]}): "
                            + rodar_opcoes(d, o, refs, leitura, reg, inicio_c5))
            else:
                pend.append(f"CDI + opção ({NOME_LEITURA[leitura]}): começa em {inicio_c5:%d/%m/%Y}")
    texto = resumo(reg, pend)
    if a.gravar:
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "resumo.md").write_text(texto, encoding="utf-8", newline="\n")
    print(texto)
    print(f"{len(reg.novas)} linha(s) nova(s) {'gravada(s) em' if a.gravar else 'para'} {reg.caminho}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
