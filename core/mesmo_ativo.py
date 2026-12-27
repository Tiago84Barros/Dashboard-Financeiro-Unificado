"""Mesmo ativo com dois códigos: um só na carteira.

As fontes de posição não combinam o código de todo papel. O FIP-IE da Pátria é
``4606422UNA`` na custódia da B3 e no consolidado da XP, e ``PIER11`` na Rico
(extrato da conta e Open Finance). São dois ``asset_id``, e a foto mais recente
é escolhida por ``asset_id``: em 19/12/2026 as mesmas cotas entraram duas vezes no
patrimônio, uma como FIP e outra como FII.

A equivalência é declarada, nunca inferida: quantidade igual e nome parecido
não provam que dois papéis são o mesmo. O que se infere é só a suspeita
(``pares_suspeitos``), que vira aviso e não mexe em número nenhum. Módulo sem
dependências, para as duas regras de ticker-base (``core.investimentos`` e
``core.carteira_tabela``) e as consultas SQL lerem a mesma tabela.

São dois papéis, e eles não apontam para o mesmo código:

- **O que o app mostra** é o código da corretora (``PIER11``), que o usuário
  reconhece. Pedido dele em 23/12/2026, para o app inteiro: ``codigo_unico``.
- **O ``asset_id`` que fica** continua o do cadastro da B3
  (``SQL_ASSET_ID_UNICO``): é nele que estão as fotos antigas e a prova de
  encerramento pela Movimentação.

O fundo da Vinci (``5082123CA1``) é outro caso: um ``asset_id`` só, mas nenhuma
corretora mostra código para ele, só o nome. ``VINCI-IV`` é um rótulo do app,
curto e sem espaço (``normalizar_ticker`` tira os espaços da chave), e o nome que
a XP escreve vem de ``NOME_NA_CORRETORA``. O Trend PE XIX é igual: a custódia o
grava pelo CNPJ (``50786035000176``) e a XP mostra o nome; ``TREND-PE-XIX`` é o
rótulo.

O provento do fundo ainda chega por um terceiro caminho. A Movimentação da B3
grava todo fundo no ticker genérico ``CFF``, e o código só aparece no começo do
nome ("4606422UNA - ..."). Por isso as funções aceitam também o nome do ativo.
Sem ele, o mesmo rendimento contava duas vezes, uma pela B3 e outra pela Rico.
"""
from __future__ import annotations

from collections.abc import Iterable
from itertools import combinations

#: código da custódia da B3 -> código na corretora, que é o que o app mostra.
#: Prova de PIER11: a mesma quantidade de cotas e o mesmo rendimento mensal, no
#: mesmo valor. Prova de VINCI-IV: o anúncio de início da oferta do Vinci Capital
#: Partners IV Advisory FIP Multiestratégia dá 5082123CA1 como o código da cota
#: Classe A na B3 (a B é 5082123CB1 e a C, 5082123CC1).
#: TREND-PE-XIX: o código gravado é o próprio CNPJ do fundo, 50.786.035/0001-76.
CODIGO_NA_CORRETORA: dict[str, str] = {
    "4606422UNA": "PIER11", "5082123CA1": "VINCI-IV", "50786035000176": "TREND-PE-XIX"}

#: código que o app mostra -> nome na tela da corretora, para o fundo que ela
#: identifica só pelo nome. A XP corta o fim ("Multiest"); aqui vai inteiro. A
#: declaração do IR não passa por aqui: lá fica o nome oficial.
NOME_NA_CORRETORA: dict[str, str] = {
    "VINCI-IV": "Vinci Capital Partners IV - Classe A - Advisory FIP Multiestratégia",
    # A XP põe na frente o FIP a que este fundo de renda fixa serve de caixa.
    "TREND-PE-XIX": "Vinci Capital Partners IV FIP Classe A - Trend PE XIX FIC FI RL"}

#: O caminho de volta, só para achar o ``asset_id`` do cadastro da B3.
CODIGO_NA_B3: dict[str, str] = {v: k for k, v in CODIGO_NA_CORRETORA.items()}

_SEPARADOR_NOME = " - "


def codigo_unico(ticker: str | None, nome: str | None = None) -> str:
    """Ticker normalizado, com o código da corretora no lugar do da B3.

    ``nome`` resolve o ativo de ticker genérico, cujo código está no nome.
    """
    t = (ticker or "").upper().strip()
    n = (nome or "").upper().strip()
    for de, para in CODIGO_NA_CORRETORA.items():
        if t == de or n.startswith(de + _SEPARADOR_NOME):
            return para
    return t


def codigos_antigos(codigo: str) -> list[str]:
    """Outros códigos sob os quais o mesmo papel pode ter sido gravado."""
    return [de for de, para in CODIGO_NA_CORRETORA.items() if para == codigo]


def nome_unico(nome: str | None, ticker: str | None = None) -> str:
    """Nome do ativo como a corretora mostra, ou o gravado com o código dela no
    lugar do da B3."""
    na_corretora = NOME_NA_CORRETORA.get(codigo_unico(ticker, nome))
    if na_corretora:
        return na_corretora
    texto = nome or ""
    for de, para in CODIGO_NA_CORRETORA.items():
        texto = texto.replace(de, para)
    return texto


def sql_codigo_unico(expr: str) -> str:
    """O mesmo que ``codigo_unico(ticker)``, para uma expressão SQL já normalizada."""
    ramos = " ".join(f"WHEN '{de}' THEN '{para}'"
                     for de, para in CODIGO_NA_CORRETORA.items())
    return f"CASE {expr} {ramos} ELSE {expr} END"


def sql_ticker_do_ativo(alias: str = "a") -> str:
    """O mesmo que ``codigo_unico(ticker, nome)``, para uma linha de ``assets``."""
    ticker, nome = f"UPPER(TRIM({alias}.ticker))", f"UPPER(TRIM({alias}.name))"
    ramos = " ".join(
        f"WHEN {ticker} = '{de}' OR {nome} LIKE '{de}{_SEPARADOR_NOME}%' THEN '{para}'"
        for de, para in CODIGO_NA_CORRETORA.items())
    return f"CASE {ramos} ELSE {ticker} END"


def sql_ticker_base(alias: str = "a") -> str:
    """``core.investimentos._base_ticker`` em SQL, para uma linha de ``assets``:
    o fracionário cai no lote padrão (BBAS3F em BBAS3, MXRF11F em MXRF11). Roda
    no Postgres e no SQLite."""
    t = f"UPPER(TRIM({alias}.ticker))"
    return f"""
    CASE WHEN {t} LIKE '%F'
              AND (LENGTH({t}) > 4 OR {t} LIKE '%11F')
         THEN SUBSTR({t}, 1, LENGTH({t}) - 1)
         ELSE {sql_ticker_do_ativo(alias)}
    END
"""


#: ``asset_id`` do código da B3 para a linha ``pps``. Sem esse ativo no
#: cadastro, a linha fica com o próprio ``asset_id``: não some.
SQL_ASSET_ID_UNICO = """COALESCE((
                SELECT na_b3.id
                FROM assets origem
                JOIN assets na_b3
                  ON na_b3.ticker = CASE UPPER(TRIM(origem.ticker)) """ + " ".join(
    f"WHEN '{de}' THEN '{para}'" for de, para in CODIGO_NA_B3.items()) + """ END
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
