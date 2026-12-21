"""⚙️ Configurações → Banco → Importar arquivo (CSV/Excel), na web.

Espelha o bloco "Rotas de importação" de ``views/configuracoes.py`` chamando
as MESMAS funções de ``core.importacao_csv``:

* ``ler_arquivo`` lê o CSV (vírgula ou ponto e vírgula) ou o Excel;
* ``importar_csv(simular=True)`` valida sem tocar no banco;
* ``importar_csv(simular=False)`` grava em ``transactions``,
  ``investment_transactions`` ou ``dividends``, as tabelas que as telas leem.

Tudo roda como o dono deste computador (``api.identidade``). O que volta para
a tela é o que o Streamlit mostra: contadores, status, avisos e os problemas
por linha ("Linha N: motivo", sem o conteúdo da linha), mascarados.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import proteger_logger
from api.configuracoes_importacao import (
    TAMANHO_MAXIMO,
    Indisponivel,
    PedidoInvalido,
    decodificar,
)
from api.identidade import como_dono
from core import importacao_csv as imp
from core.config import settings
from core.seguranca.segredos import mascarar

_log = logging.getLogger("api")
proteger_logger(_log)

ARQUIVO_INVALIDO = "O arquivo não chegou inteiro. Escolha o arquivo de novo."
ARQUIVO_GRANDE = "O arquivo passa de 5 MB."
FALHA_BANCO = "Não foi possível falar com o banco agora. Tente de novo em instantes."
TIPO_DESCONHECIDO = "Esse tipo de dado não está entre os oferecidos na tela."
#: Quantos itens de cada lista vão para a tela.
ITENS_TELA = 50
#: Linhas da prévia, como o ``df.head(5)`` do Streamlit.
LINHAS_PREVIA = 5

_CONTADORES = (
    "linhas_validas",
    "transactions_imported",
    "incomes_imported",
    "duplicates_skipped",
    "rows_skipped",
)


def _texto(valor: Any) -> str:
    return mascarar(str(valor), pessoais=True)


def _tipo(tipo: str) -> str:
    if tipo not in imp.TIPOS:
        raise PedidoInvalido(TIPO_DESCONHECIDO)
    return tipo


def _ler(nome: str, conteudo: str):
    dados = decodificar(conteudo, invalido=ARQUIVO_INVALIDO, grande=ARQUIVO_GRANDE)
    try:
        return imp.ler_arquivo(nome, dados)
    except imp.ArquivoInvalido as exc:
        raise PedidoInvalido(str(exc)) from None


def _previa(df) -> dict:
    topo = df.head(LINHAS_PREVIA)
    return {
        "colunas": [_texto(c) for c in topo.columns],
        "linhas": [[_texto(v) for v in linha] for linha in topo.itertuples(index=False)],
        "total": int(len(df)),
    }


def _resumo(summary: dict) -> dict:
    """O que ``_mostrar_resultado_csv`` do Streamlit mostra, em forma de dado."""
    avisos = [_texto(a) for a in (summary.get("avisos") or [])]
    erros = [_texto(e) for e in (summary.get("errors") or [])]
    gravadas = int(summary.get("transactions_imported", 0) or 0) + int(
        summary.get("incomes_imported", 0) or 0
    )
    return {
        "status": str(summary.get("status", "failed")),
        "simulado": bool(summary.get("simulado")),
        **{k: int(summary.get(k, 0) or 0) for k in _CONTADORES},
        "gravadas": gravadas,
        "avisos": avisos[:ITENS_TELA],
        "avisos_total": len(avisos),
        "erros": erros[:ITENS_TELA],
        "erros_total": len(erros),
    }


def contexto() -> dict:
    """O que a tela precisa antes do arquivo: tipos, colunas e o modelo."""
    return {
        "tipos": [
            {
                "chave": tipo,
                "rotulo": imp.ROTULOS[tipo],
                "obrigatorias": list(imp.COLUNAS[tipo]["obrigatorias"]),
                "opcionais": list(imp.COLUNAS[tipo]["opcionais"]),
                "valores_tipo": list(imp.VALORES_DE_TIPO[tipo]),
                "modelo_csv": imp.modelo_csv(tipo),
            }
            for tipo in imp.TIPOS
        ],
        "extensoes": list(imp.EXTENSOES),
        "linhas_maximas": imp.LINHAS_MAXIMAS,
        "tamanho_maximo": TAMANHO_MAXIMO,
        "tem_dono": bool(settings.OWNER_USER_ID),
    }


def simular(tipo: str, nome: str, conteudo: str) -> dict:
    """Lê e valida o arquivo sem gravar nada (o toggle "Simulação" do Streamlit)."""
    df = _ler(nome, conteudo)
    summary = imp.importar_csv(_tipo(tipo), df, simular=True)
    return {"resumo": _resumo(summary), "previa": _previa(df)}


def importar(tipo: str, nome: str, conteudo: str) -> dict:
    """Grava o arquivo nas tabelas canônicas, como o botão Executar do Streamlit."""
    tipo = _tipo(tipo)
    df = _ler(nome, conteudo)
    try:
        summary = como_dono(lambda: imp.importar_csv(tipo, df, simular=False))
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("importacao csv: banco indisponível (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None
    return {"resumo": _resumo(summary)}
