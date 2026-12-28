"""Chat da aba "Imóveis e dívidas": textos, chave da conversa, contexto e resposta.

O contexto leva tudo que o banco tem sobre os imóveis da pessoa (avaliação, dívida,
saldos gravados, pagamentos ligados e os ainda sem vínculo, anúncios parecidos), mais a conjuntura de
``core.contexto_mercado``. As somas saem prontas daqui: a LLM não soma lançamento.
Dado que falta é nomeado, nunca some nem vira zero.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from core import imoveis_dividas_quadro as qd
from core.chat_memory import conversation_key
from core.imoveis_dividas import Atualidade, Dado, Faixa
from core.llm_grounding import aviso_ancoragem

TITULO = "🤖 Converse sobre seus imóveis e dívidas (IA)"
PLACEHOLDER = "Pergunte sobre seus imóveis e dívidas…"
ESPERA = "Lendo seus imóveis e dívidas…"

AVISO = ("Só os imóveis cadastrados nesta aba. Estes valores não entram na carteira nem em outra "
         "conta do app e não são patrimônio total.")
SEM_PESQUISA = ("Não estão neste contexto: crescimento de preços da região, planos para os "
                "arredores e lotes já vendidos.")

_PAPEL = {"parcela": "Parcela", "condominio": "Condomínio", "iptu": "IPTU",
          "manutencao": "Manutenção"}
_ATUALIDADE = {"desatualizado": "DESATUALIZADO", "sem_data": "SEM DATA",
               "data_futura": "DATA FUTURA"}


#: O pagamento entrou sozinho na conta: a IA tem de poder dizer isso.
RECONHECIDO = " (ligado sozinho pelo app, pelo valor ou pela descrição)"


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
        linhas.append("Saldos, do mais antigo ao mais novo:")
    for s in historico:
        linhas += [_dado(f"Saldo em {s.referencia:%d/%m/%Y}", s.saldo_cheio),
                   _dado("  Parcela sem desconto", s.parcela_cheia),
                   _dado("  Parcelas restantes", s.restantes, escrever=lambda v: _br(v, 0))]
    return linhas


def _quitacao(q: qd.Quadro) -> list[str]:
    t = q.quitacao
    if t is None:
        return []
    if t.quitada:
        return ["- Dívida quitada."]
    linhas = [_dado("Parcelas que faltam para quitar", t.restantes, atualidade=q.atualidade_saldo,
                    escrever=lambda v: _br(v, 0))]
    if t.pagas is not None:
        linhas.append(f"- Parcelas pagas: {t.pagas} de {t.total}")
    if t.fim:
        linhas.append(f"- Mês previsto da última parcela: {t.fim:%m/%Y} (estimativa; uma parcela "
                      "por mês, sem antecipar nem atrasar)")
    return linhas


def _sem_registro(q: qd.Quadro) -> list[str]:
    """Mês sem pagamento ligado não prova que não foi pago."""
    return [f"- {_PAPEL[p]} sem pagamento ligado nos últimos 12 meses mostrados: "
            f"{', '.join(f'{m:%m/%Y}' for m in meses)} (pode ter sido pago e não ligado)"
            for p, meses in q.sem_registro.items()]


def _pagamentos(vinculos: Sequence[qd.Linha]) -> list[str]:
    """Total por tipo e cada pagamento. O estorno entra com sinal contrário."""
    if not vinculos:
        return ["Pagamentos ligados a este imóvel: nenhum."]
    linhas = ["Pagamentos ligados a este imóvel (valores são fato, vindos dos lançamentos; "
              "meses anteriores ao primeiro podem não estar ligados):"]
    if n := qd.ligados_pelo_app(vinculos):
        linhas.append(f"- {n} deles o app ligou sozinho: que são deste imóvel é estimativa, e "
                      "os totais abaixo os incluem")
    for papel in qd.PAPEIS:
        meus = sorted((v for v in vinculos if v["role"] == papel), key=lambda v: v["due_date"])
        if not meus:
            linhas.append(f"- {_PAPEL[papel]}: nenhum pagamento ligado")
            continue
        total = sum((-Decimal(v["amount"]) for v in meus), Decimal(0))
        linhas.append(f"- {_PAPEL[papel]}: {len(meus)} pagamento(s), total {_reais(total)}")
        linhas += [f"  - {v['due_date']:%d/%m/%Y}: {_reais(-Decimal(v['amount']))}"
                   f"{RECONHECIDO if v.get('automatico') else ''}" for v in meus]
    geral = sum((-Decimal(v["amount"]) for v in vinculos), Decimal(0))
    linhas.append(f"- Total de todos os pagamentos ligados: {_reais(geral)}")
    return linhas


def _anuncios(q: qd.Quadro) -> list[str]:
    if not q.anuncios:
        return ["Anúncios de lotes parecidos: nenhum gravado."]
    linhas = ["Anúncios de lotes à venda (PREÇO PEDIDO, não é preço de venda; só os do mesmo "
              "condomínio podem dar o valor de mercado; do menor para o maior preço por m²):"]
    for rotulo, proprio in (("no mesmo condomínio", True), ("em condomínios parecidos", False)):
        lista = [a for a in q.anuncios if a.proprio is proprio]
        faixa = qd.faixa_do_m2(lista)
        if faixa:
            linhas.append(f"- Preço pedido por m² {rotulo}: de {_reais(faixa[0])} a "
                          f"{_reais(faixa[1])}"
                          f"{' (inclui preço estimado)' if qd.tem_estimado(lista) else ''}")
    for a in q.anuncios:
        partes = [f"{_reais(a.preco)}{' (parcelado)' if a.parcelado else ''}",
                  "área FALTANDO" if a.area_m2 is None or a.preco_m2 is None
                  else f"{_br(a.area_m2, 2)} m², {_reais(a.preco_m2)} por m²"]
        origem = [a.confianca, _limpo(a.fonte), f"visto em {a.visto_em:%d/%m/%Y}",
                  f"anúncio de {a.data_da_fonte:%d/%m/%Y}" if a.data_da_fonte
                  else "anúncio sem data", _ATUALIDADE.get(a.atualidade)]
        nota = f" Nota: {_limpo(a.observacao)}" if a.observacao else ""
        onde = "mesmo condomínio" if a.proprio else "parecido"
        linhas.append(f"- {_limpo(a.nome)} ({onde}): {', '.join(partes)} "
                      f"[{'; '.join(o for o in origem if o)}]{nota}")
    return linhas


def _imovel(registro: qd.RegistroImovel, q: qd.Quadro) -> list[str]:
    valor, saldo = q.atualidade_avaliacao, q.atualidade_saldo
    taxa_alta = None if q.taxa.baixo == q.taxa.alto else q.taxa.alto
    mes = f" de {q.mes_do_custo:%m/%Y}" if q.mes_do_custo else ""
    linhas = [f"## Imóvel: {_limpo(q.nome)} ({q.tipo})",
              f"- Área: {_br(q.area_m2, 2)} m²" if q.area_m2 is not None else "- Área: FALTANDO",
              f"- Preço de compra: {_reais(q.preco_de_compra)}" if q.preco_de_compra is not None
              else "- Preço de compra: FALTANDO",
              f"- Data da compra: {q.comprado_em:%d/%m/%Y}" if q.comprado_em
              else "- Data da compra: FALTANDO",
              _faixa("Valor de mercado", q.valor, valor)]
    if q.avaliacao_nota:
        linhas.append(f"- Nota da avaliação: {_limpo(q.avaliacao_nota)}")
    linhas += [
        _dado("Saldo devedor", q.saldo, atualidade=saldo),
        _dado("Saldo com desconto para quitar", q.saldo_com_desconto, atualidade=saldo),
        _dado("Taxa de venda", q.taxa.baixo, taxa_alta, atualidade=q.atualidade_taxa),
        f"  - {q.taxa_base}",
        _faixa("Líquido estimado (sem descontar corretagem nem imposto)", q.liquido,
               q.atualidade_liquido),
        _dado(f"Custo mensal{mes}", q.custo),
        _dado(f"Parte do custo{mes} que virou patrimônio", q.patrimonio),
        _dado(f"Parte do custo{mes} que foi custo", q.foi_custo)]
    linhas += (_divida(registro) + _quitacao(q) + _pagamentos(registro.vinculos)
               + _sem_registro(q) + _anuncios(q))
    return linhas


def _soltos(soltos: Sequence[qd.Linha]) -> list[str]:
    """Só a contagem: gasto sem ligação é da vida da pessoa, não do imóvel, e a IA é externa.

    O que é do imóvel já entrou no registro, escolhido em Python."""
    if not soltos:
        return []
    return [f"Pagamentos recentes sem ligação com imóvel: {len(soltos)}. Por privacidade, data, "
            "valor e descrição não estão aqui. O app liga sozinho só a parcela e o "
            "condomínio que reconhece pelo valor ou pela descrição."]


def contexto(registros: Sequence[qd.RegistroImovel], soltos: Sequence[qd.Linha],
             hoje: date, avisos: Sequence[str] = ()) -> str:
    """O contexto completo de uma pergunta, com a conjuntura no fim."""
    from core.contexto_mercado import bloco_contexto_mercado

    linhas = [f"Data de hoje: {hoje:%d/%m/%Y}", AVISO, SEM_PESQUISA, *avisos]
    for r in registros:
        linhas += ["", *_imovel(r, qd.montar_quadro(r, hoje))]
    linhas += ["", *_soltos(soltos)]
    return "\n".join(linhas).rstrip() + "\n\n" + bloco_contexto_mercado()


# ── resposta ─────────────────────────────────────────────────────────────────

def responder(texto: str, historico: list[dict], pergunta: str) -> tuple[str, str]:
    """(resposta, aviso de número sem lastro no contexto)."""
    from core.llm_financeiro import chat_com_imoveis

    resposta = chat_com_imoveis(texto, historico, pergunta)
    return resposta, aviso_ancoragem(resposta, texto, pergunta)
