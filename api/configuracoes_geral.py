"""⚙️ Configurações → Geral na web: leitura e gravação.

Espelha ``views/configuracoes_geral.py`` chamando as MESMAS funções de
``core/``: ``secoes_app`` (seções do menu), ``core.categorias`` (criar,
retirar, devolver), ``core.controle`` (limites de orçamento) e
``core.chat_repository`` (memória da LLM). Nenhuma regra é copiada aqui; o
que este módulo faz é montar o JSON da tela e chamar a função certa como o
dono deste computador (``api.identidade``).

Fica de fora, por não se aplicar à web local de um dono só: "Trocar de
usuário" (não há login nem sessão a encerrar). O tema da web mora no próprio
navegador.
"""
from __future__ import annotations

import logging
import math
from datetime import date
from typing import Any

from api import chat_payload
from api.comum import proteger_logger
from api.identidade import como_dono, gravar_secoes, secoes_ocultas
from core import categorias as cat_repo
from core import chat_repository, secoes_app
from core.user_context import require_user

_log = logging.getLogger("api")
proteger_logger(_log)

ROTULO_TIPO = {"entrada": "Entrada", "saida": "Saída", "investimento": "Investimento"}
TODAS = "__todas__"
#: Teto de sanidade do limite mensal: número maior é engano de digitação.
LIMITE_MAXIMO = 1_000_000_000.0


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (id que ela não ofereceu, valor fora da faixa)."""


class EscolhaNaoLida(RuntimeError):
    """A escolha salva das seções não foi lida: gravar agora a apagaria."""


def _mes(hoje: date) -> str:
    return f"{hoje.month:02d}/{hoje.year}"


# -- seções -------------------------------------------------------------------

def montar_secoes(*, reler: bool = False) -> dict:
    ocultas, falhou = secoes_ocultas(reler=reler)
    return {
        "fixas": [{"modulo": s.modulo, "nome": s.nome, "rotulo": s.rotulo}
                  for s in secoes_app.SECOES if s.fixa],
        "opcionais": [{"modulo": s.modulo, "nome": s.nome, "rotulo": s.rotulo,
                       "descricao": s.descricao}
                      for s in secoes_app.SECOES if not s.fixa],
        "conta_nova": [s.nome for s in secoes_app.SECOES
                       if not s.fixa and s.modulo in secoes_app.VISIVEIS_CONTA_NOVA],
        "ocultas": [m for m in secoes_app.OPCIONAIS if m in ocultas],
        "leitura_falhou": falhou,
    }


def salvar_secoes(ocultas: list[str]) -> dict:
    estranhas = [m for m in ocultas if m not in secoes_app.OPCIONAIS]
    if estranhas:
        raise PedidoInvalido("Seção desconhecida ou fixa: " + ", ".join(estranhas) + ".")
    # Mesma trava da tela do Streamlit: sem a escolha salva lida, a tela mostra
    # tudo ligado, e gravar trocaria a escolha guardada por "nada oculto".
    if secoes_ocultas()[1]:
        raise EscolhaNaoLida(
            "Salvar fica bloqueado até a escolha salva ser lida: gravar agora "
            "apagaria o que você já tinha tirado do menu.")
    ok, msg = gravar_secoes(ocultas)
    return {"ok": ok, "mensagem": msg}


# -- categorias -----------------------------------------------------------------

def montar_categorias(tipo: str) -> dict:
    if tipo not in cat_repo.TIPOS:
        raise PedidoInvalido(f"Tipo desconhecido: {tipo}.")
    base = {"tipo": tipo, "rotulo": ROTULO_TIPO.get(tipo, tipo),
            "tipos": [{"valor": t, "rotulo": ROTULO_TIPO.get(t, t)} for t in cat_repo.TIPOS]}
    try:
        todas = como_dono(lambda: cat_repo.listar(tipo, com_retiradas=True))
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - a tela diz o que não leu
        _log.warning("Categorias indisponíveis (%s)", type(exc).__name__)
        return {**base, "erro": "Não foi possível ler as categorias.",
                "no_seletor": [], "retiradas": [], "sem_banco": []}

    def item(c: dict) -> dict:
        return {"id": c["id"], "nome": c["nome"], "minha": bool(c.get("minha"))}

    no_seletor = [item(c) for c in todas if not c["retirada"]]
    return {**base, "erro": None, "no_seletor": no_seletor,
            "retiradas": [item(c) for c in todas if c["retirada"]],
            "sem_banco": [c["nome"] for c in no_seletor if c["id"] is None]}


def criar_categoria(nome: str, tipo: str) -> dict:
    ok, msg = como_dono(lambda: cat_repo.criar(nome, tipo))
    return {"ok": ok, "mensagem": msg}


def retirar_categorias(ids: list[str], tipo: str) -> dict:
    ok, msg = como_dono(lambda: cat_repo.retirar(ids, tipo))
    return {"ok": ok, "mensagem": msg}


def devolver_categorias(ids: list[str]) -> dict:
    ok, msg = como_dono(lambda: cat_repo.devolver(ids))
    return {"ok": ok, "mensagem": msg}


# -- orçamento ------------------------------------------------------------------

def _ler_orcamento(hoje: date) -> tuple[list[dict], dict[str, float]]:
    """As categorias que o editor oferece e os limites em vigor no mês.

    A mesma seleção de ``views/configuracoes_geral.py::_render_orcamento``:
    despesa com id, que não é investimento (aporte não é gasto), e a retirada
    do seletor só se ainda tem limite em vigor -- escondê-la deixaria um
    limite disparando alerta que ninguém mais consegue zerar.
    """
    from core.controle import get_orcamentos_vigentes, is_investment_category

    def ler() -> tuple[list[dict], dict[str, float]]:
        categorias = cat_repo.listar("saida", com_retiradas=True)
        vigentes = get_orcamentos_vigentes(hoje.year, hoje.month, estrito=True)
        return categorias, vigentes

    categorias, vigentes = como_dono(ler)
    oferecidas = [
        c for c in categorias
        if c["id"] and not is_investment_category(c["nome"])
        and (not c["retirada"] or vigentes.get(c["id"], 0.0) > 0)
    ]
    return oferecidas, vigentes


def montar_orcamento(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    base = {"mes": _mes(hoje)}
    try:
        oferecidas, vigentes = _ler_orcamento(hoje)
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001
        _log.warning("Limites de orçamento indisponíveis (%s)", type(exc).__name__)
        return {**base, "erro": "Não foi possível ler os limites de orçamento.", "itens": []}
    return {**base, "erro": None, "itens": [
        {"id": c["id"], "nome": c["nome"], "retirada": bool(c["retirada"]),
         "limite": float(vigentes.get(c["id"], 0.0))}
        for c in oferecidas]}


def salvar_orcamento(valores: dict[str, float], hoje: date | None = None) -> dict:
    """Grava só o que mudou, a partir do mês corrente do servidor.

    O mês e os limites em vigor são lidos aqui, na hora de gravar, e não
    vêm do cliente: a comparação "mudou" é contra o banco, como no Streamlit.
    """
    from core.controle import salvar_orcamentos

    hoje = hoje or date.today()
    for cid, valor in valores.items():
        if not math.isfinite(valor) or valor < 0 or valor > LIMITE_MAXIMO:
            raise PedidoInvalido(f"Limite fora da faixa para a categoria {cid}.")
    oferecidas, vigentes = _ler_orcamento(hoje)
    ids = {c["id"] for c in oferecidas}
    estranhos = [cid for cid in valores if cid not in ids]
    if estranhos:
        raise PedidoInvalido("Categoria fora do editor de orçamento. Recarregue a tela.")
    mudou = {cid: v for cid, v in valores.items()
             if round(v, 2) != round(float(vigentes.get(cid, 0.0)), 2)}
    if not mudou:
        return {"ok": True, "mensagem": "Nenhum limite mudou.", "gravados": 0}
    ok, msg = como_dono(lambda: salvar_orcamentos(hoje.year, hoje.month, mudou))
    if not ok:
        return {"ok": False, "mensagem": msg or "Não foi possível gravar os limites.",
                "gravados": 0}
    return {"ok": True, "gravados": len(mudou),
            "mensagem": f"{len(mudou)} limite(s) gravado(s) a partir de {_mes(hoje)}."}


# -- memória da LLM -------------------------------------------------------------

def montar_memoria() -> dict:
    try:
        contagens = como_dono(chat_repository.contagens)
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001
        _log.warning("Histórico de conversas indisponível (%s)", type(exc).__name__)
        return {"erro": "Não foi possível ler o histórico de conversas.",
                "secoes": [], "total": 0, "todas": TODAS}
    return {
        "erro": None, "todas": TODAS,
        "total": sum(contagens.values()),
        "secoes": [{"prefixo": s.prefixo, "rotulo": s.rotulo,
                    "conversas": int(contagens.get(s.prefixo, 0))}
                   for s in chat_repository.SECOES],
    }


def limpar_memoria(secao: str) -> dict:
    prefixos = [s.prefixo for s in chat_repository.SECOES]
    if secao == TODAS:
        alvo = prefixos
    elif secao in prefixos:
        alvo = [secao]
    else:
        raise PedidoInvalido(f"Seção desconhecida: {secao}.")
    try:
        # Pela trava do chat: pergunta em andamento não regrava o que saiu, e
        # turno pendente (banco fora na hora) também é esquecido.
        apagadas = como_dono(lambda: chat_payload.apagar_secoes(tuple(alvo), require_user()))
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001
        _log.warning("Limpeza do histórico falhou (%s)", type(exc).__name__)
        return {"ok": False, "apagadas": 0, "mensagem": "Nada foi apagado."}
    return {"ok": True, "apagadas": apagadas,
            "mensagem": f"{apagadas} conversa(s) apagada(s)."}


def montar_geral() -> dict[str, Any]:
    """Tudo que a aba Geral mostra ao abrir, menos as categorias (lidas por tipo)."""
    return {"secoes": montar_secoes(reler=True), "orcamento": montar_orcamento(),
            "memoria": montar_memoria()}

