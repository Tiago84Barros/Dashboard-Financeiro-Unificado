"""🔁 Atualização de dados → 📈 Investimentos, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha a seção de
importação de investimentos de ``views/configuracoes.py`` chamando as MESMAS
funções de ``core.importacao_investimentos``:

* lote da B3 (Negociação, Movimentação, Posição, Posição Detalhada, XP
  Consolidado e extrato da Rico) -> ``executar_lote(arquivos, LOTE_B3)``;
* lote do Tesouro Direto (Consolidado e Analítico) ->
  ``executar_lote(arquivos, LOTE_TESOURO)``;
* notas em PDF da Nomad -> ``executar_importacao_investimento`` com a
  configuração de ``INVESTIMENTO_UPLOADS``;
* recálculo da carteira -> ``recalcular_carteira``.

O tipo de cada arquivo sai do conteúdo, no servidor; a tela só manda nome e
bytes. Nada aqui pede senha de B3, XP, Nomad ou banco. Tudo roda como o dono
deste computador (``api.identidade``).

O que volta para a tela é o que o Streamlit mostra: contadores, status, avisos
(mascarados), detalhe por arquivo, arquivos recusados e o recálculo. Os
``errors`` dos parsers são detalhe técnico, que o Streamlit também não põe na
tela: aqui volta só quantos foram.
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
from core import importacao_investimentos as inv
from core.config import settings
from core.seguranca.segredos import mascarar

_log = logging.getLogger("api")
proteger_logger(_log)

ARQUIVO_INVALIDO = "Um dos arquivos não chegou inteiro. Escolha os arquivos de novo."
ARQUIVO_GRANDE = "Um dos arquivos passa de 5 MB; envie esse arquivo separado do lote."
FALHA_BANCO = "Não foi possível falar com o banco agora. Tente de novo em instantes."
SEM_BANCO = "Não foi possível recalcular a carteira agora."
LOTE_DESCONHECIDO = "Esse lote não está entre os oferecidos na tela."

#: Teto por pedido. Um lote de extratos da B3 cabe com folga em 60 arquivos;
#: as notas da Nomad vêm uma por operação e passam disso.
MAX_ARQUIVOS_LOTE = 60
MAX_ARQUIVOS_NOMAD = 300
#: Soma dos arquivos de um pedido, depois de decodificados.
TOTAL_MAXIMO = 40 * 1024 * 1024
TOTAL_GRANDE = "Os arquivos somam mais de 40 MB; envie em duas vezes."
#: Quantos itens de cada lista vão para a tela, como no Streamlit.
ITENS_TELA = 50

_LOTES = {"b3": inv.LOTE_B3, "tesouro": inv.LOTE_TESOURO}
_NOMAD = next(cfg for cfg in inv.INVESTIMENTO_UPLOADS if cfg["key"] == "nomad")

_CONTADORES = (
    "records_imported",
    "transactions_imported",
    "incomes_imported",
    "positions_imported",
    "duplicates_skipped",
    "rows_skipped",
    "events_recorded",
)


def _texto(valor: Any) -> str:
    return mascarar(str(valor), pessoais=True)


def _do_banco(funcao, rotulo: str):
    try:
        return como_dono(funcao)
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("investimentos: %s indisponível (%s)", rotulo, type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None


def _ler(arquivos: list[tuple[str, str]]) -> list[tuple[str, bytes]]:
    lidos: list[tuple[str, bytes]] = []
    total = 0
    for nome, conteudo in arquivos:
        dados = decodificar(conteudo, invalido=ARQUIVO_INVALIDO, grande=ARQUIVO_GRANDE)
        total += len(dados)
        if total > TOTAL_MAXIMO:
            raise PedidoInvalido(TOTAL_GRANDE)
        lidos.append((nome, dados))
    return lidos


def _limpar_caches() -> None:
    """O ``st.cache_data.clear()`` que o Streamlit roda depois de gravar.

    A carteira (``core.investimentos.get_carteira``) fica 5 minutos no cache
    deste processo; sem isto, a tela da Carteira mostraria a foto anterior à
    importação até o prazo vencer.
    """
    try:
        import streamlit as st

        st.cache_data.clear()
    except Exception as exc:  # cache é conveniência; a gravação já aconteceu
        _log.warning("investimentos: cache não limpo (%s)", type(exc).__name__)


def _gravou(status: Any) -> bool:
    return status in ("success", "partial_success")


def _lote(chave: str) -> dict:
    lote = _LOTES.get(chave)
    if lote is None:
        raise PedidoInvalido(LOTE_DESCONHECIDO)
    return lote


def _recalculo(rec: dict | None) -> dict | None:
    if not rec:
        return None
    if rec.get("ok"):
        return {
            "ok": True,
            "posicoes": int(rec.get("positions_upserted", 0) or 0),
            "operacoes": int(rec.get("transactions_loaded", 0) or 0),
            "alertas": len(rec.get("alerts") or []),
        }
    return {"ok": False, "posicoes": 0, "operacoes": 0, "alertas": 0}


def _resumo(summary: dict) -> dict:
    """O que ``_render_import_result`` mostra, em forma de dado."""
    avisos = [_texto(a) for a in (summary.get("avisos") or [])]
    notas = [_texto(n) for n in (summary.get("files_skipped_notes") or [])]
    saida: dict[str, Any] = {
        "status": str(summary.get("status", "failed")),
        **{k: int(summary.get(k, 0) or 0) for k in _CONTADORES},
        "avisos": avisos[:ITENS_TELA],
        "avisos_total": len(avisos),
        "erros": len(summary.get("errors") or []),
        "data_snapshot": (_texto(summary["_report_date"])
                          if summary.get("_report_date") else None),
        "instituicao": (_texto(summary["_institution"])
                        if summary.get("_institution") else None),
        "executado_em": summary.get("_executed_at_local"),
        "arquivos_ignorados": int(summary.get("files_skipped", 0) or 0),
        "notas_ignorados": notas[:ITENS_TELA],
        "notas_total": len(notas),
        "recalculo": _recalculo(summary.get("_positions_recompute")),
    }
    return saida


def contexto() -> dict:
    """O que a tela precisa antes dos arquivos: os lotes e os limites."""
    def _cfg(lote: dict, ordem: tuple[str, ...]) -> dict:
        return {
            "titulo": lote["titulo"],
            "explicacao": lote["caption"],
            "extensoes": list(lote["file_types"]),
            "tipos": [lote["jobs"][k]["label"] for k in ordem],
        }

    return {
        "lotes": {
            "b3": _cfg(inv.LOTE_B3, inv.B3_ORDEM),
            "tesouro": _cfg(inv.LOTE_TESOURO, inv.TESOURO_ORDEM),
        },
        "nomad": {
            "titulo": _NOMAD["label"],
            "explicacao": _NOMAD["help"],
            "extensoes": [_NOMAD["file_types"]],
        },
        "tem_dono": bool(settings.OWNER_USER_ID),
        "tamanho_maximo": TAMANHO_MAXIMO,
        "total_maximo": TOTAL_MAXIMO,
        "max_arquivos_lote": MAX_ARQUIVOS_LOTE,
        "max_arquivos_nomad": MAX_ARQUIVOS_NOMAD,
    }


def importar_lote(chave: str, arquivos: list[tuple[str, str]]) -> dict:
    """Importa um lote (B3 ou Tesouro) como o botão Importar do Streamlit."""
    lote = _lote(chave)
    lidos = _ler(arquivos)
    consolidado = _do_banco(lambda: inv.executar_lote(lidos, lote), f"lote {chave}")
    por_arquivo = [
        {
            "arquivo": _texto(nome),
            "tipo": str(rotulo),
            "status": str(summary.get("status", "failed")),
            "novos": int(summary.get("records_imported", 0) or 0),
            "duplicados": int(summary.get("duplicates_skipped", 0) or 0),
            "ignorados": int(summary.get("rows_skipped", 0) or 0),
        }
        for nome, rotulo, summary in consolidado.get("_por_arquivo") or []
    ]
    recusados = [
        {"arquivo": _texto(nome), "abas": [_texto(a) for a in abas]}
        for nome, abas in consolidado.get("_recusados") or []
    ]
    if por_arquivo and _gravou(consolidado.get("status")):
        _limpar_caches()
    return {
        "resumo": _resumo(consolidado) if por_arquivo else None,
        "por_arquivo": por_arquivo,
        "recusados": recusados,
    }


def importar_nomad(arquivos: list[tuple[str, str]]) -> dict:
    """Importa as notas em PDF da Nomad num só lote, como no Streamlit."""
    lidos = _ler(arquivos)
    summary = _do_banco(
        lambda: inv.executar_importacao_investimento(_NOMAD, lidos), "notas da Nomad"
    )
    if _gravou(summary.get("status")):
        _limpar_caches()
    return {"resumo": _resumo(summary)}


def recalcular() -> dict:
    """Botão Recalcular: refaz as posições a partir de todas as operações."""
    rec = _do_banco(inv.recalcular_carteira, "recálculo")
    if rec is None:
        return {"ok": False, "mensagem": SEM_BANCO, "recalculo": None}
    resumo = _recalculo(rec)
    if resumo and resumo["ok"]:
        _limpar_caches()
        return {
            "ok": True,
            "mensagem": (f"✅ {resumo['posicoes']} posições recalculadas a partir de "
                         f"{resumo['operacoes']} operações."),
            "recalculo": resumo,
        }
    return {"ok": False, "mensagem": "Não foi possível recalcular a carteira.",
            "recalculo": resumo}
