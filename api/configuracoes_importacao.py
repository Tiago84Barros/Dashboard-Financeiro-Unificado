"""🔁 Atualização de dados → 💳 Fatura do cartão, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha
``views/credit_card_invoice_upload.py`` chamando as MESMAS funções:

* contas do tipo cartão -> ``core.controle.get_contas_cartao_credito``;
* prévia (sem gravar) -> ``core.controle.parse_fatura_cartao_csv`` e o resumo
  de ``core.fatura_cartao_previa``;
* importar -> ``core.controle.importar_fatura_cartao_csv`` (deduplica e trava
  a mesma fatura contra dois cliques);
* corrigir pagamentos -> ``core.controle.corrigir_classificacao_pagamentos_fatura``;
* limpar a fatura -> ``core.controle.limpar_transacoes_cartao``, só com
  ``confirmar: true`` (apaga lançamentos e não tem volta).

Tudo roda como o dono deste computador (``api.identidade``). A conta escolhida
tem de estar entre as que a tela ofereceu; o arquivo chega em base64, com teto
de tamanho. Recusa do ambiente (modo mock, banco ou dono não configurado) vira
frase neutra, como no Streamlit; o texto técnico fica fora da resposta.
"""
from __future__ import annotations

import base64
import binascii
import logging
from datetime import date

from api.comum import proteger_logger
from api.identidade import como_dono
from core import controle
from core import fatura_cartao_previa as previa

_log = logging.getLogger("api")
proteger_logger(_log)

#: Teto do arquivo: uma fatura de cartão em CSV tem poucos KB.
TAMANHO_MAXIMO = 5 * 1024 * 1024

FALHA_IMPORTACAO = "Não foi possível importar a fatura agora."
FALHA_LEITURA = "Não foi possível ler o CSV da fatura. Confira se é o modelo exportado pelo banco."
FALHA_BANCO = "Não foi possível falar com o banco agora. Tente de novo em instantes."
SEM_CONTA = "Cadastre uma conta do tipo cartão de crédito antes de importar."
CONTA_DESCONHECIDA = "Essa conta não está entre os cartões de crédito cadastrados."
ARQUIVO_INVALIDO = "O arquivo não chegou inteiro. Escolha o CSV de novo."
ARQUIVO_GRANDE = "O arquivo passa de 5 MB; uma fatura em CSV costuma ter poucos KB."
ARQUIVO_VAZIO = "O arquivo está vazio."


class PedidoInvalido(ValueError):
    """O pedido não cabe na tela (conta que ela não ofereceu, arquivo inválido)."""


class Indisponivel(RuntimeError):
    """O banco não respondeu."""


def decodificar(
    conteudo: str,
    *,
    invalido: str = ARQUIVO_INVALIDO,
    grande: str = ARQUIVO_GRANDE,
) -> bytes:
    """Bytes do arquivo que chegou em base64, com teto de ``TAMANHO_MAXIMO``.

    ``invalido`` e ``grande`` são os recados da tela que chama (CSV da fatura,
    PDF do extrato).
    """
    try:
        dados = base64.b64decode(conteudo, validate=True)
    except (binascii.Error, ValueError):
        raise PedidoInvalido(invalido) from None
    if not dados:
        raise PedidoInvalido(ARQUIVO_VAZIO)
    if len(dados) > TAMANHO_MAXIMO:
        raise PedidoInvalido(grande)
    return dados


def _contas() -> list[dict]:
    # Sem dono configurado, PermissionError sobe: a rota devolve 503 com o
    # recado, como na aba Geral.
    contas = como_dono(controle.get_contas_cartao_credito)
    return [{"id": str(c["id"]), "nome": str(c["nome"])} for c in contas]


def _exigir_conta(conta: str) -> None:
    contas = _contas()
    if not contas:
        raise PedidoInvalido(SEM_CONTA)
    if conta not in {c["id"] for c in contas}:
        raise PedidoInvalido(CONTA_DESCONHECIDA)


def montar_fatura(hoje: date | None = None) -> dict:
    """O que a tela precisa antes do arquivo: os cartões e o vencimento padrão."""
    contas = _contas()
    return {
        "contas": contas,
        "aviso_sem_conta": None if contas else SEM_CONTA,
        "vencimento_padrao": previa.inferir_vencimento(None, hoje).isoformat(),
        "linhas_previa": previa.LINHAS_PREVIA,
        "tamanho_maximo": TAMANHO_MAXIMO,
    }


def _linha(r: dict) -> dict:
    return {
        "linha": int(r["line_no"]),
        "compra": r["purchase_date"].isoformat(),
        "vencimento": r["due_date"].isoformat(),
        "final": r["card_final"],
        "categoria": r["category"],
        "descricao": r["description_raw"],
        "parcela": r["installment_label"],
        "tipo": "despesa" if r["type"] == "expense" else "crédito",
        "valor": float(r["value_brl"]),
    }


def montar_previa(nome: str, conteudo: str, vencimento: date | None) -> dict:
    """Lê o CSV sem gravar nada. Sem vencimento, usa o do nome do arquivo."""
    dados = decodificar(conteudo)
    venc = vencimento or previa.inferir_vencimento(nome)
    try:
        lido = controle.parse_fatura_cartao_csv(dados, venc)
    except Exception as exc:
        _log.warning("fatura: CSV ilegível (%s)", type(exc).__name__)
        raise PedidoInvalido(FALHA_LEITURA) from None
    rows = lido.get("rows") or []
    erros = [str(e) for e in (lido.get("errors") or [])]
    cartoes = sorted({str(r.get("card_final")) for r in rows if r.get("card_final")})
    return {
        "arquivo": nome,
        "vencimento": venc.isoformat(),
        "vencimento_do_nome": previa.inferir_vencimento(nome).isoformat(),
        "total_linhas": len(rows),
        "linhas": [_linha(r) for r in rows[:previa.LINHAS_PREVIA]],
        "erros": erros[:previa.ERROS_PREVIA],
        "erros_extra": max(0, len(erros) - previa.ERROS_PREVIA),
        "resumo": previa.resumo_previa(rows),
        "parceladas": sum(1 for r in rows if int(r.get("installment_total") or 1) > 1),
        "cartoes": cartoes,
        "pode_importar": bool(rows) and not erros,
    }


def importar(conteudo: str, vencimento: date, conta: str) -> dict:
    dados = decodificar(conteudo)
    _exigir_conta(conta)
    try:
        r = como_dono(lambda: controle.importar_fatura_cartao_csv(dados, vencimento, conta))
    except Exception as exc:
        _log.warning("fatura: importação falhou (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_BANCO) from None
    if r.get("ok"):
        resumo = r.get("summary") or {}
        inseridos = int(resumo.get("inserted", 0))
        ignorados = int(resumo.get("skipped", 0))
        return {
            "ok": True,
            "mensagem": (f"Fatura importada: {inseridos} novo(s) lançamento(s), "
                         f"{ignorados} duplicado(s) ignorado(s)."),
            "inseridos": inseridos,
            "ignorados": ignorados,
        }
    msg = str(r.get("message") or "Falha ao importar fatura.")
    if previa.falha_de_ambiente(msg):
        _log.warning("fatura: importação recusada por configuração do ambiente")
        return {"ok": False, "mensagem": FALHA_IMPORTACAO}
    return {"ok": False, "mensagem": msg}


def corrigir_pagamentos(conta: str) -> dict:
    _exigir_conta(conta)
    n = como_dono(lambda: controle.corrigir_classificacao_pagamentos_fatura(conta))
    if n:
        return {"ok": True, "corrigidos": n,
                "mensagem": f"✅ {n} pagamento(s) de fatura reclassificado(s) corretamente."}
    return {"ok": True, "corrigidos": 0,
            "mensagem": "Nenhum lançamento incorreto encontrado — dados já estão corretos."}


def limpar(conta: str, vencimento: date) -> dict:
    _exigir_conta(conta)
    n = como_dono(lambda: controle.limpar_transacoes_cartao(conta, vencimento))
    if n:
        return {"ok": True, "apagados": n,
                "mensagem": (f"✅ {n} lançamento(s) apagado(s). "
                             "Agora clique em Importar fatura para reimportar.")}
    return {"ok": True, "apagados": 0, "mensagem": "Nenhum lançamento encontrado para esta fatura."}
