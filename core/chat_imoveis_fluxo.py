"""Chat da aba "Imóveis e dívidas": textos, chave da conversa, contexto e resposta.

O contexto leva tudo que o banco tem sobre os imóveis da pessoa (avaliação, dívida,
saldos gravados, pagamentos ligados e os ainda sem vínculo), mais a conjuntura de
``core.contexto_mercado``. As somas saem prontas daqui: a LLM não soma lançamento.
Dado que falta é nomeado, nunca some nem vira zero.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal

from core import imoveis_dividas_quadro as qd
from core.chat_memory import conversation_key
from core.imoveis_dividas import Atualidade, Dado, Faixa
from core.llm_grounding import aviso_ancoragem

TITULO = "🤖 Converse sobre seus imóveis e dívidas (IA)"
INTRO = ("Pergunte sobre o valor, a dívida, os pagamentos e o custo por mês. A IA lê o que está "
         "nesta aba, a economia e as notícias, e diz quando falta algum dado.")
SUGESTOES = [
    "Quanto já paguei em parcelas e em condomínio?",
    "O que falta informar para saber quanto sobra para mim?",
    "Como os pagamentos mudaram de um mês para o outro?",
    "Como a inflação e os juros de hoje afetam este financiamento?",
]
PLACEHOLDER = "Pergunte sobre seus imóveis e dívidas…"
ESPERA = "Lendo seus imóveis e dívidas…"

AVISO = ("Só os imóveis cadastrados nesta aba. Estes valores não entram na carteira nem em outra "
         "conta do app e não são patrimônio total.")
SEM_PESQUISA = ("Não estão no banco: ofertas por plataforma de venda, crescimento de preços da "
                "região, planos para os arredores e lotes já vendidos.")

#: Pagamentos sem vínculo que entram no contexto, do mais novo para o mais antigo.
MAX_SOLTOS = 80
_PAPEL = {"parcela": "Parcela", "condominio": "Condomínio", "iptu": "IPTU",
          "manutencao": "Manutenção"}
_ATUALIDADE = {"desatualizado": "DESATUALIZADO", "sem_data": "SEM DATA",
               "data_futura": "DATA FUTURA"}


def chave() -> str:
    """Uma conversa só por pessoa: valor novo no imóvel não apaga o que já foi dito."""
    return conversation_key("imoveis_dividas", "aba")


# ── contexto ─────────────────────────────────────────────────────────────────

def _br(valor: Decimal | int, casas: int) -> str:
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def _reais(valor: Decimal) -> str:
    return f"-R$ {_br(-valor, 2)}" if valor < 0 else f"R$ {_br(valor, 2)}"


def _pct(valor: Decimal) -> str:
    return f"{_br(valor, 4).rstrip('0').rstrip(',')}%"


def _limpo(texto: object) -> str:
    """Texto livre numa linha só, para não se passar por seção do contexto."""
    return " ".join(str(texto or "").split())[:200]


def _dado(rotulo: str, baixo: Dado, alto: Dado | None = None, *, atualidade: Atualidade = "atual",
          escrever=_reais) -> str:
    faltam = ", ".join(baixo.faltam)
    if baixo.valor is None:
        return f"- {rotulo}: FALTANDO ({faltam})"
    valor = escrever(baixo.valor)
    if alto is not None and alto.valor is not None:
        valor = f"de {valor} a {escrever(alto.valor)}"
    origem = [baixo.confianca, _limpo(baixo.fonte), baixo.data and f"{baixo.data:%d/%m/%Y}",
              _ATUALIDADE.get(atualidade),
              faltam and f"não inclui: {faltam}"]
    return f"- {rotulo}: {valor} [{'; '.join(o for o in origem if o)}]"


def _faixa(rotulo: str, faixa: Faixa, atualidade: Atualidade) -> str:
    return _dado(rotulo, faixa.baixo, faixa.alto, atualidade=atualidade)


def _divida(registro: qd.RegistroImovel) -> list[str]:
    divida, falta = qd.divida_do_imovel(registro.dividas)
    if divida is None:
        return [f"Dívida: FALTANDO ({falta}). Sem isso não há saldo, juros, índice, número de "
                "parcelas nem desconto."]
    c = qd.condicoes_da_divida(divida)
    defasagem = "" if c.defasagem_meses is None else f", com {c.defasagem_meses} mês(es) de defasagem"
    linhas = ["Condições da dívida:",
              _dado("Juros por mês", c.taxa_mensal_pct, escrever=_pct),
              f"- Índice de correção: {_limpo(c.indice)}{defasagem}" if c.indice
              else "- Índice de correção: FALTANDO",
              _dado("Desconto por pagar em dia", c.desconto_pct, escrever=_pct)]
    historico = sorted(qd.historico_da_divida(registro.saldos, divida["id"]),
                       key=lambda s: s.referencia)
    if historico:
        linhas.append("Saldos gravados, do mais antigo ao mais novo:")
    for s in historico:
        linhas += [_dado(f"Saldo em {s.referencia:%d/%m/%Y}", s.saldo_cheio),
                   _dado("  Parcela sem desconto", s.parcela_cheia),
                   _dado("  Parcelas restantes", s.restantes, escrever=lambda v: _br(v, 0))]
    return linhas


def _pagamentos(vinculos: Sequence[qd.Linha]) -> list[str]:
    """Total por tipo e cada pagamento. O estorno entra com sinal contrário."""
    if not vinculos:
        return ["Pagamentos ligados a este imóvel: nenhum."]
    linhas = ["Pagamentos ligados a este imóvel (fato, vindos dos lançamentos; meses anteriores "
              "ao primeiro podem não estar ligados):"]
    for papel in qd.PAPEIS:
        meus = sorted((v for v in vinculos if v["role"] == papel), key=lambda v: v["due_date"])
        if not meus:
            linhas.append(f"- {_PAPEL[papel]}: nenhum pagamento ligado")
            continue
        total = sum((-Decimal(v["amount"]) for v in meus), Decimal(0))
        linhas.append(f"- {_PAPEL[papel]}: {len(meus)} pagamento(s), total {_reais(total)}")
        linhas += [f"  - {v['due_date']:%d/%m/%Y}: {_reais(-Decimal(v['amount']))}" for v in meus]
    geral = sum((-Decimal(v["amount"]) for v in vinculos), Decimal(0))
    linhas.append(f"- Total de todos os pagamentos ligados: {_reais(geral)}")
    return linhas


def _imovel(registro: qd.RegistroImovel, q: qd.Quadro) -> list[str]:
    valor, saldo = q.atualidade_avaliacao, q.atualidade_saldo
    derivado: Atualidade = "desatualizado" if "desatualizado" in (valor, saldo) else "atual"
    mes = f" de {q.mes_do_custo:%m/%Y}" if q.mes_do_custo else ""
    linhas = [f"## Imóvel: {_limpo(q.nome)} ({q.tipo})",
              f"- Área: {_br(q.area_m2, 2)} m²" if q.area_m2 is not None else "- Área: FALTANDO",
              _faixa("Valor de mercado", q.valor, valor)]
    if q.avaliacao_nota:
        linhas.append(f"- Nota da avaliação: {_limpo(q.avaliacao_nota)}")
    linhas += [
        _dado("Saldo devedor", q.saldo, atualidade=saldo),
        _dado("Saldo com desconto para quitar", q.saldo_com_desconto, atualidade=saldo),
        _faixa("Taxa de venda", q.taxa, valor),
        _faixa("Líquido estimado (sem descontar corretagem nem imposto)", q.liquido, derivado),
        _dado(f"Custo mensal{mes}", q.custo),
        _dado(f"Parte do custo{mes} que virou patrimônio", q.patrimonio),
        _dado(f"Parte do custo{mes} que foi custo", q.foi_custo)]
    linhas += _divida(registro) + _pagamentos(registro.vinculos)
    if q.sugestoes:
        linhas.append("Pagamentos que parecem deste imóvel, AINDA NÃO CONFIRMADOS:")
        linhas += [f"- {s.data:%d/%m/%Y}: {_reais(s.valor)}, {_limpo(s.descricao)} "
                   f"(talvez {_PAPEL[s.papel].lower()})" for s in q.sugestoes]
    return linhas


def _soltos(soltos: Sequence[qd.Linha]) -> list[str]:
    if not soltos:
        return []
    corte = f" Mostrando os {MAX_SOLTOS} mais novos de {len(soltos)}." if len(soltos) > MAX_SOLTOS else ""
    return ["## Outros pagamentos recentes da pessoa, SEM ligação com imóvel",
            "A maioria não tem relação com os imóveis. Servem só para achar um pagamento que "
            f"faltou ligar.{corte}",
            *(f"- {s['due_date']:%d/%m/%Y}: {_reais(-Decimal(s['amount']))}, "
              f"{_limpo(s['description']) or 'sem descrição'}" for s in soltos[:MAX_SOLTOS])]


def contexto(registros: Sequence[qd.RegistroImovel], soltos: Sequence[qd.Linha],
             ipca: Mapping[date, Decimal], hoje: date, avisos: Sequence[str] = ()) -> str:
    """O contexto completo de uma pergunta, com a conjuntura no fim."""
    from core.contexto_mercado import bloco_contexto_mercado

    linhas = [f"Data de hoje: {hoje:%d/%m/%Y}", AVISO, SEM_PESQUISA, *avisos]
    for r in registros:
        linhas += ["", *_imovel(r, qd.montar_quadro(r, soltos, ipca, hoje))]
    linhas += ["", *_soltos(soltos)]
    return "\n".join(linhas).rstrip() + "\n\n" + bloco_contexto_mercado()


# ── resposta ─────────────────────────────────────────────────────────────────

def responder(texto: str, historico: list[dict], pergunta: str) -> tuple[str, str]:
    """(resposta, aviso de número sem lastro no contexto)."""
    from core.llm_financeiro import chat_com_imoveis

    resposta = chat_com_imoveis(texto, historico, pergunta)
    return resposta, aviso_ancoragem(resposta, texto, pergunta)
