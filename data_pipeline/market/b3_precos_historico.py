"""Preco diario da B3 ANTES de 2010 (COTAHIST 1986-2009) no armazem local.

Por que uma tabela a parte
--------------------------
`market.b3_security_history` comeca em 2010 e e lida por varias contas (Memoria
de Mercado, safras, liquidez). Misturar 24 anos mais antigos nela mudaria essas
contas sem aviso, por tres razoes medidas nos arquivos:

* **Moeda.** Ate junho de 1994 o preco esta em cruzeiro, cruzado, cruzado novo
  ou cruzeiro real. O salto na troca de moeda aparece como "queda de 99,9%" em
  qualquer serie de retorno. Aqui cada linha guarda a moeda do dia e o preco
  convertido para real pelo fator legal (`close_unitario_brl`).
* **Codigo do papel.** Ate meados de 1998 o ticker e de tres letras mais um
  espaco ("BBD 4"). O codigo moderno ("BBDC4") sai do codigo do emissor que o
  proprio arquivo traz no campo do ISIN. E uma **inferencia**, e por isso mora
  numa coluna propria (`ticker_equivalente_inferido`); o `ticker` e sempre o que
  o arquivo disse.
* **Preco bruto.** Como em 2010+, o arquivo nao e ajustado por desdobramento
  nem por provento. O fator de ajuste do armazem (`price_adjustment_factor`)
  so comeca em 2010. Retorno medido aqui, antes de 2010, precisa ajustar por
  evento ou aceitar saltos de desdobramento.

Medido nos arquivos (11/12/2026): a mediana do salto de preco na troca de
moeda ficou em ~1.000x em 02/1986, 01/1989 e 08/1993, ~1x em 03/1990 e ~2.500x
em 07/1994 -- o esperado dos fatores legais (1.000, 1.000, 1, 1.000, 2.750),
com ruido da inflacao da epoca.

Onde grava
----------
So no armazem local (`exigir_local`). Nada disto vai para o Supabase.

Proveniencia
------------
URL, sha256 do ZIP, data de coleta e a **data de geracao do arquivo** (o
cabecalho "00" do COTAHIST). Os anos de 1986 a 1998 foram gerados pela B3 em
10/12/1999: o preco e do pregao, mas o arquivo so passou a existir naquela
data -- nao serve como "data em que o mercado soube" de um dado fundamental.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import text

from data_pipeline.market import b3_cotahist
from data_pipeline.market.b3_precos import exigir_local, preparar_linhas
from data_pipeline.market.fii_b3_history import fetch_year
from data_pipeline.market.repository import save_raw_payload

SOURCE = "b3_cotahist"
PARSER_NAME = "b3_cotahist_pre2010"
PARSER_VERSION = "1.0.0"
PRIMEIRO_ANO = 1986
ULTIMO_ANO = 2009
_LOGGER = logging.getLogger(__name__)
_BATCH_SIZE = 5_000

#: (primeiro dia, codigo, quantas unidades daquela moeda valem 1 real).
#: Fatores legais cumulativos: Real = 2.750 Cr$ reais (Lei 8.880/94);
#: Cr$ real = 1.000 Cr$ (MP 336/93); Cr$ = 1 NCz$ (Lei 8.024/90);
#: NCz$ = 1.000 Cz$ (MP 32/89); Cz$ = 1.000 Cr$ antigos (DL 2.284/86).
MOEDAS = (
    (date(1994, 7, 1), "BRL", 1),
    (date(1993, 8, 1), "CRR", 2_750),
    (date(1990, 3, 16), "CRZ", 2_750_000),
    (date(1989, 1, 16), "NCZ", 2_750_000),
    (date(1986, 2, 28), "CZ", 2_750_000_000),
    (date(1900, 1, 1), "CRZ_ANTIGO", 2_750_000_000_000),
)

_TICKER_ANTIGO = re.compile(r"^([A-Z]{2,3})\s+(\d{1,2})$")


def moeda_do_dia(dia: date) -> tuple[str, int]:
    """Moeda em vigor na data e quantas unidades dela valem 1 real."""
    for inicio, codigo, fator in MOEDAS:
        if dia >= inicio:
            return codigo, fator
    raise ValueError(f"data sem moeda conhecida: {dia}")


def equivalente_moderno(ticker: str, isin: str | None) -> str | None:
    """Codigo moderno de um ticker antigo, inferido do codigo do emissor.

    ``BBD 4`` com campo ISIN ``BBDCACPN`` vira ``BBDC4``. Nos arquivos de 1998
    o campo ja traz o ISIN de 12 posicoes (``BRACESACNOR5``) e o emissor sao as
    posicoes 2-6. Devolve ``None`` se o ticker ja esta no formato moderno ou se
    o campo nao traz quatro letras de emissor -- ausencia, nunca chute.
    """
    achado = _TICKER_ANTIGO.match(ticker.strip())
    if not achado or not isin:
        return None
    codigo = isin.strip().upper()
    emissor = codigo[2:6] if len(codigo) == 12 and codigo.startswith("BR") else codigo[:4]
    if not re.fullmatch(r"[A-Z]{4}", emissor):
        return None
    return f"{emissor}{achado.group(2)}"


def data_de_geracao(conteudo: bytes) -> date | None:
    """Data de geracao do arquivo, lida do cabecalho ``00COTAHIST.AAAABOVESPA AAAAMMDD``."""
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(conteudo)) as compactado:
        membros = [n for n in compactado.namelist() if not n.endswith("/")]
        if not membros:
            return None
        with compactado.open(membros[0]) as arquivo:
            primeira = arquivo.readline().decode("latin-1")
    achado = re.search(r"BOVESPA\s+(\d{8})", primeira)
    if not achado:
        return None
    try:
        return datetime.strptime(achado.group(1), "%Y%m%d").date()
    except ValueError:
        return None


def preparar(linhas: list[dict]) -> list[dict]:
    """Acrescenta moeda, preco em real e equivalente moderno. Sem estimar nada."""
    saida: list[dict] = []
    for linha in preparar_linhas(linhas):
        dia = date.fromisoformat(linha["trade_date"])
        moeda, fator = moeda_do_dia(dia)
        saida.append({
            **linha,
            "moeda": moeda,
            "fator_para_real": fator,
            "close_unitario_brl": float(linha["close_unitario"]) / fator,
            "ticker_equivalente_inferido": equivalente_moderno(
                linha["ticker"], linha.get("isin")),
        })
    return saida


def duplicados(linhas: list[dict]) -> list[tuple[str, str]]:
    """Pares (ticker, data) repetidos -- a chave unica da tabela os recusaria."""
    vistos: set[tuple[str, str]] = set()
    repetidos: list[tuple[str, str]] = []
    for linha in linhas:
        chave = (linha["ticker"], linha["trade_date"])
        if chave in vistos:
            repetidos.append(chave)
        vistos.add(chave)
    return repetidos


DDL = (
    """
    CREATE TABLE IF NOT EXISTS market.b3_security_history_pre2010 (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        ticker text NOT NULL,
        ticker_equivalente_inferido text,
        trade_date date NOT NULL,
        bdi text NOT NULL,
        issuer_short_name text,
        specification text,
        isin text,
        open numeric, high numeric, low numeric, average numeric,
        close numeric NOT NULL CHECK (close > 0),
        fator_cotacao integer,
        close_unitario numeric NOT NULL CHECK (close_unitario > 0),
        moeda text NOT NULL,
        fator_para_real numeric NOT NULL,
        close_unitario_brl numeric NOT NULL CHECK (close_unitario_brl > 0),
        trades integer, quantity bigint, financial_volume numeric,
        source text NOT NULL,
        source_url text NOT NULL,
        raw_payload_id bigint,
        collected_at timestamptz NOT NULL,
        archive_sha256 text NOT NULL,
        archive_generated_on date,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT b3_security_history_pre2010_ticker_data_key
            UNIQUE (ticker, trade_date)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_b3_hist_pre2010_equiv
        ON market.b3_security_history_pre2010
           (ticker_equivalente_inferido, trade_date)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_b3_hist_pre2010_data
        ON market.b3_security_history_pre2010 (trade_date)
    """,
)


def garantir_schema(conn) -> None:
    # A tabela de cargas e a mesma do COTAHIST atual (uma por arquivo).
    from data_pipeline.market import b3_precos

    for ddl in b3_precos.DDL:
        if "b3_archive_loads" in ddl:
            conn.execute(text(ddl))
    for ddl in DDL:
        conn.execute(text(ddl))


def ingerir_ano(engine, ano: int, *, conteudo: bytes | None = None,
                origem: str | None = None) -> dict:
    """Ingere um ano antigo. Reentrante: ano ja concluido e ignorado."""
    if not PRIMEIRO_ANO <= ano <= ULTIMO_ANO:
        raise ValueError(f"este ingestor cobre {PRIMEIRO_ANO}-{ULTIMO_ANO}, nao {ano}")
    exigir_local(engine)
    relatorio = {"ano": ano, "status": "completed", "linhas": 0, "tickers": 0,
                 "pulado": False}
    if conteudo is None:
        conteudo, url, headers = fetch_year(ano)
    else:
        url, headers = origem or f"local:COTAHIST_A{ano}.ZIP", {}
    sha = hashlib.sha256(conteudo).hexdigest()

    with engine.begin() as conn:
        garantir_schema(conn)
        concluido = conn.execute(text("""
            SELECT status='completed' FROM market.b3_archive_loads
             WHERE archive_year=:ano AND archive_sha256=:sha
               AND parser_name=:parser AND parser_version=:versao
        """), {"ano": ano, "sha": sha, "parser": PARSER_NAME,
               "versao": PARSER_VERSION}).scalar()
    if concluido:
        _LOGGER.info("COTAHIST %s (pre-2010) ja concluido, ignorado", ano)
        return {**relatorio, "pulado": True}

    linhas = preparar(b3_cotahist.ler_linhas(conteudo))
    if not linhas:
        raise RuntimeError(f"COTAHIST {ano} sem nenhuma linha de acao")
    fora = {linha["trade_date"][:4] for linha in linhas} - {str(ano)}
    if fora:
        raise RuntimeError(f"COTAHIST {ano} traz datas de outro ano: {sorted(fora)}")
    repetidos = duplicados(linhas)
    if repetidos:
        # Nao se escolhe um fechamento em silencio: o ano para e o caso e dito.
        raise RuntimeError(
            f"COTAHIST {ano}: {len(repetidos)} pares (ticker, data) repetidos, "
            f"ex.: {repetidos[:3]}")
    gerado = data_de_geracao(conteudo)
    coletado = datetime.now(timezone.utc)
    relatorio["linhas"] = len(linhas)
    relatorio["tickers"] = len({linha["ticker"] for linha in linhas})

    with engine.begin() as conn:
        raw_id = save_raw_payload(
            conn, None, "b3/cotahist/pre2010",
            {"ano": ano, "sha256": sha, "linhas": len(linhas),
             "gerado_em": gerado.isoformat() if gerado else None,
             "parser": PARSER_NAME, "parser_version": PARSER_VERSION},
            request_params={"year": ano}, response_headers=headers,
            collected_at=coletado, source=SOURCE,
            request_fingerprint=hashlib.sha256(
                f"{url}|{PARSER_NAME}".encode()).hexdigest(),
        )
        conn.execute(text("""
            INSERT INTO market.b3_archive_loads (
                archive_year,archive_sha256,parser_name,parser_version,source_url,
                expected_rows,loaded_rows,status,raw_payload_id,error_message,updated_at
            ) VALUES (:ano,:sha,:parser,:versao,:url,:esperado,0,'running',:raw,NULL,now())
            ON CONFLICT (archive_year,archive_sha256,parser_name,parser_version)
            DO UPDATE SET source_url=EXCLUDED.source_url,
                          expected_rows=EXCLUDED.expected_rows,
                          status='running', raw_payload_id=EXCLUDED.raw_payload_id,
                          error_message=NULL, updated_at=now()
        """), {"ano": ano, "sha": sha, "parser": PARSER_NAME,
               "versao": PARSER_VERSION, "url": url, "esperado": len(linhas),
               "raw": raw_id})

    payload = [{**linha, "source_url": url, "raw_payload_id": raw_id,
                "collected_at": coletado.isoformat(), "archive_sha256": sha,
                "archive_generated_on": gerado.isoformat() if gerado else None}
               for linha in linhas]
    gravadas = 0
    for inicio in range(0, len(payload), _BATCH_SIZE):
        lote = payload[inicio:inicio + _BATCH_SIZE]
        with engine.begin() as conn:
            resultado = conn.execute(text("""
                INSERT INTO market.b3_security_history_pre2010 (
                    ticker,ticker_equivalente_inferido,trade_date,bdi,
                    issuer_short_name,specification,isin,open,high,low,average,
                    close,fator_cotacao,close_unitario,moeda,fator_para_real,
                    close_unitario_brl,trades,quantity,financial_volume,source,
                    source_url,raw_payload_id,collected_at,archive_sha256,
                    archive_generated_on
                ) SELECT ticker,ticker_equivalente_inferido,trade_date,bdi,
                    issuer_short_name,specification,isin,open,high,low,average,
                    close,fator_cotacao,close_unitario,moeda,fator_para_real,
                    close_unitario_brl,trades,quantity,financial_volume,:source,
                    source_url,raw_payload_id,collected_at,archive_sha256,
                    archive_generated_on
                FROM jsonb_to_recordset(CAST(:linhas AS jsonb)) AS x(
                    ticker text,ticker_equivalente_inferido text,trade_date date,
                    bdi text,issuer_short_name text,specification text,isin text,
                    open numeric,high numeric,low numeric,average numeric,
                    close numeric,fator_cotacao integer,close_unitario numeric,
                    moeda text,fator_para_real numeric,close_unitario_brl numeric,
                    trades integer,quantity bigint,financial_volume numeric,
                    source_url text,raw_payload_id bigint,collected_at timestamptz,
                    archive_sha256 text,archive_generated_on date
                ) ON CONFLICT (ticker,trade_date) DO UPDATE SET
                    ticker_equivalente_inferido=EXCLUDED.ticker_equivalente_inferido,
                    bdi=EXCLUDED.bdi, issuer_short_name=EXCLUDED.issuer_short_name,
                    specification=EXCLUDED.specification, isin=EXCLUDED.isin,
                    open=EXCLUDED.open, high=EXCLUDED.high, low=EXCLUDED.low,
                    average=EXCLUDED.average, close=EXCLUDED.close,
                    fator_cotacao=EXCLUDED.fator_cotacao,
                    close_unitario=EXCLUDED.close_unitario, moeda=EXCLUDED.moeda,
                    fator_para_real=EXCLUDED.fator_para_real,
                    close_unitario_brl=EXCLUDED.close_unitario_brl,
                    trades=EXCLUDED.trades, quantity=EXCLUDED.quantity,
                    financial_volume=EXCLUDED.financial_volume,
                    source_url=EXCLUDED.source_url,
                    raw_payload_id=EXCLUDED.raw_payload_id,
                    collected_at=EXCLUDED.collected_at,
                    archive_sha256=EXCLUDED.archive_sha256,
                    archive_generated_on=EXCLUDED.archive_generated_on
            """), {"source": SOURCE,
                   "linhas": json.dumps(lote, ensure_ascii=False)})
        gravadas += resultado.rowcount if resultado.rowcount >= 0 else len(lote)

    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE market.b3_archive_loads
               SET loaded_rows=:n, status='completed', updated_at=now(),
                   completed_at=now()
             WHERE archive_year=:ano AND archive_sha256=:sha
               AND parser_name=:parser AND parser_version=:versao
        """), {"n": gravadas, "ano": ano, "sha": sha,
               "parser": PARSER_NAME, "versao": PARSER_VERSION})
    relatorio["gravadas"] = gravadas
    return relatorio


def ingerir(engine, *, anos: range | None = None, pasta_cache: Path | None = None,
            cache_apenas: bool = False) -> dict:
    """Ingere o intervalo. ``cache_apenas`` nao toca a rede."""
    from data_pipeline.market.fii_b3_history import CACHE_ROOT

    exigir_local(engine)
    pasta = pasta_cache or CACHE_ROOT
    geral = {"status": "completed", "anos": [], "linhas": 0, "erros": []}
    for ano in anos or range(PRIMEIRO_ANO, ULTIMO_ANO + 1):
        try:
            conteudo = None
            caminho = pasta / f"COTAHIST_A{ano}.ZIP"
            if caminho.exists():
                conteudo = caminho.read_bytes()
            elif cache_apenas:
                geral["erros"].append({"ano": ano, "erro": "ZIP ausente no cache"})
                continue
            relatorio = ingerir_ano(engine, ano, conteudo=conteudo)
            geral["anos"].append(relatorio)
            geral["linhas"] += relatorio["linhas"]
        except Exception as erro:  # noqa: BLE001 - um ano falho nao para os outros
            _LOGGER.exception("Falha no COTAHIST %s", ano)
            geral["erros"].append({"ano": ano, "erro": str(erro)[:500]})
    if geral["erros"]:
        geral["status"] = "partial" if geral["anos"] else "failed"
    return geral
