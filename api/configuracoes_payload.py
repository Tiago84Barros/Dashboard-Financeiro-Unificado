"""Payload da ⚙️ Configurações no app web. Só leitura.

Duas abas por ora:

* 🗺️ Mapa do App: o mesmo ``docs/mapa_app/mapa.json`` que o iframe do
  Streamlit lê (``design.mapa_app.dados_mapa``), devolvido como dado para o
  React desenhar sem iframe nem HTML injetado. O mapa só descreve o app: não
  lê banco nem conta de ninguém. Por isso não há guarda de administrador,
  como na aba do Streamlit.
* 🎯 Grau de Confiança: a ÚLTIMA medição gravada em ``confianca_snapshots``
  (``core.confianca_snapshot.carregar_ultimo``), a mesma que
  ``views/confianca.py`` lê. A leitura nunca remede nem grava: "Medir agora"
  e "Recalcular" são o POST de ``api/telas/configuracoes_acoes.py``, atrás
  do token.
* 🧭 Restrições: a fila de lacunas que ``core.lacunas.painel.carregar``
  funde (log local + ``app_lacunas``), a mesma que
  ``views/configuracoes_restricoes.py`` lê, com as contagens, os filtros e
  os rótulos das mesmas funções de ``core``, e as opções da "Decisão".
  Nunca decide: quem grava é ``api.restricoes_acoes``. O atalho do Claude
  Code (``montar_claude_code``) devolve o pedido e os links de um item, de
  ``core.lacunas.claude_code``, os mesmos do Streamlit: só texto, nada é
  enviado.
* 📚 Documentação: os fluxogramas, o dicionário de indicadores e a ordem das
  abas de ``core.documentacao_conteudo``, os mesmos que ``views/documentacao.py``
  desenha, com o detalhe de cada etapa saído da mesma
  ``_generic_flow_detail``. A Visão geral é o mesmo HTML do iframe do
  Streamlit (``design.visao_geral_app.pagina_html``), devolvido como texto
  para o React pôr num iframe isolado. Só texto do app: não lê banco nem
  conta de ninguém.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from core import confianca_snapshot
from core import documentacao_conteudo as doc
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
from core.lacunas import claude_code
from core.lacunas import painel as lacunas_painel
from design.mapa_app import dados_mapa
from design.visao_geral_app import TEMAS as TEMAS_VISAO_GERAL
from design.visao_geral_app import pagina_html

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


# --- 🧭 Restrições ---------------------------------------------------------

#: Mesmo prazo do ``st.cache_data(ttl=300)`` da aba do Streamlit: o chip
#: "cache 5 min" da tela diz a verdade nas duas.
_RESTRICOES_TTL_S = 300.0
_restricoes_cache: dict[str, tuple[float, tuple[list[dict[str, Any]], dict[str, Any]]]] = {}

#: Filtro padrão, o mesmo do Streamlit: a fila em aberto de Restrição e Erro.
NATUREZA_PADRAO = "Restrição e Erro"
SITUACAO_PADRAO = lacunas_painel.STATUS_EM_ABERTO


class FiltroInvalido(ValueError):
    """Rótulo de filtro que a tela não oferece (vira 422)."""


class ItemAusente(LookupError):
    """Impressão que a fila lida não tem (vira 404)."""
_restricoes_trava = threading.Lock()


def limpar_cache_restricoes() -> None:
    with _restricoes_trava:
        _restricoes_cache.clear()


def _item_restricao(i: dict[str, Any]) -> dict[str, Any]:
    """Só os campos que a tabela e a ficha desenham, com as datas já no
    formato curto e a mensagem em trechos (negrito sem HTML)."""
    msg = str(i.get("ultima_mensagem") or "")
    contexto = i.get("contexto") or {}
    return {
        "impressao": str(i["impressao"]),
        "tela": str(i.get("tela") or ""),
        "natureza": str(i["natureza"]),
        "tom": lacunas_painel.tom_da_natureza(i["natureza"]),
        "status": str(i["status"]),
        # O que o seletor "Decisão" mostra marcado: ``em_pr`` (do corretor)
        # aparece como Pendente, como no Streamlit.
        "decisao": (str(i["status"]) if i["status"] in lacunas_painel.DECISAO_EXPLICACAO
                    else "aberta"),
        "status_rotulo": lacunas_painel.STATUS_ROTULO.get(i["status"], str(i["status"])),
        "situacao": lacunas_painel.rotulo_situacao(i["status"]),
        "mensagem": msg,
        "mensagem_partes": [{"texto": tr, "negrito": ng}
                            for tr, ng in lacunas_painel.partes_mensagem(msg)],
        "entidade": str(i.get("entidade") or ""),
        "modulo": str(i.get("modulo") or ""),
        "codigo": str(i.get("codigo") or ""),
        "ocorrencias": int(i.get("ocorrencias") or 0),
        "ocorrencias_14d": int(i.get("ocorrencias_14d") or 0),
        "primeira_vez": lacunas_painel.data_curta(i.get("primeira_vez")),
        "ultima_vez": lacunas_painel.data_curta(i.get("ultima_vez")),
        "reincidente": bool(i.get("reincidente")),
        "contexto": (", ".join(f"{k}={v}" for k, v in sorted(contexto.items()))
                     if isinstance(contexto, dict) else str(contexto)),
        "pr_url": str(i.get("pr_url") or ""),
        "nota_triagem": str(i.get("nota_triagem") or ""),
    }


def _ler_restricoes() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        dados = lacunas_painel.carregar()
    except Exception as exc:  # noqa: BLE001 - a falha vira 503 com a fonte nomeada
        _log.warning("painel de restricoes nao lido (%s)", type(exc).__name__)
        raise TelaIndisponivel(f"Restrições indisponíveis ({type(exc).__name__}).") from exc
    itens = dados.itens
    return itens, {
        "fontes": [{"nome": str(nome), "estado": str(estado),
                    "ok": str(estado).startswith("ok")}
                   for nome, estado in dados.fontes.items()],
        "lido_em": lacunas_painel.data_curta(dados.gerado_em),
        "cache_min": int(_RESTRICOES_TTL_S // 60),
        "cards": [{"rotulo": r, "valor": v, "texto": tx, "tom": tom}
                  for r, v, tx, tom in lacunas_painel.cards_contagem(itens)],
        "filtros": {
            "naturezas": [{"rotulo": r, "valores": list(v)}
                          for r, v in lacunas_painel.FILTRO_NATUREZA.items()],
            "situacoes": [{"rotulo": r, "valores": list(v)}
                          for r, v in lacunas_painel.FILTRO_STATUS.items()],
            "telas": [lacunas_painel.TODAS,
                      *sorted({i["tela"] for i in itens if i.get("tela")})],
        },
        "total": len(itens),
    }


def _painel_em_cache() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    agora = time.monotonic()
    with _restricoes_trava:
        achado = _restricoes_cache.get("painel")
        if achado and agora - achado[0] < _RESTRICOES_TTL_S:
            return achado[1]
    valor = _ler_restricoes()
    with _restricoes_trava:
        _restricoes_cache["painel"] = (time.monotonic(), valor)
    return valor


def montar_restricoes(natureza: str = NATUREZA_PADRAO, situacao: str = SITUACAO_PADRAO,
                      tela: str = lacunas_painel.TODAS, busca: str = "") -> dict[str, Any]:
    """A fila de 🧭 Restrições, só leitura, lida no máximo a cada 5 minutos.

    Lê com ``painel.carregar`` -- que funde sem gravar -- e nunca chama
    ``painel.decidir`` (quem grava é ``api.restricoes_acoes``, pela rota com
    token). Os filtros são os rótulos que a tela oferece e passam por
    ``painel.filtrar``, a mesma função do Streamlit. A falha de uma fonte
    (log local ou nuvem) volta nomeada em ``fontes``; a da leitura inteira
    vira 503.
    """
    if natureza not in lacunas_painel.FILTRO_NATUREZA:
        raise FiltroInvalido("Natureza fora das opções da tela.")
    if situacao not in lacunas_painel.FILTRO_STATUS:
        raise FiltroInvalido("Situação fora das opções da tela.")
    itens, base = _painel_em_cache()
    if tela not in base["filtros"]["telas"]:
        # A tela pode sumir na releitura (a fonte que a tinha caiu). Fila
        # vazia, e a tela entra nas opções DESTA resposta para o seletor
        # mostrá-la e o usuário poder voltar a "Todas"; o cache não muda.
        base = {**base, "filtros": {**base["filtros"],
                                    "telas": [*base["filtros"]["telas"], tela]}}
    vistos = lacunas_painel.filtrar(itens, lacunas_painel.FILTRO_NATUREZA[natureza],
                                    lacunas_painel.FILTRO_STATUS[situacao], tela, busca)
    return {**base,
            "filtro": {"natureza": natureza, "situacao": situacao, "tela": tela, "busca": busca},
            "decisoes": [{"status": st, "texto": texto}
                         for st, texto in lacunas_painel.DECISAO_EXPLICACAO.items()],
            "itens": [_item_restricao(i) for i in vistos]}


def montar_claude_code(impressao: str) -> dict[str, Any]:
    """"Corrigir com o Claude Code": o pedido de UM item e os dois links.

    Procura o item na fila inteira já lida (o mesmo cache de 5 minutos), não
    só na filtrada: o filtro é da tela, o item é da fila. O pedido e os links
    saem de ``core.lacunas.claude_code``, os mesmos do Streamlit. Só texto:
    abrir o link não envia nada; o Claude Code só vê o item quando o usuário
    envia a mensagem.
    """
    itens, _ = _painel_em_cache()
    item = next((i for i in itens if i.get("impressao") == impressao), None)
    if item is None:
        raise ItemAusente("Item fora da fila lida. Recarregue a fila.")
    texto = claude_code.pedido(item)
    return {
        "impressao": impressao,
        "pedido": texto,
        "link_nova_sessao": claude_code.link_nova_sessao(texto),
        "link_sessao_fixa": claude_code.sessao_fixa(),
    }


# ── 📚 Documentação ────────────────────────────────────────────────────────

#: A cor de cada grupo do dicionário (``_GROUP_ACCENTS``) traduzida para o tom
#: da paleta da web, como ``cor_token`` a traduz para o tema do Streamlit.
_TOM_POR_COR = {
    "#00C896": "positivo",
    "#4A9EFF": "info",
    "#F6C90E": "alerta",
    "#9B51E0": "invest",
    "#FC5C7D": "negativo",
}
#: Grupo sem cor declarada: o Streamlit cai no verde (``#00C896``).
_TOM_PADRAO = "positivo"


def _tom_do_grupo(grupo: str) -> str:
    cor = doc._GROUP_ACCENTS.get(grupo, "#00C896")
    return _TOM_POR_COR.get(cor.upper(), _TOM_PADRAO)


def _etapa(flow: doc.FlowSpec, node_id: str, rotulo: str) -> dict[str, Any]:
    no = flow.nodes[node_id]
    return {
        "id": node_id,
        "rotulo": rotulo,
        "camada": no.layer,
        "detalhe": doc._generic_flow_detail(flow, no),
    }


def _fluxo(flow: doc.FlowSpec) -> dict[str, Any]:
    return {
        "chave": flow.key,
        "titulo": flow.title,
        "subtitulo": flow.subtitle,
        "notas": list(flow.notes),
        "padrao": flow.default,
        "etapas": [_etapa(flow, nid, rotulo) for nid, rotulo in doc._flow_sequence(flow)],
    }


def _aba_documentacao(rotulo: str, conteudo: doc.FlowSpec | str) -> dict[str, Any]:
    if isinstance(conteudo, doc.FlowSpec):
        return {"rotulo": rotulo, "tipo": "fluxo", "fluxo": _fluxo(conteudo)}
    if conteudo == doc.VISAO_GERAL:
        return {"rotulo": rotulo, "tipo": "visao_geral"}
    if conteudo == doc.DICIONARIO:
        return {"rotulo": rotulo, "tipo": "indicadores"}
    raise ValueError(f"aba da documentação sem desenho: {rotulo!r}")


def montar_documentacao() -> dict[str, Any]:
    """As abas da 📚 Documentação na ordem do Streamlit, com o texto de cada uma."""
    grupos = sorted({item["Grupo"] for item in doc.INDICADORES})
    return {
        "intro_fluxo": doc.INTRO_FLUXO,
        "abas": [_aba_documentacao(rotulo, c) for rotulo, c in doc.ABAS],
        "indicadores": {
            "titulo": doc.INDICADORES_TITULO,
            "intro": doc.INDICADORES_INTRO,
            "grupos": ["Todos", *grupos],
            "itens": [
                {
                    "grupo": item["Grupo"],
                    "indicador": item["Indicador"],
                    "o_que_mede": item["O que mede"],
                    "importancia": item["Importância"],
                    "leitura": item["Leitura"],
                    "autores": item["Autores"],
                    "tom": _tom_do_grupo(item["Grupo"]),
                }
                for item in doc.INDICADORES
            ],
            "demonstracoes": [
                {
                    "demonstracao": item["Demonstração"],
                    "componentes": item["Componentes"],
                    "importancia": item["Importância"],
                    "cuidados": item["Cuidados"],
                }
                for item in doc.DEMONSTRACOES
            ],
            "autores": [{"autor": autor, "texto": texto} for autor, texto in doc.AUTORES],
            "nota_autores": doc.NOTA_AUTORES,
        },
    }


def montar_visao_geral(tema: str) -> dict[str, Any]:
    """O HTML da Visão geral com o tema pedido, o mesmo do iframe do Streamlit.

    Sai como texto para o React pôr em ``<iframe srcDoc sandbox="">``: o
    documento roda isolado, sem script e sem acesso à página do app.
    """
    if tema not in TEMAS_VISAO_GERAL:
        raise FiltroInvalido("Tema fora das opções da tela (dark ou light).")
    try:
        html = pagina_html(tema)
    except (OSError, ValueError) as exc:
        _log.warning("visão geral ilegível: %s", type(exc).__name__)
        raise TelaIndisponivel(
            "A página da Visão geral (docs/visao_geral/como_funciona.html) não pôde ser lida."
        ) from None
    return {"tema": tema, "html": html}
