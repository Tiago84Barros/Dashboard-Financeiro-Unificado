"""Payload da ⚙️ Configurações no app web. Só leitura.

Duas abas por ora:

* 🗺️ Mapa do App: o mesmo ``docs/mapa_app/mapa.json`` que o iframe do
  Streamlit lê (``design.mapa_app.dados_mapa``), devolvido como dado para o
  React desenhar sem iframe nem HTML injetado. O mapa só descreve o app: não
  lê banco nem conta de ninguém. Por isso não há guarda de administrador,
  como na aba do Streamlit.
* 🎯 Grau de Confiança: a ÚLTIMA medição gravada em ``confianca_snapshots``
  (``core.confianca_snapshot.carregar_ultimo``), a mesma que
  ``views/confianca.py`` lê. Nunca remede e nunca grava: "Medir agora" e
  "Recalcular" seguem no Streamlit até a decisão de segurança do usuário.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from core import confianca_snapshot
from core.confianca_secao import (
    FAIXA_ALTA,
    FAIXA_MEDIA,
    SECOES_SEM_AFIRMACAO,
    ConfiancaSecao,
    confianca_global,
    faixa_do_pct,
    fora_da_nota,
    resumo_detalhe,
)
from design.mapa_app import dados_mapa

_log = logging.getLogger("api")
proteger_logger(_log)

#: Campos que o desenho usa. Qualquer outro campo do JSON fica de fora.
_CAMPOS_NO = ("nome", "resumo", "explicacao", "so_admin", "bastidores", "cor", "grupo")


def _no(bruto: dict[str, Any]) -> dict[str, Any]:
    no: dict[str, Any] = {campo: bruto[campo] for campo in _CAMPOS_NO if campo in bruto}
    no["so_admin"] = bool(no.get("so_admin"))
    no["bastidores"] = bool(no.get("bastidores"))
    no["filhos"] = [_no(f) for f in bruto.get("filhos") or []]
    return no


def _contar(no: dict[str, Any]) -> tuple[int, int]:
    """(nós, nós só de administrador) da árvore, contando o próprio nó."""
    total, admin = 1, int(no["so_admin"])
    for filho in no["filhos"]:
        t, a = _contar(filho)
        total, admin = total + t, admin + a
    return total, admin


def montar_mapa() -> dict[str, Any]:
    """Árvore do Mapa do App e os três números do cabeçalho do modelo.html.

    Os números são os do ``modelo.html``: telas do menu (raiz sem os
    bastidores), partes no mapa (todos os nós menos a raiz) e partes só de
    administrador.
    """
    try:
        bruto = dados_mapa()
    except (OSError, ValueError) as exc:
        _log.warning("Mapa do App: mapa.json ilegível (%s).", type(exc).__name__)
        raise TelaIndisponivel(f"Mapa do App indisponível ({type(exc).__name__}).") from exc
    raiz = _no(bruto)
    total, admin = _contar(raiz)
    return {
        "raiz": raiz,
        "data_mapa": bruto.get("data_mapa") or None,
        "numeros": {
            "telas": sum(1 for f in raiz["filhos"] if not f["bastidores"]),
            "partes": total - 1,
            "so_admin": admin,
        },
    }


# -- 🎯 Grau de Confiança ------------------------------------------------------

_ORDEM_FAIXAS = ("Alta", "Media", "Baixa", "Nao medido")


def _secao(s: ConfiancaSecao) -> dict[str, Any]:
    return {
        "secao": s.secao,
        "pct": s.pct,
        "faixa": s.faixa,
        "cobertura": s.cobertura_da_medicao,
        "componentes": [
            {"nome": c.nome, "pct": c.pct, "evidencia": c.evidencia}
            for c in s.componentes
        ],
        "notas": list(s.notas),
        "fora_da_nota": list(fora_da_nota(s.secao)),
    }


def _rigor(bruto: Any) -> dict[str, Any] | None:
    """A tabela do rigor dos três motores, como ``_tabela_rigor_html`` a lê.

    No JSON gravado cada célula é ``[ok, detalhe]`` ou ``null`` (pergunta não
    declarada). O detalhe sai cortado no mesmo ponto do Streamlit.
    """
    if not isinstance(bruto, dict):
        return None
    motores = bruto.get("motores") or {}
    if not isinstance(motores, dict) or not motores:
        return None
    dimensoes = [str(d) for d in bruto.get("dimensoes") or []]
    saida: dict[str, dict[str, Any]] = {}
    for classe, dims in motores.items():
        celulas: dict[str, Any] = {}
        for dim in dimensoes:
            item = (dims or {}).get(dim)
            if item is None:
                celulas[dim] = {"ok": None, "detalhe": "não declarada"}
            else:
                ok, detalhe = item
                celulas[dim] = {"ok": None if ok is None else bool(ok),
                                "detalhe": resumo_detalhe(detalhe)}
        saida[str(classe)] = celulas
    return {"dimensoes": dimensoes, "motores": saida}


def montar_confianca() -> dict[str, Any]:
    """A última medição do Grau de Confiança, pronta para o React desenhar.

    ``medicao`` é ``None`` quando nada foi gravado ainda -- o mesmo estado
    vazio que ``views/confianca.render_corpo`` desenha. Os números (geral,
    faixa, idade, vencida) saem das mesmas funções de ``core`` que o
    Streamlit usa; o React só desenha.
    """
    base: dict[str, Any] = {
        "faixas": {"alta": FAIXA_ALTA, "media": FAIXA_MEDIA},
        "validade_dias": confianca_snapshot.VALIDADE_DIAS,
        "sem_afirmacao": list(SECOES_SEM_AFIRMACAO),
    }
    snap = confianca_snapshot.carregar_ultimo()
    if snap is None:
        return {**base, "medicao": None}
    secoes, rigor, medido_em = snap
    geral = confianca_global(secoes)
    contagem = {f: sum(1 for s in secoes if s.faixa == f) for f in _ORDEM_FAIXAS}
    return {
        **base,
        "medicao": {
            "medido_em": medido_em.isoformat(),
            "medido_em_texto": medido_em.astimezone().strftime("%d/%m/%Y %H:%M"),
            "idade": confianca_snapshot.rotulo_idade(medido_em),
            "vencida": confianca_snapshot.vencida(medido_em),
            "secoes_medidas": sum(1 for s in secoes if s.pct is not None),
            "secoes_total": len(secoes),
            "geral": {"pct": geral, "faixa": faixa_do_pct(geral)},
            "contagem_faixas": {f: n for f, n in contagem.items() if n},
            "secoes": [_secao(s) for s in secoes],
            "rigor": _rigor(rigor),
        },
    }
