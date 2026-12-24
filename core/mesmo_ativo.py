"""Mesmo ativo com dois códigos: um só na carteira.

As fontes de posição não combinam o código de todo papel. O FIP-IE da Pátria é
``4606422UNA`` na custódia da B3 e no consolidado da XP, e ``PIER11`` na Rico
(extrato da conta e Open Finance). São dois ``asset_id``, e a foto mais recente
é escolhida por ``asset_id``: em 19/12/2026 as mesmas cotas entraram duas vezes no
patrimônio, uma como FIP e outra como FII.

A equivalência é declarada, nunca inferida: quantidade igual e nome parecido
não provam que dois papéis são o mesmo. O que se infere é só a suspeita
(``pares_suspeitos``), que vira aviso e não mexe em número nenhum. Módulo sem dependências, para as duas
regras de ticker-base (``core.investimentos`` e ``core.carteira_tabela``) e as
consultas SQL lerem a mesma tabela.
"""
from __future__ import annotations

from collections.abc import Iterable
from itertools import combinations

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


def sql_ticker_base(expr: str) -> str:
    """``core.investimentos._base_ticker`` em SQL: o fracionário cai no lote
    padrão (BBAS3F em BBAS3, MXRF11F em MXRF11). Roda no Postgres e no SQLite."""
    t = f"UPPER(TRIM({expr}))"
    return f"""
    CASE WHEN {t} LIKE '%F'
              AND (LENGTH({t}) > 4 OR {t} LIKE '%11F')
         THEN SUBSTR({t}, 1, LENGTH({t}) - 1)
         ELSE {sql_codigo_unico(t)}
    END
"""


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


# Folgas da suspeita. A quantidade de cotas é a mesma, salvo arredondamento; o
# valor diverge porque cada fonte fotografa num dia e só uma pode ter cotação
# viva. Medido no histórico em 23/12/2026: seis pares passam nas duas folgas, e
# os cinco que são papéis diferentes já apareceram lado a lado num extrato.
FOLGA_QUANTIDADE = 0.001
FOLGA_VALOR = 0.10


def _perto(a: float, b: float, folga: float) -> bool:
    return a > 0 and b > 0 and abs(a - b) <= folga * max(a, b)


def pares_suspeitos(posicoes: list[dict]) -> list[tuple[dict, dict]]:
    """Pares de posições com a mesma quantidade e valor quase igual.

    Duas posições sem foto (``snapshot_report_date``) não formam par: vêm da
    mesma lista de negociações, e lá cada papel tem um código só.
    """
    return [
        (a, b) for a, b in combinations(posicoes, 2)
        if (a.get("snapshot_report_date") or b.get("snapshot_report_date"))
        and _perto(float(a.get("quantidade") or 0), float(b.get("quantidade") or 0),
                   FOLGA_QUANTIDADE)
        and _perto(float(a.get("valor_mercado") or 0), float(b.get("valor_mercado") or 0),
                   FOLGA_VALOR)
    ]


def sem_os_vistos_juntos(pares: list[tuple[dict, dict]],
                         extratos: Iterable[set[str]]) -> list[tuple[dict, dict]]:
    """Tira os pares que um mesmo extrato já listou lado a lado.

    Uma fonte dá um código a cada papel: se ela mostra os dois na mesma data,
    são dois papéis. ``extratos`` traz os tickers-base de cada (fonte, data).
    """
    listas = list(extratos)
    return [(a, b) for a, b in pares
            if not any({a["ticker"], b["ticker"]} <= lista for lista in listas)]


def _br(valor: float, casas: int) -> str:
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def texto_do_par(a: dict, b: dict) -> str:
    """O aviso da tela. Diz o que conferir e que o total não foi mexido."""
    qtd = float(a["quantidade"])
    menor = min(float(a["valor_mercado"]), float(b["valor_mercado"]))
    return (
        f"{a['ticker']} e {b['ticker']} têm a mesma quantidade "
        f"({_br(qtd, 0 if qtd == int(qtd) else 2)}) e valor quase igual. Pode ser o mesmo "
        f"papel com dois códigos: nesse caso, o total está R$ {_br(menor, 2)} "
        "maior que o real. Confira nas corretoras; nada foi descontado."
    )
