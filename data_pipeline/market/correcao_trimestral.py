"""Demonstrações da B3 em que o número da brapi está errado e o da CVM é conhecido.

Dois defeitos distintos chegavam às demonstrações em ``market``:

* **Outra companhia.** Depois de uma incorporação a brapi responde ao código
  extinto com os dados da sucessora (outro registro na CVM). O balanço dela era
  gravado sob o código antigo, inclusive nos anos anteriores à operação. As
  demonstrações desse payload são descartadas (``companhia_alheia``). O que
  já estava gravado, trimestre ou ano, resultado, balanço ou fluxo de caixa,
  se corrige por ``aplicar``: a tabela guarda todos, apesar do nome.
* **Lucro errado em trimestre ou ano avulso.** O número oficial, conferido na
  CVM (o do trimestre, contra o acumulado do ano), fica em ``market.correcao_trimestral`` junto da linha
  original. Toda escrita consulta a tabela e vale o oficial, qualquer que seja
  o número da brapi: o mesmo payload já rendeu dois valores errados diferentes
  conforme a versão da normalização, então "mudou" não quer dizer "consertou".
  Número novo sai no log; para adotar o dela, ``reverter`` o lote. Sem
  conseguir ler a tabela (``NAO_CARREGADAS``), nenhuma demonstração é gravada.
  A correção acompanha a companhia na troca de código: o código atual é
  resolvido na leitura, por ``market.ticker_alias``; desfeita a troca, volta só
  ao código antigo.

Só ``aplicar``/``reverter`` alteram o histórico, sempre na transação de quem
chama. A rotina diária nunca as executa: mover histórico pede uma pessoa.
Lotes que tocam a mesma coluna são revertidos do mais novo para o mais antigo.
"""
from __future__ import annotations

import json
import logging
import math

from sqlalchemy import text

from data_pipeline.market.troca_codigo import ler_trocas

logger = logging.getLogger(__name__)

TABELA = "market.correcao_trimestral"
_PADRAO = "income_statements"
_DEMONSTRACOES = (_PADRAO, "balance_sheets", "cash_flow_statements")

MOTIVO_LUCRO = "lucro_divergente"
MOTIVO_ALHEIA = "companhia_alheia"

#: (código, símbolo devolvido) com registros diferentes na CVM, mas a MESMA
#: série: a Brisanet trocou de registro e os trimestres da brapi coincidem com
#: os que a própria BRIT3 entregou.
MESMA_SERIE = frozenset({("BRIT3", "BRST3")})

#: Colunas que uma correção pode alterar em cada demonstração. A primeira é a
#: conferida com ``errado`` antes de gravar. Os nomes entram no SQL, então as
#: listas são fechadas.
CAMPOS = {
    "income_statements": ("net_income", "revenue", "gross_profit", "ebit",
                          "ebitda", "eps", "raw_payload_id"),
    "balance_sheets": ("total_assets", "total_liabilities", "equity", "cash",
                       "gross_debt", "net_debt", "current_assets",
                       "current_liabilities", "raw_payload_id"),
    "cash_flow_statements": ("operating_cash_flow", "investing_cash_flow",
                             "financing_cash_flow", "capex", "free_cash_flow",
                             "raw_payload_id"),
}

#: ``carregar`` falhou: não se sabe quais trimestres têm correção. É diferente
#: de ``{}`` (nenhuma correção) e se compara por identidade.
NAO_CARREGADAS = object()

_DDL = f"""
CREATE TABLE IF NOT EXISTS {TABELA} (
    id bigserial PRIMARY KEY, lote text NOT NULL, ticker text NOT NULL,
    year integer NOT NULL, quarter integer NOT NULL, motivo text NOT NULL,
    escopo text, errado numeric, oficial numeric,
    linha jsonb NOT NULL, novo jsonb NOT NULL,
    criado_em timestamptz NOT NULL DEFAULT now(), revertido_em timestamptz,
    tabela text NOT NULL DEFAULT '{_PADRAO}');
ALTER TABLE {TABELA} ADD COLUMN IF NOT EXISTS
    tabela text NOT NULL DEFAULT '{_PADRAO}';
CREATE INDEX IF NOT EXISTS correcao_trimestral_lote_idx ON {TABELA} (lote);
CREATE INDEX IF NOT EXISTS correcao_trimestral_chave_idx
    ON {TABELA} (ticker, year, quarter);"""


def _simbolo(s) -> str:
    return str(s or "").strip().upper().replace(".SA", "")


def companhia_alheia(tk: str, alias_sym: str | None, novo: str | None,
                     cvm_map: dict | None) -> bool:
    """O payload pedido por ``tk`` é de outra companhia?

    Só afirma com os dois registros da CVM conhecidos e diferentes. Troca de
    código provada (``novo``) é a mesma companhia.
    """
    tk, sym = _simbolo(tk), _simbolo(alias_sym)
    if not sym or sym == tk or novo or (tk, sym) in MESMA_SERIE:
        return False
    a, b = (cvm_map or {}).get(tk), (cvm_map or {}).get(sym)
    return a is not None and b is not None and int(a) != int(b)


def _existe(conn) -> bool:
    return bool(conn.execute(text("SELECT to_regclass(:t) IS NOT NULL"),
                             {"t": TABELA}).scalar())


def carregar(engine) -> dict:
    """``(ticker, ano, trimestre) -> {"errado", "oficial"}`` das correções de
    lucro em vigor. A do código antigo vale também no atual, salvo se o atual
    tiver a sua; entre vários antigos, vale a mais recente. Base sem a tabela
    devolve ``{}``; falha de leitura (das correções ou das trocas de código)
    devolve ``NAO_CARREGADAS``, para ninguém gravar o número errado por engano."""
    try:
        with engine.connect() as conn:
            if not _existe(conn):
                return {}
            rows = conn.execute(text(
                f"SELECT ticker, year, quarter, errado, oficial FROM {TABELA} "
                "WHERE revertido_em IS NULL AND motivo = :m ORDER BY id"),
                {"m": MOTIVO_LUCRO}).fetchall()
            trocas = ler_trocas(conn)
    except Exception as erro:  # noqa: BLE001 - quem grava decide pelo sentinela
        logger.error("correções trimestrais não carregadas; demonstrações não "
                     "serão gravadas: %s", erro)
        return NAO_CARREGADAS
    mapa = {(r[0], int(r[1]), int(r[2])): {"errado": r[3], "oficial": r[4]}
            for r in rows}
    # da mais recente para a mais antiga: entre códigos antigos vale a última
    for tk, ano, tri, errado, oficial in reversed(rows):
        if tk in trocas:
            mapa.setdefault((trocas[tk], int(ano), int(tri)),
                            {"errado": errado, "oficial": oficial})
    return mapa


def _igual(a, b) -> bool:
    """Mesmo valor; nulo e zero contam como o mesmo "sem lucro" da brapi."""
    return math.isclose(float(a or 0), float(b or 0), rel_tol=1e-9, abs_tol=0.5)


def _mesmo(a, b) -> bool:
    """Como ``_igual``, mas ausente e zero são valores diferentes."""
    return (a is None) == (b is None) and _igual(a, b)


def corrigir_lucros(linhas, correcoes: dict | None) -> int:
    """Põe o lucro oficial no trimestre ou no ano conferido na CVM. A linha
    anual casa com a correção de ``quarter`` 0, como em ``aplicar``. Devolve
    quantas linhas mudaram."""
    n = 0
    for r in linhas or []:
        if not correcoes or r.get("period") not in ("quarterly", "annual"):
            continue
        tri = 0 if r["period"] == "annual" else r.get("quarter")
        c = correcoes.get((r.get("ticker"), r.get("year"), tri))
        if not c or _mesmo(r.get("net_income"), c["oficial"]):
            continue
        if not _igual(r.get("net_income"), c["errado"]):
            logger.warning("%s %sT%s: a brapi mandou %s; mantido o oficial %s",
                        r.get("ticker"), r.get("year"), r.get("quarter"),
                        r.get("net_income"), c["oficial"])
        r["net_income"] = c["oficial"]
        n += 1
    return n


def preparar(data: dict, tk: str, alias_sym: str | None, novo: str | None,
             cvm_map: dict | None, correcoes: dict | None) -> bool:
    """Passo comum às três escritas de demonstrações, depois do
    ``_reconcile_ticker``. Devolve True quando as demonstrações foram
    descartadas: payload de outra companhia ou correções não carregadas."""
    if correcoes is NAO_CARREGADAS:
        logger.error("%s: demonstrações não gravadas, correções oficiais "
                     "indisponíveis", tk)
        for t in _DEMONSTRACOES:
            data[t] = []
        return True
    if companhia_alheia(tk, alias_sym, novo, cvm_map):
        logger.warning("%s: a brapi devolveu %s, outra companhia na CVM; "
                       "demonstrações descartadas", tk, alias_sym)
        for t in _DEMONSTRACOES:
            data[t] = []
        return True
    if novo and correcoes:
        # troca ainda pendente: as linhas já vêm no código novo, a correção não
        correcoes = {**{(novo, ano, tri): c for (cod, ano, tri), c
                        in correcoes.items() if cod == tk}, **correcoes}
    corrigir_lucros(data.get("income_statements"), correcoes)
    return False


def _campos(tabela: str) -> tuple:
    if tabela not in CAMPOS:
        raise ValueError(f"demonstração inválida: {tabela}")
    return CAMPOS[tabela]


def criar_tabela(conn) -> None:
    """Cria a tabela ou acrescenta a coluna que faltar na versão antiga."""
    conn.exec_driver_sql(_DDL)


def aplicar(conn, lote: str, linhas: list[dict]) -> int:
    """Guarda a linha original e grava a correção, na transação de quem chama.

    Cada item: ``id, ticker, year, quarter, errado, motivo, escopo, novo``
    (``novo`` = coluna -> valor) e, opcional, ``tabela`` (a demonstração; sem
    ela, o resultado). ``quarter`` 0 é a linha anual. ``errado`` é o valor
    medido na primeira coluna de ``CAMPOS[tabela]``. Se a linha não estiver
    como foi medida, levanta ValueError e nada é gravado. ``MOTIVO_LUCRO`` só
    vale para o resultado e exige ``net_income`` em ``novo``: é esse número que
    a ingestão passa a repetir.
    """
    if conn.execute(text(f"SELECT count(*) FROM {TABELA} WHERE lote = :l"),
                    {"l": lote}).scalar():
        raise ValueError(f"lote {lote} já existe")
    for x in linhas:
        tabela = x.get("tabela") or _PADRAO
        campos = _campos(tabela)
        alvo, conferida = f"market.{tabela}", campos[0]
        fora = set(x["novo"]) - set(campos)
        if fora or not x["novo"]:
            raise ValueError(f"colunas inválidas: {sorted(fora)}")
        if x["motivo"] == MOTIVO_LUCRO and (tabela != _PADRAO
                                            or "net_income" not in x["novo"]):
            raise ValueError(f"{MOTIVO_LUCRO} exige net_income em {_PADRAO}")
        ident = f"{tabela} {x['ticker']} {x['year']}T{x['quarter']}"
        atual = conn.execute(text(
            f"SELECT {conferida} FROM {alvo} WHERE id = :id AND ticker = :tk "
            "AND year = :y AND quarter = :q AND period = :p FOR UPDATE"),
            {"id": x["id"], "tk": x["ticker"], "y": x["year"], "q": x["quarter"],
             "p": "quarterly" if x["quarter"] else "annual"}).fetchone()
        if atual is None:
            raise ValueError(f"{ident}: linha não encontrada")
        if (atual[0] is None) != (x["errado"] is None) or not _igual(atual[0], x["errado"]):
            raise ValueError(f"{ident}: {conferida} mudou desde a medição")
        conn.execute(text(
            f"INSERT INTO {TABELA} (lote, ticker, year, quarter, motivo, escopo, "
            "errado, oficial, linha, novo, tabela) "
            f"SELECT :l, ticker, year, quarter, :m, :e, {conferida}, "
            "CAST(:o AS numeric), to_jsonb(s), CAST(:n AS jsonb), :t "
            f"FROM {alvo} s WHERE id = :id"),
            {"l": lote, "m": x["motivo"], "e": x.get("escopo"),
             "o": x["novo"].get(conferida), "n": json.dumps(x["novo"]),
             "id": x["id"], "t": tabela})
        sets = ", ".join(f"{c} = :{c}" for c in x["novo"])
        conn.execute(text(f"UPDATE {alvo} SET {sets}, updated_at = now() "
                          "WHERE id = :id"), {**x["novo"], "id": x["id"]})
    return len(linhas)


def reverter(conn, lote: str) -> dict:
    """Devolve a cada coluna corrigida o valor original. Coluna que a ingestão
    já trocou por um número novo fica como está (``mantidas``). Recusa o lote
    coberto por outro mais novo ainda em vigor: o original do mais novo é o valor
    deste, e revertê-lo depois traria de volta um número já desfeito. Recusa
    também o lote com linha que não existe mais (a troca de código apaga a do
    código antigo quando os dois têm o mesmo trimestre): a linha que ficou
    seguiria corrigida e o lote sairia como revertido."""
    criar_tabela(conn)  # base anterior à coluna ``tabela``
    rows = conn.execute(text(
        f"SELECT id, (linha->>'id')::bigint, novo, tabela FROM {TABELA} "
        "WHERE lote = :l AND revertido_em IS NULL ORDER BY id FOR UPDATE"),
        {"l": lote}).fetchall()
    if not rows:
        raise ValueError(f"lote {lote} desconhecido ou já revertido")
    por_cima = conn.execute(text(
        f"SELECT DISTINCT n.lote FROM {TABELA} v JOIN {TABELA} n "
        "ON n.id > v.id AND n.lote <> v.lote AND n.revertido_em IS NULL "
        "AND n.tabela = v.tabela AND n.linha->>'id' = v.linha->>'id' "
        "WHERE v.lote = :l AND v.revertido_em IS NULL AND EXISTS ("
        "SELECT 1 FROM jsonb_object_keys(v.novo) k "
        "JOIN jsonb_object_keys(n.novo) m ON m = k) ORDER BY 1"),
        {"l": lote}).scalars().all()
    if por_cima:
        raise ValueError(f"lote {lote} coberto por outro mais novo; reverta antes: "
                         + ", ".join(por_cima))
    sumidas = [s for t in sorted({r[3] for r in rows}) if _campos(t)
               for s in conn.execute(text(
        "SELECT v.linha->>'ticker' || ' ' || (v.linha->>'year') || 'T' || "
        f"(v.linha->>'quarter') FROM {TABELA} v "
        "WHERE v.lote = :l AND v.revertido_em IS NULL AND v.tabela = :t "
        f"AND NOT EXISTS (SELECT 1 FROM market.{t} s "
        "WHERE s.id = (v.linha->>'id')::bigint) "
        "ORDER BY 1"), {"l": lote, "t": t}).scalars()]
    if sumidas:
        raise ValueError(
            f"lote {lote}: {len(sumidas)} linha(s) corrigida(s) não existem mais; se "
            "foi troca de código, reverta antes a troca: " + ", ".join(sumidas[:10]))
    prog = {"linhas": len(rows), "colunas": 0, "mantidas": 0}
    for cid, sid, novo, tabela in rows:
        alvo = f"market.{tabela}"
        for c in (json.loads(novo) if isinstance(novo, str) else novo):
            if c not in _campos(tabela):
                raise ValueError(f"coluna inválida no lote: {c}")
            n = conn.execute(text(
                f"UPDATE {alvo} s SET "
                f"{c} = (jsonb_populate_record(NULL::{alvo}, b.linha)).{c}, "
                f"updated_at = now() FROM {TABELA} b WHERE b.id = :b AND s.id = :s "
                f"AND s.{c} IS NOT DISTINCT FROM "
                f"(jsonb_populate_record(NULL::{alvo}, b.novo)).{c}"),
                {"b": cid, "s": sid}).rowcount
            prog["colunas" if n else "mantidas"] += 1
    conn.execute(text(f"UPDATE {TABELA} SET revertido_em = now() "
                      "WHERE lote = :l AND revertido_em IS NULL"), {"l": lote})
    return prog


def lotes(conn) -> list:
    if not _existe(conn):
        return []
    return conn.execute(text(
        f"SELECT lote, motivo, count(*), min(criado_em), max(revertido_em) "
        f"FROM {TABELA} GROUP BY lote, motivo ORDER BY 4, 1, 2")).fetchall()
