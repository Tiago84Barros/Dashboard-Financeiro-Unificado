"""Mesmo ativo com dois códigos: um só na carteira.

As fontes de posição não combinam o código de todo papel. O FIP-IE da Pátria é
``4606422UNA`` na custódia da B3 e no consolidado da XP, e ``PIER11`` na Rico
(extrato da conta e Open Finance). São dois ``asset_id``, e a foto mais recente
é escolhida por ``asset_id``: em 19/12/2026 as mesmas cotas entraram duas vezes no
patrimônio, uma como FIP e outra como FII.

A equivalência é declarada, nunca inferida: quantidade igual e nome parecido
não provam que dois papéis são o mesmo. Módulo sem dependências, para as duas
regras de ticker-base (``core.investimentos`` e ``core.carteira_tabela``) e as
consultas SQL lerem a mesma tabela.
"""
from __future__ import annotations

#: código de outra fonte -> código da custódia da B3, que é o que fica. Prova
#: de PIER11: a mesma quantidade de cotas e o mesmo rendimento mensal, no mesmo valor.
CODIGO_NA_B3: dict[str, str] = {"PIER11": "4606422UNA"}


def codigo_unico(ticker: str | None) -> str:
    """Ticker normalizado, com o código da B3 no lugar do de outra fonte."""
    t = (ticker or "").upper().strip()
    return CODIGO_NA_B3.get(t, t)


def sql_codigo_unico(expr: str) -> str:
    """O mesmo que ``codigo_unico``, para uma expressão SQL já normalizada."""
    ramos = " ".join(f"WHEN '{de}' THEN '{para}'" for de, para in CODIGO_NA_B3.items())
    return f"CASE {expr} {ramos} ELSE {expr} END"


#: ``asset_id`` do código da B3 para a linha ``pps``. Sem esse ativo no
#: cadastro, a linha fica com o próprio ``asset_id``: não some.
SQL_ASSET_ID_UNICO = """COALESCE((
                SELECT na_b3.id
                FROM assets origem
                JOIN assets na_b3
                  ON na_b3.ticker = """ + sql_codigo_unico("UPPER(TRIM(origem.ticker))") + """
                WHERE origem.id = pps.asset_id
                  AND UPPER(TRIM(origem.ticker)) IN (""" + ", ".join(
    f"'{de}'" for de in CODIGO_NA_B3) + """)
                ORDER BY na_b3.id
                LIMIT 1
            ), pps.asset_id)"""
