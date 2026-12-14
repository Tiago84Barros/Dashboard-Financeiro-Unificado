"""⚙️ Configurações → 🔒 Segurança na web, pelas mesmas funções do Streamlit.

Quem age é sempre o dono deste computador (``settings.OWNER_USER_ID``, por
``api.identidade.como_dono``); o pedido nunca traz usuário. As guardas de
administrador moram em ``core.user_accounts`` (``require_admin``), não aqui: a
API só decide o que mostrar, e um bloco recusado diz por quê, nunca some.

Senha não passa pelo log: o módulo registra só a classe do erro.
"""
from __future__ import annotations

import logging
from datetime import datetime

from api.comum import proteger_logger
from api.identidade import como_dono
from core import user_accounts
from core.config import settings
from core.user_context import is_admin

_log = logging.getLogger("api")
proteger_logger(_log)

NOME_DO_BANCO = {"principal": "Supabase principal", "novos": "Supabase das contas novas"}

SO_ADMIN_LISTA = ("A lista de quem tem acesso ao aplicativo é visível apenas "
                  "para quem o administra.")
SO_ADMIN_EXCLUIR = "Excluir uma conta é ação de quem administra o aplicativo."
#: ``core.presenca`` é um registro em memória do processo do Streamlit: a API
#: local é outro processo e não enxerga essas sessões. Contar zero aqui seria
#: afirmar que ninguém está logado.
LOGADOS_FORA_DA_WEB = (
    "Quem está logado agora é contado pelo servidor do Streamlit, em memória. "
    "A API local é outro programa e não enxerga essas sessões: a contagem "
    "continua no modo legado (Streamlit)."
)


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (conta que ela não ofereceu, confirmação errada)."""


def _data(valor) -> str:
    return valor.strftime("%d/%m/%Y") if isinstance(valor, datetime) else "—"


def _usuarios() -> tuple[list[dict], list[str]]:
    falhas: list[str] = []
    return user_accounts.list_users(falhas), falhas


def _bloco_usuarios() -> dict:
    """Usuários cadastrados: só o administrador; os outros leem por que não."""
    if not is_admin():
        return {"permitido": False, "motivo": SO_ADMIN_LISTA, "erro": None,
                "avisos": [], "linhas": [], "ativos": 0}
    try:
        usuarios, falhas = _usuarios()
    except PermissionError:
        return {"permitido": False, "motivo": SO_ADMIN_LISTA, "erro": None,
                "avisos": [], "linhas": [], "ativos": 0}
    except Exception as exc:
        _log.warning("Lista de usuários falhou (%s)", type(exc).__name__)
        return {"permitido": True, "motivo": None, "avisos": [], "linhas": [], "ativos": 0,
                "erro": "Não foi possível carregar os usuários cadastrados."}
    admin_id = str(settings.ADMIN_USER_ID or "")
    linhas = [{
        "id": str(p["id"]),
        "banco": str(p.get("banco") or "principal"),
        "nome": p["name"],
        "email": p["email"],
        "cadastro": _data(p.get("created_at")),
        "situacao": "Ativo" if p["active"] else "Inativo",
        "perfil": "Administrador" if str(p["id"]) == admin_id else "Usuário",
        "banco_nome": NOME_DO_BANCO.get(p.get("banco"), "—"),
    } for p in usuarios]
    return {"permitido": True, "motivo": None, "erro": None, "avisos": falhas,
            "linhas": linhas, "ativos": sum(1 for p in usuarios if p["active"])}


def montar_seguranca() -> dict:
    """Tudo que a aba mostra. Sem dono configurado, PermissionError (503)."""
    def ler() -> dict:
        admin = is_admin()
        usuarios = _bloco_usuarios()
        return {
            "protecao": {"senha_configurada": bool(settings.APP_PASSWORD)},
            "admin": admin,
            "usuarios": usuarios,
            "logados": {"disponivel": False, "motivo": LOGADOS_FORA_DA_WEB},
            "exclusao": {
                "permitido": admin and usuarios["erro"] is None,
                "motivo": None if admin else SO_ADMIN_EXCLUIR,
                # A conta do administrador nunca é candidata (core também recusa).
                "candidatos": [
                    {"id": u["id"], "banco": u["banco"], "nome": u["nome"],
                     "email": u["email"], "banco_nome": u["banco_nome"]}
                    for u in usuarios["linhas"] if u["perfil"] != "Administrador"
                ],
            },
        }
    return como_dono(ler)


def trocar_senha(atual: str, nova: str, confirmacao: str) -> dict:
    """Troca a senha do dono pelo mesmo ``change_password`` do Streamlit."""
    if nova != confirmacao:
        return {"ok": False, "mensagem": "As senhas não coincidem."}
    try:
        como_dono(lambda: user_accounts.change_password(atual, nova))
    except PermissionError:
        raise
    except ValueError as exc:
        # Mensagens de regra do core ("exatamente 8 caracteres", "senha atual").
        return {"ok": False, "mensagem": str(exc)}
    except Exception as exc:
        _log.warning("Troca de senha falhou (%s)", type(exc).__name__)
        return {"ok": False, "mensagem": "Não foi possível alterar a senha."}
    return {"ok": True, "mensagem": "Senha alterada. Use a nova senha no próximo login do app."}


def excluir_conta(user_id: str, banco: str, email_digitado: str) -> dict:
    """Exclui uma conta e TODOS os dados dela, com a confirmação refeita aqui.

    A tela pede o e-mail da conta por extenso; a API confere de novo contra a
    lista do banco, para que um pedido montado à mão não pule a confirmação.
    """
    def excluir() -> dict:
        if not is_admin():
            return {"ok": False, "mensagem": SO_ADMIN_EXCLUIR}
        try:
            usuarios, _ = _usuarios()
        except PermissionError:
            return {"ok": False, "mensagem": SO_ADMIN_EXCLUIR}
        alvo = next((p for p in usuarios
                     if str(p["id"]) == user_id and str(p.get("banco") or "principal") == banco),
                    None)
        if alvo is None:
            raise PedidoInvalido("Conta não encontrada na lista atual.")
        if email_digitado.strip().lower() != str(alvo["email"]).strip().lower():
            return {"ok": False, "mensagem": "O e-mail digitado não confere com a conta escolhida."}
        try:
            apagadas = user_accounts.excluir_usuario(user_id, banco)
        except ValueError as exc:
            return {"ok": False, "mensagem": str(exc)}
        total = sum(apagadas.values())
        return {"ok": True, "linhas": total, "tabelas": len(apagadas),
                "mensagem": f"Conta de {alvo['name']} excluída: {total} linha(s) em "
                            f"{len(apagadas)} tabela(s)."}
    try:
        return como_dono(excluir)
    except (PermissionError, PedidoInvalido):
        raise
    except Exception as exc:
        _log.warning("Exclusão de conta falhou (%s)", type(exc).__name__)
        return {"ok": False, "mensagem": "Não foi possível excluir a conta."}
