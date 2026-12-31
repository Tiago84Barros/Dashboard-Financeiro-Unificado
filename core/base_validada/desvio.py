"""Desvia para a versão congelada as consultas que o código do app já faz.

O :class:`LeitorBase` serve ao estudo que escreve as próprias consultas. Uma
medição que refaz a aba do app roda o código do app, e esse código consulta as
tabelas vivas pelo nome. Dentro de ``with desviado(leitor):`` cada tabela de
negócio citada num ``FROM`` ou ``JOIN`` vira a fonte congelada (cópia + filtro),
com a soma conferida antes da primeira leitura.

O app costuma trocar erro de leitura por tabela vazia. Por isso a recusa não
basta: tabela fora da versão é anotada, e a saída do bloco falha com a lista.
"""
from __future__ import annotations

import re
from contextlib import contextmanager

from core.base_validada.versao import BaseNaoValidada

_ESQUEMAS = r"market_us|market|public|macro_staging|noticias"
_TABELA = re.compile(
    rf'(?P<antes>\b(?:FROM|JOIN)\s+)"?(?P<esq>{_ESQUEMAS})"?\."?(?P<tab>\w+)"?'
    r"(?P<apelido>\s+(?:AS\s+)?(?!(?:WHERE|JOIN|LEFT|RIGHT|INNER|FULL|CROSS|ON|USING|GROUP|"
    r"ORDER|LIMIT|OFFSET|UNION|EXCEPT|INTERSECT|HAVING|WINDOW|FETCH|FOR|NATURAL|"
    r"TABLESAMPLE)\b)[A-Za-z_]\w*)?", re.I)
_VIRGULA = re.compile(
    rf'\bFROM\s[^()]*?,\s*"?(?:{_ESQUEMAS})"?\."?\w+"?\s*(?:\w+\s*)?(?:,|WHERE|$)', re.I)
_ESCRITA = re.compile(
    r"^\s*(?:INSERT|UPDATE|DELETE|MERGE|TRUNCATE|DROP|ALTER|CREATE|COPY)\b", re.I)


def desviar_sql(sql: str, fonte) -> str:
    """``sql`` com cada tabela de negócio trocada por ``fonte(nome)``."""
    if _ESCRITA.match(sql):
        raise BaseNaoValidada("a medição sobre a base congelada só lê; escrita recusada")
    if _VIRGULA.search(sql):
        raise BaseNaoValidada("tabela depois de vírgula no FROM: use JOIN para o desvio vê-la")

    def _troca(m):
        nome = f"{m['esq'].lower()}.{m['tab'].lower()}"
        apelido = m["apelido"] or f" {m['tab']}"
        return f"{m['antes']}(SELECT * FROM {fonte(nome)}){apelido}"

    return _TABELA.sub(_troca, sql)


def _endereco(engine):
    """Servidor, porta e base; a senha e o driver não distinguem o banco."""
    url = getattr(engine, "url", None)
    return (url.host, url.port, url.database) if url is not None else None


@contextmanager
def desviado(leitor, externas: dict[str, str] | None = None):
    """Enquanto dura, toda consulta do processo lê a versão de ``leitor``.

    ``externas``: ``{tabela: filtro}`` do que a medição precisa e a versão não
    tem. A tabela viva é lida com o filtro (o corte de data da versão) e fica em
    ``leitor.externas_lidas``, que a medição grava ao lado do carimbo.
    """
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    fora: set[str] = set()
    externas = externas or {}
    leitor.externas_lidas = {}
    congeladas = getattr(leitor, "_manifesto", {}).get("tabelas", {})
    if repetidas := sorted(set(externas) & set(congeladas)):
        raise BaseNaoValidada("já está na versão, não pode ser lida por fora dela: "
                              + ", ".join(repetidas))
    banco = _endereco(getattr(leitor, "engine", None))

    def _fonte(nome):
        if nome in externas:
            leitor.externas_lidas[nome] = externas[nome]
            return f"{nome} WHERE ({externas[nome]})"
        try:
            return leitor.fonte_congelada(nome)
        except BaseNaoValidada:
            fora.add(nome)
            raise

    def _antes(con, _cur, sql, params, _ctx, _many):
        # a conferência da soma, na conexão do próprio leitor, lê a tabela real
        if con is getattr(leitor, "_con", None):
            return sql, params
        if banco and _endereco(con.engine) != banco and _TABELA.search(sql):
            fora.update(f"{m['esq']}.{m['tab']} (outro banco)" for m in _TABELA.finditer(sql))
            raise BaseNaoValidada("consulta a outro banco durante a medição")
        return desviar_sql(sql, _fonte), params

    event.listen(Engine, "before_cursor_execute", _antes, retval=True)
    try:
        yield leitor
    finally:
        event.remove(Engine, "before_cursor_execute", _antes)
    if fora:
        raise BaseNaoValidada("a medição pediu tabela fora da versão: " + ", ".join(sorted(fora)))
