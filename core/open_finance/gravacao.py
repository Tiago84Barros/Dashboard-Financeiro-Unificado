"""Gravação do Open Finance: conta corrente entra pelo caminho do extrato.

Um movimento da conta corrente lido pela Pluggy é o mesmo fato que uma linha
do extrato em PDF. Por isso ele não ganha caminho próprio: vira a mesma linha
que o leitor do PDF produz e passa pelas mesmas peças --

- classificação com as categorias e as regras guardadas do dono
  (``classificar_com_regras_do_banco``);
- conciliação com o lançamento digitado à mão (``preparar_conciliacao``);
- gravação idempotente em ``bank_statement_movements`` e, se classificado,
  publicação em ``transactions`` com ``source='import'``
  (``import_bank_statement_rows``).

O que muda é a identidade. A linha leva ``id_externo`` (o id da transação na
Pluggy), e o hash sai dele, não do texto. A origem fica em
``bank_statement_movements.origem_arquivo = 'open_finance:pluggy'``.

Regras desta gravação, todas a favor de não contar duas vezes:

1. **Só conta corrente.** Cartão de crédito fica de fora: as telas do cartão
   reconhecem a fatura só por ``source='csv'``, e um lançamento de cartão
   gravado por aqui cairia no fluxo de caixa. Vem num passo próprio.
2. **Só movimento lançado** (``POSTED``). O pendente ainda pode mudar de valor
   ou sumir.
3. **Data de corte obrigatória**, posterior ao último extrato em PDF gravado.
   O hash do PDF sai do texto e o da Pluggy sai do id: os dois não se
   reconhecem, e a mesma saída entraria duas vezes.
4. **Par com lançamento manual não grava sozinho.** Se a conciliação acha um
   lançamento digitado que pode ser o mesmo movimento, a linha espera a
   conferência de uma pessoa. Gravar seria duplicar; vincular sem conferir
   seria adivinhar.
5. **Sem conciliação, nada grava.** Se ela não pode ser feita (banco fora,
   sem conta corrente), a regra 4 não pode ser cumprida.

O resumo devolvido traz só contagens. Descrição e valor não saem daqui.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from core.open_finance.resumo import data_local

logger = logging.getLogger(__name__)

ORIGEM = "open_finance:pluggy"
TIPOS_GRAVAVEIS = frozenset({"BANK"})
SEM_DESCRICAO = "Sem descrição"


class GravacaoRecusada(RuntimeError):
    """A gravação não pode seguir sem arriscar contar o mesmo gasto duas vezes."""


@dataclass
class ResultadoGravacao:
    """Contagens da gravação de uma conta. Nenhuma descrição, nenhum valor."""

    lidos: int = 0
    pendentes_no_banco: int = 0
    antes_do_corte: int = 0
    sem_data: int = 0
    ja_gravados: int = 0
    aguardando_conferencia: int = 0
    gravados: int = 0
    publicados: int = 0
    sem_categoria: int = 0
    duplicados: int = 0
    simulado: bool = True
    avisos: list[str] = field(default_factory=list)

    @property
    def candidatos(self) -> int:
        return self.lidos - self.pendentes_no_banco - self.antes_do_corte - self.sem_data


def movimento_de_transacao(tx: Mapping[str, Any], banco: str) -> dict | None:
    """Converte uma transação da Pluggy na linha do extrato. ``None`` sem data.

    O sinal vem do ``type`` (``DEBIT`` sai, ``CREDIT`` entra), não do sinal de
    ``amount``: é o campo que a Pluggy documenta para a direção.
    """
    from core.bank_statement_import import _infer_bank_type, _norm

    dia = data_local(tx.get("date"))
    if dia is None:
        return None
    bruto = abs(float(tx.get("amount") or 0.0))
    saida = str(tx.get("type") or "").upper() == "DEBIT"
    valor = round(-bruto if saida else bruto, 2)
    descricao = " ".join(str(tx.get("description") or "").split())[:500] or SEM_DESCRICAO
    return {
        "banco": banco,
        "conta": None,
        "data_movimento": dia,
        "data_lancamento": None,
        "tipo_original_banco": _infer_bank_type(descricao, valor),
        "descricao_original": descricao,
        "descricao_normalizada": _norm(descricao),
        "valor": valor,
        "direcao": "saida" if saida else "entrada",
        "categoria_id": None,
        "subcategoria_id": None,
        "categoria_sugerida_texto": None,
        "subcategoria_sugerida_texto": None,
        "status_classificacao": "pendente",
        "confianca_classificacao": 0.0,
        "origem_arquivo": ORIGEM,
        "id_externo": f"pluggy:{tx.get('id')}",
    }


def selecionar_movimentos(
    transacoes: Iterable[Mapping[str, Any]],
    banco: str,
    a_partir_de: date,
    resultado: ResultadoGravacao,
) -> list[dict]:
    """Filtra pelas regras 2 e 3 e converte. Conta o que ficou de fora."""
    linhas: list[dict] = []
    for tx in transacoes:
        resultado.lidos += 1
        if str(tx.get("status") or "").upper() == "PENDING":
            resultado.pendentes_no_banco += 1
            continue
        if not tx.get("id"):
            resultado.sem_data += 1
            continue
        linha = movimento_de_transacao(tx, banco)
        if linha is None:
            resultado.sem_data += 1
            continue
        if linha["data_movimento"] < a_partir_de:
            resultado.antes_do_corte += 1
            continue
        linhas.append(linha)
    return linhas


_SQL_ULTIMO_PDF = """
    SELECT MAX(data_movimento) AS ultimo
    FROM bank_statement_movements
    WHERE user_id = CAST(:uid AS uuid)
      AND COALESCE(origem_arquivo, '') NOT LIKE 'open_finance:%'
"""


def ultimo_extrato_pdf() -> date | None:
    """Data do último movimento gravado por extrato em PDF (ou outra origem)."""
    from sqlalchemy import text

    from core.bank_statement_import import _ensure_tables, _owner_id
    from core.database import get_engine

    engine = get_engine()
    if engine is None:
        raise GravacaoRecusada("Banco não configurado.")
    owner = _owner_id()
    with engine.begin() as conn:
        _ensure_tables(conn)
        linha = conn.execute(text(_SQL_ULTIMO_PDF), {"uid": owner}).fetchone()
    ultimo = getattr(linha, "ultimo", None) if linha else None
    if ultimo is None:
        return None
    return ultimo if isinstance(ultimo, date) else date.fromisoformat(str(ultimo)[:10])


def conferir_corte(a_partir_de: date, ultimo_pdf: date | None) -> None:
    """Regra 3: o corte tem de ficar depois do último extrato em PDF."""
    if ultimo_pdf is not None and a_partir_de <= ultimo_pdf:
        raise GravacaoRecusada(
            f"A data de corte ({a_partir_de:%d/%m/%Y}) precisa ser depois do último "
            f"extrato em PDF gravado ({ultimo_pdf:%d/%m/%Y}). Antes dela, o mesmo "
            "movimento entraria duas vezes."
        )


def gravar_conta_corrente(
    transacoes: Iterable[Mapping[str, Any]],
    *,
    banco: str,
    a_partir_de: date,
    gravar: bool = False,
    classificar=None,
    conciliar=None,
    importar=None,
) -> ResultadoGravacao:
    """Leva os movimentos de uma conta corrente ao Controle Financeiro.

    Com ``gravar=False`` (padrão) faz tudo menos a escrita: classifica,
    concilia e conta. As três peças entram por parâmetro só para o teste;
    em uso, são as do extrato.
    """
    from core import bank_statement_import as extrato
    from core import conciliacao_bancaria as conciliacao

    classificar = classificar or extrato.classificar_com_regras_do_banco
    conciliar = conciliar or conciliacao.preparar_conciliacao
    importar = importar or extrato.import_bank_statement_rows

    resultado = ResultadoGravacao(simulado=not gravar)
    linhas = selecionar_movimentos(transacoes, banco, a_partir_de, resultado)
    if not linhas:
        return resultado

    linhas = classificar(linhas, banco)
    ctx = conciliar(linhas)
    if not ctx.get("ok"):
        raise GravacaoRecusada(
            "A conciliação com os lançamentos manuais não pôde ser feita "
            "(banco fora do ar ou sem conta corrente). Nada foi gravado."
        )
    ja = set(ctx.get("ja_importados") or ())
    vinculos = ctx.get("vinculos") or {}
    a_gravar: list[dict] = []
    for i, linha in enumerate(linhas):
        if i in ja:
            resultado.ja_gravados += 1
        elif i in vinculos:
            resultado.aguardando_conferencia += 1
        else:
            a_gravar.append(linha)
    resultado.sem_categoria = sum(1 for linha in a_gravar if not linha.get("categoria_id"))

    if not gravar or not a_gravar:
        return resultado

    retorno = importar(a_gravar, ORIGEM, banco=banco)
    if not retorno.get("ok"):
        raise GravacaoRecusada(str(retorno.get("message") or "A gravação falhou."))
    resumo = retorno.get("summary") or {}
    resultado.gravados = int(resumo.get("inserted") or 0)
    resultado.publicados = int(resumo.get("published") or 0)
    resultado.duplicados = int(resumo.get("skipped") or 0)
    logger.info(
        "[open_finance] conta corrente: %s gravados, %s publicados, %s aguardando conferência",
        resultado.gravados, resultado.publicados, resultado.aguardando_conferencia,
    )
    return resultado


def formatar_resultado(resultado: ResultadoGravacao) -> str:
    """Uma linha de terminal, só com contagens."""
    verbo = "gravaria" if resultado.simulado else "gravou"
    partes = [
        f"  conta corrente: {resultado.lidos} lido(s)",
        f"{resultado.pendentes_no_banco} pendente(s) no banco",
        f"{resultado.antes_do_corte} antes do corte",
    ]
    if resultado.sem_data:
        partes.append(f"{resultado.sem_data} sem data ou id")
    partes += [
        f"{resultado.ja_gravados} já gravado(s)",
        f"{resultado.aguardando_conferencia} parecido(s) com lançamento manual, esperando conferência",
    ]
    if resultado.simulado:
        a_gravar = (resultado.candidatos - resultado.ja_gravados
                    - resultado.aguardando_conferencia)
        partes.append(f"{verbo} {a_gravar} ({resultado.sem_categoria} sem categoria, ficam pendentes)")
    else:
        partes.append(
            f"{verbo} {resultado.gravados}, publicou {resultado.publicados} no fluxo de caixa, "
            f"{resultado.duplicados} duplicado(s) ignorado(s)"
        )
    return "; ".join(partes)
