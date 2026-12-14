"""Controle CNPJ na web: lançamentos, categorias, previstos e dados da empresa.

Espelha os formulários da tela do Streamlit (``views/controle_cnpj.py``) e
chama as MESMAS funções de ``core.pj.repositorio``: ``criar_lancamento``,
``classificar``, ``dar_baixa``, ``excluir``, ``salvar_empresa`` e
``criar_categoria``/``renomear_categoria``/``excluir_categoria``. As regras
(situação, repetição só para previsto, categoria válida, só manual não
conciliado sai, linha da DRE fixa) moram no core; este módulo valida o pedido
contra o que o servidor lê de novo e grava como o dono deste computador.

Diferenças deliberadas em relação ao Streamlit:

- Excluir (lançamento, previsto ou categoria) pede confirmação explícita: a
  tela pergunta antes e o corpo leva ``confirmar: true``. No Streamlit um
  clique bastava.
- Valor acima de R$ 1 bilhão é recusado como engano de digitação.
- Id que a tela não ofereceu (lançamento que não é do dono, previsto já
  baixado, lançamento já classificado na lista de pendentes) é recusado antes
  de chegar ao banco, com mensagem própria.
- Mensagem do core só vai à tela se for uma recusa de negócio conhecida
  (``RECUSAS_CONHECIDAS``); falha do banco vira ``MSG_FALHA``.
"""
from __future__ import annotations

import logging
import math
import re
from collections.abc import Callable
from datetime import date

from api.comum import proteger_logger, resposta_de_gravacao
from api.identidade import como_dono
from core.pj import relatorios as rel
from core.pj import repositorio as repo
from core.pj.plano_contas import (
    EFEITO_DO_GRUPO,
    GRUPO_PADRAO_NOVA_CATEGORIA,
    GRUPOS_DRE,
    NOME_GRUPO,
    SEM_CATEGORIA,
)
from core.pj.simples import ANEXOS_DESCRICAO, TABELAS
from core.previstos import MAX_REPETICOES

_log = logging.getLogger("api")
proteger_logger(_log)

#: Teto de sanidade: valor maior é engano de digitação.
VALOR_MAXIMO = 1_000_000_000.0
#: Mesmo teto da lista "Classificar" do Streamlit.
MAX_PENDENTES = rel.MAX_PENDENTES
#: Diferença a partir da qual o valor pago substitui o previsto (como a tela).
TOLERANCIA_VALOR_PAGO = 0.005
MSG_FALHA = "Não foi possível gravar agora. Tente de novo."
#: Recusas de negócio de ``core.pj.repositorio`` que podem ir à tela. Qualquer
#: outra mensagem vira ``MSG_FALHA``. O teste
#: ``test_toda_recusa_do_core_esta_na_lista`` lê o código das funções e falha se
#: surgir recusa nova fora desta lista.
RECUSAS_CONHECIDAS = (
    "Banco não configurado",
    "Situação inválida",
    "Informe",
    "Repetir vale só",
    "Categoria inválida",
    "Lançamento não encontrado",
    "Previsto não encontrado",
    "Só lançamento manual",
    "Anexo inválido",
    "CNPJ precisa",
    "Escolha a linha da DRE",
    "Já existe uma categoria",
    "Categoria não encontrada",
    f"\"{SEM_CATEGORIA}\" é reservado",
)
#: "3 lançamento(s) usam esta categoria…": começa com a contagem, não com texto fixo.
_RECUSA_USOS = re.compile(r"^\d+ lançamento\(s\) usam esta categoria")


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (id que ela não ofereceu, valor fora da faixa)."""


def _valor_valido(valor: float) -> float:
    if not math.isfinite(valor) or valor <= 0:
        raise PedidoInvalido("Informe um valor maior que zero.")
    if valor > VALOR_MAXIMO:
        raise PedidoInvalido("Valor acima do teto de R$ 1 bilhão: confira a digitação.")
    return float(valor)


def _responder(resultado: tuple[bool, str], *, sucesso: str, evento: str) -> dict:
    ok, msg = resultado
    recusas = RECUSAS_CONHECIDAS
    if not ok and _RECUSA_USOS.match(str(msg or "")):
        recusas = (*RECUSAS_CONHECIDAS, str(msg))
    return resposta_de_gravacao(ok, msg, sucesso=sucesso, recusas=recusas,
                                falha=MSG_FALHA, evento=evento, log=_log)


def _excluivel(x: dict) -> bool:
    """Só lançamento manual ainda não conciliado com o extrato sai (regra do core)."""
    return x.get("origem") == "manual" and not x.get("chave")


def _lancamento(lancamento_id: str) -> dict:
    x = next((x for x in repo.listar_lancamentos() if x["id"] == lancamento_id), None)
    if x is None:
        raise PedidoInvalido("Lançamento não encontrado.")
    return x


def _codigo_valido(codigo: str | None) -> str | None:
    if codigo is not None and codigo not in repo.plano_de_contas().por_codigo:
        raise PedidoInvalido("Categoria inválida.")
    return codigo


# ─────────────────────────────────────────────────────────────────────────────
# Leitura do que os formulários oferecem
# ─────────────────────────────────────────────────────────────────────────────

def montar_opcoes(hoje: date) -> dict:
    """Listas dos formulários, lidas do banco como o dono."""
    def ler() -> dict:
        empresa = repo.obter_empresa() or {}
        plano = repo.plano_de_contas()
        lancs = repo.listar_lancamentos()
        manuais = sorted((x for x in lancs if _excluivel(x)),
                         key=lambda x: x["data"], reverse=True)
        return {
            "categorias": [{"codigo": c.codigo, "nome": c.nome, "grupo": c.grupo}
                           for c in plano.todas],
            "grupos": [{"valor": g, "rotulo": NOME_GRUPO[g], "efeito": EFEITO_DO_GRUPO[g]}
                       for g, _ in GRUPOS_DRE],
            "grupo_padrao": GRUPO_PADRAO_NOVA_CATEGORIA,
            "proprias": [{"codigo": c["codigo"], "nome": c["nome"],
                          "grupo_rotulo": NOME_GRUPO.get(c["grupo"], c["grupo"]),
                          "usos": c["usos"]}
                         for c in repo.listar_categorias()],
            "manuais": [{"id": x["id"], "data": x["data"].isoformat(),
                         "descricao": x["descricao"], "valor": x["valor"]}
                        for x in manuais],
            "anexos": [{"valor": a, "rotulo": ANEXOS_DESCRICAO[a]} for a in TABELAS],
            "empresa": {"cnpj": empresa.get("cnpj") or "",
                        "razao_social": empresa.get("razao_social") or "",
                        "anexo": empresa.get("anexo_simples") or repo.ANEXO_PADRAO},
            "max_repeticoes": MAX_REPETICOES,
            "max_pendentes": MAX_PENDENTES,
            "valor_maximo": VALOR_MAXIMO,
            "data_padrao": hoje.isoformat(),
        }
    return como_dono(ler)


# ─────────────────────────────────────────────────────────────────────────────
# Lançamentos
# ─────────────────────────────────────────────────────────────────────────────

def criar_lancamento(*, entrada: bool, data: date, valor: float, descricao: str,
                     categoria: str | None, previsto: bool, repeticoes: int) -> dict:
    """Lançamento manual ou previsto, como "➕ Novo lançamento manual"."""
    valor = _valor_valido(valor)
    if not 1 <= repeticoes <= MAX_REPETICOES:
        raise PedidoInvalido(f"Repetir vai de 1 a {MAX_REPETICOES} vezes.")

    def gravar() -> dict:
        codigo = _codigo_valido(categoria)
        nome_cat = repo.plano_de_contas().rotulo(codigo)
        return _responder(
            repo.criar_lancamento(data, descricao.strip() or nome_cat, valor,
                                  entrada=entrada, categoria=codigo,
                                  status="previsto" if previsto else "pago",
                                  repeticoes=repeticoes),
            sucesso="Lançamento salvo.", evento="lançamento do CNPJ")
    return como_dono(gravar)


def classificar(escolhas: list[tuple[str, str]]) -> dict:
    """"Salvar categorias" da lista de pendentes. Como o Streamlit, grava todas
    as escolhas e mostra a primeira recusa, se houver."""
    if len(escolhas) > MAX_PENDENTES:
        raise PedidoInvalido(f"No máximo {MAX_PENDENTES} lançamentos por vez.")

    def gravar() -> dict:
        pendentes = {x["id"] for x in repo.listar_lancamentos() if not x["categoria"]}
        por_codigo = repo.plano_de_contas().por_codigo
        for lancamento_id, codigo in escolhas:
            if lancamento_id not in pendentes:
                raise PedidoInvalido("Lançamento não encontrado ou já classificado.")
            if codigo not in por_codigo:
                raise PedidoInvalido("Categoria inválida.")
        primeira_recusa = None
        gravadas = 0
        for lancamento_id, codigo in escolhas:
            try:
                ok, msg = repo.classificar(lancamento_id, codigo)
            except Exception as exc:
                # Cada classificação fecha a sua transação: o que veio antes já ficou gravado.
                # Sem nada gravado, a falha segue como erro da rota; com parte gravada, a tela
                # precisa saber, para reler a lista em vez de reenviar o que já saiu dela.
                if not gravadas:
                    raise
                _log.warning("classificação do CNPJ parou no meio do lote (%s)",
                             type(exc).__name__)
                primeira_recusa = primeira_recusa or (False, "")
                break
            if ok:
                gravadas += 1
            elif primeira_recusa is None:
                primeira_recusa = (ok, msg)
        resposta = _responder(primeira_recusa or (True, ""), sucesso="Categorias salvas.",
                              evento="classificação do CNPJ")
        if primeira_recusa and gravadas:
            # Parte gravou: a tela recarrega a lista, senão reenviaria o que já saiu de "sem categoria".
            resposta["gravou"] = True
        return resposta
    return como_dono(gravar)


def corrigir(*, lancamento_id: str, categoria: str | None, lembrar: bool) -> dict:
    """"✏️ Corrigir categoria": qualquer lançamento; ``None`` é "Sem categoria"."""
    def gravar() -> dict:
        _lancamento(lancamento_id)
        codigo = _codigo_valido(categoria)
        return _responder(repo.classificar(lancamento_id, codigo, lembrar=lembrar),
                          sucesso="Categoria corrigida.", evento="correção de categoria do CNPJ")
    return como_dono(gravar)


def excluir_lancamento(lancamento_id: str) -> dict:
    """"🗑️ Excluir lançamento manual"."""
    def gravar() -> dict:
        if not _excluivel(_lancamento(lancamento_id)):
            raise PedidoInvalido("Só lançamento manual, ainda não conciliado com o "
                                 "extrato, pode ser excluído.")
        return _responder(repo.excluir(lancamento_id), sucesso="Lançamento excluído.",
                          evento="exclusão de lançamento do CNPJ")
    return como_dono(gravar)


# ─────────────────────────────────────────────────────────────────────────────
# Previstos
# ─────────────────────────────────────────────────────────────────────────────

def _previsto(lancamento_id: str) -> dict:
    x = next((x for x in repo.listar_lancamentos()
              if x["id"] == lancamento_id and x["status"] == "previsto"), None)
    if x is None:
        raise PedidoInvalido("Previsto não encontrado ou já baixado.")
    return x


def dar_baixa(*, lancamento_id: str, data_pagamento: date, valor_pago: float) -> dict:
    """"Dar baixa": o valor pago só substitui o previsto se for diferente."""
    valor_pago = _valor_valido(valor_pago)

    def gravar() -> dict:
        previsto = _previsto(lancamento_id)
        diferente = abs(valor_pago - abs(previsto["valor"])) >= TOLERANCIA_VALOR_PAGO
        return _responder(
            repo.dar_baixa(lancamento_id, data_pagamento, valor_pago if diferente else None),
            sucesso="Baixa feita.", evento="baixa de previsto do CNPJ")
    return como_dono(gravar)


def excluir_previsto(lancamento_id: str) -> dict:
    """"Excluir previsto"."""
    def gravar() -> dict:
        _previsto(lancamento_id)
        return _responder(repo.excluir(lancamento_id), sucesso="Previsto excluído.",
                          evento="exclusão de previsto do CNPJ")
    return como_dono(gravar)


# ─────────────────────────────────────────────────────────────────────────────
# Categorias da empresa e dados da empresa
# ─────────────────────────────────────────────────────────────────────────────

def _rodar(acao: Callable[[], tuple[bool, str]], *, sucesso: str, evento: str) -> dict:
    return como_dono(lambda: _responder(acao(), sucesso=sucesso, evento=evento))


def criar_categoria(*, nome: str, grupo: str) -> dict:
    nome_limpo = " ".join(nome.split())
    return _rodar(lambda: repo.criar_categoria(nome, grupo),
                  sucesso=f"Categoria \"{nome_limpo}\" criada.",
                  evento="criação de categoria do CNPJ")


def renomear_categoria(*, codigo: str, novo_nome: str) -> dict:
    return _rodar(lambda: repo.renomear_categoria(codigo, novo_nome),
                  sucesso="Categoria renomeada.", evento="renomeação de categoria do CNPJ")


def excluir_categoria(codigo: str) -> dict:
    return _rodar(lambda: repo.excluir_categoria(codigo),
                  sucesso="Categoria excluída.", evento="exclusão de categoria do CNPJ")


def salvar_empresa(*, cnpj: str, razao_social: str, anexo: str) -> dict:
    return _rodar(lambda: repo.salvar_empresa(cnpj, razao_social, anexo),
                  sucesso="Dados da empresa salvos.", evento="dados da empresa")
