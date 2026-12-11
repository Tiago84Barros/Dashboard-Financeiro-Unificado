# -*- coding: utf-8 -*-
"""Ingere no armazem LOCAL os fundamentos das empresas americanas extintas, pelo CIK.

Por que existe: `scripts/ingest_us_delisted.py` entra por TICKER, e so 1.926 das
12.107 saidas registradas em `market_us.delistings` tem ticker (quase nenhuma
antes de 2020: o inline-XBRL nao carrega o simbolo). As demais nunca tiveram o
balanco gravado, e o armazem fica so com sobrevivente. A SEC, porem, serve
`companyfacts` por CIK, com ou sem ticker.

O que este passo faz:

  - Para cada saida cujo CIK ainda nao esta em `market_us.companies`, baixa o
    companyfacts em data.sec.gov (fonte publica, sem chave) e grava a empresa
    (`companies.source = 'sec_edgar'`, `is_active = FALSE`) e as demonstracoes
    anuais e trimestrais, com a procedencia que o parser ja carrega: `source`,
    `source_version`, `available_at` (data em que o dado ficou conhecido) e
    `ingested_at` (data da coleta).
  - Liga `delistings.company_id` ao registro novo, para a saida e a empresa
    apontarem uma para a outra.

O que NAO faz:

  - Nao cria linha em `market_us.assets`: a tabela exige simbolo e o CIK sem
    ticker nao tem um. Sem ativo, a empresa fica no armazem como historico de
    fundamentos, mas ainda nao entra no universo do ranking. Isso e decisao de
    outro passo (convencao de simbolo sintetico x nada).
  - Nao grava preco, dividendo nem split: nenhuma fonte acessivel serve preco
    de empresa extinta.
  - Nao toca o Supabase. A conexao e sempre a do armazem local.

Filtros (o que fica de fora e e contado, nunca some em silencio):

  - saida refutada por continuidade (`delistings.refuted_by`);
  - CIK sem SIC na lista da SEC (entidade sem atividade operacional declarada);
  - SIC de veiculo de investimento (6722, 6726, 6770, 6799) e de securitizacao
    (6189), os mesmos que o resto do pipeline trata como nao operacionais.
  Nao ha como separar companhia de investimento pelos formularios sem baixar o
  `submissions` de cada CIK; o filtro por SIC e a evidencia barata, e o
  resultado e conferido por amostra no relatorio.

Identificacao na SEC: o `User-Agent` vem por `--user-agent` (ou pela variavel
`SEC_UA_INGESTAO_CIK`) e nao ha valor padrao. Este script nao le o `.env`.

Com `--alvo ativos` o mesmo caminho atende os ativos VIVOS que a classificacao
deixou em `cik_sem_empresa`: a empresa nasce ativa, o perfil (nome e SIC) vem do
`submissions` da data.sec.gov quando o CIK esta fora de `sec_entidade`, e nada liga
nem reclassifica o ativo. Quem decide entrar no ranking e outro passo.

Guarda de disco: antes de cada lote mede o espaco livre do disco do armazem e
para se ficar abaixo de `--disco-min-gb`.

    python scripts/ingerir_fundamentos_deslistadas_por_cik_us.py --user-agent "..." --dry-run
    python scripts/ingerir_fundamentos_deslistadas_por_cik_us.py --user-agent "..." --limit 20
    python scripts/ingerir_fundamentos_deslistadas_por_cik_us.py --user-agent "..." --aplicar
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402

from data_pipeline.us import edgar_facts as ef  # noqa: E402
from data_pipeline.us import repository as repo  # noqa: E402
from data_pipeline.us.edgar import COMPANYFACTS_URL, EdgarProvider  # noqa: E402
from data_pipeline.us.providers import Budget  # noqa: E402

SIC_INVESTIMENTO = ("6722", "6726", "6770", "6799")
SIC_SECURITIZACAO = ("6189",)
SIC_REIT = "6798"

_TABELAS = (
    ("income_statements", ef.build_income_rows, ef.build_income_quarterly_rows),
    ("balance_sheets", ef.build_balance_rows, ef.build_balance_quarterly_rows),
    ("cash_flow_statements", ef.build_cashflow_rows, ef.build_cashflow_quarterly_rows),
)

_SQL_SAIDAS = """
  SELECT lpad(d.cik::text, 10, '0') AS cik,
         MIN(d.delisted_date)       AS delisted_date
  FROM market_us.delistings d
  WHERE d.refuted_by IS NULL
    AND NOT EXISTS (SELECT 1 FROM market_us.companies c
                    WHERE c.cik = lpad(d.cik::text, 10, '0'))
  GROUP BY lpad(d.cik::text, 10, '0')
  ORDER BY 1
"""

# Ativos VIVOS que a classificacao deixou sem empresa (`cik_sem_empresa`): a SEC
# lista o CIK, mas a companhia nunca foi ingerida. Entram so os CIKs que ainda
# nao estao em `companies`, de ativo ainda sem vinculo, ativo e nao deslistado
# (o erro sozinho nao prova que vive: `log_unlinked_assets` registra todo ativo
# sem vinculo).
_SQL_ATIVOS = """
  SELECT DISTINCT lpad(substring(e.message from 'CIK ([0-9]+)'), 10, '0') AS cik
  FROM market_us.ingestion_errors e
  JOIN market_us.assets a ON a.symbol = e.symbol
  WHERE e.error_type = 'cik_sem_empresa' AND NOT e.resolved
    AND a.company_id IS NULL AND a.is_active AND NOT a.is_delisted
    AND substring(e.message from 'CIK ([0-9]+)') IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM market_us.companies c
                    WHERE c.cik = lpad(substring(e.message from 'CIK ([0-9]+)'), 10, '0'))
  ORDER BY 1
"""

_SQL_ENTIDADES = ("SELECT cik, nome, sic, sic_descricao, estado_incorporacao, http_status "
                  "FROM market_us.sec_entidade")


def _engine():
    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(
        _warehouse_url().replace("postgresql://", "postgresql+psycopg2://"))


def _cik10(valor) -> str:
    return str(int(valor)).zfill(10)


def separar_alvos(saidas: list[dict], entidades: dict[str, dict], ativos: bool) -> tuple[list[dict], dict]:
    """Quem segue para a ingestao e a contagem de quem fica de fora, com o motivo.

    `sec_entidade` guarda tambem a consulta que FALHOU (http_status != 200, campos
    nulos). Esse perfil nao diz nada do CIK: nunca vira `sem_sic`. Em `--alvo ativos`
    o CIK vai para a busca no `submissions` (data.sec.gov); em `deslistadas`, que
    nao busca perfil, fica contado a parte, sem motivo inventado.
    """
    contagem: dict[str, int] = {}
    alvos: list[dict] = []
    for s in saidas:
        ent = entidades.get(s["cik"])
        if ent is not None and ent.get("http_status") != 200:
            if ativos:
                alvos.append({**s, "ent": None})   # perfil buscado no submissions
            else:
                contagem["perfil_em_cache_com_falha"] = \
                    contagem.get("perfil_em_cache_com_falha", 0) + 1
            continue
        if ent is None and ativos:
            alvos.append({**s, "ent": None})   # perfil buscado no submissions
            continue
        motivo = "fora_da_lista_sec" if ent is None else classificar(ent.get("sic"))
        if motivo:
            contagem[motivo] = contagem.get(motivo, 0) + 1
            continue
        alvos.append({**s, "ent": ent})
    return alvos, contagem


def classificar(sic: str | None) -> str | None:
    """Motivo de exclusao, ou None quando a entidade segue para a ingestao."""
    sic = str(sic or "").strip()
    if not sic:
        return "sem_sic"
    if sic.startswith(SIC_INVESTIMENTO):
        return "sic_investimento"
    if sic.startswith(SIC_SECURITIZACAO):
        return "sic_securitizacao"
    return None


def perfil_da_entidade(cik: str, ent: dict, ativa: bool = False) -> dict:
    sic = str(ent.get("sic") or "").strip()
    desc = ent.get("sic_descricao")
    return {
        "cik": cik, "name": ent.get("nome") or f"CIK {cik}",
        "sector": desc, "industry": desc,
        "country": ent.get("estado_incorporacao"), "currency": "USD",
        "description": desc, "is_reit": sic == SIC_REIT,
        "is_investment_company": False, "is_adr": False,
        "is_active": ativa, "source": "sec_edgar",
    }


def montar_linhas(facts: dict) -> dict[str, list[dict]]:
    """{tabela: linhas anuais + trimestrais}, sem simbolo (a coluna aceita NULL)."""
    return {tabela: construtor_a(facts, None) + construtor_t(facts, None)
            for tabela, construtor_a, construtor_t in _TABELAS}


def _entidade_da_sec(provider: EdgarProvider, cik: str) -> dict | None:
    """Nome e SIC pelo `submissions` (data.sec.gov), para CIK fora de `sec_entidade`."""
    try:
        sub = provider.submissions(cik)
    except Exception:  # noqa: BLE001
        return None
    if not sub:
        return None
    return {"nome": sub.get("name"), "sic": sub.get("sic"),
            "sic_descricao": sub.get("sicDescription"),
            "estado_incorporacao": sub.get("stateOfIncorporation")}


def _baixar(provider: EdgarProvider, cik: str):
    """Roda no worker: rede + parser. Devolve ('ok', linhas) ou (motivo, None)."""
    try:
        facts = provider._get(COMPANYFACTS_URL.format(cik=cik))
    except Exception as exc:  # noqa: BLE001
        return f"erro_rede:{type(exc).__name__}", None
    if not facts:
        return "sem_xbrl", None
    try:
        linhas = montar_linhas(facts)
    except Exception as exc:  # noqa: BLE001
        return f"erro_parser:{type(exc).__name__}", None
    if not any(linhas.values()):
        return "sem_demonstracoes", None
    return "ok", linhas


def _disco_livre_gb(caminho: str) -> float:
    return shutil.disk_usage(caminho).free / 1e9


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--user-agent", default=os.environ.get("SEC_UA_INGESTAO_CIK"),
                    help="identificacao enviada a SEC (sem padrao; o script nao le o .env)")
    ap.add_argument("--alvo", choices=("deslistadas", "ativos"), default="deslistadas",
                    help="deslistadas: saidas sem empresa; ativos: ativos vivos "
                         "sem empresa (cik_sem_empresa). Nenhum liga nem classifica ativo.")
    ap.add_argument("--limit", type=int, default=None, help="so os N primeiros (piloto)")
    ap.add_argument("--aplicar", action="store_true",
                    help="grava no armazem local; sem isto so simula")
    ap.add_argument("--dry-run", action="store_true",
                    help="so conta os alvos, sem tocar a SEC")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--taxa", type=int, default=4, help="chamadas por segundo")
    ap.add_argument("--lote", type=int, default=200)
    ap.add_argument("--disco", default="C:\\" if os.name == "nt" else "/",
                    help="caminho do disco a vigiar")
    ap.add_argument("--disco-min-gb", type=float, default=4.0)
    args = ap.parse_args()

    engine = _engine()
    with engine.connect() as conn:
        saidas = [dict(r._mapping) for r in conn.execute(text(
            _SQL_ATIVOS if args.alvo == "ativos" else _SQL_SAIDAS))]
        entidades = {_cik10(r[0]): {"nome": r[1], "sic": r[2], "sic_descricao": r[3],
                                    "estado_incorporacao": r[4], "http_status": r[5]}
                     for r in conn.execute(text(_SQL_ENTIDADES))}

    ativos = args.alvo == "ativos"
    contagem = {("ativos_sem_empresa" if ativos else "saidas_sem_empresa"): len(saidas)}
    alvos, excluidos = separar_alvos(saidas, entidades, ativos)
    contagem.update(excluidos)
    contagem["candidatas"] = len(alvos)
    if args.limit:
        alvos = alvos[:args.limit]

    if args.dry_run:
        print(json.dumps({**contagem, "no_lote": len(alvos)}, default=str))
        return 0
    if not (args.user_agent or "").strip():
        print("faltou --user-agent: este script nao tem identificacao padrao.",
              file=sys.stderr)
        return 2

    provider = EdgarProvider(user_agent=args.user_agent.strip(), rate=args.taxa,
                             budget=Budget())
    resultado = {**contagem, "tentadas": 0, "gravadas": 0, "linhas": 0,
                 "linhas_por_tabela": {}, "sem_xbrl": 0, "sem_demonstracoes": 0,
                 "erros": 0, "parou_por_disco": False,
                 "modo": "aplicar" if args.aplicar else "simulacao"}
    t0 = time.time()
    run_id = None
    if args.aplicar:
        with engine.begin() as conn:
            run_id = repo.start_run(
                conn, f"us_{'ativos' if ativos else 'deslistadas'}_cik_{time.strftime('%Y%m%d_%H%M%S')}",
                "fundamentals", {"alvos": len(alvos), "fonte": "data.sec.gov"})

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for inicio in range(0, len(alvos), args.lote):
            livre = _disco_livre_gb(args.disco)
            if livre < args.disco_min_gb:
                resultado["parou_por_disco"] = True
                resultado["disco_livre_gb"] = round(livre, 2)
                print(f"PARADO: {livre:.2f} GB livres, abaixo de {args.disco_min_gb}",
                      flush=True)
                break
            lote = alvos[inicio:inicio + args.lote]
            if ativos:
                for a in lote:
                    if a["ent"] is None:
                        a["ent"] = _entidade_da_sec(provider, a["cik"])
            baixados = list(pool.map(lambda a: _baixar(provider, a["cik"]), lote))
            for alvo, (estado, linhas) in zip(lote, baixados):
                resultado["tentadas"] += 1
                if ativos and estado == "ok":
                    motivo = ("sem_perfil" if alvo["ent"] is None
                              else classificar(alvo["ent"].get("sic")))
                    if motivo:
                        resultado[motivo] = resultado.get(motivo, 0) + 1
                        continue
                if estado != "ok":
                    chave = "erros" if estado.startswith("erro") else estado
                    resultado[chave] = resultado.get(chave, 0) + 1
                    if estado.startswith("erro"):
                        print(f"{alvo['cik']} {estado}", flush=True)
                    continue
                n = sum(len(v) for v in linhas.values())
                resultado["linhas"] += n
                for tabela, v in linhas.items():
                    resultado["linhas_por_tabela"][tabela] = \
                        resultado["linhas_por_tabela"].get(tabela, 0) + len(v)
                if not args.aplicar:
                    resultado["gravadas"] += 1
                    continue
                with engine.begin() as conn:
                    company_id = repo.upsert_company(
                        conn, perfil_da_entidade(alvo["cik"], alvo["ent"], ativa=ativos))
                    for tabela, v in linhas.items():
                        repo.upsert_statements(conn, tabela, company_id, None, v)
                    if not ativos:
                        conn.execute(text(
                            "UPDATE market_us.delistings SET company_id = :c "
                            "WHERE lpad(cik::text, 10, '0') = :k AND company_id IS NULL"),
                            {"c": company_id, "k": alvo["cik"]})
                resultado["gravadas"] += 1
            print(f"[{resultado['tentadas']}/{len(alvos)}] gravadas={resultado['gravadas']} "
                  f"sem_xbrl={resultado['sem_xbrl']} erros={resultado['erros']} "
                  f"linhas={resultado['linhas']} livre={_disco_livre_gb(args.disco):.1f}GB "
                  f"({time.time() - t0:.0f}s)", flush=True)

    resultado["segundos"] = round(time.time() - t0, 1)
    if run_id:
        with engine.begin() as conn:
            repo.finish_run(conn, run_id,
                            "paused" if resultado["parou_por_disco"] else "completed",
                            json.dumps({k: v for k, v in resultado.items()
                                        if k != "linhas_por_tabela"}, default=str))
    print(json.dumps(resultado, default=str))
    return 3 if resultado["parou_por_disco"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
