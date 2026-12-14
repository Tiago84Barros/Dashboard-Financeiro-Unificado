"""🔁 Atualização de dados → 🏦 Extrato bancário, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha
``views/bank_statement_upload.py`` chamando as MESMAS funções:

* prévia (sem gravar) -> ``core.bank_statement_import.preview_bank_statement_pdf``;
* categorias e rótulos -> ``get_bank_statement_categories`` e
  ``rotulos_de_categoria`` (resolução pelo id, nunca pelo nome);
* edições da prévia -> ``core.bank_statement_import.aplicar_edicoes``;
* conciliação -> ``core.conciliacao_bancaria.preparar_conciliacao`` e
  ``conferencia_da_previa``;
* importar -> ``core.bank_statement_import.import_bank_statement_rows``;
* últimas conferências -> ``core.conciliacao_bancaria.ultimas_conferencias``.

O PDF é lido de novo no servidor a cada pedido: a tela manda o arquivo e as
edições, nunca as linhas prontas. Assim nada do que grava vem montado pelo
navegador. Os vínculos com lançamentos manuais chegam como índices e valem só
os que a própria conciliação propôs. Tudo roda como o dono deste computador
(``api.identidade``). Recusa do ambiente vira frase neutra, como no Streamlit.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import date
from typing import Any

from api.comum import proteger_logger
from api.configuracoes_importacao import (
    TAMANHO_MAXIMO,
    Indisponivel,
    PedidoInvalido,
    decodificar,
)
from api.identidade import como_dono
from core import bank_statement_import as extrato
from core import conciliacao_bancaria as conciliacao
from core.config import settings
from core.seguranca.segredos import mascarar

_log = logging.getLogger("api")
proteger_logger(_log)

ARQUIVO_INVALIDO = "O arquivo não chegou inteiro. Escolha o PDF de novo."
ARQUIVO_GRANDE = "O arquivo passa de 5 MB; um extrato em PDF costuma ter poucas centenas de KB."
BANCO_DESCONHECIDO = "Esse banco não está entre os modelos de extrato suportados."
FALHA_LEITURA = "Não foi possível ler o PDF do extrato. Confira se é o extrato exportado pelo banco."
FALHA_BANCO = "Não foi possível falar com o banco agora. Tente de novo em instantes."
FALHA_IMPORTACAO = "Não foi possível importar o extrato agora."
ARQUIVO_MUDOU = "O arquivo mudou desde a prévia. Gere a prévia de novo."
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
SEM_MOVIMENTO = "Nenhum movimento foi identificado neste PDF."
ESCANEADO = "O PDF parece ser escaneado ou uma imagem; não foi possível ler o texto."
MODO_MOCK = "A gravação está desabilitada neste ambiente; a prévia continua disponível."
SEM_CONCILIACAO = "Conciliação indisponível agora (sem banco conectado). A importação segue normal."

#: Quantos erros de leitura a tela mostra, como no Streamlit.
ERROS_PREVIA = 5

def _exigir_banco(banco: str) -> None:
    if banco not in extrato.SUPPORTED_BANKS:
        raise PedidoInvalido(BANCO_DESCONHECIDO)


def _iso(valor: Any) -> str | None:
    return valor.isoformat() if hasattr(valor, "isoformat") else None


def _ler(banco: str, nome: str, conteudo: str) -> dict:
    """PDF lido e classificado, sem gravar nada."""
    _exigir_banco(banco)
    dados = decodificar(conteudo, invalido=ARQUIVO_INVALIDO, grande=ARQUIVO_GRANDE)
    try:
        return como_dono(lambda: extrato.preview_bank_statement_pdf(dados, nome, banco=banco))
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("extrato: PDF ilegível (%s)", type(exc).__name__)
        raise PedidoInvalido(FALHA_LEITURA) from None


def _categorias() -> tuple[dict[str, dict], dict[str, str]]:
    try:
        categorias = como_dono(extrato.get_bank_statement_categories)
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("extrato: categorias indisponíveis (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None
    return extrato.rotulos_de_categoria(categorias)


def _erros(lido: dict) -> list[str]:
    return [mascarar(str(e), pessoais=True) for e in (lido.get("errors") or [])][:ERROS_PREVIA]


def _resumo(resumo: dict) -> dict:
    return {
        "movimentos": int(resumo.get("rows", 0)),
        "entradas": int(resumo.get("entradas", 0)),
        "saidas": int(resumo.get("saidas", 0)),
        "total_entradas": round(float(resumo.get("total_entradas") or 0.0), 2),
        "total_saidas": round(float(resumo.get("total_saidas") or 0.0), 2),
        "classificados": int(resumo.get("classificados", 0)),
        "pendentes": int(resumo.get("pendentes", 0)),
        "periodo_inicio": _iso(resumo.get("periodo_inicio")),
        "periodo_fim": _iso(resumo.get("periodo_fim")),
    }


def _saldo_detectado(lido: dict) -> dict:
    """Saldo final lido do PDF e a data que a tela sugere, como no Streamlit:
    a do saldo impresso ou, sem ela, a do último movimento."""
    final = (lido.get("saldos") or {}).get("final") or {}
    datas = [r["data_movimento"] for r in (lido.get("rows") or []) if r.get("data_movimento")]
    data = final.get("data") or (max(datas) if datas else None)
    valor = final.get("valor")
    return {"data": _iso(data), "valor": None if valor is None else round(float(valor), 2)}


def contexto() -> dict:
    """O que a tela precisa antes do arquivo: bancos, modo mock e conferências."""
    try:
        conferencias = como_dono(lambda: conciliacao.ultimas_conferencias(criar_tabelas=False))
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("extrato: conferências indisponíveis (%s)", type(exc).__name__)
        conferencias = None
    return {
        "bancos": list(extrato.SUPPORTED_BANKS),
        "mock": bool(settings.MOCK_MODE),
        "aviso_mock": MODO_MOCK if settings.MOCK_MODE else None,
        "tamanho_maximo": TAMANHO_MAXIMO,
        "conferencias": None if conferencias is None else [
            {
                "conta": str(c.get("conta") or ""),
                "data_saldo": _iso(c.get("data_saldo")),
                "saldo_extrato": round(float(c.get("saldo_extrato") or 0.0), 2),
                "saldo_app": round(float(c.get("saldo_app") or 0.0), 2),
                "diferenca": round(float(c.get("diferenca") or 0.0), 2),
                "fecha": bool(c.get("fecha")),
            }
            for c in conferencias
        ],
    }


def montar_previa(banco: str, nome: str, conteudo: str) -> dict:
    """Lê o PDF sem gravar nada e devolve as linhas para revisar."""
    lido = _ler(banco, nome, conteudo)
    rows = lido.get("rows") or []
    escaneado = bool((lido.get("diagnostics") or {}).get("scanned"))
    if not rows:
        erros = _erros(lido)
        # Como no Streamlit: os erros de leitura e o aviso de PDF escaneado.
        # Sem nenhum dos dois, a web diz que não achou movimento em vez de
        # deixar a tela em branco (mudança de layout listada no PR).
        return {
            "arquivo": nome,
            "linhas": [],
            "erros": erros,
            "aviso": ESCANEADO if escaneado else (None if erros else SEM_MOVIMENTO),
            "resumo": _resumo(lido.get("summary") or {}),
            "categorias": [],
            "saldo_detectado": {"data": None, "valor": None},
            "pode_importar": False,
        }
    cat_por_rotulo, rotulo_por_id = _categorias()
    return {
        "arquivo": nome,
        "linhas": [
            {
                "indice": i,
                "data": _iso(r.get("data_movimento")),
                "tipo_banco": str(r.get("tipo_original_banco") or "-"),
                "descricao": str(r.get("descricao_original") or ""),
                "direcao": str(r.get("direcao") or "saida"),
                "categoria": extrato.rotulo_da_linha(r, rotulo_por_id),
                "valor": round(float(r.get("valor") or 0.0), 2),
            }
            for i, r in enumerate(rows)
        ],
        "erros": _erros(lido),
        "aviso": None,
        "resumo": _resumo(lido.get("summary") or {}),
        "categorias": [extrato.ROTULO_PENDENTE, *cat_por_rotulo.keys()],
        "saldo_detectado": _saldo_detectado(lido),
        "pode_importar": not settings.MOCK_MODE,
    }


def _linhas_editadas(banco: str, nome: str, conteudo: str, edicoes: list[dict]) -> list[dict]:
    lido = _ler(banco, nome, conteudo)
    rows = lido.get("rows") or []
    if not rows or len(rows) != len(edicoes):
        raise PedidoInvalido(ARQUIVO_MUDOU)
    cat_por_rotulo, _ = _categorias()
    validas = {extrato.ROTULO_PENDENTE, *cat_por_rotulo.keys()}
    if any(str(e.get("categoria") or extrato.ROTULO_PENDENTE) not in validas for e in edicoes):
        raise PedidoInvalido(CATEGORIA_DESCONHECIDA)
    return extrato.aplicar_edicoes(rows, edicoes, cat_por_rotulo)


def _preparar(rows: list[dict], data_saldo: date | None, valor_saldo: float | None) -> dict:
    # Como no Streamlit: a data só vale para a conferência quando há saldo.
    data = data_saldo if valor_saldo is not None else None
    try:
        return como_dono(lambda: conciliacao.preparar_conciliacao(rows, data))
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("extrato: conciliação falhou (%s)", type(exc).__name__)
        return {"ok": False}


def _escolhidos(ctx: dict, vincular: list[int]) -> dict[int, str]:
    vinculos = ctx.get("vinculos") or {}
    if any(i not in vinculos for i in vincular):
        raise PedidoInvalido(VINCULO_DESCONHECIDO)
    return {i: str(vinculos[i]["transaction_id"]) for i in sorted(set(vincular))}


def _assinatura(vinculos: dict) -> str:
    """Resumo dos pares propostos (índice → lançamento), sem expor os ids.

    A tela devolve a assinatura que viu; a importação recalcula a conciliação
    e só grava se os pares forem os mesmos que a pessoa conferiu.
    """
    pares = sorted((int(i), str(v["transaction_id"])) for i, v in vinculos.items())
    return hashlib.sha256(json.dumps(pares).encode("utf-8")).hexdigest()[:32]


def _conferencia(conf: dict | None, data_saldo: date | None) -> dict | None:
    if conf is None:
        return None
    return {
        "data_saldo": _iso(data_saldo),
        "saldo_extrato": round(float(conf["saldo_extrato"]), 2),
        "saldo_app": round(float(conf["saldo_app"]), 2),
        "a_lancar": round(float(conf["a_lancar"]), 2),
        "saldo_projetado": round(float(conf["saldo_projetado"]), 2),
        "pendente": round(float(conf["pendente"]), 2),
        "diferenca": round(float(conf["diferenca"]), 2),
        "fecha": bool(conf["fecha"]),
        "explicada_por_pendentes": bool(conf["explicada_por_pendentes"]),
    }


def montar_conciliacao(
    banco: str,
    nome: str,
    conteudo: str,
    edicoes: list[dict],
    data_saldo: date | None,
    valor_saldo: float | None,
    desmarcar: list[int],
) -> dict:
    """Pares com lançamentos manuais e a conferência de saldo, sem gravar.

    Todo par proposto vem marcado, como as caixas do Streamlit, menos os
    índices de ``desmarcar``. Um índice que não tem mais par é ignorado: a
    edição de um valor pode desfazer o par sem que a tela saiba antes.
    """
    rows = _linhas_editadas(banco, nome, conteudo, edicoes)
    ctx = _preparar(rows, data_saldo, valor_saldo)
    if not ctx.get("ok"):
        return {"ok": False, "aviso": SEM_CONCILIACAO, "janela_dias": conciliacao.JANELA_DIAS}
    vinculos = ctx.get("vinculos") or {}
    marcados = sorted(set(vinculos) - set(desmarcar))
    escolhidos = _escolhidos(ctx, marcados)
    conf = conciliacao.conferencia_da_previa(rows, ctx, escolhidos, data_saldo, valor_saldo)
    return {
        "ok": True,
        "conta": str((ctx.get("conta") or {}).get("nome") or ""),
        "janela_dias": conciliacao.JANELA_DIAS,
        "ja_importados": sorted(int(i) for i in (ctx.get("ja_importados") or set())),
        "assinatura": _assinatura(vinculos),
        "vinculos": [
            {
                "indice": int(i),
                "data_movimento": _iso(rows[i].get("data_movimento")),
                "descricao_movimento": str(rows[i].get("descricao_original") or "-"),
                "valor_movimento": round(float(rows[i].get("valor") or 0.0), 2),
                "previsto": bool(v.get("previsto")),
                "data": _iso(v.get("data")),
                "descricao": str(v.get("descricao") or "(sem descrição)"),
                "forca": conciliacao.ROTULO_FORCA.get(str(v.get("forca")), ""),
                "marcado": i in escolhidos,
            }
            for i, v in sorted(vinculos.items())
        ],
        "conferencia": _conferencia(conf, data_saldo),
    }


def importar(
    banco: str,
    nome: str,
    conteudo: str,
    edicoes: list[dict],
    data_saldo: date | None,
    valor_saldo: float | None,
    vincular: list[int],
    assinatura: str | None,
) -> dict:
    """Grava o extrato com as edições e os vínculos marcados.

    ``assinatura`` é a da conciliação que a tela mostrou (``None`` quando ela
    não veio). Se a conciliação refeita agora propõe outros pares, nada é
    gravado: a pessoa confere de novo. Se ela não pode ser refeita, só segue
    quem não marcou par nenhum, como no Streamlit sem banco; quem marcou
    pares não importa sem eles, o que duplicaria os lançamentos manuais.
    """
    rows = _linhas_editadas(banco, nome, conteudo, edicoes)
    ctx = _preparar(rows, data_saldo, valor_saldo)
    saldo_extrato = None
    if not ctx.get("ok") and vincular:
        raise Indisponivel(SEM_REVALIDAR)
    if ctx.get("ok"):
        vista = assinatura if assinatura is not None else _assinatura({})
        if vista != _assinatura(ctx.get("vinculos") or {}):
            raise PedidoInvalido(CONCILIACAO_MUDOU)
        escolhidos = _escolhidos(ctx, vincular)
        for i, tx_id in escolhidos.items():
            rows[i]["vincular_transaction_id"] = tx_id
        conf = conciliacao.conferencia_da_previa(rows, ctx, escolhidos, data_saldo, valor_saldo)
        # Como no Streamlit: o saldo só fica guardado quando foi conferido.
        if conf is not None:
            saldo_extrato = {"data": data_saldo, "valor": float(valor_saldo)}
    try:
        r = como_dono(lambda: extrato.import_bank_statement_rows(
            rows, nome, banco=banco, saldo_extrato=saldo_extrato))
    except PermissionError:
        raise
    except Exception as exc:
        _log.warning("extrato: importação falhou (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None
    if r.get("ok"):
        return {"ok": True, "mensagem": str(r.get("message") or "Extrato importado.")}
    msg = str(r.get("message") or "")
    if r.get("errors") or msg in extrato.MENSAGENS_DO_USUARIO:
        return {"ok": False, "mensagem": mascarar(msg, pessoais=True)}
    _log.warning("extrato: importação recusada pelo ambiente")
    return {"ok": False, "mensagem": FALHA_IMPORTACAO}
