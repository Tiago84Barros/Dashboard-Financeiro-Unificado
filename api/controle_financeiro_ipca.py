"""Controle Financeiro na web: criar a cesta do IPCA Pessoal v2.

Espelha a aba "Criar/Atualizar cesta" do Streamlit chamando as MESMAS funções de
``core/ipca_pessoal_v2/criacao.py``: a mesma lista de subitens por grupo, a mesma
normalização dos pesos, a mesma data de vigência e o mesmo repositório (banco, com
o cofre local criptografado de reserva).

A cesta é só acréscimo: cada uma é um snapshot imutável, identificado pelo hash do
conteúdo. Gravar não apaga nem altera cesta anterior; por isso não há confirmação
extra. Quem grava é sempre o dono deste computador; o corpo nunca traz usuário.

Diferença deliberada em relação ao Streamlit: falha ao gravar vira mensagem fixa,
sem o texto do erro (o Streamlit mostrava a exceção).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from api.identidade import como_dono
from core.config import settings
from core.ipca_pessoal_v2 import cesta_por_grupos, criacao, retrospectiva
from core.ipca_pessoal_v2.painel import catalogo_publicado_estrito
from core.user_context import require_user

_log = logging.getLogger("api")
proteger_logger(_log)

MSG_CATALOGO_INDISPONIVEL = "Não foi possível carregar o catálogo do IPCA agora. Tente de novo em instantes."
MSG_GASTOS_INDISPONIVEIS = "Não foi possível ler os seus gastos agora. Tente de novo em instantes."
MSG_FALHA = "Não foi possível gravar a cesta agora. Tente de novo."
MSG_SEM_BANCO = "Banco indisponível: a cesta não foi gravada."
MSG_MOCK = "Modo mock ativo: a cesta não é gravada."
MSG_JA_EXISTIA = "Cesta já existia ({destino})."
MSG_CRIADA = "Cesta criada ({destino}). Hash: {inicio_hash}..."
#: Destinos que o repositório devolve; outro valor não vai à tela.
DESTINOS = ("remoto", "local")


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela. A mensagem é fixa e pode ir ao usuário."""


def _catalogo():
    try:
        return catalogo_publicado_estrito()
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("IPCA cesta: catálogo publicado indisponível (%s)", type(exc).__name__)
        raise TelaIndisponivel(MSG_CATALOGO_INDISPONIVEL) from exc


def montar_opcoes() -> dict[str, Any]:
    """Subitens do formulário, agrupados como no Streamlit. Não lê nada do dono."""
    catalogo = _catalogo()
    try:
        base = criacao.competencia_base(catalogo)
    except criacao.CestaInvalida as exc:
        _log.warning("IPCA cesta: catálogo sem competências")
        raise TelaIndisponivel(MSG_CATALOGO_INDISPONIVEL) from exc
    grupos = [
        {"nome": nome, "subitens": [{"codigo": f.codigo, "nome": f.nome} for f in folhas]}
        for nome, folhas in criacao.folhas_por_grupo(catalogo, base)
    ]
    return {
        "grupos": grupos,
        "n_subitens": sum(len(g["subitens"]) for g in grupos),
        "mensagem_vazia": criacao.MSG_SEM_FOLHAS if not grupos else None,
        "tolerancia_soma": criacao.TOLERANCIA_SOMA,
        "gravacao_desligada": MSG_MOCK if settings.MOCK_MODE else None,
    }


def _hoje() -> date:
    return date.today()


def _pesos_reais(hoje: date | None = None) -> cesta_por_grupos.PesosReais:
    """Gasto real do dono por grupo do IPCA na janela. Falha na leitura vira ``TelaIndisponivel``."""
    hoje = hoje or _hoje()
    inicio, fim = cesta_por_grupos.janela(hoje)

    def ler() -> cesta_por_grupos.PesosReais:
        linhas = cesta_por_grupos.ler_lancamentos(require_user(), inicio, fim)
        return cesta_por_grupos.calcular_pesos_reais(linhas, hoje)

    try:
        return como_dono(ler)
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("IPCA cesta: gastos indisponíveis (%s)", type(exc).__name__)
        raise TelaIndisponivel(MSG_GASTOS_INDISPONIVEIS) from exc


def montar_grupos(hoje: date | None = None) -> dict[str, Any]:
    """Os grupos do IPCA com o peso real de cada um e o que ficou fora da conta."""
    catalogo = _catalogo()
    try:
        grupos = cesta_por_grupos.grupos_do_catalogo(catalogo)
    except criacao.CestaInvalida as exc:
        raise TelaIndisponivel(MSG_CATALOGO_INDISPONIVEL) from exc
    pesos = _pesos_reais(hoje)
    peso = pesos.peso(grupos)
    return {
        "grupos": [{"nome": g, "gasto": pesos.gasto_por_grupo.get(g, 0.0), "peso": peso[g]} for g in grupos],
        "total": round(pesos.total, 2),
        "janela": {"inicio": pesos.inicio.isoformat(), "fim": pesos.fim.isoformat()},
        "fora": [{"categoria": f.categoria, "motivo": f.motivo, "total": f.total} for f in pesos.fora],
        "gravacao_desligada": MSG_MOCK if settings.MOCK_MODE else None,
    }


AVISO_RETROSPECTIVA = (
    "Simulação para trás: aplica os seus gastos reais dos últimos 12 meses como pesos fixos sobre "
    "as altas oficiais do IBGE nos últimos 12 meses publicados. Usa a variação de cada grupo, não de cada subitem. "
    "Não é a cesta salva, que só vale a partir do mês seguinte à criação."
)
MSG_RETRO_SEM_GASTO = "Sem gasto na janela: não há como pesar os grupos."


def _f(x: Any) -> float | None:
    return None if x is None else float(x)


def montar_retrospectiva(hoje: date | None = None) -> dict[str, Any]:
    """Sua inflação nos últimos 12 meses publicados, com o peso real dos seus gastos. Só leitura."""
    catalogo = _catalogo()
    pesos = _pesos_reais(hoje)
    try:
        r = retrospectiva.calcular_retrospectiva(catalogo, pesos)
    except criacao.CestaInvalida:
        _log.warning("IPCA retrospectiva: sem gasto ou catálogo sem grupo")
        return {"estado": "sem_gasto", "mensagem": MSG_RETRO_SEM_GASTO, "aviso": AVISO_RETROSPECTIVA}
    return {
        "estado": "ok",
        "mensagem": None,
        "aviso": AVISO_RETROSPECTIVA,
        "janela": {"inicio": r.inicio.isoformat(), "fim": r.fim.isoformat()},
        "janela_gastos": {"inicio": pesos.inicio.isoformat(), "fim": pesos.fim.isoformat()},
        "pessoal": _f(r.pessoal),
        "oficial": _f(r.oficial),
        "diferenca": _f(r.diferenca),
        "grupos": [{"nome": g.nome, "peso": float(g.peso), "variacao": _f(g.variacao)} for g in r.grupos],
        "serie": [{"competencia": c.isoformat(), "pessoal": _f(p), "oficial": _f(o)} for c, p, o in r.serie],
    }


def criar_cesta_grupos(grupos: list[str]) -> dict[str, Any]:
    """Cesta dos grupos marcados, com o peso real de cada um. Recusa de negócio vira 422."""
    catalogo = _catalogo()
    pesos = _pesos_reais()
    try:
        snapshot = cesta_por_grupos.montar_cesta_por_grupos(catalogo, grupos, pesos, datetime.now(timezone.utc))
    except criacao.CestaInvalida as exc:
        raise PedidoInvalido(str(exc)) from None
    return _gravar(snapshot)


def criar_cesta(pesos: dict[str, float]) -> dict[str, Any]:
    """Monta a cesta com os pesos e grava como o dono. Recusa de negócio vira 422."""
    catalogo = _catalogo()
    try:
        snapshot = criacao.montar_cesta(catalogo, pesos, datetime.now(timezone.utc))
    except criacao.CestaInvalida as exc:
        raise PedidoInvalido(str(exc)) from None
    return _gravar(snapshot)


def _gravar(snapshot) -> dict[str, Any]:
    def gravar() -> dict[str, Any]:
        user_id = require_user()
        if settings.MOCK_MODE:
            return {"ok": False, "mensagem": MSG_MOCK}
        repo = criacao.repositorio_de_gravacao()
        if repo is None:
            _log.warning("IPCA cesta: sem banco para gravar")
            return {"ok": False, "mensagem": MSG_SEM_BANCO}
        try:
            resultado = repo.salvar(user_id, snapshot)
        except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário é fixa
            _log.warning("IPCA cesta: falha ao gravar (%s)", type(exc).__name__)
            return {"ok": False, "mensagem": MSG_FALHA}
        destino = resultado.destino if resultado.destino in DESTINOS else "?"
        if not resultado.criado:
            return {"ok": True, "mensagem": MSG_JA_EXISTIA.format(destino=destino)}
        return {"ok": True, "mensagem": MSG_CRIADA.format(
            destino=destino, inicio_hash=resultado.snapshot_hash[:16])}

    return como_dono(gravar)
