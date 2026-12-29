"""Aba "Imóveis e dívidas" de Investimentos: a leitura da versão web. A aba não grava.

As contas vêm de ``core/imoveis_dividas.py`` e o SQL de ``core/imoveis_dividas_banco.py``.
Aqui só se escolhe o que vai à tela: rótulo, selo, chave e aviso.
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, TypeVar

from api.comum import TelaIndisponivel
from api.identidade import como_dono
from core import casa_financiada as cf
from core import imoveis_dividas_banco as banco
from core import imoveis_dividas_quadro as qd
from core.config import settings
from core.database import get_engine
from core.imoveis_dividas import Dado, Faixa, ParteDoValor
from core.user_context import require_user

_log = logging.getLogger("api")
T = TypeVar("T")

AVISO = ("Esta aba mostra só os imóveis cadastrados aqui. Outros imóveis e dívidas ficam de fora, "
         "e o saldo da conta corrente no app pode estar errado. Não some estes valores ao patrimônio.")
AVISO_LIQUIDO = ("Valor de mercado menos o saldo devedor cheio e a taxa de venda. "
                 "Não desconta corretagem nem imposto.")
AVISO_ANUNCIOS = ("Preço pedido no anúncio não é preço de venda. Só os lotes do mesmo condomínio "
                  "podem entrar no valor de mercado do seu imóvel.")
AVISO_SEM_IPCA = "O IPCA não pôde ser lido agora. A parcela mais nova pode não aparecer ainda."
SEM_DONO = "Dono não configurado: defina OWNER_USER_ID no .env da API local e reinicie a API."
MSG_LEITURA = "os imóveis e dívidas não puderam ser lidos agora."
_NIVEL = {"fato": ("Fato", "positivo"), "estimativa": ("Estimativa", "info"),
          "faltando": ("Faltando", "alerta")}
_PAPEL = {"parcela": "Parcela", "condominio": "Condomínio", "iptu": "IPTU", "manutencao": "Manutenção"}

_TIPO = {"terreno": "Terreno", "casa": "Casa", "apartamento": "Apartamento",
         "comercial": "Imóvel comercial", "outro": "Outro imóvel"}
_PARTE = {"divida": "Dívida", "taxa": "Taxa de venda", "liquido": "Sobra",
          "coberto": "Valor do imóvel", "descoberto": "Falta para cobrir a dívida e a taxa",
          "patrimonio": "Virou patrimônio", "custo": "Foi custo"}


# ── leitura ──────────────────────────────────────────────────────────────────

def _num(valor: Decimal | None) -> float | None:
    return None if valor is None else float(valor)


def _numero(rotulo: str, baixo: Dado, alto: Dado | None = None, *, atualidade: str = "atual",
            nota: str | None = None, aviso: str | None = None) -> dict[str, Any]:
    """Um número da tela. ``alto`` só existe nas faixas; ausente nunca vira zero."""
    nivel, tom = _NIVEL[baixo.confianca]
    selo = " · ".join(p for p in (nivel, baixo.fonte, baixo.data and f"{baixo.data:%d/%m/%Y}") if p)
    ausente = baixo.valor is None
    faltam = ", ".join(baixo.faltam)
    return {
        "rotulo": rotulo, "baixo": _num(baixo.valor), "alto": _num(alto.valor) if alto else None,
        "tom": "negativo" if not ausente and baixo.valor < 0 else "texto",
        "selo": {"rotulo": selo, "tom": tom},
        "desatualizado": atualidade == "desatualizado" and not ausente,
        "falta": (f"Falta: {faltam}." if ausente else f"Não inclui: {faltam}.") if faltam else None,
        "nota": nota, "aviso": aviso}


def _faixa(rotulo: str, faixa: Faixa, **k: Any) -> dict[str, Any]:
    return _numero(rotulo, faixa.baixo, faixa.alto, **k)


def _partes(partes: Sequence[ParteDoValor]) -> list[dict[str, Any]]:
    return [{"chave": p.nome, "rotulo": _PARTE[p.nome], "valor": _num(p.valor),
             "pct": round(float(p.pct), 2)} for p in partes]


def _precos(q: qd.Quadro) -> list[dict[str, Any]]:
    """Uma barra por ponta da faixa. Vazia se falta dado: não há divisão a mostrar."""
    pontas = [(q.valor.baixo.valor, q.partes)]
    if q.valor.alto.valor != q.valor.baixo.valor:
        pontas.append((q.valor.alto.valor, q.partes_alto))
    if any(preco is None or not partes for preco, partes in pontas):
        return []
    # A largura compara as barras entre si: o preço maior tem a barra maior.
    totais = [sum(p.valor for p in partes) for _, partes in pontas]
    return [{"preco": _num(preco), "largura": round(float(total / max(totais) * 100), 2),
             "partes": _partes(partes)}
            for (preco, partes), total in zip(pontas, totais, strict=True)]


def _quitacao(q: qd.Quadro) -> dict[str, Any] | None:
    t = q.quitacao
    if t is None:
        return None
    if t.indice is None:
        aviso = "O índice de correção do contrato não foi informado. A conta não o inclui."
    elif t.indice == "nenhum":
        aviso = "O contrato não tem índice de correção."
    else:
        aviso = f"Cálculo sem a correção futura pelo {t.indice}, que também aumenta a parcela."
    return {
        **_numero("Falta para quitar", t.restantes, atualidade=q.atualidade_saldo),
        "quitada": t.quitada, "fim": t.fim and t.fim.isoformat(), "pagas": t.pagas, "total": t.total,
        "caminho": [{"mes": p.mes.isoformat(), "hoje": _num(p.parcela_de_hoje),
                     "juros": _num(p.com_juros)} for p in t.caminho],
        "aviso_caminho": aviso}


def _aviso_dos_ligados(n: int) -> str | None:
    """A tela diz quando a soma tem pagamento que ninguém confirmou ser do imóvel."""
    if not n:
        return None
    plural = "s" if n > 1 else ""
    return (f"Inclui {n} pagamento{plural} que o app ligou sozinho, pelo valor ou pela "
            "descrição.")


def _pagos(q: qd.Quadro) -> dict[str, Any]:
    """Mês sem registro vai nulo, nunca zero."""
    papeis = [p for p in qd.PAPEIS if any(p in m.valores for m in q.pagos)]
    return {
        "series": [{"chave": p, "nome": _PAPEL[p]} for p in papeis],
        "meses": [{"mes": m.mes.isoformat(), **{p: _num(m.valores.get(p)) for p in papeis}}
                  for m in q.pagos],
        "sem_registro": [f"{_PAPEL[p]}: {', '.join(f'{m:%m/%Y}' for m in meses)}"
                         for p, meses in q.sem_registro.items()],
        "aviso": _aviso_dos_ligados(q.ligados_pelo_app)}


def _anuncios(q: qd.Quadro) -> dict[str, Any] | None:
    """Os lotes à venda, no mesmo condomínio e nos parecidos. Nulo sem anúncio gravado."""
    if not q.anuncios:
        return None
    geral = qd.faixa_do_m2(q.anuncios)
    grupos = (("No mesmo condomínio", True), ("Em condomínios parecidos", False))
    faixas = []
    for rotulo, proprio in grupos:
        lista = [a for a in q.anuncios if a.proprio is proprio]
        faixas.append((rotulo, proprio, qd.faixa_do_m2(lista), qd.tem_estimado(lista)))
    return {
        "aviso": AVISO_ANUNCIOS,
        "faixas": [{"rotulo": rotulo, "proprio": proprio, "baixo": _num(f[0]), "alto": _num(f[1]),
                    "estimado": estimado} for rotulo, proprio, f, estimado in faixas if f],
        "itens": [{
            "chave": a.chave, "nome": a.nome, "proprio": a.proprio, "preco": _num(a.preco),
            "area_m2": _num(a.area_m2), "preco_m2": _num(a.preco_m2),
            "largura": (round(float(a.preco_m2 / geral[1] * 100), 2)
                        if geral and a.preco_m2 is not None else None),
            "parcelado": a.parcelado, "estimado": a.confianca == "estimativa", "fonte": a.fonte,
            # Só endereço de site vira link: outro esquema executaria na tela.
            "url": a.url if a.url and a.url.startswith(("https://", "http://")) else None,
            "visto_em": a.visto_em.isoformat(),
            "data_da_fonte": a.data_da_fonte and a.data_da_fonte.isoformat(),
            "desatualizado": a.atualidade == "desatualizado", "observacao": a.observacao}
            for a in q.anuncios]}


def _imovel(q: qd.Quadro) -> dict[str, Any]:
    saldo, valor = q.atualidade_saldo, q.atualidade_avaliacao
    # Sobre o preço de compra, a taxa é um valor só: "X a X" não é faixa.
    taxa_alta = None if q.taxa.baixo == q.taxa.alto else q.taxa.alto
    mes = f" de {q.mes_do_custo:%m/%Y}" if q.mes_do_custo else ""
    return {
        "id": q.id, "nome": q.nome, "tipo": _TIPO[q.tipo], "area_m2": _num(q.area_m2),
        "compra": None if q.preco_de_compra is None and q.comprado_em is None else {
            "preco": _num(q.preco_de_compra),
            "data": q.comprado_em and q.comprado_em.isoformat()},
        "tem_divida": q.tem_divida,
        "liquido": {**_faixa("Líquido estimado", q.liquido, atualidade=q.atualidade_liquido,
                             aviso=AVISO_LIQUIDO),
                    "detalhes": [_numero("Taxa de venda", q.taxa.baixo, taxa_alta,
                                         atualidade=q.atualidade_taxa, nota=q.taxa_base)]},
        "precos": _precos(q),
        "valor": {**_faixa("Valor de mercado", q.valor, atualidade=valor, nota=q.avaliacao_nota),
                  "detalhes": []},
        "saldo": {**_numero("Saldo devedor", q.saldo, atualidade=saldo),
                  "detalhes": [_numero("Com desconto para quitar", q.saldo_com_desconto,
                                       atualidade=saldo)]},
        "quitacao": _quitacao(q), "anuncios": _anuncios(q),
        "custo": {**_numero(f"Custo mensal{mes}", q.custo, atualidade=saldo),
                  "detalhes": [_numero("Virou patrimônio", q.patrimonio),
                               _numero("Foi custo", q.foi_custo)]},
        "destino": _partes(q.partes_custo), "pagos": _pagos(q),
        "saldos": [{"em": em.isoformat(), "valor": _num(v)} for em, v in q.saldos],
        "por_ano": [{"ano": a.ano, "pagas": a.pagas, "restantes": a.restantes}
                    for a in q.por_ano],
        "ja_pago": None if q.parcelas_ligadas is None else {
            "parcelas": q.parcelas_ligadas[0], "valor": _num(q.parcelas_ligadas[1])},
        "custo_partes": [{"chave": p, "nome": _PAPEL[p], "valor": _num(v)}
                         for p, v in q.custo_por_papel.items()]}


def _sem_detalhe(acao: Callable[[], T], mensagem: str = MSG_LEITURA) -> T:
    """A falha vira frase fixa; o log leva só a classe do erro."""
    try:
        return acao()
    except PermissionError:
        raise TelaIndisponivel(SEM_DONO) from None
    except TelaIndisponivel:
        raise
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário é fixa
        _log.warning("imóveis: leitura falhou (%s)", type(exc).__name__)
        raise TelaIndisponivel(mensagem) from None


@dataclass(frozen=True)
class Leitura:
    """O que o banco tem dos imóveis: a mesma leitura serve à tela e ao chat.

    ``registros`` já conta os pagamentos novos; ``soltos`` são os que ficaram sem imóvel.
    """
    registros: Sequence[qd.RegistroImovel] = ()
    soltos: Sequence[qd.Linha] = ()
    avisos: Sequence[str] = ()


def ler(hoje: date) -> Leitura:
    if settings.MOCK_MODE:  # sem imóvel, o bloco não aparece
        return Leitura()

    def do_banco() -> Leitura:
        user_id, engine = require_user(), get_engine()
        if engine is None:
            raise TelaIndisponivel(MSG_LEITURA)
        # A casa onde a pessoa mora fica no Controle Financeiro, não em Investimentos.
        registros, soltos = cf.separar(*banco.ler_registros(engine, user_id, hoje), moradia=False)
        ipca, avisos = {}, []
        if any(r.dividas for r in registros):
            try:
                ipca = banco.ipca_mensal()
            except Exception as exc:  # noqa: BLE001 - só a parcela nova depende dele
                _log.warning("imóveis: IPCA não lido (%s)", type(exc).__name__)
            if not ipca:
                avisos.append(AVISO_SEM_IPCA)
        return Leitura(*qd.com_pagamentos_novos(registros, soltos, ipca), avisos)
    return _sem_detalhe(lambda: como_dono(do_banco))


def montar(hoje: date) -> dict[str, Any]:
    def bloco() -> dict[str, Any]:
        lido = ler(hoje)
        return {"aviso": AVISO, "avisos": list(lido.avisos),
                "imoveis": [_imovel(qd.montar_quadro(r, hoje)) for r in lido.registros]}
    return _sem_detalhe(bloco)
