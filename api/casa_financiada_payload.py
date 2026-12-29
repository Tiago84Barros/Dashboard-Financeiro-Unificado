"""Aba "Casa financiada" do Controle Financeiro: a leitura da versão web. A aba não grava.

Mostra só o imóvel cadastrado como moradia. As contas vêm de ``core/casa_financiada.py``;
aqui só se escolhe o que vai à tela. Os demais imóveis ficam em Investimentos.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from api.comum import TelaIndisponivel
from api.identidade import como_dono
from api.imoveis_dividas_payload import (
    _PAPEL,
    _TIPO,
    _aviso_dos_ligados,
    _faixa,
    _num,
    _numero,
    _sem_detalhe,
)
from core import bcb_sgs
from core import casa_financiada as cf
from core import imoveis_dividas_banco as banco
from core import imoveis_dividas_quadro as qd
from core.config import settings
from core.database import get_engine
from core.user_context import require_user

_log = logging.getLogger("api")

AVISO = ("Acompanha o financiamento da casa onde você mora. Ela não entra nos investimentos, e "
         "estes valores não se somam às outras contas do app.")
AVISO_SEM_TR = ("A TR, o índice que corrige a dívida, não pôde ser lida agora. "
                "O saldo mostrado não tem essa correção.")
AVISO_OUTROS = "Seguro e tarifa são o que sobra do valor pago depois do abatimento e dos juros."
AVISO_JA_FEITO = ("Conta desde a primeira parcela que abate a dívida. Os juros do tempo de obra "
                  "ficam de fora; a correção pela TR conta desde a assinatura.")
MSG_LEITURA = "o financiamento da casa não pôde ser lido agora."


@dataclass(frozen=True)
class Leitura:
    """A mesma leitura serve à tela e ao chat. ``registros`` já conta os pagamentos novos."""
    registros: Sequence[qd.RegistroImovel] = ()
    soltos: Sequence[qd.Linha] = ()
    tr: Mapping[date, Decimal] = field(default_factory=dict)
    avisos: Sequence[str] = ()


def _ler_tr(registros: Sequence[qd.RegistroImovel], hoje: date) -> tuple[dict[date, Decimal], list[str]]:
    inicios = [d["start_date"] for r in registros for d in r.dividas
               if cf.e_sac(d) and d.get("index_code") == "TR" and d.get("start_date")]
    if not inicios:
        return {}, []
    try:
        tr = bcb_sgs.tr_mensal(min(inicios), hoje)
    except Exception as exc:  # noqa: BLE001 - só a correção do saldo depende dela
        _log.warning("casa financiada: TR não lida (%s)", type(exc).__name__)
        tr = {}
    return tr, [] if tr else [AVISO_SEM_TR]


def ler(hoje: date) -> Leitura:
    if settings.MOCK_MODE:
        return Leitura()

    def do_banco() -> Leitura:
        user_id, engine = require_user(), get_engine()
        if engine is None:
            raise TelaIndisponivel(MSG_LEITURA)
        registros, soltos = cf.separar(*banco.ler_registros(engine, user_id, hoje), moradia=True)
        tr, avisos = _ler_tr(registros, hoje)
        return Leitura(*cf.com_pagamentos_novos(registros, soltos, tr, hoje), tr, avisos)
    return _sem_detalhe(lambda: como_dono(do_banco), MSG_LEITURA)


# ── tela ─────────────────────────────────────────────────────────────────────

def meses_por_extenso(datas: Sequence[date]) -> str:
    """``02/2024 a 07/2024 e 10/2025``: meses seguidos viram um intervalo só."""
    grupos: list[list[date]] = []
    for d in sorted(datas):
        if grupos and cf.mesmo_dia(grupos[-1][-1].replace(day=1), 1) == d.replace(day=1):
            grupos[-1].append(d)
        else:
            grupos.append([d])
    textos = [f"{g[0]:%m/%Y}" if len(g) == 1 else f"{g[0]:%m/%Y} a {g[-1]:%m/%Y}" for g in grupos]
    return " e ".join(p for p in (", ".join(textos[:-1]), *textos[-1:]) if p)


def lembretes(casa: cf.CasaFinanciada) -> list[str]:
    """O que o banco não fecha sozinho e a pessoa pode conferir."""
    saida = []
    if casa.a_lancar:
        saida.append(f"Falta lançar a parcela de {meses_por_extenso(casa.a_lancar)}.")
    if casa.sem_pagamento:
        saida.append(f"Sem pagamento lançado em {meses_por_extenso(casa.sem_pagamento)}. "
                     "A conta considera essas parcelas pagas.")
    if casa.abaixo_do_calculado:
        saida.append(f"O valor lançado em {meses_por_extenso(casa.abaixo_do_calculado)} é menor que "
                     "a parcela calculada. Confira o lançamento.")
    if casa.sem_tr and len(casa.sem_tr) < len(casa.saldos):
        saida.append(f"Sem a TR de {meses_por_extenso(casa.sem_tr)}: "
                     "esses meses ficaram sem correção.")
    return [*saida, *casa.avisos]


def _pagos(casa: cf.CasaFinanciada) -> dict[str, Any]:
    """Mês sem registro vai nulo, nunca zero."""
    papeis = [p for p in qd.PAPEIS if any(p in valores for _, valores in casa.pagos)]
    return {"series": [{"chave": p, "nome": _PAPEL[p]} for p in papeis],
            "meses": [{"mes": mes.isoformat(), **{p: _num(valores.get(p)) for p in papeis}}
                      for mes, valores in casa.pagos],
            "sem_registro": [], "aviso": _aviso_dos_ligados(casa.ligados_pelo_app)}


def _partes(casa: cf.CasaFinanciada) -> list[dict[str, Any]]:
    """Quanto do valor da casa ainda é dívida. Uma linha por ponta da faixa."""
    saldo = casa.saldo.valor
    pontas = dict.fromkeys(p.valor for p in (casa.valor.baixo, casa.valor.alto))
    if saldo is None or any(v is None or v <= saldo for v in pontas):
        return []
    return [{"valor": _num(v), "divida": _num(saldo), "sua": _num(v - saldo)} for v in pontas]


def _casa(registro: qd.RegistroImovel, casa: cf.CasaFinanciada) -> dict[str, Any]:
    faltam = casa.restantes.valor
    mes = f" de {casa.custo_mes:%m/%Y}" if casa.custo_mes else ""
    abatido, financiado = casa.abatido.valor, casa.financiado.valor
    alto = None if casa.valor.alto.valor == casa.valor.baixo.valor else casa.valor.alto
    preco = casa.comprado_por.valor
    return {
        "id": casa.imovel["id"], "nome": casa.imovel["name"], "tipo": _TIPO[casa.imovel["kind"]],
        "area_m2": _num(casa.imovel.get("area_m2")),
        "compra": None if preco is None and casa.comprado_em is None else {
            "preco": _num(preco), "data": casa.comprado_em and casa.comprado_em.isoformat()},
        "saldo": _numero("Saldo devedor", casa.saldo),
        "restantes": {**_numero("Falta para quitar", casa.restantes),
                      "fim": casa.fim and casa.fim.isoformat(), "total": casa.total,
                      "pagas": (None if faltam is None or casa.total is None
                                else casa.total - int(faltam))},
        "custo": {**_numero(f"Custo mensal{mes}", casa.custo), "detalhes": []},
        "custo_partes": [{"chave": p, "nome": _PAPEL[p], "valor": _num(v)}
                         for p, v, _ in casa.custo_partes],
        "destino": [],
        "abatido": {**_numero("Dívida já abatida", casa.abatido),
                    "pct": (round(float(abatido / financiado * 100), 2)
                            if abatido is not None and financiado else None)},
        "financiado": _numero("Valor financiado", casa.financiado),
        "saldos": [{"em": em.isoformat(), "valor": _num(v), "previsto": previsto}
                   for em, v, previsto in casa.saldos],
        "parcelas": [{"em": p.vencimento.isoformat(), "amortizacao": _num(p.amortizacao),
                      "juros": _num(p.juros), "outros": _num(p.outros), "pago": _num(p.pago)}
                     for p in casa.parcelas],
        "aviso_parcelas": AVISO_OUTROS,
        "ja_feito": None if casa.juros_pagos is None else {
            "abatido": _num(abatido), "juros": _num(casa.juros_pagos),
            "correcao": _num(casa.correcao), "aviso": AVISO_JA_FEITO},
        "por_ano": [{"ano": a.ano, "juros": _num(a.juros), "amortizacao": _num(a.amortizacao),
                     "previsto": a.previsto} for a in casa.por_ano],
        "pagos": _pagos(casa),
        "valor": (_numero("Valor da casa", casa.valor.baixo, atualidade=casa.atualidade_valor)
                  if alto is None else _faixa("Valor da casa", casa.valor,
                                              atualidade=casa.atualidade_valor)),
        "partes": _partes(casa), "lembretes": lembretes(casa)}


def montar(hoje: date) -> dict[str, Any]:
    def bloco() -> dict[str, Any]:
        lido = ler(hoje)
        return {"aviso": AVISO, "avisos": list(lido.avisos),
                "casas": [_casa(r, cf.montar_casa(r, lido.tr, hoje)) for r in lido.registros]}
    return _sem_detalhe(bloco, MSG_LEITURA)
