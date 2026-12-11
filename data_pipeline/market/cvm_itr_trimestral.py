"""
data_pipeline/market/cvm_itr_trimestral.py — ITR (trimestral) da CVM no armazém local.

Irmã de ``cvm_dfp_anual``: mesma fonte oficial (dados abertos da CVM, sem
login), mesma regra de ligação de contas (a função ``cvm_dfp_anual.mapear_contas``
é a ÚNICA que liga conta da CVM a coluna do armazém), mesma procedência por
linha, tabela PRÓPRIA e só no armazém local.

Uma linha por (companhia, data-base do trimestre): ``market.cvm_itr_trimestral``.

O que o ITR traz, e como entra:

* **Resultado (DRE).** Do 2º trimestre em diante o arquivo traz DUAS colunas: o
  trimestre isolado e o acumulado do ano fiscal. As duas entram, lado a lado:
  ``revenue`` (trimestre) e ``revenue_ytd`` (acumulado). No 1º trimestre as duas
  coincidem.
* **Balanço (BPA/BPP).** Posição na data-base: ``total_assets``, ``equity``...
* **Fluxo de caixa (DFC).** Só vem acumulado: ``operating_cash_flow_ytd``...
  Fluxo de caixa de um trimestre isolado seria uma subtração entre dois
  arquivos (derivação, não leitura); fica de fora.
* **4º trimestre.** Não existe no ITR (é a DFP). Não é calculado aqui: o 4T
  isolado = anual − acumulado de 9 meses é uma conta entre duas tabelas e quem
  a quiser a faz sabendo que é derivada.

O ano fiscal pode não ser o civil: em vez de "trimestre 1/2/3" a linha guarda a
data-base (``period_end_date``), o início do acumulado (``ytd_start_date``) e
quantos meses ele cobre (``ytd_months``).

Valor que o ITR não entrega fica NULL. Nada é estimado. Ficam FORA, pelos
mesmos motivos da DFP: ``ebitda``, ``capex``, ``free_cash_flow``, ``cash``,
``gross_debt`` e ``net_debt``.

Procedência por linha: ``source`` (``cvm_itr``), ``source_url``,
``archive_sha256``, ``collected_at``, ``first_delivered_at`` (DT_RECEB da
PRIMEIRA versão: quando o mercado viu o número), ``last_delivered_at`` e
``versions``. Os valores são os da ÚLTIMA versão (o arquivo só guarda essa).
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from data_pipeline.market import b3_saidas as bs
from data_pipeline.market.cvm_dfp_anual import _data, _num, mapear_contas

logger = logging.getLogger(__name__)

SOURCE = "cvm_itr"
PARSER_NAME = "cvm_itr_trimestral"
PARSER_VERSION = "1.0.0"
ITR_URL = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_{ano}.zip"
ANO_MIN = 2011           # o ITR em dados abertos começa em 2011
TABELA = "market.cvm_itr_trimestral"
MAX_DIAS_TRIMESTRE = 100  # acima disso a coluna "trimestre" não é um trimestre
MIN_DIAS_TRIMESTRE = 80   # abaixo disso é fração (há colunas de 1 mês, zeradas, no arquivo)

# Colunas de valor da tabela, na ordem em que são gravadas.
COLS_TRIMESTRE = ("revenue", "gross_profit", "ebit", "net_income", "eps_on", "eps_pn")
COLS_ACUMULADO = tuple(f"{c}_ytd" for c in COLS_TRIMESTRE) + (
    "operating_cash_flow_ytd", "investing_cash_flow_ytd", "financing_cash_flow_ytd")
COLS_POSICAO = ("total_assets", "total_liabilities", "equity",
                "current_assets", "current_liabilities")
COLUNAS_VALOR = COLS_TRIMESTRE + COLS_ACUMULADO + COLS_POSICAO

_USO = ("CD_CVM", "DT_REFER", "ORDEM_EXERC", "DT_INI_EXERC", "CD_CONTA",
        "DS_CONTA", "VL_CONTA", "ESCALA_MOEDA")
_GRUPOS = ("DRE", "BPA", "BPP", "DFC_MD", "DFC_MI")


# --------------------------------------------------------------------------
# Leitura do ZIP
# --------------------------------------------------------------------------
@dataclass
class Trimestre:
    cd_cvm: int
    ano: int
    period_end_date: pd.Timestamp
    ytd_start_date: pd.Timestamp | None
    ytd_months: int | None
    first_delivered_at: pd.Timestamp | None
    last_delivered_at: pd.Timestamp | None
    versions: int
    consolidado: bool
    valores: dict[str, float | None]


def _ler(z: zipfile.ZipFile, nome: str) -> pd.DataFrame | None:
    """CSV de demonstração, só o período corrente (ÚLTIMO), valores em R$."""
    if nome not in z.namelist():
        return None
    df = pd.read_csv(z.open(nome), sep=";", encoding="latin1", dtype=str,
                     usecols=lambda c: c in _USO)
    df = df[df["ORDEM_EXERC"].str.upper() == "ÚLTIMO"].copy()
    df["cd"] = pd.to_numeric(df["CD_CVM"], errors="coerce")
    df["valor"] = pd.to_numeric(df["VL_CONTA"], errors="coerce")
    df = df.dropna(subset=["cd", "valor"])
    escala = df["ESCALA_MOEDA"].str.upper().map(bs._ESCALA).fillna(1.0)
    # LPA (3.99.x) é por ação: a escala da planilha não se aplica.
    df["valor"] = df["valor"].where(df["CD_CONTA"].str.startswith("3.99"),
                                    df["valor"] * escala)
    df["cd"] = df["cd"].astype(int)
    return df


def _contas(linhas: pd.DataFrame) -> dict[str, tuple[str, float]]:
    out: dict[str, tuple[str, float]] = {}
    for r in linhas.itertuples(index=False):
        out.setdefault(str(r.CD_CONTA), (str(r.DS_CONTA), float(r.valor)))
    return out


def _vazio() -> dict[str, float | None]:
    return {c: None for c in mapear_contas(bs.DemonstracaoAnual(0, 0, pd.NaT, True)).keys()}


def _valores(ytd: dict, tri: dict) -> dict[str, float | None]:
    """Junta o acumulado e o trimestre no vocabulário final. UMA ligação de contas."""
    fy = mapear_contas(bs.DemonstracaoAnual(0, 0, pd.NaT, True, ytd))
    fq = mapear_contas(bs.DemonstracaoAnual(0, 0, pd.NaT, True, tri)) if tri else _vazio()
    v: dict[str, float | None] = {}
    for c in COLS_TRIMESTRE:
        v[c] = fq[c]
        v[f"{c}_ytd"] = fy[c]
    for c in ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow"):
        v[f"{c}_ytd"] = fy[c]
    for c in COLS_POSICAO:
        v[c] = fy[c]
    return v


def _proveniencia(z: zipfile.ZipFile, ano: int) -> dict[tuple[int, pd.Timestamp], dict]:
    cab = None
    nome = f"itr_cia_aberta_{ano}.csv"
    if nome in z.namelist():
        cab = pd.read_csv(z.open(nome), sep=";", encoding="latin1", dtype=str)
    info: dict[tuple[int, pd.Timestamp], dict] = {}
    if cab is None:
        return info
    cab["cd"] = pd.to_numeric(cab["CD_CVM"], errors="coerce")
    cab = cab.dropna(subset=["cd"])
    cab["receb"] = pd.to_datetime(cab["DT_RECEB"], errors="coerce")
    cab["refer"] = pd.to_datetime(cab["DT_REFER"], errors="coerce")
    cab["versao"] = pd.to_numeric(cab["VERSAO"], errors="coerce")
    for (cd, refer), g in cab.groupby(["cd", "refer"]):
        info[(int(cd), refer)] = {
            "first": g["receb"].min(), "last": g["receb"].max(),
            "versions": int(g["versao"].nunique()) or 1,
        }
    return info


def ler_trimestres(zip_bytes: bytes, ano: int, cds: set[int] | None = None) -> list[Trimestre]:
    """Um ``Trimestre`` por (companhia, data-base) com DRE no ZIP do ``ano``.

    Prefere o consolidado: o individual só entra para a data-base em que a
    companhia não publicou DRE consolidada.
    """
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    info = _proveniencia(z, ano)
    feitos: set[tuple[int, str]] = set()
    out: list[Trimestre] = []
    for escopo in ("con", "ind"):
        partes = []
        for g in _GRUPOS:
            df = _ler(z, f"itr_cia_aberta_{g}_{escopo}_{ano}.csv")
            if df is not None and not df.empty:
                df["grupo"] = "DRE" if g == "DRE" else "BP_DFC"
                partes.append(df)
        if not partes:
            continue
        df = pd.concat(partes, ignore_index=True)
        if cds is not None:
            df = df[df["cd"].isin(cds)]
        for (cd, refer), g in df.groupby(["cd", "DT_REFER"], sort=True):
            dre = g[g["grupo"] == "DRE"]
            if dre.empty or (int(cd), refer) in feitos:
                continue
            feitos.add((int(cd), refer))
            fim = pd.Timestamp(refer)
            dre = dre.assign(ini=pd.to_datetime(dre["DT_INI_EXERC"], errors="coerce"))
            ini_acum = dre["ini"].min()
            # coluna "trimestre": a de ~3 meses terminando na data-base. O arquivo traz
            # também colunas de 1 ou 2 meses (valor 0); pegar a de início mais tardio
            # gravava esse zero como trimestre (90 linhas nos dados reais, 2011-2022).
            dur = (fim - dre["ini"]).dt.days
            cand = dre.loc[dur.between(MIN_DIAS_TRIMESTRE, MAX_DIAS_TRIMESTRE), "ini"]
            ini_tri = cand.max() if len(cand) else pd.NaT
            resto = g[g["grupo"] != "DRE"]
            ytd = _contas(pd.concat([dre[dre["ini"] == ini_acum], resto]))
            tri: dict = {}
            if pd.notna(ini_tri):
                tri = _contas(dre[dre["ini"] == ini_tri])
            meses = (round((fim - ini_acum).days / 30.4375)
                     if pd.notna(ini_acum) else None)
            p = info.get((int(cd), fim), {})
            out.append(Trimestre(
                cd_cvm=int(cd), ano=ano, period_end_date=fim,
                ytd_start_date=ini_acum if pd.notna(ini_acum) else None,
                ytd_months=int(meses) if meses is not None else None,
                first_delivered_at=p.get("first"), last_delivered_at=p.get("last"),
                versions=p.get("versions", 1), consolidado=(escopo == "con"),
                valores=_valores(ytd, tri)))
    return sorted(out, key=lambda t: (t.cd_cvm, t.period_end_date))


# --------------------------------------------------------------------------
# Banco (só armazém local)
# --------------------------------------------------------------------------
_COLS_SQL = ", ".join(f"{c} numeric" for c in COLUNAS_VALOR)
DDL = (
    f"""
    CREATE TABLE IF NOT EXISTS {TABELA} (
        cd_cvm               integer      NOT NULL,
        period_end_date      date         NOT NULL,
        year                 integer      NOT NULL,
        ytd_start_date       date,
        ytd_months           integer,
        consolidated         boolean      NOT NULL,
        {_COLS_SQL},
        first_delivered_at   date,
        last_delivered_at    date,
        versions             integer      NOT NULL DEFAULT 1,
        source               text         NOT NULL,
        source_url           text         NOT NULL,
        archive_sha256       text         NOT NULL,
        collected_at         timestamptz  NOT NULL,
        parser_name          text         NOT NULL,
        parser_version       text         NOT NULL,
        PRIMARY KEY (cd_cvm, period_end_date)
    )
    """,
    f"CREATE INDEX IF NOT EXISTS ix_cvm_itr_trimestral_year ON {TABELA} (year)",
)

_BATCH = 500
_CAMPOS = (["cd_cvm", "period_end_date", "year", "ytd_start_date", "ytd_months",
            "consolidated", *COLUNAS_VALOR, "first_delivered_at", "last_delivered_at",
            "versions", "source", "source_url", "archive_sha256", "collected_at",
            "parser_name", "parser_version"])
_TIPOS = {"cd_cvm": "integer", "period_end_date": "date", "year": "integer",
          "ytd_start_date": "date", "ytd_months": "integer", "consolidated": "boolean",
          "first_delivered_at": "date", "last_delivered_at": "date",
          "versions": "integer", "source": "text", "source_url": "text",
          "archive_sha256": "text", "collected_at": "timestamptz",
          "parser_name": "text", "parser_version": "text"}


def linhas_do_ano(zip_bytes: bytes, ano: int, *, url: str, coletado: datetime,
                  cds: set[int] | None = None) -> list[dict]:
    sha = hashlib.sha256(zip_bytes).hexdigest()
    out = []
    for t in ler_trimestres(zip_bytes, ano, cds):
        linha = {
            "cd_cvm": t.cd_cvm, "period_end_date": _data(t.period_end_date),
            "year": t.ano, "ytd_start_date": _data(t.ytd_start_date),
            "ytd_months": t.ytd_months, "consolidated": bool(t.consolidado),
            "first_delivered_at": _data(t.first_delivered_at),
            "last_delivered_at": _data(t.last_delivered_at),
            "versions": int(t.versions),
            "source": SOURCE, "source_url": url, "archive_sha256": sha,
            "collected_at": coletado.isoformat(),
            "parser_name": PARSER_NAME, "parser_version": PARSER_VERSION,
        }
        for c in COLUNAS_VALOR:
            linha[c] = _num(t.valores.get(c))
        out.append(linha)
    return out


def garantir_schema(conn) -> None:
    for ddl in DDL:
        conn.execute(text(ddl))


def _sql_upsert() -> str:
    tipos = {c: _TIPOS.get(c, "numeric") for c in _CAMPOS}
    cols = ", ".join(_CAMPOS)
    rec = ", ".join(f"{c} {tipos[c]}" for c in _CAMPOS)
    sets = ", ".join(f"{c}=EXCLUDED.{c}" for c in _CAMPOS
                     if c not in ("cd_cvm", "period_end_date"))
    return f"""
        INSERT INTO {TABELA} ({cols})
        SELECT {cols} FROM jsonb_to_recordset(CAST(:linhas AS jsonb)) AS x({rec})
        ON CONFLICT (cd_cvm, period_end_date) DO UPDATE SET {sets}
    """


def ingerir_ano(engine, ano: int, zip_bytes: bytes, *, url: str | None = None,
                cds: set[int] | None = None, gravar: bool = True) -> dict:
    """Lê o ZIP do ``ano`` e grava (ou só conta, se ``gravar=False``).

    Repetível: a chave é (cd_cvm, period_end_date) e a repetição só reescreve a
    mesma linha. Só grava no armazém local (``exigir_local``).
    """
    from data_pipeline.market.b3_precos import exigir_local

    exigir_local(engine)
    url = url or ITR_URL.format(ano=ano)
    coletado = datetime.now(timezone.utc)
    linhas = linhas_do_ano(zip_bytes, ano, url=url, coletado=coletado, cds=cds)
    rel = {"ano": ano, "linhas": len(linhas), "gravadas": 0,
           "consolidadas": sum(1 for x in linhas if x["consolidated"])}
    if not linhas or not gravar:
        return rel
    with engine.begin() as conn:
        garantir_schema(conn)
    sql = text(_sql_upsert())
    for i in range(0, len(linhas), _BATCH):
        lote = linhas[i:i + _BATCH]
        with engine.begin() as conn:
            conn.execute(sql, {"linhas": json.dumps(lote, ensure_ascii=False)})
        rel["gravadas"] += len(lote)
    return rel


def achar_zip(ano: int, pastas: list[Path]) -> bytes | None:
    for p in pastas:
        f = p / f"itr_cia_aberta_{ano}.zip"
        if f.exists():
            return f.read_bytes()
    return None


def baixar_zip(ano: int, timeout: int = 900, tentativas: int = 3) -> bytes:
    import requests

    ultimo: Exception | None = None
    for _ in range(tentativas):
        try:
            r = requests.get(ITR_URL.format(ano=ano), timeout=timeout)
            r.raise_for_status()
            return r.content
        except requests.RequestException as e:  # rede instável: tenta de novo
            ultimo = e
    raise RuntimeError(f"ITR {ano}: download falhou depois de {tentativas} tentativas: {ultimo}")
