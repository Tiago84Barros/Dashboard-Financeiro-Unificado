"""Versão congelada da base e o leitor único dos estudos.

Uma versão é um manifesto JSON em ``data/base_validada/versoes/<nome>.json``:

* ``data_corte``: nenhuma linha depois dela entra;
* por tabela: o filtro, de onde ler (a tabela viva ou a cópia), a contagem
  de linhas e a soma de conferência;
* as exclusões (ativo + motivo) que as checagens decidiram;
* o resumo das checagens que aprovaram a versão.

``data/base_validada/VIGENTE`` diz qual versão os estudos usam.

O estudo lê só pelo ``LeitorBase``. Ele:

1. recusa tabela que não está no manifesto;
2. aplica o corte e as exclusões;
3. confere, uma vez por processo e tabela, que a contagem e a soma batem com
   o manifesto -- se a rotina reescreveu uma linha antiga, o estudo FALHA em
   vez de rodar em cima de dado diferente do aprovado;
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


def medir(con, fisica: str, filtro: str) -> tuple[int, str]:
    """(linhas, soma) da tabela física sob o filtro. Só Postgres."""
    from sqlalchemy import text
    r = con.execute(text(_sql_conferencia(fisica, filtro))).one()
    return int(r[0]), str(r[1])


def filtro_de(tabela_spec, data_corte: date, exclusoes: list[dict]) -> str:
    """Corte por data + ativos excluídos. Literal SQL montado de valores próprios."""
    col = tabela_spec.coluna_data
    partes = [f'"{col}" <= DATE \'{data_corte.isoformat()}\'']
    chaves = sorted({e["chave"] for e in exclusoes})
    if chaves and tabela_spec.chave_ativo != tabela_spec.coluna_data:
        lista = ", ".join("'" + c.replace("'", "''") + "'" for c in chaves)
        partes.append(f'"{tabela_spec.chave_ativo}" NOT IN ({lista})')
    return " AND ".join(partes)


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
                "`python scripts/validar_base.py --congelar` antes do estudo")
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


def gravar(manifesto: dict, tornar_vigente: bool = True) -> Path:
    p = caminho(manifesto["nome"])
    if p.exists():
        raise BaseNaoValidada(f"a versão {manifesto['nome']} já existe: versão "
                              "congelada não se regrava; use outro nome")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifesto, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if tornar_vigente:
        ARQ_VIGENTE.write_text(manifesto["nome"] + "\n", encoding="utf-8")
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
    """
    versao: str | None = None
    engine: object = None
    _manifesto: dict = field(default=None, repr=False)
    _conferidas: set = field(default_factory=set, repr=False)
    _lidas: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        self._manifesto = carregar(self.versao)
        self.versao = self._manifesto["nome"]
        if self.engine is None:
            from sqlalchemy import create_engine

            from scripts.publish_fii_selection_from_local import _warehouse_url
            self.engine = create_engine(_warehouse_url())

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
        with self.engine.connect() as con:
            self._conferir(con, tabela, t)
            df = pd.read_sql(text(sql), con, params=params or {})
        self._lidas[tabela] = self._lidas.get(tabela, 0) + len(df)
        return df

    def carimbo(self) -> dict:
        """O que o estudo grava junto do resultado."""
        return {"versao_base": self.versao, "data_corte": self._manifesto["data_corte"],
                "tabelas_lidas": dict(self._lidas),
                "aceites": self._manifesto.get("aceites", {})}
