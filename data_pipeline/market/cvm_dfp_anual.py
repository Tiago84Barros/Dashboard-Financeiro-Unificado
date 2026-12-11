"""
data_pipeline/market/cvm_dfp_anual.py — DFP anual da CVM no armazém local.

Por que existe (11/12/2026). Os balanços do armazém (``market.income_statements``
e irmãs) vêm de uma fonte só, a brapi, e só cobrem quem ela ainda lista. Quem
trocou de código ou saiu da bolsa (a BRF antiga, a JBS antiga, CELP3, IGTA3...)
ficou sem balanço em alguns ou em todos os exercícios, embora a CVM tenha
publicado a DFP de todas. Aqui a DFP vira linhas numa tabela PRÓPRIA, só no
armazém local, com procedência por linha.

Por que tabela própria e não as três existentes:

* as existentes não têm coluna de fonte: uma linha da CVM ficaria
  indistinguível de uma da brapi, e as duas medem coisas um pouco diferentes
  (``medir_divergencia_brapi_cvm.py``);
* quem as lê (seleção B3, safras, backtests) passaria a ver, sem aviso, um
  universo maior e outra fonte. Trocar isso é decisão a tomar com medição, não
  efeito colateral de uma carga.

As colunas levam o MESMO nome das tabelas do armazém (``revenue``, ``equity``,
``operating_cash_flow``...), para quem quiser unir as fontes no futuro.

Valor que a DFP não entrega fica NULL. Nada é estimado. Ficam FORA da tabela:

* ``ebitda`` (a CVM não tem a linha), ``capex`` e ``free_cash_flow`` (dependem
  de leitura de nota explicativa);
* ``cash``, ``gross_debt`` e ``net_debt``: conferidos contra os balanços da
  brapi já carregados, só uns 40–50% batem dentro de 1%. A definição de caixa
  e de dívida bruta da brapi não é a da CVM (aplicações financeiras, debêntures,
  arrendamento). Gravar com o mesmo nome enganaria quem uniu as fontes. Entram
  quando houver regra auditável.

Procedência por linha: ``source``, ``source_url`` (do ZIP), ``archive_sha256``,
``collected_at``, ``first_delivered_at`` (DT_RECEB da PRIMEIRA versão: quando o
mercado viu o número), ``last_delivered_at`` e ``versions``. Os valores são os
da ÚLTIMA versão (o arquivo de dados abertos só guarda essa); quando
``versions > 1`` o número pode ter mudado depois de ``first_delivered_at``.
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

logger = logging.getLogger(__name__)

SOURCE = "cvm_dfp"
PARSER_NAME = "cvm_dfp_anual"
PARSER_VERSION = "1.0.0"
DFP_URL = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip"
ANO_MIN = 2010
TABELA = "market.cvm_dfp_anual"

# Colunas de valor, com o nome que têm nas tabelas do armazém.
COLUNAS_VALOR = (
    "revenue", "gross_profit", "ebit", "net_income", "eps_on", "eps_pn",
    "total_assets", "total_liabilities", "equity",
    "current_assets", "current_liabilities",
    "operating_cash_flow", "investing_cash_flow", "financing_cash_flow",
)


# --------------------------------------------------------------------------
# A ligação CVM -> colunas do armazém. É UMA função; ninguém mais mapeia conta.
# --------------------------------------------------------------------------
def _pl_total(dem: bs.DemonstracaoAnual) -> float | None:
    c = dem.contas
    cod = bs._conta_de_topo(c, "2", lambda d: "patrimonio liquido" in d) or "2.03"
    return bs._v(c, cod)


def mapear_contas(dem: bs.DemonstracaoAnual) -> dict[str, float | None]:
    """Valores da DFP no vocabulário do armazém (R$, não em milhares).

    Reaproveita ``b3_saidas.fundamentos`` (já testada contra os planos de
    contas comercial, de bancos e de seguradoras) e acrescenta as linhas que o
    armazém tem e aquela função não devolve.
    """
    c = dem.contas
    f = bs.fundamentos(dem, "3")
    ativo = f["total_assets"]
    pl_total = _pl_total(dem)
    return {
        "revenue": f["revenue"],
        "gross_profit": bs._v(c, "3.03"),
        "ebit": f["ebit"],
        "net_income": f["net_income"],
        "eps_on": bs.lpa_da_classe(c, "3", manter_zero=True),
        "eps_pn": bs.lpa_da_classe(c, "4", manter_zero=True),
        "total_assets": ativo,
        "total_liabilities": (ativo - pl_total) if ativo is not None and pl_total is not None else None,
        "equity": f["equity"],
        "current_assets": f["current_assets"],
        "current_liabilities": f["current_liabilities"],
        "operating_cash_flow": f["fco"],
        "investing_cash_flow": bs._v(c, "6.02"),
        "financing_cash_flow": bs._v(c, "6.03"),
    }


# --------------------------------------------------------------------------
# Leitura do ZIP
# --------------------------------------------------------------------------
@dataclass
class Exercicio:
    cd_cvm: int
    ano: int
    period_end_date: pd.Timestamp | None
    first_delivered_at: pd.Timestamp | None
    last_delivered_at: pd.Timestamp | None
    versions: int
    consolidado: bool
    valores: dict[str, float | None]


def cds_com_dre(zip_bytes: bytes, ano: int) -> set[int]:
    """Códigos CVM que têm DRE (consolidada ou individual) neste ZIP."""
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    out: set[int] = set()
    for escopo in ("con", "ind"):
        dre = bs._ler_csv(z, f"dfp_cia_aberta_DRE_{escopo}_{ano}.csv")
        if dre is not None:
            out |= set(pd.to_numeric(dre["CD_CVM"], errors="coerce").dropna().astype(int))
    return out


def uma_data_base_por_companhia(zip_bytes: bytes, ano: int) -> bytes:
    """Devolve o ZIP só com a data-base MAIS RECENTE de cada companhia.

    Achado do Codex (PR #870). Quem muda o fim do exercício, ou reapresenta um
    exercício antigo, aparece com duas ``DT_REFER`` no mesmo ZIP do ano. O leitor
    (``b3_saidas.ler_dfp``) guarda a primeira ocorrência de cada conta sem olhar a
    data, e a linha misturaria períodos sob uma data só. Nos dados reais são 19
    pares companhia-ano em 2010-2025. A tabela tem uma linha por (companhia, ano):
    fica a data-base mais recente, escolhida pelas DRE (con e ind), e o filtro vale
    para todos os arquivos do ZIP. Sem duplicidade devolve o mesmo ``zip_bytes``.
    """
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    refs = []
    for escopo in ("con", "ind"):
        dre = bs._ler_csv(z, f"dfp_cia_aberta_DRE_{escopo}_{ano}.csv")
        if dre is not None and {"CD_CVM", "DT_REFER"} <= set(dre.columns):
            refs.append(pd.DataFrame({
                "cd": pd.to_numeric(dre["CD_CVM"], errors="coerce"),
                "ref": pd.to_datetime(dre["DT_REFER"], errors="coerce"),
            }))
    if not refs:
        return zip_bytes
    r = pd.concat(refs).dropna()
    if (r.groupby("cd")["ref"].nunique() <= 1).all():
        return zip_bytes
    escolhida = r.groupby("cd")["ref"].max()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as novo:
        for nome in z.namelist():
            df = bs._ler_csv(z, nome) if nome.lower().endswith(".csv") else None
            if df is None or not {"CD_CVM", "DT_REFER"} <= set(df.columns):
                novo.writestr(nome, z.read(nome))
                continue
            cd = pd.to_numeric(df["CD_CVM"], errors="coerce")
            ref = pd.to_datetime(df["DT_REFER"], errors="coerce")
            alvo = cd.map(escolhida)
            df = df[(ref == alvo) | alvo.isna()]
            novo.writestr(nome, df.to_csv(sep=";", index=False).encode("latin1", "replace"))
    return out.getvalue()


def ler_exercicios(zip_bytes: bytes, ano: int, cds: set[int] | None = None) -> list[Exercicio]:
    """Um ``Exercicio`` por companhia com DRE no ZIP do ``ano``.

    ``cds=None`` lê todas as que têm DRE. Cada companhia entra com UMA data-base
    (a mais recente do ZIP): ver ``uma_data_base_por_companhia``.
    """
    zip_bytes = uma_data_base_por_companhia(zip_bytes, ano)
    if cds is None:
        cds = cds_com_dre(zip_bytes, ano)
    dems = bs.ler_dfp(zip_bytes, ano, cds)
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    cab = bs._ler_csv(z, f"dfp_cia_aberta_{ano}.csv")
    info: dict[int, dict] = {}
    if cab is not None:
        cab["cd"] = pd.to_numeric(cab["CD_CVM"], errors="coerce")
        cab = cab[cab["cd"].isin(cds)].copy()
        cab["receb"] = pd.to_datetime(cab["DT_RECEB"], errors="coerce")
        cab["refer"] = pd.to_datetime(cab["DT_REFER"], errors="coerce")
        cab["versao"] = pd.to_numeric(cab["VERSAO"], errors="coerce")
        for cd, g in cab.groupby("cd"):
            info[int(cd)] = {
                "first": g["receb"].min(), "last": g["receb"].max(),
                "versions": int(g["versao"].nunique()) or 1,
                "end": g["refer"].max(),
            }
    out = []
    for cd, dem in sorted(dems.items()):
        i = info.get(cd, {})
        out.append(Exercicio(
            cd_cvm=cd, ano=ano,
            period_end_date=i.get("end"),
            first_delivered_at=i.get("first") if i else dem.available_at,
            last_delivered_at=i.get("last"),
            versions=i.get("versions", 1),
            consolidado=dem.consolidado,
            valores=mapear_contas(dem),
        ))
    return out


# --------------------------------------------------------------------------
# Banco (só armazém local)
# --------------------------------------------------------------------------
_COLS_SQL = ", ".join(f"{c} numeric" for c in COLUNAS_VALOR)
DDL = (
    f"""
    CREATE TABLE IF NOT EXISTS {TABELA} (
        cd_cvm               integer      NOT NULL,
        year                 integer      NOT NULL,
        period_end_date      date,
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
        PRIMARY KEY (cd_cvm, year)
    )
    """,
    f"CREATE INDEX IF NOT EXISTS ix_cvm_dfp_anual_year ON {TABELA} (year)",
)

_BATCH = 500


def _num(x):
    if x is None:
        return None
    try:
        if x != x:  # NaN
            return None
    except TypeError:
        return None
    return float(x)


def _data(x) -> str | None:
    if x is None or pd.isna(x):
        return None
    return pd.Timestamp(x).date().isoformat()


def linhas_do_ano(zip_bytes: bytes, ano: int, *, url: str, coletado: datetime,
                  cds: set[int] | None = None) -> list[dict]:
    sha = hashlib.sha256(zip_bytes).hexdigest()
    out = []
    for e in ler_exercicios(zip_bytes, ano, cds):
        linha = {
            "cd_cvm": e.cd_cvm, "year": e.ano,
            "period_end_date": _data(e.period_end_date),
            "consolidated": bool(e.consolidado),
            "first_delivered_at": _data(e.first_delivered_at),
            "last_delivered_at": _data(e.last_delivered_at),
            "versions": int(e.versions),
            "source": SOURCE, "source_url": url, "archive_sha256": sha,
            "collected_at": coletado.isoformat(),
            "parser_name": PARSER_NAME, "parser_version": PARSER_VERSION,
        }
        for c in COLUNAS_VALOR:
            linha[c] = _num(e.valores.get(c))
        out.append(linha)
    return out


def garantir_schema(conn) -> None:
    for ddl in DDL:
        conn.execute(text(ddl))


_CAMPOS = (["cd_cvm", "year", "period_end_date", "consolidated", *COLUNAS_VALOR,
            "first_delivered_at", "last_delivered_at", "versions", "source",
            "source_url", "archive_sha256", "collected_at", "parser_name",
            "parser_version"])
_TIPOS = {"cd_cvm": "integer", "year": "integer", "period_end_date": "date",
          "consolidated": "boolean", "first_delivered_at": "date",
          "last_delivered_at": "date", "versions": "integer", "source": "text",
          "source_url": "text", "archive_sha256": "text",
          "collected_at": "timestamptz", "parser_name": "text",
          "parser_version": "text"}


def _sql_upsert() -> str:
    tipos = {c: _TIPOS.get(c, "numeric") for c in _CAMPOS}
    cols = ", ".join(_CAMPOS)
    rec = ", ".join(f"{c} {tipos[c]}" for c in _CAMPOS)
    sets = ", ".join(f"{c}=EXCLUDED.{c}" for c in _CAMPOS if c not in ("cd_cvm", "year"))
    return f"""
        INSERT INTO {TABELA} ({cols})
        SELECT {cols} FROM jsonb_to_recordset(CAST(:linhas AS jsonb)) AS x({rec})
        ON CONFLICT (cd_cvm, year) DO UPDATE SET {sets}
    """


def ingerir_ano(engine, ano: int, zip_bytes: bytes, *, url: str | None = None,
                cds: set[int] | None = None, gravar: bool = True) -> dict:
    """Lê o ZIP do ``ano`` e grava (ou só conta, se ``gravar=False``).

    Repetível: a chave é (cd_cvm, year) e a repetição só reescreve a mesma
    linha. Só grava no armazém local (``exigir_local``).
    """
    from data_pipeline.market.b3_precos import exigir_local

    exigir_local(engine)
    url = url or DFP_URL.format(ano=ano)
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
        f = p / f"dfp_cia_aberta_{ano}.zip"
        if f.exists():
            return f.read_bytes()
    return None


def baixar_zip(ano: int, timeout: int = 600) -> bytes:
    import requests

    r = requests.get(DFP_URL.format(ano=ano), timeout=timeout)
    r.raise_for_status()
    return r.content
