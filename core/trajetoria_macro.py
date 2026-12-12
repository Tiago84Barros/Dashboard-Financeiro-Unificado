"""Sensibilidade dos pesos ao histórico macro: núcleo único das telas.

É o expander "🕰️ Sensibilidade dos pesos ao histórico macro" que o Streamlit
desenha em ``design.macro_portfolio.render_historical_macro_path`` (Empresas
Americanas, Portfólio B3 e Seleção de FIIs) e que a API web devolve em JSON.
Os textos, as datas de corte e a tabela por ano saem daqui, para as duas
interfaces mostrarem o mesmo número com a mesma frase.

A conta em si é ``core.macro_data.portfolio_context.historical_macro_weight_path``:
reaplica a composição atual ao macro de cada fim de ano. Nada é gravado.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import pandas as pd

ANO_INICIAL = 2010

TITULO = "🕰️ Sensibilidade dos pesos ao histórico macro"
LEGENDA = ("Reaplica a composição atual aos dados macro de cada fim de ano, para "
           "testar a sensibilidade dos pesos.")
DETALHE_VIES = ("Reconstrução ex post para testar sensibilidade: não é backtest dos "
                "constituintes, não elimina viés de sobrevivência e não prevê retorno.")
DETALHE_CALIBRACAO = ("Sensibilidades setoriais iniciais. A calibração exige treino móvel e "
                      "evidência fora da amostra com dados conhecidos na época.")
BOTAO = "Calcular trajetória desde 2010"
INDISPONIVEL = "A trajetória macro não está disponível no momento."
LACUNA_SEM_BANCO = "PostgreSQL macro do Docker local não está configurado."
LACUNA_INDISPONIVEL = "Trajetória macro indisponível: dados ou restrições da carteira."
ROTULO_ANO = "Data de corte reconstruída"

# (chave do JSON, coluna exibida). A ordem é a da tabela do Streamlit.
COLUNAS: tuple[tuple[str, str], ...] = (
    ("ativo", "Ativo"),
    ("peso_fundamental", "Peso fundamental"),
    ("peso_contextual", "Peso contextual"),
    ("delta_peso", "Δ peso"),
    ("impacto_macro", "Impacto macro"),
    ("cobertura", "Cobertura"),
)


def impressao_carteira(holdings: pd.DataFrame | None) -> str:
    """Impressão digital da carteira: entra na chave de quem guarda a trajetória.

    Score ou fundamentos novos mudam os pesos sem mudar o snapshot macro; sem
    isto, a trajetória guardada descreveria a carteira anterior."""
    linhas = [] if holdings is None else holdings.to_dict("records")
    texto = json.dumps(linhas, sort_keys=True, default=str)
    return hashlib.sha256(texto.encode()).hexdigest()


def cortes(agora: datetime, ano_inicial: int = ANO_INICIAL) -> list[datetime]:
    """Fim de cada ano desde ``ano_inicial`` até o ano passado, mais ``agora``."""
    return [
        datetime(ano, 12, 31, 23, 59, tzinfo=timezone.utc)
        for ano in range(ano_inicial, agora.year)
    ] + [agora]


def calcular(
    engine: Any,
    *,
    asset_class: str,
    holdings: pd.DataFrame,
    symbol_column: str,
    sector_column: str,
    score_column: str,
    mode: str,
    rebuild: Callable | None = None,
    agora: datetime | None = None,
    ano_inicial: int = ANO_INICIAL,
) -> pd.DataFrame:
    """A trajetória do botão. Erros de banco e de restrição sobem para quem chama."""
    from core.macro_data.portfolio_context import historical_macro_weight_path

    return historical_macro_weight_path(
        engine,
        asset_class=asset_class,
        holdings=holdings,
        symbol_column=symbol_column,
        sector_column=sector_column,
        score_column=score_column,
        cutoffs=cortes(agora or datetime.now(timezone.utc), ano_inicial),
        mode=mode,
        rebuild=rebuild,
    )


def tabela(path: pd.DataFrame) -> pd.DataFrame:
    """A trajetória com ``Ano`` e ``Δ peso``, nas colunas que a tela mostra."""
    view = path.copy()
    view["Ano"] = pd.to_datetime(view["as_of"], utc=True).dt.year
    view["Δ peso"] = view["weight_contextual"] - view["weight_fundamental"]
    return view.rename(columns={
        "symbol": "Ativo",
        "weight_fundamental": "Peso fundamental",
        "weight_contextual": "Peso contextual",
        "macro_impact": "Impacto macro",
        "coverage": "Cobertura",
    })


def anos(view: pd.DataFrame) -> list[int]:
    """Anos de corte, do mais recente ao mais antigo (a ordem do seletor)."""
    return [int(a) for a in sorted(view["Ano"].unique(), reverse=True)]


def do_ano(view: pd.DataFrame, ano: int) -> pd.DataFrame:
    """As linhas de um ano, do maior peso contextual ao menor."""
    selecionado = view[view["Ano"].eq(ano)]
    return selecionado[[rotulo for _, rotulo in COLUNAS]].sort_values(
        "Peso contextual", ascending=False)


def _numero(v: Any) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def linhas_por_ano(path: pd.DataFrame) -> dict[str, list[dict[str, Any]]]:
    """A tabela de cada ano em registros JSON; a chave é o ano em texto."""
    if path is None or path.empty:
        return {}
    view = tabela(path)
    saida: dict[str, list[dict[str, Any]]] = {}
    for ano in anos(view):
        saida[str(ano)] = [
            {"ativo": str(linha["Ativo"]),
             **{chave: _numero(linha[rotulo]) for chave, rotulo in COLUNAS[1:]}}
            for linha in do_ano(view, ano).to_dict("records")
        ]
    return saida
