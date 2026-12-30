"""Versão congelada da base e o leitor único dos estudos.

Uma versão é um manifesto JSON em ``data/base_validada/versoes/<nome>.json``:

* ``data_corte``: nenhuma linha depois dela entra;
* por tabela: o filtro, de onde ler (a tabela viva ou a cópia), a contagem
  de linhas e a soma de conferência;
* as exclusões que as checagens decidiram, por tabela. Cada uma é:

  - ``{"chave", "motivo"}``: o ativo inteiro sai;
  - ``{"chave", "data", "acao": "tirar", "motivo"}``: só aquele dia sai (o
    preço dele está errado e o resto da série está certo);
  - ``{"chave", "data", "acao": "quebra", "motivo"}``: a linha fica, mas o
    nível do preço muda ali sem evento registrado; o retorno daquele dia é
    falso e não entra (``LeitorBase.quebras`` e ``retorno_sem_quebra``);
* o resumo das checagens que aprovaram a versão.

``data/base_validada/VIGENTE`` diz qual versão os estudos usam.

O estudo lê só pelo ``LeitorBase``. Ele:

1. recusa tabela que não está no manifesto;
2. aplica o corte e as exclusões;
3. confere, uma vez por leitor e tabela, que a contagem e a soma batem com
   o manifesto -- se a rotina reescreveu uma linha antiga, o estudo FALHA em
   vez de rodar em cima de dado diferente do aprovado. A conferência e todas
   as leituras do leitor correm numa só transação REPEATABLE READ, só
   leitura: o mesmo retrato do banco. Uma gravação da rotina no meio do
   estudo não entra na leitura depois de a soma ter batido;
4. devolve um carimbo (versão + tabelas lidas) que o estudo grava junto do
   resultado.

A mesma soma serve para conferir uma migração para a nuvem: copie as tabelas,
rode ``conferir_versao`` contra o banco novo e compare.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock

import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
DIR_VERSOES = RAIZ / "data" / "base_validada" / "versoes"
ARQ_VIGENTE = RAIZ / "data" / "base_validada" / "VIGENTE"
ESQUEMA_COPIAS = "base_validada"
SCHEMA_MANIFESTO = "base_validada.v1"
_NOME_OK = re.compile(r"^base_\d{4}-\d{2}-\d{2}(_[a-z0-9]+)?$")
_IDENT_OK = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")


class BaseNaoValidada(RuntimeError):
    """O estudo tentou ler fora da versão aprovada, ou ela mudou."""


# --- Soma de conferência --------------------------------------------------------

def _sql_conferencia(fisica: str, filtro: str) -> str:
    # hashtextextended(linha::text): 64 bits por linha; a soma em numeric não
    # estoura e não depende da ordem. Detecta linha mudada, nova ou apagada.
    return (f"SELECT count(*) AS linhas, "
            f"coalesce(sum(hashtextextended(t::text, 0)::numeric), 0)::text AS soma "
            f"FROM {fisica} t WHERE {filtro}")


# ``linha::text`` depende da sessão (fuso de timestamptz, estilo de data,
# dígitos de float). Fixados na transação da medida, a mesma linha dá a mesma
# soma em qualquer conexão, inclusive no destino de uma migração.
_SQL_SESSAO_CANONICA = ("SELECT set_config('TimeZone', 'UTC', true), "
                        "set_config('DateStyle', 'ISO, MDY', true), "
                        "set_config('IntervalStyle', 'postgres', true), "
                        "set_config('extra_float_digits', '1', true)")


def medir(con, fisica: str, filtro: str) -> tuple[int, str]:
    """(linhas, soma) da tabela física sob o filtro. Só Postgres.

    Fixa a serialização da sessão (só na transação corrente) antes de medir.
    """
    from sqlalchemy import text
    con.execute(text(_SQL_SESSAO_CANONICA))
    r = con.execute(text(_sql_conferencia(fisica, filtro))).one()
    return int(r[0]), str(r[1])


def _lit(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def filtro_de(tabela_spec, data_corte: date, exclusoes: list[dict]) -> str:
    """Corte por data + ativos e dias excluídos. Literal SQL de valores próprios.

    A "quebra" não entra no filtro: a linha dela é válida; só o retorno que a
    atravessa é falso.
    """
    col = tabela_spec.coluna_data
    # tabela sem data (um mapa, como o de trocas de código) entra inteira.
    # "< corte + 1" e não "<= corte": numa coluna timestamptz, "<= DATE" pára
    # à meia-noite e perde o que chegou no dia do corte. A data vira instante
    # no fuso da sessão, que a medida e o leitor fixam em UTC; numa coluna
    # date as duas formas são iguais.
    partes = [f'"{col}" < DATE \'{data_corte.isoformat()}\' + 1'] if col else []
    if tabela_spec.chave_ativo == tabela_spec.coluna_data:
        return " AND ".join(partes)
    k = tabela_spec.chave_ativo
    chaves = sorted({e["chave"] for e in exclusoes if not e.get("data")})
    if chaves:
        partes.append(f'"{k}" NOT IN ({", ".join(_lit(c) for c in chaves)})')
    dias = sorted({(e["chave"], date.fromisoformat(str(e["data"])[:10]))
                   for e in exclusoes if col and e.get("data") and e.get("acao") == "tirar"
                   and e["chave"] not in chaves})
    if dias:
        valores = ", ".join(f"({_lit(c)}, DATE '{d.isoformat()}')" for c, d in dias)
        partes.append(f'NOT (("{k}", "{col}"::date) IN (VALUES {valores}))')
    return " AND ".join(partes) or "TRUE"


def quebras_de(exclusoes: list[dict]) -> pd.DataFrame:
    """(chave, data) das quebras de nível: o retorno que chega nelas é falso."""
    q = [(e["chave"], pd.Timestamp(str(e["data"])[:10])) for e in exclusoes
         if e.get("data") and e.get("acao") == "quebra"]
    return pd.DataFrame(q, columns=["chave", "data"]).drop_duplicates()


def retorno_sem_quebra(df: pd.DataFrame, quebras: pd.DataFrame, *, chave: str,
                       data: str, preco: str) -> pd.Series:
    """Retorno de um pregão ao seguinte, NaN no dia de quebra de nível.

    Tirado o dia errado, o retorno pula dele: vai da véspera ao dia seguinte,
    que é o certo. Na quebra o nível muda e fica; o retorno do dia é falso e
    vira NaN, e o resto da série segue.

    A quebra vale para o retorno que a atravessa, não só para o da data
    exata: se outra checagem tirou o dia da quebra, o retorno do pregão
    seguinte que ficou (que cruza a mudança de nível) é que vira NaN.
    """
    d = df.sort_values([chave, data])
    # fill_method=None: preço faltante não vira retorno zero seguido de um
    # retorno de dois pregões apresentado como diário
    r = d.groupby(chave)[preco].pct_change(fill_method=None)
    if not quebras.empty and not d.empty:
        dt = pd.to_datetime(d[data])
        lado = pd.DataFrame({"chave": d[chave].to_numpy(), "ate": dt.to_numpy(),
                             "de": dt.groupby(d[chave]).shift(1).to_numpy(),
                             "i": d.index})
        q = quebras.rename(columns={"data": "dq"})
        m = lado.merge(q, on="chave")
        cruza = m[(m["dq"] <= m["ate"]) & (m["de"].isna() | (m["de"] < m["dq"]))]
        r[r.index.isin(cruza["i"])] = float("nan")
    return r.reindex(df.index)


def nome_copia(nome_versao: str, tabela: str) -> str:
    sufixo = nome_versao.replace("base_", "").replace("-", "_")
    return f"{ESQUEMA_COPIAS}.v{sufixo}__{tabela.replace('.', '__')}"


# --- Manifesto ------------------------------------------------------------------

def caminho(nome: str) -> Path:
    if not _NOME_OK.match(nome):
        raise ValueError(f"nome de versão inválido: {nome!r} (use base_AAAA-MM-DD)")
    return DIR_VERSOES / f"{nome}.json"


def carregar(nome: str | None = None) -> dict:
    if nome is None:
        if not ARQ_VIGENTE.exists():
            raise BaseNaoValidada(
                "nenhuma versão da base foi aprovada ainda: rode "
                "`python scripts/validar_base.py --corte AAAA-MM-DD --congelar "
                "base_AAAA-MM-DD` antes do estudo")
        nome = ARQ_VIGENTE.read_text(encoding="utf-8").strip()
    p = caminho(nome)
    if not p.exists():
        raise BaseNaoValidada(f"versão {nome} não existe em {p}")
    m = json.loads(p.read_text(encoding="utf-8"))
    if m.get("schema") != SCHEMA_MANIFESTO or not m.get("aprovada"):
        raise BaseNaoValidada(f"versão {nome} não é uma versão aprovada")
    return m


def montar_manifesto(nome: str, data_corte: date, tabelas: dict[str, dict],
                     checagens: list[dict], exclusoes: dict[str, list[dict]],
                     aceites: dict[str, str] | None = None) -> dict:
    """Monta o manifesto. Recusa se alguma checagem bloqueia sem aceite.

    ``aceites``: {nome da checagem: justificativa}. Existe para o caso de uma
    checagem reprovar por um motivo que o Tiago avaliou e aceitou; o aceite
    fica gravado no manifesto, com o texto, e o estudo herda essa ressalva.
    """
    aceites = aceites or {}
    pendentes = [c["nome"] for c in checagens
                 if c["status"] in ("reprovou", "inconclusivo") and c["nome"] not in aceites]
    if pendentes:
        raise BaseNaoValidada("a versão não pode ser congelada; checagens que "
                              "bloqueiam: " + "; ".join(pendentes))
    caminho(nome)  # valida o nome
    return {
        "schema": SCHEMA_MANIFESTO, "nome": nome, "aprovada": True,
        "criada_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_corte": data_corte.isoformat(),
        "tabelas": tabelas, "exclusoes": exclusoes, "aceites": aceites,
        "checagens": [{"nome": c["nome"], "status": c["status"], "resumo": c["resumo"]}
                      for c in checagens],
    }


def marcar_vigente(nome: str) -> None:
    ARQ_VIGENTE.write_text(nome + "\n", encoding="utf-8")


def gravar(manifesto: dict, tornar_vigente: bool = True) -> Path:
    p = caminho(manifesto["nome"])
    if p.exists():
        raise BaseNaoValidada(f"a versão {manifesto['nome']} já existe: versão "
                              "congelada não se regrava; use outro nome")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if tornar_vigente:
        marcar_vigente(manifesto["nome"])
    return p


def conferir_versao(con, manifesto: dict) -> dict[str, str]:
    """Confere todas as tabelas. {tabela: "ok" | motivo}. Serve à migração."""
    out = {}
    for nome, t in manifesto["tabelas"].items():
        try:
            linhas, soma = medir(con, t["fisica"], t["filtro"])
        except Exception as e:  # tabela sumiu, esquema mudou
            out[nome] = f"não deu para ler: {type(e).__name__}"
            continue
        if (linhas, soma) == (t["linhas"], t["soma"]):
            out[nome] = "ok"
        else:
            out[nome] = (f"mudou: {linhas} linhas (versão: {t['linhas']}); "
                         f"soma {'igual' if soma == t['soma'] else 'diferente'}")
    return out


# --- Leitor único ------------------------------------------------------------------

@dataclass
class LeitorBase:
    """Único caminho de leitura dos estudos.

    >>> base = LeitorBase()                        # versão vigente
    >>> df = base.ler("market.historical_prices", ["ticker", "date", "close"],
    ...               onde="source = :s", params={"s": "b3_cotahist"})
    >>> resultado["base"] = base.carimbo()
    >>> base.fechar()                              # ou ``with LeitorBase() as base``

    Uma conexão por leitor, aberta na primeira leitura, numa transação
    REPEATABLE READ só leitura que dura até ``fechar``: a soma conferida e as
    linhas devolvidas vêm do mesmo retrato.
    """
    versao: str | None = None
    engine: object = None
    _manifesto: dict = field(default=None, repr=False)
    _conferidas: set = field(default_factory=set, repr=False)
    _lidas: dict = field(default_factory=dict, repr=False)
    _con: object = field(default=None, repr=False)
    #: preenchido por ``desvio.desviado``: tabela fora da versão → filtro usado
    externas_lidas: dict = field(default_factory=dict, repr=False)
    _trava: object = field(default_factory=RLock, repr=False)

    def __post_init__(self):
        self._manifesto = carregar(self.versao)
        self.versao = self._manifesto["nome"]
        if self.engine is None:
            from sqlalchemy import create_engine

            from scripts.publish_fii_selection_from_local import _warehouse_url
            self.engine = create_engine(_warehouse_url())

    def _conexao(self):
        if self._con is None:
            from sqlalchemy import text
            con = self.engine.connect().execution_options(isolation_level="REPEATABLE READ")
            # primeiro comando da transação; o retrato é tirado na 1ª consulta
            con.execute(text("SET TRANSACTION READ ONLY"))
            self._con = con
        return self._con

    def fechar(self) -> None:
        if self._con is not None:
            try:
                self._con.rollback()
            finally:
                self._con.close()
                self._con = None
                self._conferidas.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fechar()

    @property
    def data_corte(self) -> date:
        return date.fromisoformat(self._manifesto["data_corte"])

    def _tabela(self, nome: str) -> dict:
        t = self._manifesto["tabelas"].get(nome)
        if t is None:
            raise BaseNaoValidada(
                f"{nome} não está na versão {self.versao}. Tabela fora da versão "
                "não é lida: inclua-a no inventário e congele uma versão nova.")
        if not _IDENT_OK.match(t["fisica"]):
            raise BaseNaoValidada(f"nome físico inválido no manifesto: {t['fisica']!r}")
        return t

    def _conferir(self, con, nome: str, t: dict) -> None:
        if nome in self._conferidas:
            return
        linhas, soma = medir(con, t["fisica"], t["filtro"])
        if (linhas, soma) != (t["linhas"], t["soma"]):
            raise BaseNaoValidada(
                f"{nome} mudou desde a versão {self.versao} ({linhas} linhas agora, "
                f"{t['linhas']} na versão). O estudo não roda em dado diferente do "
                "aprovado: congele uma versão nova.")
        self._conferidas.add(nome)

    def ler(self, tabela: str, colunas: list[str] | None = None, onde: str | None = None,
            params: dict | None = None) -> pd.DataFrame:
        from sqlalchemy import text
        t = self._tabela(tabela)
        cols = "*"
        if colunas:
            if not all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", c) for c in colunas):
                raise ValueError("nome de coluna inválido")
            cols = ", ".join(f'"{c}"' for c in colunas)
        sql = f"SELECT {cols} FROM {t['fisica']} WHERE ({t['filtro']})"
        if onde:
            sql += f" AND ({onde})"
        con = self._conexao()
        self._conferir(con, tabela, t)
        df = pd.read_sql(text(sql), con, params=params or {})
        self._lidas[tabela] = self._lidas.get(tabela, 0) + len(df)
        return df

    def fonte_congelada(self, tabela: str) -> str:
        """``fisica WHERE (filtro)`` já conferida, para ``desvio.desviado``."""
        t = self._tabela(tabela)
        with self._trava:  # a aba lê em paralelo, e a conexão do leitor é uma só
            self._conferir(self._conexao(), tabela, t)
        self._lidas.setdefault(tabela, t["linhas"])
        return f"{t['fisica']} WHERE ({t['filtro']})"

    def tem(self, tabela: str) -> bool:
        """A versão leva ``tabela``? (tabela incluída numa versão mais nova)"""
        return tabela in self._manifesto["tabelas"]

    def quebras(self, tabela: str) -> pd.DataFrame:
        """Quebras de nível da tabela, para ``retorno_sem_quebra``."""
        self._tabela(tabela)
        return quebras_de(self._manifesto.get("exclusoes", {}).get(tabela, []))

    def carimbo(self) -> dict:
        """O que o estudo grava junto do resultado."""
        return {"versao_base": self.versao, "data_corte": self._manifesto["data_corte"],
                "tabelas_lidas": dict(self._lidas),
                "aceites": self._manifesto.get("aceites", {})}
