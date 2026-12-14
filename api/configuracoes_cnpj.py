"""🔁 Atualização de dados → 🏢 CNPJ (extrato da conta da empresa), na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha
``views/cnpj_upload.py`` chamando as MESMAS funções:

* leitura do arquivo -> ``core.pj.extratos.ler_extrato`` (OFX hoje);
* chaves já gravadas, regras e pares -> ``core.pj.repositorio.preparar_importacao``;
* categoria sugerida -> ``core.pj.plano_contas.sugerir_categoria``;
* conferência de saldo -> ``repositorio.saldo_calculado`` sobre
  ``relatorios.lancamentos_apos_importacao``;
* importar -> ``core.pj.repositorio.importar_extrato``.

O arquivo é lido de novo no servidor a cada pedido: a tela manda o arquivo, a
categoria escolhida para cada movimento novo e os pares marcados, nunca as
linhas prontas. Os movimentos são indicados pela posição no arquivo, e os
pares valem só os que a própria conciliação propôs. A importação refaz a
conciliação e só grava se os pares forem os que a pessoa conferiu
(``assinatura``). Tudo roda como o dono deste computador (``api.identidade``).
"""
from __future__ import annotations

import hashlib
import json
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
from core.conciliacao_bancaria import ROTULO_FORCA
from core.config import settings
from core.pj import relatorios
from core.pj import repositorio as repo
from core.pj.extratos import extensoes_aceitas, ler_extrato
from core.pj.plano_contas import SEM_CATEGORIA, PlanoDeContas, sugerir_categoria
from core.seguranca.segredos import mascarar

_log = logging.getLogger("api")
proteger_logger(_log)

ARQUIVO_INVALIDO = "O arquivo não chegou inteiro. Escolha o extrato de novo."
ARQUIVO_GRANDE = "O arquivo passa de 5 MB; um extrato em OFX costuma ter poucas dezenas de KB."
FALHA_LEITURA = "Não foi possível ler o extrato. Confira se é o OFX exportado pelo banco."
FALHA_BANCO = "Não foi possível falar com o banco agora. Tente de novo em instantes."
FALHA_IMPORTACAO = "Não foi possível importar o extrato agora."
MODO_MOCK = "A gravação está desabilitada neste ambiente; a prévia continua disponível."
ARQUIVO_MUDOU = (
    "Os movimentos novos deste arquivo mudaram desde a prévia. Gere a prévia de novo."
)
CATEGORIA_DESCONHECIDA = "Essa categoria não está entre as oferecidas na prévia."
VINCULO_DESCONHECIDO = "Esse vínculo não está entre os pares propostos pela conciliação."
CONCILIACAO_MUDOU = (
    "Os lançamentos do app mudaram desde a conferência dos pares. "
    "Confira os pares de novo antes de importar."
)
SEM_REVALIDAR = (
    "Não foi possível conferir de novo os pares marcados. "
    "Nada foi gravado; tente importar em instantes."
)
SEM_SALDO_PARA_GRAVAR = "O arquivo não trouxe movimento novo nem saldo final; não há o que gravar."
MENSAGEM_SEM_BANCO = "Banco não configurado ou sessão sem dono."


def _iso(valor: Any) -> str | None:
    return valor.isoformat() if hasattr(valor, "isoformat") else None


def _ler(nome: str, conteudo: str):
    dados = decodificar(conteudo, invalido=ARQUIVO_INVALIDO, grande=ARQUIVO_GRANDE)
    try:
        return ler_extrato(dados, nome)
    except Exception as exc:
        _log.warning("cnpj: extrato ilegível (%s)", type(exc).__name__)
        raise PedidoInvalido(FALHA_LEITURA) from None


def _do_banco(funcao, rotulo: str):
    """Chama o repositório como o dono; falha do banco vira 503 neutro."""
    try:
        return como_dono(funcao)
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("cnpj: %s indisponível (%s)", rotulo, type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None


def _preparar(movimentos: list[dict]) -> dict:
    return _do_banco(lambda: repo.preparar_importacao(movimentos), "preparação")


def _plano() -> PlanoDeContas:
    return _do_banco(repo.plano_de_contas, "plano de contas")


def _novos(movimentos: list[dict], ctx: dict) -> list[int]:
    """Posições no arquivo dos movimentos que ainda não foram gravados."""
    ja = ctx.get("ja_importadas") or set()
    return [i for i, m in enumerate(movimentos) if m["chave"] not in ja]


def _assinatura(vinculos: dict) -> str:
    """Resumo dos pares propostos (posição → lançamento), sem expor os ids."""
    pares = sorted((int(i), str(v["transaction_id"])) for i, v in vinculos.items())
    return hashlib.sha256(json.dumps(pares).encode("utf-8")).hexdigest()[:32]


def _escolhidos(vinculos: dict, vincular: list[int]) -> dict[int, str]:
    if any(i not in vinculos for i in vincular):
        raise PedidoInvalido(VINCULO_DESCONHECIDO)
    return {i: str(vinculos[i]["transaction_id"]) for i in sorted(set(vincular))}


def _saldo_final(extrato) -> dict | None:
    saldo = extrato.saldo_final
    if not saldo or saldo.get("data") is None or saldo.get("valor") is None:
        return None
    return saldo


def _conferencia(extrato, movimentos: list[dict], novos_idx: list[int],
                 escolhidos: dict[int, str]) -> dict:
    """Conferência de saldo como no Streamlit (``_conferencia_de_saldo``)."""
    saldo = _saldo_final(extrato)
    if saldo is None:
        return {"tipo": "sem_saldo", "data": None, "saldo_banco": None,
                "saldo_app": None, "diferenca": None, "fecha": None}
    empresa = _do_banco(repo.obter_empresa, "empresa")
    base = {"data": _iso(saldo["data"]), "saldo_banco": round(float(saldo["valor"]), 2)}
    if not empresa or empresa.get("saldo_inicial") is None:
        return {"tipo": "primeiro", **base, "saldo_app": None, "diferenca": None, "fecha": None}
    novos = [movimentos[i] for i in novos_idx]
    posicao = {i: k for k, i in enumerate(novos_idx)}
    lancs = _do_banco(repo.listar_lancamentos, "lançamentos")
    hipoteticos = relatorios.lancamentos_apos_importacao(
        lancs, novos, {posicao[i]: tid for i, tid in escolhidos.items() if i in posicao})
    projetado = repo.saldo_calculado(empresa, hipoteticos, saldo["data"]) or 0.0
    dif = round(float(saldo["valor"]) - projetado, 2)
    return {"tipo": "comparada", **base, "saldo_app": round(float(projetado), 2),
            "diferenca": dif, "fecha": abs(dif) < 0.01}


def contexto() -> dict:
    """O que a tela precisa antes do arquivo: formatos aceitos e modo mock."""
    return {
        "extensoes": extensoes_aceitas(),
        "mock": bool(settings.MOCK_MODE),
        "aviso_mock": MODO_MOCK if settings.MOCK_MODE else None,
        "tamanho_maximo": TAMANHO_MAXIMO,
    }


def montar_previa(nome: str, conteudo: str) -> dict:
    """Lê o arquivo sem gravar nada: movimentos novos e a categoria sugerida."""
    extrato = _ler(nome, conteudo)
    avisos = [mascarar(str(a), pessoais=True) for a in extrato.avisos]
    movimentos = extrato.movimentos
    vazio = {
        "arquivo": nome, "formato": extrato.formato, "banco": None, "conta": None,
        "movimentos": 0, "periodo_inicio": None, "periodo_fim": None, "avisos": avisos,
        "ja_importados": 0, "linhas": [], "categorias": [], "tem_saldo": False,
        "pode_importar": False,
    }
    if not movimentos:
        return vazio
    ctx = _preparar(movimentos)
    plano = _plano()
    regras = ctx.get("regras") or {}
    datas = [m["data"] for m in movimentos]
    novos_idx = _novos(movimentos, ctx)
    tem_saldo = _saldo_final(extrato) is not None
    return {
        **vazio,
        "banco": str(extrato.banco) if extrato.banco else None,
        "conta": str(extrato.conta) if extrato.conta else None,
        "movimentos": len(movimentos),
        "periodo_inicio": _iso(min(datas)),
        "periodo_fim": _iso(max(datas)),
        "ja_importados": len(movimentos) - len(novos_idx),
        "linhas": [
            {
                "indice": i,
                "data": _iso(movimentos[i]["data"]),
                "descricao": str(movimentos[i].get("descricao") or ""),
                "valor": round(float(movimentos[i]["valor"]), 2),
                "categoria": plano.rotulo(sugerir_categoria(movimentos[i], regras, plano)),
            }
            for i in novos_idx
        ],
        "categorias": [SEM_CATEGORIA, *plano.nomes()],
        "tem_saldo": tem_saldo,
        "pode_importar": not settings.MOCK_MODE and (bool(novos_idx) or tem_saldo),
    }


def montar_conciliacao(nome: str, conteudo: str, desmarcar: list[int]) -> dict:
    """Pares com lançamentos manuais e a conferência de saldo, sem gravar.

    Todo par proposto vem marcado, como as caixas do Streamlit, menos as
    posições de ``desmarcar``; uma posição que não tem par é ignorada.
    """
    extrato = _ler(nome, conteudo)
    movimentos = extrato.movimentos
    if not movimentos:
        return {"ok": False, "assinatura": _assinatura({}), "vinculos": [],
                "conferencia": _conferencia(extrato, [], [], {})}
    ctx = _preparar(movimentos)
    novos_idx = _novos(movimentos, ctx)
    vinculos = {i: v for i, v in (ctx.get("vinculos") or {}).items() if i in novos_idx}
    escolhidos = _escolhidos(vinculos, sorted(set(vinculos) - set(desmarcar)))
    return {
        "ok": bool(ctx.get("ok")),
        "assinatura": _assinatura(vinculos),
        "vinculos": [
            {
                "indice": int(i),
                "data_movimento": _iso(movimentos[i]["data"]),
                "descricao_movimento": str(movimentos[i].get("descricao") or "-"),
                "valor_movimento": round(float(movimentos[i]["valor"]), 2),
                "previsto": bool(v.get("previsto")),
                "data": _iso(v.get("data")),
                "descricao": str(v.get("descricao") or "(sem descrição)"),
                "forca": ROTULO_FORCA.get(str(v.get("forca")), ""),
                "marcado": i in escolhidos,
            }
            for i, v in sorted(vinculos.items())
        ],
        "conferencia": _conferencia(extrato, movimentos, novos_idx, escolhidos),
    }


def importar(
    nome: str,
    conteudo: str,
    categorias: list[dict],
    vincular: list[int],
    assinatura: str | None,
) -> dict:
    """Grava os movimentos novos com a categoria escolhida e os pares marcados.

    ``categorias``: ``{"indice", "categoria"}`` para cada movimento novo que a
    prévia mostrou. Se o conjunto de movimentos novos mudou (outra importação
    gravou parte deles), nada é gravado. Sem movimento novo, grava só o saldo
    do extrato, como o botão "Gravar o saldo do extrato" do Streamlit.
    """
    extrato = _ler(nome, conteudo)
    movimentos = extrato.movimentos
    saldo = _saldo_final(extrato)
    if not movimentos:
        raise PedidoInvalido(ARQUIVO_MUDOU)
    ctx = _preparar(movimentos)
    novos_idx = _novos(movimentos, ctx)
    escolha = {int(c["indice"]): str(c["categoria"]) for c in categorias}
    if len(escolha) != len(categorias) or set(escolha) != set(novos_idx):
        raise PedidoInvalido(ARQUIVO_MUDOU)
    if not novos_idx and saldo is None:
        raise PedidoInvalido(SEM_SALDO_PARA_GRAVAR)
    plano = _plano()
    if any(nome_cat not in {SEM_CATEGORIA, *plano.nomes()} for nome_cat in escolha.values()):
        raise PedidoInvalido(CATEGORIA_DESCONHECIDA)
    if not ctx.get("ok") and vincular:
        raise Indisponivel(SEM_REVALIDAR)
    vinculos = {i: v for i, v in (ctx.get("vinculos") or {}).items() if i in novos_idx}
    escolhidos: dict[int, str] = {}
    if ctx.get("ok"):
        vista = assinatura if assinatura is not None else _assinatura({})
        if vista != _assinatura(vinculos):
            raise PedidoInvalido(CONCILIACAO_MUDOU)
        escolhidos = _escolhidos(vinculos, vincular)
    por_nome = plano.codigo_por_nome()
    finais = []
    for i in novos_idx:
        codigo = por_nome.get(escolha[i])
        item = {**movimentos[i], "categoria": codigo if codigo in plano.por_codigo else None}
        if i in escolhidos:
            item["vincular_id"] = escolhidos[i]
        finais.append(item)
    try:
        r = como_dono(lambda: repo.importar_extrato(finais, nome, saldo))
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("cnpj: importação falhou (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None
    if r.get("ok"):
        return {"ok": True, "mensagem": str(r.get("message") or "Extrato importado.")}
    msg = str(r.get("message") or "")
    if msg == MENSAGEM_SEM_BANCO:
        return {"ok": False, "mensagem": msg}
    _log.warning("cnpj: importação recusada pelo ambiente")
    return {"ok": False, "mensagem": FALHA_IMPORTACAO}
