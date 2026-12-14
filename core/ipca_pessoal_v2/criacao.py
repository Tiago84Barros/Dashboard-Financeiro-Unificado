"""Criação da cesta do IPCA Pessoal v2, comum à tela Streamlit e à API web.

Sem Streamlit. A tela (``views/controle_ipca_pessoal_v2.py``) e a API
(``api/controle_financeiro_ipca.py``) chamam estas mesmas funções: a mesma lista de
subitens, a mesma normalização dos pesos e a mesma data de vigência nos dois lados.

A gravação é só acréscimo: a cesta é um snapshot imutável, identificado pelo hash do
conteúdo. Gravar a mesma cesta de novo não cria outra; uma cesta nova não apaga a anterior.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime

from core.database import get_engine
from core.ipca_pessoal_v2.catalogo import CatalogoIpca, ItemCatalogo
from core.ipca_pessoal_v2.repositorio import (
    ArmazemLocalCriptografado,
    RepositorioSnapshotsIpca,
    RepositorioSnapshotsSqlAlchemy,
)
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal, criar_snapshot

#: Distância da soma até 1 a partir da qual a tela avisa que os pesos serão normalizados.
TOLERANCIA_SOMA = 0.001
GRUPO_SEM_PAI = "Outros"

MSG_SEM_COMPETENCIAS = "Catálogo sem competências disponíveis."
MSG_SEM_FOLHAS = "Nenhum subitem folha encontrado na competência base."
MSG_SEM_PESO = "Selecione pelo menos um subitem com peso > 0."
MSG_FORA_DO_CATALOGO = "Há subitem que não está no catálogo do IBGE desta competência. Recarregue a tela."
MSG_CESTA_INVALIDA = "Não foi possível montar a cesta com esses pesos."


class CestaInvalida(ValueError):
    """Pedido de cesta recusado. A mensagem é fixa, em português, e pode ir à tela."""


def competencia_base(catalogo: CatalogoIpca) -> date:
    """Último mês publicado no catálogo: é a base da cesta nova."""
    competencias = catalogo.competencias()
    if not competencias:
        raise CestaInvalida(MSG_SEM_COMPETENCIAS)
    return max(competencias)


def folhas_por_grupo(catalogo: CatalogoIpca, competencia: date) -> list[tuple[str, list[ItemCatalogo]]]:
    """Subitens-folha da competência, agrupados pelo grupo do IPCA a que pertencem.

    Sobe pela cadeia de ``pai`` até achar o grupo; folha sem grupo vai para "Outros".
    A ordem é a do catálogo, a mesma que o formulário do Streamlit sempre mostrou.
    """
    grupos: dict[str, list[ItemCatalogo]] = {}
    for folha in catalogo.folhas(competencia):
        item = folha
        while item.pai and item.nivel not in ("grupo", "indice_geral"):
            pai = catalogo.item(competencia, item.pai)
            if pai is None:
                break
            item = pai
        nome = item.nome if item.nivel == "grupo" else GRUPO_SEM_PAI
        grupos.setdefault(nome, []).append(folha)
    return list(grupos.items())


def somar_meses(d: date, n: int) -> date:
    total = d.year * 12 + (d.month - 1) + n
    return date(total // 12, total % 12 + 1, 1)


def inicio_vigencia(base: date, criada_em: datetime) -> date:
    """Primeiro mês de vigência da cesta: depois da base e depois do dia da criação.

    O snapshot exige ``created_at < valid_from``; então a cesta criada em dezembro
    sobre um catálogo de outubro vale a partir de janeiro, não de novembro.
    """
    proximo_mes = somar_meses(criada_em.date().replace(day=1), 1)
    return max(somar_meses(base, 1), proximo_mes)


def montar_cesta(catalogo: CatalogoIpca, pesos: Mapping[str, float], agora: datetime) -> SnapshotPessoal:
    """Snapshot da cesta a partir dos pesos informados no formulário.

    Fica só o subitem com peso acima de zero; os pesos são normalizados para somar 1.
    Código que não é folha da competência base é recusado (o formulário só oferece folhas).
    """
    base = competencia_base(catalogo)
    selecionados = {codigo: float(valor) for codigo, valor in pesos.items() if float(valor) > 0}
    if not selecionados:
        raise CestaInvalida(MSG_SEM_PESO)
    folhas = {item.codigo for item in catalogo.folhas(base)}
    if not set(selecionados) <= folhas:
        raise CestaInvalida(MSG_FORA_DO_CATALOGO)
    soma = sum(selecionados.values())
    normalizados = {codigo: valor / soma for codigo, valor in selecionados.items()}
    try:
        return criar_snapshot(
            base=base,
            created_at=agora,
            valid_from=inicio_vigencia(base, agora),
            pesos_entrada=normalizados,
            catalogo_sha256=catalogo.sha256,
        )
    except ValueError as exc:
        raise CestaInvalida(MSG_CESTA_INVALIDA) from exc


def repositorio_de_gravacao() -> RepositorioSnapshotsIpca | None:
    """Banco remoto, com o cofre local criptografado de reserva quando a chave existe.

    ``None`` quando não há como montar o acesso ao banco.
    """
    try:
        engine = get_engine()
    except Exception:  # noqa: BLE001 - sem banco não há gravação; quem chama avisa
        return None
    if engine is None:
        return None
    remoto = RepositorioSnapshotsSqlAlchemy(engine)
    try:
        local = ArmazemLocalCriptografado()
    except RuntimeError:
        local = None  # chave Fernet não configurada: só o remoto
    return RepositorioSnapshotsIpca(remoto, local)
