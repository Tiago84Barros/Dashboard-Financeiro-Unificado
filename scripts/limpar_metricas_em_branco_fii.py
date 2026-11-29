# -*- coding: utf-8 -*-
"""Apaga as observações da CVM que o parser 1.8.3 corrige, antes do reprocessamento.

Até o parser 1.8.2, ``vacancia_fisica`` e ``delinquency`` do informe trimestral
tratavam o percentual em branco do imóvel como zero, e ``liquidity_ratio`` do
mensal virava zero quando os quatro campos de liquidez vinham em branco. O
1.8.3 deixa de emitir esses casos, mas o ingest não remove observação antiga:
sem esta limpeza, o fundo que agora não emite a métrica manteria o zero velho
(o mesmo cuidado do 1.8.1 com ``pct_imoveis_renda``).

Só toca o armazém local (``_warehouse_url()``), nunca o Supabase, e não
imprime senha nem URL. Sem ``--aplicar`` só relata. Com ``--aplicar`` apaga,
numa transação, as três métricas nas duas fontes da CVM, só nos anos que o
reprocessamento volta a ler (de ``max(2016, ano atual - anos + 1)`` em
diante), as arestas de linhagem dessas linhas e o checkpoint do parser atual
nesses anos, para o reprocessamento não pular arquivo.

Antes de apagar, ``--aplicar`` grava a cópia de segurança (regra de migração
destrutiva do AGENTS.md): as linhas inteiras que vão sair, mais os vínculos
``supersedes_id`` que o banco anula, num JSONL em ``local_staging/backups/``
(fora do git). Relê o arquivo e confere ids e contagens; só então apaga, na
mesma transação da leitura. Se algo falhar, nada é apagado. ``--restaurar``
desfaz a limpeza: devolve as linhas com os ids originais e, se o
reprocessamento já regravou parte delas, troca a regravada pela da cópia; os
checkpoints do escopo voltam a ser os da cópia, para o próximo ingest reler
o arquivo que o reprocessamento interrompido marcou como concluído.

Ordem de uso (no computador que roda o Docker ``dfu_warehouse``)::

    python scripts/limpar_metricas_em_branco_fii.py
    python scripts/limpar_metricas_em_branco_fii.py --aplicar
    python scripts/ingest_fii_cvm_local.py --kinds quarterly,monthly --years 11

Caminho de volta, se o reprocessamento falhar::

    python scripts/limpar_metricas_em_branco_fii.py --restaurar local_staging/backups/<arquivo>.jsonl
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import uuid
from collections import Counter
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# (fonte, métrica) que o 1.8.3 mudou
ALVOS = (
    ("cvm_informe_trimestral", "vacancia_fisica"),
    ("cvm_informe_trimestral", "delinquency"),
    ("cvm_informe_mensal", "liquidity_ratio"),
)
VERSAO_MINIMA = (1, 8, 3)
PRIMEIRO_ANO_CVM = 2016  # o mesmo piso de ingest_cvm_structured
_LOTE = 1000
PASTA_COPIAS = ROOT / "local_staging" / "backups"
T_OBS = "fii_metric_observations"
T_LINHAGEM = "fii_lineage_edges"
T_CHECKPOINT = "fii_cvm_archive_loads"
# chave natural da observação: UNIQUE da migration 023
CHAVE_NATURAL = ("ticker", "metric_name", "reference_date", "available_at", "vintage", "source")
# o que identifica o mesmo fato entre duas gravações: sem ``available_at``,
# que o ingest preenche com a hora da coleta quando a CVM não publica data
# (``fii_cvm_structured``: ``published or collected_at``) e muda a cada ingest
CHAVE_ESTAVEL = tuple(c for c in CHAVE_NATURAL if c != "available_at")
SUPERSEDES = "supersedes"  # vínculo (id, supersedes_id) que o ON DELETE SET NULL anula


def primeiro_ano(anos: int, hoje: date | None = None) -> int:
    """Primeiro ano que ``ingest_cvm_structured(years=anos)`` reprocessa."""
    atual = (hoje or datetime.now(timezone.utc).date()).year
    return max(PRIMEIRO_ANO_CVM, atual - max(int(anos), 1) + 1)


def _versao_da_vintage(vintage: str | None) -> int:
    achado = re.search(r":v(\d+)$", str(vintage or ""))
    return int(achado.group(1)) if achado else 1


def parser_atual_basta(versao: str) -> bool:
    partes = tuple(int(p) for p in re.findall(r"\d+", versao)[:3])
    return partes >= VERSAO_MINIMA


def ler_alvos(conn, desde: int) -> list[dict]:
    """Linhas das três métricas-alvo com referência a partir de ``desde``."""
    from sqlalchemy import text

    linhas: list[dict] = []
    for fonte, metrica in ALVOS:
        res = conn.execute(text("""
            SELECT id, ticker, metric_name, source, reference_date, vintage,
                   value_numeric
            FROM market.fii_metric_observations
            WHERE source = :fonte AND metric_name = :metrica
              AND reference_date >= :desde
        """), {"fonte": fonte, "metrica": metrica, "desde": date(desde, 1, 1)})
        linhas.extend(dict(r._mapping) for r in res)
    return linhas


def resumo(linhas: list[dict]) -> dict:
    """Contagem por (fonte, métrica, ano): total, zeros e versões antigas.

    Versão antiga é a vintage com ``Versao`` menor que a maior gravada para o
    mesmo fundo-data: o reprocessamento só reemite a maior, então ela some de
    vez com a limpeza.
    """
    maior: dict[tuple, int] = {}
    for li in linhas:
        chave = (li["ticker"], li["metric_name"], li["source"], str(li["reference_date"]))
        maior[chave] = max(maior.get(chave, 0), _versao_da_vintage(li["vintage"]))
    total, zeros, antigas = Counter(), Counter(), Counter()
    for li in linhas:
        ano = int(str(li["reference_date"])[:4])
        grupo = (li["source"], li["metric_name"], ano)
        total[grupo] += 1
        if li["value_numeric"] is not None and float(li["value_numeric"]) == 0:
            zeros[grupo] += 1
        chave = (li["ticker"], li["metric_name"], li["source"], str(li["reference_date"]))
        if _versao_da_vintage(li["vintage"]) < maior[chave]:
            antigas[grupo] += 1
    return {g: {"linhas": total[g], "zero": zeros[g], "versao_antiga": antigas[g]}
            for g in sorted(total)}


_SQL_CHECKPOINT = """
    FROM market.fii_cvm_archive_loads
    WHERE archive_kind IN ('monthly', 'quarterly') AND archive_year >= :desde
      AND parser_name = :nome AND parser_version = :versao
"""


def _tabelas(conn) -> set[str]:
    from sqlalchemy import inspect

    return set(inspect(conn).get_table_names(schema="market"))


def _colunas(conn, tabela: str) -> set[str]:
    from sqlalchemy import inspect

    return {c["name"] for c in inspect(conn).get_columns(tabela, schema="market")}


def _em_lotes(conn, sql: str, ids: list, params: dict | None = None) -> list[dict]:
    from sqlalchemy import bindparam, text

    linhas: list[dict] = []
    stmt = text(sql).bindparams(bindparam("ids", expanding=True))
    for i in range(0, len(ids), _LOTE):
        res = conn.execute(stmt, {**(params or {}), "ids": ids[i:i + _LOTE]})
        linhas.extend(dict(r._mapping) for r in res)
    return linhas


def ler_para_copia(conn, ids: list[int], *, desde: int, parser_name: str,
                   parser_version: str) -> dict[str, list[dict]]:
    """Tudo o que ``apagar`` vai tirar ou mudar, com todas as colunas."""
    from sqlalchemy import text

    tabelas = _tabelas(conn)
    copia: dict[str, list[dict]] = {T_OBS: _em_lotes(
        conn, f"SELECT * FROM market.{T_OBS} WHERE id IN :ids ORDER BY id", ids)}
    copia[T_LINHAGEM] = _em_lotes(conn, f"""
        SELECT * FROM market.{T_LINHAGEM}
        WHERE child_type = 'fii_metric_observation' AND child_id IN :ids
    """, [str(x) for x in ids]) if T_LINHAGEM in tabelas else []
    copia[T_CHECKPOINT] = [dict(r._mapping) for r in conn.execute(
        text("SELECT * " + _SQL_CHECKPOINT),
        {"desde": desde, "nome": parser_name, "versao": parser_version},
    )] if T_CHECKPOINT in tabelas else []
    alvo = set(ids)
    copia[SUPERSEDES] = [
        li for li in _em_lotes(conn, f"""
            SELECT id, supersedes_id FROM market.{T_OBS} WHERE supersedes_id IN :ids
        """, ids) if li["id"] not in alvo
    ] if "supersedes_id" in _colunas(conn, T_OBS) else []
    return copia


def _para_json(valor):
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, uuid.UUID):
        return str(valor)
    if isinstance(valor, (bytes, bytearray, memoryview)):
        return {"__bytes__": base64.b64encode(bytes(valor)).decode("ascii")}
    raise TypeError(f"tipo sem serialização: {type(valor).__name__}")


def gravar_copia(copia: dict[str, list[dict]], destino: Path, meta: dict) -> dict:
    """Grava o JSONL, relê e confere. Erro na conferência levanta exceção."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    contagem = {t: len(v) for t, v in copia.items()}
    with destino.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps({"meta": {**meta, "contagem": contagem}}, ensure_ascii=False) + "\n")
        for tabela, linhas in copia.items():
            for li in linhas:
                fh.write(json.dumps({"tabela": tabela, "linha": li}, ensure_ascii=False,
                                    default=_para_json, sort_keys=True) + "\n")
    meta_lida, lido = ler_copia(destino)
    if meta_lida.get("contagem") != contagem or {t: len(v) for t, v in lido.items()} != {
            t: n for t, n in contagem.items() if n}:
        raise RuntimeError("cópia de segurança não confere: contagem diferente do banco")
    ids_banco = sorted(int(li["id"]) for li in copia[T_OBS])
    ids_lidos = sorted(int(li["id"]) for li in lido.get(T_OBS, []))
    if ids_banco != ids_lidos:
        raise RuntimeError("cópia de segurança não confere: ids diferentes do banco")
    sha = hashlib.sha256(destino.read_bytes()).hexdigest()
    return {"arquivo": destino, "sha256": sha, "contagem": contagem}


def ler_copia(arquivo: Path) -> tuple[dict, dict[str, list[dict]]]:
    meta: dict = {}
    linhas: dict[str, list[dict]] = {}
    with Path(arquivo).open(encoding="utf-8") as fh:
        for n, bruto in enumerate(fh):
            reg = json.loads(bruto)
            if n == 0:
                meta = reg["meta"]
                continue
            linhas.setdefault(reg["tabela"], []).append(reg["linha"])
    return meta, linhas


def _do_json(valor, tipo):
    if valor is None or tipo is None:
        return valor
    if isinstance(valor, dict) and "__bytes__" in valor:
        return base64.b64decode(valor["__bytes__"])
    if not isinstance(valor, str):
        return valor
    if tipo is datetime:
        return datetime.fromisoformat(valor)
    if tipo is date:
        return date.fromisoformat(valor[:10])
    if tipo is time:
        return time.fromisoformat(valor)
    if tipo is Decimal:
        return Decimal(valor)
    if tipo is uuid.UUID:
        return uuid.UUID(valor)
    return valor


def _tabela_refletida(conn, nome: str, meta):
    from sqlalchemy import Table

    tab = Table(nome, meta, schema="market", autoload_with=conn)
    tipos = {}
    for col in tab.columns:
        try:
            tipos[col.name] = col.type.python_type
        except NotImplementedError:
            tipos[col.name] = None
    return tab, tipos


def restaurar(conn, arquivo: Path) -> dict:
    """Desfaz a limpeza: devolve as linhas da cópia com os ids originais.

    Se o reprocessamento parou no meio, parte das observações já foi regravada
    com id novo para o mesmo fato: mesmo ticker, métrica, referência, versão
    e fonte (``CHAVE_ESTAVEL``). O ``available_at`` fica fora da comparação:
    quando a CVM não publica a data, o ingest usa a hora da coleta, e a
    regravada tem outro. Essa linha regravada sai, com as arestas de
    linhagem dela, e a da cópia volta no lugar: a restauração devolve o
    estado de antes da limpeza, e a linhagem copiada volta a apontar para um
    id que existe. Linha cujo id está na cópia nunca conta como regravada.

    Observação com o mesmo id já presente é pulada (restaurar duas vezes não
    duplica). Aresta e checkpoint que já existem são pulados. Aresta cuja
    observação não existe e vínculo ``supersedes_id`` para id ausente não
    entram: ficam contados, nunca viram referência solta. Cada linha entra no
    seu próprio ponto de salvamento.

    Os checkpoints do escopo da limpeza (mesmo parser, mensal/trimestral, ano
    a partir de ``desde``, lidos do cabeçalho da cópia) voltam a ser
    exatamente os da cópia: o que o reprocessamento gravou depois sai. Sem
    isso, o arquivo reprocessado em parte ficaria marcado como concluído, e o
    próximo ingest o pularia, deixando o valor velho restaurado no lugar.
    """
    from sqlalchemy import MetaData, and_, delete, exists, select, text
    from sqlalchemy.exc import IntegrityError

    cabecalho, copia = ler_copia(arquivo)
    faltam = {"desde", "parser_name", "parser_version"} - set(cabecalho)
    if faltam:
        raise RuntimeError(f"cópia sem o escopo da limpeza ({', '.join(sorted(faltam))})")
    meta = MetaData()
    feito: dict[str, dict] = {}

    obs, tipos = _tabela_refletida(conn, T_OBS, meta)
    linhagem = (_tabela_refletida(conn, T_LINHAGEM, meta)[0]
                if T_LINHAGEM in _tabelas(conn) else None)
    chave = [c for c in CHAVE_ESTAVEL if c in obs.c]
    ids_copia = {int(li["id"]) for li in copia.get(T_OBS, [])}
    voltou = pulou = trocadas = 0
    for li in copia.get(T_OBS, []):
        valores = {k: _do_json(v, tipos.get(k)) for k, v in li.items() if k in tipos}
        with conn.begin_nested():
            if conn.execute(select(obs.c.id).where(obs.c.id == valores["id"])).first():
                pulou += 1
                continue
            regravadas = [r[0] for r in conn.execute(select(obs.c.id).where(and_(
                *(obs.c[c].is_not_distinct_from(valores.get(c)) for c in chave))))
                if int(r[0]) not in ids_copia]
            for rid in regravadas:
                if linhagem is not None:
                    conn.execute(delete(linhagem).where(and_(
                        linhagem.c.child_type == "fii_metric_observation",
                        linhagem.c.child_id == str(rid))))
                conn.execute(delete(obs).where(obs.c.id == rid))
            trocadas += len(regravadas)
            conn.execute(obs.insert().values(**valores))
            voltou += 1
    feito[T_OBS] = {"restauradas": voltou, "puladas": pulou,
                    "regravadas_substituidas": trocadas}

    if copia.get(T_LINHAGEM) and linhagem is not None:
        _, tipos_l = _tabela_refletida(conn, T_LINHAGEM, MetaData())
        voltou = pulou = orfas = 0
        for li in copia[T_LINHAGEM]:
            valores = {k: _do_json(v, tipos_l.get(k)) for k, v in li.items() if k in tipos_l}
            filho = valores.get("child_id")
            if valores.get("child_type") == "fii_metric_observation" and not conn.execute(
                    select(obs.c.id).where(obs.c.id == int(filho))).first():
                orfas += 1
                continue
            try:
                with conn.begin_nested():
                    conn.execute(linhagem.insert().values(**valores))
                voltou += 1
            except IntegrityError:
                pulou += 1
        feito[T_LINHAGEM] = {"restauradas": voltou, "puladas": pulou,
                             "sem_observacao": orfas}

    if T_CHECKPOINT in _tabelas(conn):
        ck, tipos_c = _tabela_refletida(conn, T_CHECKPOINT, meta)
        # o escopo volta a ser o da cópia: sai o que o reprocessamento gravou
        removidos = conn.execute(text("DELETE " + _SQL_CHECKPOINT), {
            "desde": int(cabecalho["desde"]), "nome": cabecalho["parser_name"],
            "versao": cabecalho["parser_version"]}).rowcount or 0
        voltou = pulou = 0
        for li in copia.get(T_CHECKPOINT, []):
            valores = {k: _do_json(v, tipos_c.get(k)) for k, v in li.items() if k in tipos_c}
            try:
                with conn.begin_nested():
                    conn.execute(ck.insert().values(**valores))
                voltou += 1
            except IntegrityError:
                pulou += 1
        feito[T_CHECKPOINT] = {"restauradas": voltou, "puladas": pulou,
                               "removidos_pos_limpeza": removidos}

    vinculos = sem_alvo = 0
    for li in copia.get(SUPERSEDES, []):
        if not conn.execute(select(exists().where(obs.c.id == li["supersedes_id"]))).scalar():
            sem_alvo += 1
            continue
        vinculos += conn.execute(text(f"""
            UPDATE market.{T_OBS} SET supersedes_id = :sup
            WHERE id = :id AND supersedes_id IS NULL
        """), {"sup": li["supersedes_id"], "id": li["id"]}).rowcount or 0
    feito[SUPERSEDES] = {"restauradas": vinculos, "sem_observacao": sem_alvo}
    return feito


def apagar(conn, ids: list[int], *, desde: int, parser_name: str,
           parser_version: str) -> dict:
    """Apaga as observações, as arestas de linhagem delas e o checkpoint.

    O checkpoint (``fii_cvm_archive_loads``) do parser atual nos anos limpos
    também sai: se o 1.8.3 já tivesse rodado antes da limpeza, o
    reprocessamento pularia o arquivo e deixaria o buraco.
    """
    from sqlalchemy import bindparam, text

    tabelas = _tabelas(conn)
    checkpoints = 0
    if T_CHECKPOINT in tabelas:
        checkpoints = conn.execute(
            text("DELETE " + _SQL_CHECKPOINT),
            {"desde": desde, "nome": parser_name, "versao": parser_version}).rowcount or 0
    tem_linhagem = T_LINHAGEM in tabelas
    apagadas = arestas = 0
    for i in range(0, len(ids), _LOTE):
        lote = ids[i:i + _LOTE]
        if tem_linhagem:
            arestas += conn.execute(text("""
                DELETE FROM market.fii_lineage_edges
                WHERE child_type = 'fii_metric_observation' AND child_id IN :ids
            """).bindparams(bindparam("ids", expanding=True)),
                {"ids": [str(x) for x in lote]}).rowcount or 0
        apagadas += conn.execute(text(
            "DELETE FROM market.fii_metric_observations WHERE id IN :ids"
        ).bindparams(bindparam("ids", expanding=True)), {"ids": lote}).rowcount or 0
    return {"observacoes": apagadas, "arestas_linhagem": arestas,
            "checkpoints": checkpoints}


def imprimir(tab: dict, desde: int) -> None:
    print(f"Observações-alvo com referência a partir de {desde}:")
    print(f"{'fonte':>24} {'métrica':>16} {'ano':>5} {'linhas':>7} {'zero':>6} {'v.antiga':>8}")
    soma = Counter()
    for (fonte, metrica, ano), c in tab.items():
        print(f"{fonte:>24} {metrica:>16} {ano:>5} {c['linhas']:>7} {c['zero']:>6} "
              f"{c['versao_antiga']:>8}")
        soma.update(c)
    print(f"{'total':>47} {soma['linhas']:>7} {soma['zero']:>6} {soma['versao_antiga']:>8}")
    print("\nzero = valor gravado igual a 0 (parte é o branco virado zero);"
          " v.antiga = vintage que o reprocessamento não reemite.")


def main() -> int:
    from scripts._saida_utf8 import saida_utf8

    saida_utf8()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--anos", type=int, default=11,
                    help="o mesmo --years que o reprocessamento vai usar (padrão 11)")
    ap.add_argument("--aplicar", action="store_true",
                    help="grava a cópia de segurança, confere e apaga (numa transação)")
    ap.add_argument("--restaurar", type=Path, metavar="ARQUIVO",
                    help="devolve ao armazém as linhas de uma cópia gravada por --aplicar")
    args = ap.parse_args()

    from sqlalchemy import create_engine

    from data_pipeline.market.fii_cvm_structured import PARSER_NAME, PARSER_VERSION
    from scripts.publish_fii_selection_from_local import _warehouse_url

    engine = create_engine(_warehouse_url())
    if args.restaurar:
        with engine.begin() as conn:
            feito = restaurar(conn, args.restaurar)
        for tabela, c in feito.items():
            extra = f", {c['puladas']} já existiam" if "puladas" in c else ""
            if c.get("regravadas_substituidas"):
                extra += f", {c['regravadas_substituidas']} regravada(s) pelo reprocessamento trocada(s)"
            if c.get("sem_observacao"):
                extra += f", {c['sem_observacao']} sem observação (não entrou)"
            if c.get("removidos_pos_limpeza"):
                extra += f", {c['removidos_pos_limpeza']} gravado(s) depois da limpeza removido(s)"
            print(f"{tabela}: {c['restauradas']} restaurada(s){extra}")
        return 0

    desde = primeiro_ano(args.anos)
    with engine.connect() as conn:
        linhas = ler_alvos(conn, desde)
    imprimir(resumo(linhas), desde)

    if not args.aplicar:
        print("\n[somente relato] use --aplicar para apagar.")
        return 0
    if not parser_atual_basta(PARSER_VERSION):
        print(f"\nparser {PARSER_VERSION} não corrige o branco; atualize o código antes.")
        return 1
    carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destino = PASTA_COPIAS / f"limpeza_parser_{PARSER_VERSION.replace('.', '_')}_{carimbo}.jsonl"
    with engine.begin() as conn:
        # relê dentro da transação: a cópia é exatamente o que vai sair
        ids = sorted(int(li["id"]) for li in ler_alvos(conn, desde))
        opcoes = {"desde": desde, "parser_name": PARSER_NAME, "parser_version": PARSER_VERSION}
        copia = gravar_copia(ler_para_copia(conn, ids, **opcoes), destino,
                             {"criada_em": carimbo, **opcoes})
        print(f"\ncópia de segurança conferida: {copia['arquivo'].relative_to(ROOT)}")
        print(f"  sha256 {copia['sha256']}")
        print("  " + ", ".join(f"{t}: {n}" for t, n in copia["contagem"].items()))
        feito = apagar(conn, ids, **opcoes)
        if feito["observacoes"] != copia["contagem"][T_OBS]:
            raise RuntimeError("apagado difere da cópia; transação desfeita")
    print(f"\napagadas {feito['observacoes']} observação(ões), "
          f"{feito['arestas_linhagem']} aresta(s) de linhagem e "
          f"{feito['checkpoints']} checkpoint(s) do parser {PARSER_VERSION}.")
    print("Agora reprocesse:\n  python scripts/ingest_fii_cvm_local.py "
          f"--kinds quarterly,monthly --years {args.anos}")
    print("Se o reprocessamento falhar, volte com:\n  python "
          f"scripts/limpar_metricas_em_branco_fii.py --restaurar {destino.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
