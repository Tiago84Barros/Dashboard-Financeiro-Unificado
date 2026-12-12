"""Payload de Empresas B3, etapa 6a (aba 🏢 Empresas por Setor), só leitura.

O filtro de ações, os logos e os textos saem de ``core.empresas_b3_setores``;
a grade por setor, de ``core.empresas_por_setor``; o selo de frescor, de
``core.frescor``; o aviso de trimestre defasado, de
``core.b3_atualidade_trimestral.aviso_da_medida``; o aviso da cópia congelada,
de ``core.fonte_b3``. É a mesma regra da tela do Streamlit
(``views/empresas_b3.py``).

A API não grava nada: o que o Streamlit registra como lacuna vai aqui nas
listas ``avisos`` e ``detalhes``.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any

import core.b3_data as _db
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro
from core.b3_atualidade_trimestral import aviso_da_medida, medir_banco
from core.empresas_b3_setores import (
    AVISO_CADASTRO_VAZIO_ABA,
    INFO_INDISPONIVEL,
    ROTULO_SEM_SETOR_B3,
    aviso_do_cadastro,
    logo_url,
    so_acoes,
)
from core.empresas_por_setor import (
    TAMANHO_PAGINA,
    card,
    grupos_por_setor,
    ordenar_empresas,
)
from core.fonte_b3 import (
    AVISO_RESERVA_TELA,
    ConexaoB3,
    aviso_reserva,
    conferir_volta,
    detalhe_reserva,
    geracao,
)
from core.frescor import (
    carimbo_do_modulo,
    data_do_preco,
    mensagem_do_selo,
    resumo_curto,
    selo_medido,
)
from core.market_companies import normalize_b3_companies

_log = logging.getLogger("api")

TITULO = "Empresas B3"
SUBTITULO = "Análise fundamentalista e construção quantitativa de portfólios brasileiros."
MERCADO = "B3 · Brasil"
NOTA = ("Na web, esta tela lista as empresas por setor. Análise de Empresa, "
        "Criação e Avaliação de Portfólio e Carteira 20 continuam no Streamlit.")
AVISO_FALHA_LEITURA = "A lista de empresas da B3 não pôde ser lida agora."

# Uma hora, como o ``st.cache_data`` de ``design.componentes``; a chave é o dia e
# a geração de ``core.fonte_b3``: a volta do armazém troca a geração e a medida
# feita sobre a cópia congelada deixa de valer.
_ATUALIDADE_TTL_S = 3600.0
_atualidade_cache: dict[tuple, tuple[float, Any]] = {}


def _base() -> dict[str, Any]:
    return {"titulo": TITULO, "subtitulo": SUBTITULO, "nota": NOTA,
            "metadados": [{"rotulo": "Mercado", "valor": MERCADO}],
            "avisos": [], "detalhes": [], "vazio": None,
            "total": 0, "mostradas": 0, "restantes": 0, "limite": TAMANHO_PAGINA,
            "pagina": TAMANHO_PAGINA, "setores": []}


def _selo(out: dict[str, Any]) -> None:
    """Idade da vitrine, como ``frescor_da_vitrine`` + ``selo_de_frescor`` do Streamlit."""
    dados = selo_medido("b3", lambda: carimbo_do_modulo("b3"), lambda: data_do_preco("b3"))
    if dados:
        out["detalhes"].append(f"Vitrine B3: {resumo_curto(dados)}.")
    msg = mensagem_do_selo(dados)
    if msg:
        nivel, texto = msg
        out["avisos" if nivel == "aviso" else "detalhes"].append(texto)


def _medida_atualidade() -> dict | None:
    hoje = date.today()
    return _com_cache(_atualidade_cache, (hoje.isoformat(), geracao()), _ATUALIDADE_TTL_S,
                      lambda: medir_banco(ConexaoB3(), hoje))


def _atualidade(out: dict[str, Any]) -> None:
    """Trimestre defasado; falha em silêncio, como ``aviso_atualidade_trimestral_b3``."""
    try:
        saida = aviso_da_medida(_medida_atualidade())
    except Exception:  # noqa: BLE001 - contexto nao derruba a tela
        _log.warning("Falha ao medir a atualidade da base B3", exc_info=True)
        return
    if saida:
        tipo, texto = saida
        out["avisos" if tipo == "aviso" else "detalhes"].append(texto)


def _reserva(out: dict[str, Any]) -> None:
    """Cópia congelada do Supabase: o aviso vai para o topo, como o ``slot_reserva``."""
    motivo = aviso_reserva()
    if motivo:
        out["avisos"].insert(0, AVISO_RESERVA_TELA)
        out["detalhes"].append(detalhe_reserva(motivo))


def conferir_volta_do_armazem() -> None:
    """Antes de ler: se a B3 caiu na cópia congelada e o armazém voltou, limpa o cache.

    É o que o ``app.py`` do Streamlit faz antes de desenhar a tela; sem isso a
    lista de empresas ficaria na cópia congelada até o cache vencer, enquanto o
    selo, que lê ao vivo, já descreveria o armazém. A conferência é extra: falha
    não derruba a tela.
    """
    try:
        conferir_volta()
    except Exception:  # noqa: BLE001 - conferência é extra, nunca requisito
        _log.warning("Falha ao conferir se o armazém voltou", exc_info=True)


def montar_setores(limite: int = TAMANHO_PAGINA) -> dict[str, Any]:
    """Empresas B3 por setor; ``limite`` é quantos cards ficam visíveis."""
    conferir_volta_do_armazem()
    out = _base()
    out["limite"] = limite
    _selo(out)
    _atualidade(out)
    try:
        df_set = _db.load_setores()
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao ler o cadastro de setores da B3", exc_info=True)
        out["avisos"].append(AVISO_FALHA_LEITURA)
        out["detalhes"].append(f"Leitura dos setores: {type(exc).__name__}.")
        out["vazio"] = INFO_INDISPONIVEL
        _reserva(out)
        return out
    # A proveniência é lida antes do filtro: ``attrs`` pode não sobreviver a ele.
    fallback_legado = bool(getattr(df_set, "attrs", {}).get("fallback_legado"))
    df_set = so_acoes(df_set)
    aviso = aviso_do_cadastro(df_set, fallback_legado)
    if aviso:
        out["avisos"].append(aviso)
    if df_set.empty:
        out["vazio"] = INFO_INDISPONIVEL
        out["avisos"].append(AVISO_CADASTRO_VAZIO_ABA)
        _reserva(out)
        return out

    df = ordenar_empresas(normalize_b3_companies(df_set, logo_url))
    total = int(len(df))
    out["total"] = total
    out["mostradas"] = min(limite, total)
    out["restantes"] = max(total - limite, 0)
    out["setores"] = [
        {"titulo": g["titulo"], "classificado": g["classificado"], "total": g["total"],
         "cards": [card(row) for _, row in g["empresas"].iterrows()]}
        for g in grupos_por_setor(df, limite, ROTULO_SEM_SETOR_B3)
    ]
    _reserva(out)
    return _json_seguro(out)
