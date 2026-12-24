"""🎯 Estratégia de Investimentos, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha
``views/configuracoes_estrategia.py`` chamando as MESMAS funções:
``core.estrategia.repositorio`` (iniciar, salvar, concluir, descartar),
``core.estrategia.politica`` (normalizar, aplicar, progresso),
``core.llm_estrategia`` (a entrevista) e ``core.estrategia.apresentacao``
(contexto da IA, fala, diferenças do formulário), que a tela do Streamlit
também usa.

Toda escrita confere o ``rascunho_id`` que a tela mandou contra o rascunho
aberto agora: uma aba velha não grava por cima de uma edição mais nova, nem
conclui ou descarta o rascunho errado. Tudo roda como o dono deste computador
(``api.identidade``).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, TypeVar

from api.comum import proteger_logger
from api.configuracoes_importacao import Indisponivel, PedidoInvalido
from api.identidade import como_dono
from core import llm_estrategia as entrevista
from core.estrategia import apresentacao as apr
from core.estrategia import perfil_financeiro
from core.estrategia import politica as pol
from core.estrategia import repositorio as repo
from core.seguranca.segredos import mascarar

_log = logging.getLogger("api")
proteger_logger(_log)

FALHA_LEITURA = "Não foi possível ler a estratégia."
TABELA_AUSENTE = "A configuração da estratégia não está disponível no momento."
LACUNA_TABELA = ("A tabela da estratégia ainda não existe neste banco. Rode a "
                 f"migration 076 (`{repo.MIGRATION}`) no Supabase.")
FALHA_INICIAR = "Não foi possível iniciar a estratégia agora."
FALHA_INICIAR_GERAL = "Não foi possível iniciar."
FALHA_SALVAR = "Não foi possível salvar."
FALHA_RESPOSTA = "A resposta não foi gravada."
FALHA_CONCLUIR = "Não foi possível concluir."
FALHA_DESCARTAR = "Não foi possível descartar."
RASCUNHO_VELHO = ("Esta edição não está mais aberta (talvez tenha sido "
                  "concluída ou descartada em outra aba). Recarregue a página.")
RASCUNHO_MUDOU = apr.RASCUNHO_MUDOU
MODO_FORM = "📝 Revisar respostas"
SEM_IA = ("A entrevista com a IA não está disponível no momento. Você ainda "
          f"pode preencher tudo em {MODO_FORM}.")
CAMPO_DESCONHECIDO = "Esse campo não está entre as perguntas da estratégia."
SEM_PERFIL = ("Sem lançamentos reais no Controle Financeiro dos últimos 12 "
              "meses. A IA vai perguntar sobre renda e gastos em vez de "
              "avaliá-los.")
COM_PERFIL = ("Resumo do Controle Financeiro que a IA lê para avaliar seu "
              "padrão de gasto e sugerir uma estratégia viável. É contexto, "
              "não resposta: só entra na estratégia o que você confirmar.")

#: Como no Streamlit: o resumo do Controle Financeiro e o bloco de mercado
#: valem 10 minutos. O bloco lido do armazém local levou 25 s frio.
TTL_CONTEXTO_S = 600
_CACHE: dict[str, tuple[float, Any]] = {}
_TRAVA = threading.Lock()
_T = TypeVar("_T")


def limpar_cache() -> None:
    with _TRAVA:
        _CACHE.clear()


def _guardado(chave: str, ler: Callable[[], _T]) -> _T:
    agora = time.monotonic()
    with _TRAVA:
        item = _CACHE.get(chave)
        if item and agora - item[0] < TTL_CONTEXTO_S:
            return item[1]
    valor = ler()
    with _TRAVA:
        _CACHE[chave] = (agora, valor)
    return valor


def _perfil_financeiro() -> str:
    """Resumo de 12 meses do Controle Financeiro ("" sem dado real)."""
    def ler() -> str:
        perfil = perfil_financeiro.carregar()
        return perfil_financeiro.texto(perfil) if perfil else ""
    return _guardado("perfil", ler)


def _contexto_mercado() -> str:
    """Macro, curva, câmbio e noticiário geral (regra 10 da entrevista)."""
    def ler() -> str:
        from core.contexto_mercado import bloco_contexto_mercado
        return bloco_contexto_mercado()
    return _guardado("mercado", ler)


def _contexto() -> str:
    return apr.montar_contexto(_perfil_financeiro, _contexto_mercado)


# -- leitura -------------------------------------------------------------------

def _campo(campo: pol.Campo, politica: dict) -> dict:
    return {
        "chave": campo.chave,
        "rotulo": campo.rotulo,
        "tipo": campo.tipo,
        "grupo": campo.grupo,
        "obrigatorio": campo.obrigatorio,
        "opcoes": [{"valor": k, "rotulo": r} for k, r in campo.opcoes],
        "minimo": campo.minimo,
        "maximo": campo.maximo,
        "unidade": campo.unidade,
        "valor": pol.valor(politica, campo.chave),
    }


def _situacao(estado: repo.Estado) -> dict:
    status = estado.status
    v = estado.vigente
    base = estado.rascunho or estado.vigente
    prog = base.progresso if base is not None else None
    pct = prog.pct if prog is not None else 0.0
    return {
        "status": status,
        "rotulo": pol.ROTULO_STATUS[status],
        "icone": apr.ICONE_STATUS.get(status, ""),
        "versao": v.version if v is not None else None,
        "concluida_em": (f"{v.completed_at:%d/%m/%Y}"
                         if v is not None and v.completed_at else None),
        "editando_versao": (estado.rascunho.version
                            if estado.rascunho is not None and v is not None
                            else None),
        "pct": pct,
        "rotulo_progresso": f"Configuração da estratégia: {pct:.0f}% concluída",
        "contagem": (f"Campos mínimos: {prog.obrigatorios_ok} de "
                     f"{prog.obrigatorios_total} · complementares: "
                     f"{prog.complementares_ok} de {prog.complementares_total}"
                     if prog is not None else None),
    }


def _entrevista(rascunho: repo.Registro) -> dict:
    from api.chat_payload import aviso_ia

    disponivel = entrevista.llm_disponivel()
    historico = list(rascunho.entrevista)
    if not historico:
        historico = [apr.mensagem("assistant",
                                  entrevista.abertura(rascunho.politica))]
    turnos = sum(1 for m in historico if m.get("role") == "user")
    perfil = ""
    try:
        perfil = _perfil_financeiro()
    except Exception as exc:  # noqa: BLE001
        _log.warning("estrategia: perfil financeiro falhou (%s)",
                     type(exc).__name__)
    return {
        "llm_disponivel": disponivel,
        "aviso_ia": aviso_ia(disponivel),
        "mensagens": [{"papel": m.get("role"), "texto": m.get("content", "")}
                      for m in historico],
        "turnos": turnos,
        "max_turnos": entrevista.MAX_TURNOS,
        "limite_atingido": turnos >= entrevista.MAX_TURNOS,
        "perfil": perfil,
        "perfil_legenda": COM_PERFIL if perfil else SEM_PERFIL,
        "provedores": (list(entrevista.provedores_disponiveis())
                       if disponivel else []),
    }


def _payload(estado: repo.Estado) -> dict:
    out: dict[str, Any] = {
        "titulo": "🎯 Estratégia de Investimentos",
        "tabela_ausente": False,
        "situacao": _situacao(estado),
        "rascunho": None,
        "vigente": None,
        "texto_ia": None,
        "avisos": [],
        "detalhes": [],
    }
    v = estado.vigente
    if v is not None:
        revisao = v.status == pol.NEEDS_REVIEW
        out["vigente"] = {
            "versao": v.version,
            "status": v.status,
            "precisa_revisao": revisao,
            "motivos": apr.motivos_revisao(v) if revisao else [],
            "alertas": pol.alertas(v.politica),
            "respostas": apr.linhas_respostas(v.politica),
        }
    r = estado.rascunho
    if r is not None:
        prog = r.progresso
        ent = _entrevista(r)
        if ent["llm_disponivel"]:
            out["detalhes"].append("Provedores de IA da entrevista: "
                                   + ", ".join(ent.pop("provedores")))
        else:
            ent.pop("provedores")
            out["avisos"].append("Nenhum provedor de IA configurado para a "
                                 "entrevista da estratégia.")
        out["rascunho"] = {
            "id": r.id,
            "revisao": apr.revisao(r),
            "versao": r.version,
            "minimos_completos": prog.minimos_completos,
            "faltantes": [pol.POR_CHAVE[c].rotulo for c in prog.faltantes],
            "alertas": pol.alertas(r.politica),
            "campos": [_campo(c, r.politica) for c in pol.CAMPOS],
            "classes": [{"chave": k, "nome": n} for k, n in pol.CLASSES],
            "max_texto": pol.MAX_TEXTO,
            "entrevista": ent,
            "rotulo_descartar": ("Descartar esta edição" if v is not None
                                 else "Descartar rascunho"),
        }
    atual = r or v
    if atual is not None:
        out["texto_ia"] = {
            "rascunho": r is not None,
            "texto": pol.texto_da_politica(atual.politica,
                                           versao=atual.version,
                                           status=atual.status),
        }
    return out


def carregar() -> dict:
    def acao() -> dict:
        try:
            estado = repo.carregar()
        except Exception as exc:  # noqa: BLE001
            _log.warning("estrategia: leitura falhou (%s)", type(exc).__name__)
            raise Indisponivel(FALHA_LEITURA) from None
        if estado.tabela_ausente:
            return {"titulo": "🎯 Estratégia de Investimentos",
                    "tabela_ausente": True, "info": TABELA_AUSENTE,
                    "avisos": [LACUNA_TABELA], "detalhes": []}
        return _payload(estado)
    return como_dono(acao)


# -- escrita -------------------------------------------------------------------

def _rascunho_aberto(rascunho_id: str) -> tuple[repo.Estado, repo.Registro]:
    try:
        estado = repo.carregar()
    except Exception as exc:  # noqa: BLE001
        _log.warning("estrategia: leitura falhou (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_LEITURA) from None
    if estado.rascunho is None or estado.rascunho.id != rascunho_id:
        raise PedidoInvalido(RASCUNHO_VELHO)
    return estado, estado.rascunho


def _recado(tipo: str, texto: str) -> dict:
    return {"tipo": tipo, "texto": texto}


def iniciar() -> dict:
    """Abre o rascunho (cópia da vigente, se houver). Idempotente."""
    def acao() -> dict:
        try:
            r = repo.iniciar()
        except repo.TabelaAusente:
            raise Indisponivel(FALHA_INICIAR) from None
        except Exception as exc:  # noqa: BLE001
            _log.warning("estrategia: iniciar falhou (%s)", type(exc).__name__)
            raise Indisponivel(FALHA_INICIAR_GERAL) from None
        return {"ok": True, "rascunho_id": r.id if r is not None else None}
    return como_dono(acao)


def responder(rascunho_id: str, texto: str) -> dict:
    """Uma resposta na entrevista: a IA lê, registra o que foi dito e pergunta."""
    resposta = texto.strip()
    if not resposta:
        raise PedidoInvalido("Escreva sua resposta antes de enviar.")

    def acao() -> dict:
        _estado, rascunho = _rascunho_aberto(rascunho_id)
        if not entrevista.llm_disponivel():
            raise PedidoInvalido(SEM_IA)
        historico = list(rascunho.entrevista)
        if not historico:
            historico = [apr.mensagem("assistant",
                                      entrevista.abertura(rascunho.politica))]
        if sum(1 for m in historico if m.get("role") == "user") >= entrevista.MAX_TURNOS:
            raise PedidoInvalido(
                f"A entrevista chegou ao limite de {entrevista.MAX_TURNOS} "
                f"respostas. Ajuste o que faltar em {MODO_FORM}.")
        etapa = entrevista.proxima_etapa(
            rascunho.politica, historico, resposta, contexto=_contexto())
        historico += [apr.mensagem("user", resposta),
                      apr.mensagem("assistant", apr.fala_da_etapa(etapa))]
        try:
            repo.salvar_rascunho(rascunho.id, etapa.politica, historico,
                                 esperado_em=rascunho.updated_at)
        except repo.RascunhoMudou:
            raise PedidoInvalido(RASCUNHO_MUDOU) from None
        except Exception as exc:  # noqa: BLE001
            _log.warning("estrategia: resposta não gravada (%s)",
                         type(exc).__name__)
            raise Indisponivel(FALHA_RESPOSTA) from None
        recado = apr.aviso_da_etapa(etapa)
        return {"ok": True,
                "recado": (_recado(recado[0], mascarar(recado[1], pessoais=True))
                           if recado else None)}
    return como_dono(acao)


def _bruto(campo: pol.Campo, valor: Any, atual: Any) -> Any:
    """O valor do formulário como o widget do Streamlit o devolveria."""
    if valor is None:
        return None
    if campo.tipo == "texto":
        if not isinstance(valor, str):
            raise PedidoInvalido(f"{campo.rotulo}: escreva um texto.")
        return valor.strip() or None
    if campo.tipo == "escolha" and not isinstance(valor, str):
        raise PedidoInvalido(f"{campo.rotulo}: escolha uma das opções.")
    if campo.tipo == "bool" and not isinstance(valor, bool):
        raise PedidoInvalido(f"{campo.rotulo}: responda sim ou não.")
    if campo.tipo == "numero" and (isinstance(valor, bool)
                                   or not isinstance(valor, (int, float))):
        raise PedidoInvalido(f"{campo.rotulo}: informe um número.")
    if campo.tipo == "multi":
        if not isinstance(valor, list) or not all(isinstance(i, str) for i in valor):
            raise PedidoInvalido(f"{campo.rotulo}: escolha uma ou mais opções.")
        # Lista vazia é "não informado", salvo se já foi respondido "nenhum".
        return valor if valor or atual == [] else None
    if campo.tipo in ("alocacao", "limites"):
        if not isinstance(valor, dict):
            raise PedidoInvalido(f"{campo.rotulo}: informe um número por classe.")
        if any(isinstance(v, bool) or not isinstance(v, (int, float, type(None)))
               for v in valor.values()):
            raise PedidoInvalido(f"{campo.rotulo}: informe um número por classe.")
        valores = {k: v for k, v in valor.items() if v is not None}
        return valores or None
    return valor


def salvar_respostas(rascunho_id: str, revisao: str | None, valores: dict[str, Any]) -> dict:
    """O formulário "Revisar respostas": só o que mudou é regravado.

    O formulário manda todos os campos que mostrou, inclusive os que a pessoa
    não tocou. Se o rascunho mudou depois que a tela o leu (outra aba, ou a
    entrevista), esses campos velhos apagariam o que foi salvo lá; por isso a
    gravação só segue quando a ``revisao`` que a tela mostrou é a atual.
    """
    desconhecidos = [c for c in valores if c not in pol.POR_CHAVE]
    if desconhecidos:
        raise PedidoInvalido(CAMPO_DESCONHECIDO)

    def acao() -> dict:
        _estado, rascunho = _rascunho_aberto(rascunho_id)
        if apr.revisao(rascunho) != revisao:
            raise PedidoInvalido(RASCUNHO_MUDOU)
        politica = rascunho.politica
        brutos = {c: _bruto(pol.POR_CHAVE[c], v, pol.valor(politica, c))
                  for c, v in valores.items()}
        mudancas, remocoes = apr.diferencas(politica, brutos)
        nova, erros = pol.aplicar(politica, mudancas, fonte="manual")
        for chave in remocoes:
            nova = pol.remover(nova, chave)
        if erros:
            return {"ok": False, "erros": list(erros.values())}
        if not mudancas and not remocoes:
            return {"ok": True, "recado": _recado("info", "Nenhuma resposta mudou.")}
        try:
            repo.salvar_rascunho(rascunho.id, nova, rascunho.entrevista,
                                 esperado_em=rascunho.updated_at)
        except repo.RascunhoMudou:
            raise PedidoInvalido(RASCUNHO_MUDOU) from None
        except Exception as exc:  # noqa: BLE001
            _log.warning("estrategia: salvar falhou (%s)", type(exc).__name__)
            raise Indisponivel(FALHA_SALVAR) from None
        return {"ok": True, "recado": _recado(
            "success",
            f"{len(mudancas) + len(remocoes)} resposta(s) atualizada(s).")}
    return como_dono(acao)


def concluir(rascunho_id: str) -> dict:
    def acao() -> dict:
        _estado, rascunho = _rascunho_aberto(rascunho_id)
        try:
            ok, erros = repo.concluir(rascunho.id)
        except Exception as exc:  # noqa: BLE001
            _log.warning("estrategia: concluir falhou (%s)", type(exc).__name__)
            raise Indisponivel(FALHA_CONCLUIR) from None
        if not ok:
            return {"ok": False, "erros": list(erros)}
        return {"ok": True, "recado": _recado(
            "success", f"Estratégia concluída (versão {rascunho.version}). A "
                       "análise inteligente dos seus ativos já está "
                       "disponível nesta aba.")}
    return como_dono(acao)


def descartar(rascunho_id: str) -> dict:
    def acao() -> dict:
        estado, rascunho = _rascunho_aberto(rascunho_id)
        try:
            apagou = repo.descartar_rascunho(rascunho.id)
        except Exception as exc:  # noqa: BLE001
            _log.warning("estrategia: descartar falhou (%s)", type(exc).__name__)
            raise Indisponivel(FALHA_DESCARTAR) from None
        if not apagou:
            raise PedidoInvalido(RASCUNHO_VELHO)
        return {"ok": True, "recado": _recado(
            "info", "Rascunho descartado."
            + (" A versão concluída continua valendo."
               if estado.vigente else ""))}
    return como_dono(acao)
