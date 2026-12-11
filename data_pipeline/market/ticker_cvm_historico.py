"""
data_pipeline/market/ticker_cvm_historico.py — ticker -> codigo_cvm, ano a ano.

Por que existe (11/12/2026). ``market.ticker_cvm`` guarda só o mapa de HOJE e é
montado com o FCA dos últimos três anos. Quem saiu da bolsa, trocou de código ou
foi incorporado antes disso ficou sem ponte para os balanços da CVM
(``cvm_dfp_anual``, ``cvm_itr_trimestral``). Aqui o FCA de cada ano vira uma
observação: "no FCA de <ano>, o código <ticker> pertencia ao CNPJ <x>, que o
cadastro da CVM identifica como codigo_cvm <y>".

Por que tabela própria e não mais linhas em ``ticker_cvm``:

* ``ticker_cvm`` não tem coluna de procedência; uma linha histórica ficaria
  indistinguível de uma vigente;
* quem lê ``ticker_cvm`` (universo da ingestão da brapi, sucessão de códigos,
  memória de mercado) passaria a ver, sem aviso, tickers mortos. Trocar isso é
  decisão a tomar com medição, não efeito colateral de uma carga.

Só entra o que a CVM DIZ. Nada é inferido:

* sem casamento por nome de empresa nem por raiz do ticker (testado contra o
  próprio FCA: o nome erra 1 em cada 30 e deixa 4 em cada 10 sem resposta);
* o FCA de 2010 a 2017 não traz ``Codigo_Negociacao`` (coluna vazia): esses anos
  ficam de fora, e o ticker que só existiu antes de 2018 continua sem ponte;
* um ticker pode aparecer com mais de um ``codigo_cvm`` ao longo dos anos
  (código reaproveitado por outra empresa). As observações ficam TODAS, uma por
  ano; quem consome decide pela data, com a janela de negociação ao lado.

``Data_Referencia`` do FCA é a data a que o documento se refere, NÃO a data em
que o mercado o viu (a entrega não vem neste arquivo). Para uso ponto-no-tempo,
trate o ano do FCA com atraso; ``data_inicio_negociacao`` e ``data_fim_negociacao``
são fatos do próprio ticker.

Procedência por linha: ``source``, ``source_url`` (do ZIP anual), ``archive_sha256``
(do CSV de valores mobiliários lido), ``cad_sha256`` (do cadastro usado na
junção), ``collected_at``.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import text

from core import cvm_cadastro as cad

logger = logging.getLogger(__name__)

SOURCE = "cvm_fca_valor_mobiliario"
PARSER_NAME = "ticker_cvm_historico"
PARSER_VERSION = "1.1.0"
REGRA = "fca_cnpj_igual_cadastro"  # CNPJ do FCA == CNPJ do cad_cia_aberta -> CD_CVM
TABELA = "market.ticker_cvm_historico"
# antes de 2018 a coluna Codigo_Negociacao do FCA vem vazia
ANO_MIN = 2018

DDL = (
    f"""
    CREATE TABLE IF NOT EXISTS {TABELA} (
        ticker                  text         NOT NULL,
        ano_fca                 integer      NOT NULL,
        codigo_cvm              integer      NOT NULL,
        cnpj                    text         NOT NULL,
        valor_mobiliario        text,
        mercado                 text,
        segmento                text,
        data_inicio_negociacao  date,
        data_fim_negociacao     date,
        janelas_negociacao      jsonb,
        fca_data_referencia     date,
        fca_id_documento        text,
        fca_versao              text,
        source                  text         NOT NULL,
        source_url              text         NOT NULL,
        archive_sha256          text         NOT NULL,
        cad_sha256              text         NOT NULL,
        collected_at            timestamptz  NOT NULL,
        parser_name             text         NOT NULL,
        parser_version          text         NOT NULL,
        regra_ligacao           text,
        PRIMARY KEY (ticker, ano_fca, codigo_cvm)
    )
    """,
    f"ALTER TABLE {TABELA} ADD COLUMN IF NOT EXISTS regra_ligacao text",
    f"CREATE INDEX IF NOT EXISTS ix_ticker_cvm_hist_cod ON {TABELA} (codigo_cvm)",
)

_BATCH = 1000
_CAMPOS = ("ticker", "ano_fca", "codigo_cvm", "cnpj", "valor_mobiliario", "mercado",
           "segmento", "data_inicio_negociacao", "data_fim_negociacao", "janelas_negociacao",
           "fca_data_referencia", "fca_id_documento", "fca_versao", "source",
           "source_url", "archive_sha256", "cad_sha256", "collected_at",
           "parser_name", "parser_version", "regra_ligacao")
_TIPOS = {"ano_fca": "integer", "codigo_cvm": "integer",
          "data_inicio_negociacao": "date", "data_fim_negociacao": "date",
          "fca_data_referencia": "date", "collected_at": "timestamptz",
          "janelas_negociacao": "jsonb"}


def sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def _junta(valores) -> str | None:
    """Valores distintos e nao vazios, em ordem, separados por ' | '."""
    return " | ".join(sorted({v for v in valores if v})) or None


def _casco(janelas: list[dict]) -> tuple[str | None, str | None]:
    """Menor inicio e maior fim das janelas COM inicio informado.

    Se alguma delas segue aberta (sem fim), o fim fica ``None``: aberto, nunca
    um fim inventado. Linha sem inicio (balcao) nao entra na conta.
    """
    com_inicio = [j for j in janelas if j["inicio"]]
    if not com_inicio:
        return None, None
    fim = None if any(j["fim"] is None for j in com_inicio) else max(j["fim"] for j in com_inicio)
    return min(j["inicio"] for j in com_inicio), fim


def linhas_do_ano(fca_csv: bytes, cadastro: dict[str, dict], ano: int, *, url: str,
                  cad_sha: str, coletado: datetime) -> tuple[list[dict], dict]:
    """Observações do ano, uma por (ticker, codigo_cvm). Devolve (linhas, sobras).

    O FCA repete o mesmo ticker quando ele teve mais de uma janela de negociação
    no ano (relistagem, mudança de segmento) ou aparece também no balcão. As
    linhas se agrupam; todas as janelas ficam em ``janelas_negociacao`` e o
    início/fim da linha é o casco delas (ver ``_casco``).

    ``sobras`` conta o que ficou de fora, para o relatório: CNPJ que o cadastro
    não conhece (``sem_cadastro``) e linhas que se juntaram a outra (``agrupadas``).
    ``janelas_negociacao`` fica como lista de dicts: o lote inteiro é serializado
    uma vez só (em ``ingerir_ano``), para o banco receber um array jsonb e não
    uma string JSON dentro do jsonb.
    """
    arq_sha = sha256(fca_csv)
    grupos: dict[tuple[str, int], list[dict]] = {}
    sobras = {"sem_cadastro": 0, "agrupadas": 0}
    for r in cad.parse_fca_valmob_detalhado(fca_csv):
        meta = cadastro.get(r["cnpj"])
        if not meta:
            sobras["sem_cadastro"] += 1
            continue
        g = grupos.setdefault((r["ticker"], meta["codigo_cvm"]), [])
        if g:
            sobras["agrupadas"] += 1
        g.append(r)
    linhas: list[dict] = []
    for (ticker, cod), rs in grupos.items():
        janelas = [{"mercado": r["mercado"], "inicio": _iso(r["data_inicio_negociacao"]),
                    "fim": _iso(r["data_fim_negociacao"])} for r in rs]
        ini, fim = _casco(janelas)
        linhas.append({
            "ticker": ticker, "ano_fca": ano, "codigo_cvm": cod, "cnpj": rs[0]["cnpj"],
            "valor_mobiliario": _junta(r["valor_mobiliario"] for r in rs),
            "mercado": _junta(r["mercado"] for r in rs),
            "segmento": _junta(r["segmento"] for r in rs),
            "data_inicio_negociacao": ini, "data_fim_negociacao": fim,
            "janelas_negociacao": janelas,  # lista; so vira texto ao serializar o lote
            "fca_data_referencia": _iso(rs[0]["fca_data_referencia"]),
            "fca_id_documento": rs[0]["fca_id_documento"], "fca_versao": rs[0]["fca_versao"],
            "source": SOURCE, "source_url": url, "archive_sha256": arq_sha,
            "cad_sha256": cad_sha, "collected_at": coletado.isoformat(),
            "parser_name": PARSER_NAME, "parser_version": PARSER_VERSION, "regra_ligacao": REGRA,
        })
    return linhas, sobras


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def garantir_schema(conn) -> None:
    for ddl in DDL:
        conn.execute(text(ddl))


def _sql_upsert() -> str:
    cols = ", ".join(_CAMPOS)
    defs = ", ".join(f"{c} {_TIPOS.get(c, 'text')}" for c in _CAMPOS)
    sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in _CAMPOS
                     if c not in ("ticker", "ano_fca", "codigo_cvm"))
    return f"""
        INSERT INTO {TABELA} ({cols})
        SELECT {cols} FROM jsonb_to_recordset(CAST(:linhas AS jsonb)) AS t({defs})
        ON CONFLICT (ticker, ano_fca, codigo_cvm) DO UPDATE SET {sets}
    """


def ingerir_ano(engine, ano: int, fca_csv: bytes, cadastro: dict[str, dict], *,
                cad_sha: str, gravar: bool = True) -> dict:
    """Lê o FCA do ``ano`` e grava (ou só conta, se ``gravar=False``).

    Repetível: a chave é (ticker, ano_fca, codigo_cvm). Só grava no armazém
    local (``exigir_local``).
    """
    from data_pipeline.market.b3_precos import exigir_local

    exigir_local(engine)
    linhas, sobras = linhas_do_ano(
        fca_csv, cadastro, ano, url=cad.FCA_ZIP.format(year=ano), cad_sha=cad_sha,
        coletado=datetime.now(timezone.utc))
    rel = {"ano": ano, "linhas": len(linhas), "gravadas": 0, **sobras}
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
