"""Proventos de renda da B3: a resposta mais nova da brapi como fonte da soma anual.

``market.dividends`` e unica por (ticker, event_date, tipo, valor) e o upsert
nao apaga. Quando a brapi corrige a data de pagamento, a linha antiga fica ao
lado da nova, e a soma crua por ano conta o mesmo provento duas vezes -- ou o
conta no ano errado, quando a correcao atravessa a virada do ano. Medido em
29/10/2026 no armazem local contra a resposta mais nova arquivada em
``market.brapi_raw_payloads``: a soma crua batia em 65,6% dos ticker-anos, e a
melhor regra de leitura em 86,1%.

Por isso o card de dividendos, o grafico, a serie da LLM, o adaptador de FII
e o DY do valuation leem o arquivo publicado a partir dessa resposta, e o
banco so entra para o ticker que o arquivo nao cobre.

Tickers e valores aqui sao sinteticos.
"""
from __future__ import annotations

import gzip
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from core import proventos_b3 as pb
from core.dividend_types import renda_por_evento, soma_por_ano

ROOT = Path(__file__).resolve().parents[1]


def _item(rate, ex, pay, label="DIVIDENDO", remarks=""):
    """Uma linha de ``cashDividends`` no formato da brapi."""
    return {"rate": rate, "label": label, "remarks": remarks,
            "lastDatePrior": f"{ex}T00:00:00.000Z" if ex else None,
            "paymentDate": f"{pay}T00:00:00.000Z" if pay else None}


def _foto(ticker, itens, quando=datetime(2026, 10, 20, 3, tzinfo=timezone.utc)):
    """Uma tupla como ``SQL_FOTOS`` devolve."""
    return (ticker, quando, ticker, {"cashDividends": itens})


FOTO_A = _foto("AAAA3", [
    _item(0.5, "2024-03-10", "2024-04-15"),
    _item(0.5, "2024-03-10", "2024-04-15"),               # a mesma linha repetida
    _item(0.3, "2024-03-10", "2024-04-15"),               # outra declaracao, mesmo dia
    _item(0.2, "2024-03-10", "2024-04-15", label="JCP"),  # outro tipo, mesmo dia
    _item(1.0, "2024-05-02", "2024-05-20", label="AMORTIZAÇÃO"),
    _item(0.4, "2024-08-25", "2024-09-12"),               # calendario real
    _item(0.4, "2024-09-01", "2024-09-01"),               # a safra colapsada dele
    _item(0.1, "2023-12-28", None),                       # sem pagamento informado
])


def _anos(df, ticker):
    sel = df[df["ticker"] == ticker]
    return {int(a): round(float(t), 6) for a, t in zip(sel["ano"], sel["total"])}


def _linha_banco(ticker, amount, ex, pay, criado="2026-07-01", tipo="DIVIDENDO"):
    ex_d = pd.Timestamp(ex)
    pay_d = pd.Timestamp(pay) if pay else pd.NaT
    return {"ticker": ticker, "type": tipo, "amount": amount, "ex_date": ex_d,
            "payment_date": pay_d, "event_date": pay_d if pay else ex_d,
            "created_at": pd.Timestamp(criado, tz="UTC")}


# --------------------------------------------------------------------------
# a foto vira eventos
# --------------------------------------------------------------------------

def test_foto_so_renda_sem_copia_e_com_declaracoes_distintas():
    ev = pb.eventos_das_fotos([FOTO_A])

    assert list(ev.columns) == list(pb.COLUNAS)
    assert "AMORTIZAÇÃO" not in set(ev["type"])
    # a linha repetida conta uma vez; valor e tipo diferentes no mesmo dia somam
    abril = ev[ev["event_date"] == pd.Timestamp("2024-04-15")]
    assert sorted(abril["amount"]) == [0.2, 0.3, 0.5]
    # a safra colapsada sai porque o mes tem o calendario real
    setembro = ev[ev["event_date"].dt.month == 9]
    assert list(setembro["payment_date"]) == [pd.Timestamp("2024-09-12")]
    # sem pagamento, o evento cai na data-ex
    assert pd.Timestamp("2023-12-28") in set(ev["event_date"])

    assert _anos(soma_por_ano(ev), "AAAA3") == {2023: 0.1, 2024: 1.4}


def test_foto_vazia_devolve_quadro_com_as_colunas():
    ev = pb.eventos_das_fotos([_foto("AAAA3", [])])
    assert ev.empty and list(ev.columns) == list(pb.COLUNAS)


def test_foto_com_ticker_minusculo_sai_em_maiusculas():
    ev = pb.eventos_das_fotos([_foto("aaaa3", [_item(0.5, "2024-03-10", "2024-04-15")])])
    assert set(ev["ticker"]) == {"AAAA3"}


# --------------------------------------------------------------------------
# a regra de leitura do banco, para quem a foto nao cobre
# --------------------------------------------------------------------------

def test_revisao_da_data_de_pagamento_conta_uma_vez_e_fica_a_mais_nova():
    """A brapi corrigiu o pagamento de 28/12 para 10/01: a soma crua contava o
    provento em 2024 E em 2025."""
    df = pd.DataFrame([
        _linha_banco("BBBB4", 0.5, "2024-12-10", "2024-12-28", criado="2026-07-01"),
        _linha_banco("BBBB4", 0.5, "2024-12-10", "2025-01-10", criado="2026-08-01"),
    ])
    ev = renda_por_evento(df)
    assert len(ev) == 1
    assert ev["payment_date"].iloc[0] == pd.Timestamp("2025-01-10")
    assert _anos(soma_por_ano(ev), "BBBB4") == {2025: 0.5}


def test_parcelas_da_mesma_declaracao_somam():
    df = pd.DataFrame([
        _linha_banco("BBBB4", 0.5, "2024-03-10", "2024-06-15"),
        _linha_banco("BBBB4", 0.5, "2024-03-10", "2024-12-15"),
    ])
    assert len(renda_por_evento(df)) == 2


def test_linha_sem_pagamento_se_junta_a_uma_parcela_so():
    df = pd.DataFrame([
        _linha_banco("BBBB4", 0.5, "2024-03-10", "2024-06-15"),
        _linha_banco("BBBB4", 0.5, "2024-03-10", "2024-12-15"),
        _linha_banco("BBBB4", 0.5, "2024-03-10", None),
    ])
    ev = renda_por_evento(df)
    assert len(ev) == 2
    assert ev["payment_date"].notna().all()


def test_linha_sem_pagamento_e_sem_gemea_fica():
    df = pd.DataFrame([_linha_banco("BBBB4", 0.5, "2024-03-10", None)])
    ev = renda_por_evento(df)
    assert len(ev) == 1 and ev["event_date"].iloc[0] == pd.Timestamp("2024-03-10")


def test_valores_distintos_na_mesma_data_somam():
    df = pd.DataFrame([
        _linha_banco("BBBB4", 0.5, "2024-03-10", "2024-04-15"),
        _linha_banco("BBBB4", 0.3, "2024-03-10", "2024-04-15"),
    ])
    assert sorted(renda_por_evento(df)["amount"]) == [0.3, 0.5]


def test_faixa_encadeada_nao_funde_valores_a_mais_de_0_1_por_cento():
    """1,0000 -> 1,0009 -> 1,0018 cai numa faixa so, porque cada vizinho fica a
    0,1% do anterior. O par das pontas, nas mesmas datas, fica a 0,18% e e
    outra declaracao; a do meio, de outro ano, nao o torna o mesmo provento."""
    df = pd.DataFrame([
        _linha_banco("BBBB4", 1.0000, "2024-03-10", "2024-04-15"),
        _linha_banco("BBBB4", 1.0018, "2024-03-10", "2024-04-15"),
        _linha_banco("BBBB4", 1.0009, "2022-03-10", "2022-04-15"),
    ])
    ev = renda_por_evento(df)
    assert sorted(ev["amount"]) == [1.0, 1.0009, 1.0018]


def test_linha_sem_pagamento_nao_se_junta_por_faixa_encadeada():
    df = pd.DataFrame([
        _linha_banco("BBBB4", 1.0000, "2024-03-10", "2024-04-15"),
        _linha_banco("BBBB4", 1.0018, "2024-03-10", None),
        _linha_banco("BBBB4", 1.0009, "2022-03-10", "2022-04-15"),
        _linha_banco("BBBB4", 2.0000, "2023-03-10", None),
        _linha_banco("BBBB4", 2.0036, "2023-03-10", None),
        _linha_banco("BBBB4", 2.0018, "2021-03-10", "2021-04-15"),
    ])
    assert sorted(renda_por_evento(df)["amount"]) == [1.0, 1.0009, 1.0018,
                                                      2.0, 2.0018, 2.0036]


def test_regra_de_leitura_aceita_quadro_sem_created_at():
    df = pd.DataFrame([
        _linha_banco("BBBB4", 0.5, "2024-12-10", "2024-12-28"),
        _linha_banco("BBBB4", 0.5, "2024-12-10", "2025-01-10"),
    ]).drop(columns="created_at")
    assert len(renda_por_evento(df)) == 1


def test_soma_por_ano_pela_coluna_pedida_e_sem_a_data_fica_de_fora():
    ev = pd.DataFrame({
        "ticker": ["BBBB4", "BBBB4"], "amount": [0.5, 0.2],
        "ex_date": [pd.Timestamp("2023-12-20"), pd.NaT],
        "event_date": [pd.Timestamp("2024-01-10"), pd.Timestamp("2024-02-10")],
    })
    assert _anos(soma_por_ano(ev), "BBBB4") == {2024: 0.7}
    assert _anos(soma_por_ano(ev, data="ex_date"), "BBBB4") == {2023: 0.5}
    assert list(soma_por_ano(ev.iloc[0:0]).columns) == ["ticker", "ano", "total"]


# --------------------------------------------------------------------------
# a leitura: arquivo para quem ele cobre, banco para o resto
# --------------------------------------------------------------------------

PUBLICADO = {"por_ticker": {
    "AAAA3": {"foto_em": "2026-10-20", "anos": {"2023": 0.1, "2024": 1.4}},
    "CCCC11": {"foto_em": "2026-10-20", "anos": {}},
}}


@pytest.fixture
def banco(monkeypatch):
    import core.market_read as mr

    chamadas: list[dict] = []
    linhas = [
        _linha_banco("BBBB4", 0.5, "2024-12-10", "2024-12-28", criado="2026-07-01"),
        _linha_banco("BBBB4", 0.5, "2024-12-10", "2025-01-10", criado="2026-08-01"),
        _linha_banco("AAAA3", 9.9, "2024-03-10", "2024-04-15"),
    ]

    def _q(sql, params=None, engine=None):
        chamadas.append({"sql": sql, "params": dict(params or {})})
        pedidos = set((params or {}).get("tks") or [])
        return pd.DataFrame([r for r in linhas if r["ticker"] in pedidos])

    monkeypatch.setattr(mr, "_q", _q)
    return chamadas


def test_ticker_coberto_sai_do_arquivo_e_o_resto_do_banco(monkeypatch, banco):
    monkeypatch.setattr(pb, "carregar", lambda: PUBLICADO)

    out = pb.renda_anual(["AAAA3.SA", "bbbb4", None, ""])

    assert _anos(out, "AAAA3") == {2023: 0.1, 2024: 1.4}  # nada do 9,9 do banco
    assert _anos(out, "BBBB4") == {2025: 0.5}
    assert [c["params"]["tks"] for c in banco] == [["BBBB4"]]
    assert out.attrs["fonte"] == f"{pb.FONTE_ARQUIVO} + {pb.FONTE_BANCO}"
    assert "load_error" not in out.attrs


def test_coberto_sem_renda_nao_consulta_o_banco(monkeypatch, banco):
    """Cobertura vazia e a fonte dizendo que nao houve renda; o banco traria
    de volta a copia que o arquivo existe para nao ter."""
    monkeypatch.setattr(pb, "carregar", lambda: PUBLICADO)

    out = pb.renda_anual(["CCCC11"])

    assert out.empty and list(out.columns) == ["ticker", "ano", "total"]
    assert banco == []
    assert out.attrs["fonte"] == pb.FONTE_ARQUIVO


def test_sem_arquivo_tudo_vem_do_banco_pela_regra_de_leitura(banco):
    # o conftest ja troca `carregar` por um arquivo ausente
    out = pb.renda_anual(["BBBB4"])
    assert _anos(out, "BBBB4") == {2025: 0.5}
    assert out.attrs["fonte"] == pb.FONTE_BANCO


def test_falha_do_banco_chega_no_attrs(monkeypatch):
    import core.market_read as mr

    def _q(sql, params=None, engine=None):
        frame = pd.DataFrame()
        frame.attrs["load_error"] = "query_failed"
        return frame

    monkeypatch.setattr(mr, "_q", _q)
    monkeypatch.setattr(pb, "carregar", lambda: PUBLICADO)

    out = pb.renda_anual(["AAAA3", "BBBB4"])

    assert _anos(out, "AAAA3") == {2023: 0.1, 2024: 1.4}
    assert out.attrs["load_error"] == "query_failed"


def test_load_dividendos_anuais_carrega_a_fonte_para_o_rotulo(monkeypatch, banco):
    import core.market_read as mr

    monkeypatch.setattr(pb, "carregar", lambda: PUBLICADO)
    mr.load_dividendos_anuais.clear()
    try:
        out = mr.load_dividendos_anuais("AAAA3")
    finally:
        mr.load_dividendos_anuais.clear()

    assert list(out["Dividendos"]) == [0.1, 1.4]
    assert list(out["Data"]) == [pd.Timestamp("2023-12-31"), pd.Timestamp("2024-12-31")]
    assert out.attrs["fonte"] == pb.FONTE_ARQUIVO
    assert out.attrs["foto_em"] == {"AAAA3": "2026-10-20"}


def test_exercicio_no_ano_civil_aberto_fica_sem_total_de_proventos(monkeypatch):
    """O exercício encerrado fora de dezembro já tem demonstração do ano civil
    em curso; a soma de proventos desse ano é parcial e não vira o total."""
    import datetime as dt

    import core.market_read as mr

    ano = dt.date.today().year
    numericas = ("Receita_Liquida", "EBIT", "EBITDA", "Lucro_Liquido", "LPA",
                 "Patrimonio_Liquido", "Divida_Liquida", "Divida_Total",
                 "Ativo_Total", "Caixa", "FCO", "FCI", "FCF")
    demo = pd.DataFrame({"Ticker": ["AAAA3", "AAAA3"], "_year": [ano - 1, ano],
                         **{c: [1.0, 1.0] for c in numericas}})
    monkeypatch.setattr(mr, "_q", lambda sql, params=None, engine=None: demo.copy())
    monkeypatch.setattr(mr, "_renda_anual", lambda tks: pd.DataFrame(
        {"ticker": ["AAAA3", "AAAA3"], "ano": [ano - 1, ano], "total": [1.4, 0.6]}))
    mr.load_demonstracoes.clear()
    mr.load_demonstracoes_batch.clear()
    try:
        um = mr.load_demonstracoes("AAAA3")
        lote = mr.load_demonstracoes_batch(("AAAA3",))["AAAA3"]
    finally:
        mr.load_demonstracoes.clear()
        mr.load_demonstracoes_batch.clear()

    for out in (um, lote):
        assert out["Dividendos"].iloc[0] == 1.4
        assert pd.isna(out["Dividendos"].iloc[1])
        assert out["Receita_Liquida"].notna().all()  # o exercício fica, sem o total parcial


def test_demonstracoes_levam_a_procedencia_dos_dividendos_por_ticker(monkeypatch):
    """Patch 5, LLM e snapshot leem Dividendos daqui: sem o dia da resposta, a
    que a brapi parou de renovar passaria por atual."""
    import core.market_read as mr

    numericas = ("Receita_Liquida", "EBIT", "EBITDA", "Lucro_Liquido", "LPA",
                 "Patrimonio_Liquido", "Divida_Liquida", "Divida_Total",
                 "Ativo_Total", "Caixa", "FCO", "FCI", "FCF")
    demo = pd.DataFrame({"Ticker": ["AAAA3", "BBBB4"], "_year": [2023, 2023],
                         **{c: [1.0, 1.0] for c in numericas}})

    def _divs(tks):
        out = pd.DataFrame({"ticker": ["AAAA3", "BBBB4"], "ano": [2023, 2023],
                            "total": [1.4, 0.6]})
        out = out[out["ticker"].isin(tks)].reset_index(drop=True)
        out.attrs["foto_em"] = {"AAAA3": "2026-07-03"}
        return out

    def _q(sql, params=None, engine=None):
        pedidos = params.get("tks") or [params.get("t")]
        return demo[demo["Ticker"].isin(pedidos)].copy()

    monkeypatch.setattr(mr, "_q", _q)
    monkeypatch.setattr(mr, "_renda_anual", _divs)
    mr.load_demonstracoes.clear()
    mr.load_demonstracoes_batch.clear()
    try:
        um = mr.load_demonstracoes("AAAA3")
        lote = mr.load_demonstracoes_batch(("AAAA3", "BBBB4"))
    finally:
        mr.load_demonstracoes.clear()
        mr.load_demonstracoes_batch.clear()

    def _sem_fonte_b3(attrs):  # de onde veio a leitura: ``core.fonte_b3``
        return {k: v for k, v in attrs.items() if k != "fonte_b3"}

    for out in (um, lote["AAAA3"]):
        assert _sem_fonte_b3(out.attrs) == {"fonte": pb.FONTE_ARQUIVO,
                                            "foto_em": {"AAAA3": "2026-07-03"}}
    assert _sem_fonte_b3(lote["BBBB4"].attrs) == {"fonte": pb.FONTE_BANCO, "foto_em": {}}


def test_renda_anual_traz_o_dia_da_resposta_so_de_quem_o_arquivo_cobre(monkeypatch, banco):
    monkeypatch.setattr(pb, "carregar", lambda: PUBLICADO)
    out = pb.renda_anual(["AAAA3", "BBBB4", "CCCC11"])
    assert out.attrs["foto_em"] == {"AAAA3": "2026-10-20", "CCCC11": "2026-10-20"}


def test_procedencia_data_a_resposta_e_marca_a_que_parou_de_renovar():
    attrs = {"fonte": pb.FONTE_ARQUIVO, "foto_em": {"AAAA3": "2026-10-20"}}
    no_limite = date(2026, 10, 20) + timedelta(days=pb.FOTO_MAXIMA_DIAS)
    assert pb.procedencia(attrs, hoje=no_limite) == "brapi, resposta de 20/10/2026"
    assert pb.procedencia(attrs, hoje=no_limite + timedelta(days=1)) == (
        f"brapi, resposta de 20/10/2026 — VELHA: {pb.FOTO_MAXIMA_DIAS + 1} dias sem renovação")


def test_procedencia_pela_resposta_mais_velha_e_sem_arquivo_inalterada():
    misto = {"fonte": f"{pb.FONTE_ARQUIVO} + {pb.FONTE_BANCO}",
             "foto_em": {"AAAA3": "2026-10-20", "DDDD3": "2026-07-03", "EEEE3": None}}
    assert pb.idade_da_foto(misto, hoje=date(2026, 10, 29)) == (date(2026, 7, 3), 118)
    assert pb.procedencia(misto, hoje=date(2026, 10, 29)) == (
        f"brapi, resposta de 03/07/2026 — VELHA: 118 dias sem renovação + {pb.FONTE_BANCO}")
    assert pb.procedencia({"fonte": pb.FONTE_BANCO, "foto_em": {}}) == pb.FONTE_BANCO
    assert pb.idade_da_foto({"foto_em": {"EEEE3": None}}) is None
    assert pb.procedencia({}) == ""


def test_eventos_do_armazem_partilha_como_a_leitura(monkeypatch):
    pedidos = {}

    class _Resultado:
        def fetchall(self):
            return [FOTO_A]

    class _Conn:
        def execute(self, sql):
            return _Resultado()

    def _read_sql_query(sql, conn, params=None):
        pedidos["sql"], pedidos["params"] = str(sql), params
        return pd.DataFrame([
            _linha_banco("BBBB4", 0.5, "2024-12-10", "2025-01-10"),
            # AAAA3 tem foto: o ano que ela cobre fica com ela...
            _linha_banco("AAAA3", 9.0, "2024-06-10", "2024-07-10"),
            # ...e o ano que ela perdeu volta do banco.
            _linha_banco("AAAA3", 0.7, "2021-06-10", "2021-07-10"),
        ])

    monkeypatch.setattr(pd, "read_sql_query", _read_sql_query)

    ev = pb.eventos_do_armazem(_Conn())

    # O banco é lido inteiro e partilhado aqui (anos_que_a_foto_nao_tem).
    assert not pedidos["params"]
    assert "foto_em" not in ev.columns
    assert _anos(soma_por_ano(ev), "AAAA3") == {2021: 0.7, 2023: 0.1, 2024: 1.4}
    assert _anos(soma_por_ano(ev), "BBBB4") == {2025: 0.5}
    assert ev.attrs["anos_do_banco"] == 1


# --------------------------------------------------------------------------
# o valor na base da data (a brapi divide o provento antigo desde 14/11/2026)
# --------------------------------------------------------------------------

_ANTES = datetime(2026, 10, 29, 3, tzinfo=timezone.utc)
_DEPOIS = datetime(2026, 11, 28, 3, tzinfo=timezone.utc)

#: A resposta antiga: duas declarações no mesmo dia, listadas fora de ordem.
REF_D = _foto("DDDD3", [
    _item(0.3, "2022-03-10", "2022-04-15"),
    _item(0.5, "2022-03-10", "2022-04-15"),
    _item(0.8, "2023-08-01", "2023-08-20"),
], quando=_ANTES)

#: A resposta nova: a mesma lista dividida por 2 (desdobramento de 2024), mais
#: um provento declarado depois da referência e outro com o pagamento mudado.
NOVA_D = _foto("DDDD3", [
    _item(0.25, "2022-03-10", "2022-04-15"),
    _item(0.15, "2022-03-10", "2022-04-15"),
    _item(0.4, "2023-08-01", "2023-08-22"),   # pagamento mudou: sem par
    _item(0.6, "2026-09-01", "2026-09-20"),   # novo: sem par
], quando=_DEPOIS)


def test_valor_volta_para_a_base_da_data_pela_chave_e_pela_ordem():
    ev = pb.eventos_na_base_da_data([NOVA_D], [REF_D])

    abril = ev[ev["event_date"] == pd.Timestamp("2022-04-15")]
    assert sorted(abril["amount"]) == [0.3, 0.5]
    # sem par, fica o valor da resposta nova
    assert ev.loc[ev["event_date"] == pd.Timestamp("2023-08-22"), "amount"].tolist() == [0.4]
    assert ev.loc[ev["event_date"] == pd.Timestamp("2026-09-20"), "amount"].tolist() == [0.6]
    # a lista é a da resposta nova: o pagamento de 20/08/2023 não volta
    assert pd.Timestamp("2023-08-20") not in set(ev["event_date"])
    assert _anos(soma_por_ano(ev), "DDDD3") == {2022: 0.8, 2023: 0.4, 2026: 0.6}
    assert ev.attrs == {"valor_da_referencia": 2, "sem_referencia": 2, "valor_mudou": 2,
                        "valor_no_fim_do_ano": 0, "fim_do_ano_sem_confirmacao": 0}
    assert list(ev.columns) == [*pb.COLUNAS, "amount_hoje", "amount_ano"]
    # sem evento de ações na foto, a base do fim do ano é a da data
    assert ev["amount_ano"].tolist() == ev["amount"].tolist()
    # o valor da resposta nova fica ao lado, para a conta dos 12 meses
    assert sorted(abril["amount_hoje"]) == [0.15, 0.25]


def test_sem_referencia_o_valor_fica_o_da_resposta_nova():
    ev = pb.eventos_na_base_da_data([NOVA_D], [])
    assert ev["amount"].tolist() == pb.eventos_das_fotos([NOVA_D])["amount"].tolist()
    assert ev.attrs["sem_referencia"] == 4 and ev.attrs["valor_da_referencia"] == 0


def test_resposta_mais_nova_anterior_ao_corte_e_a_propria_referencia():
    ev = pb.eventos_na_base_da_data([REF_D], [REF_D])
    assert ev.drop(columns=["amount_hoje", "amount_ano"]).equals(pb.eventos_das_fotos([REF_D]))
    assert ev["amount_hoje"].tolist() == ev["amount"].tolist()
    assert ev.attrs["valor_mudou"] == 0 and ev.attrs["sem_referencia"] == 0


def test_referencia_de_outro_ticker_nao_casa():
    outro = (("EEEE3",) + REF_D[1:])
    ev = pb.eventos_na_base_da_data([NOVA_D], [outro])
    assert ev.attrs["valor_da_referencia"] == 0


def test_tres_declaracoes_contra_duas_casa_as_menores():
    nova = _foto("DDDD3", [_item(v, "2022-03-10", "2022-04-15") for v in (0.15, 0.25, 0.05)],
                 quando=_DEPOIS)
    ev = pb.eventos_na_base_da_data([nova], [REF_D])
    # 0,05 e 0,15 casam com 0,3 e 0,5 pela ordem; 0,25 fica sem par
    assert sorted(ev["amount"]) == [0.25, 0.3, 0.5]


def test_corte_so_na_consulta_de_referencia():
    assert pb.CORTE_BASE_DE_HOJE in pb.SQL_FOTOS_DE_REFERENCIA
    assert "fetched_at <" not in pb.SQL_FOTOS
    assert pb.SQL_FOTOS_DE_REFERENCIA.replace(
        f" AND fetched_at < '{pb.CORTE_BASE_DE_HOJE}'", "") == pb.SQL_FOTOS


class _ConnDuasFotos:
    """Devolve a resposta nova para ``SQL_FOTOS`` e a antiga para a referência."""

    def __init__(self, novas, referencias):
        self.novas, self.referencias, self.sqls = novas, referencias, []

    def execute(self, sql):
        s = str(sql)
        self.sqls.append(s)
        linhas = self.referencias if "fetched_at <" in s else self.novas

        class _R:
            def fetchall(self):
                return linhas
        return _R()


def test_eventos_do_armazem_usa_o_valor_na_base_da_data(monkeypatch):
    monkeypatch.setattr(pd, "read_sql_query",
                        lambda sql, conn, params=None: pd.DataFrame(
                            [_linha_banco("DDDD3", 0.9, "2019-06-10", "2019-07-10")]))

    ev = pb.eventos_do_armazem(_ConnDuasFotos([NOVA_D], [REF_D]))

    assert _anos(soma_por_ano(ev), "DDDD3") == {2019: 0.9, 2022: 0.8, 2023: 0.4, 2026: 0.6}
    assert ev.attrs["valor_mudou"] == 2 and ev.attrs["anos_do_banco"] == 1


def test_eventos_do_armazem_guarda_o_valor_de_hoje_e_o_do_banco_e_um_so(monkeypatch):
    monkeypatch.setattr(pd, "read_sql_query",
                        lambda sql, conn, params=None: pd.DataFrame(
                            [_linha_banco("DDDD3", 0.9, "2019-06-10", "2019-07-10")]))

    ev = pb.eventos_do_armazem(_ConnDuasFotos([NOVA_D], [REF_D]))

    assert ev["amount_hoje"].notna().all()
    banco = ev[ev["ex_date"] == pd.Timestamp("2019-06-10")]
    assert banco["amount_hoje"].tolist() == banco["amount"].tolist() == [0.9]
    hoje = ev.assign(amount=ev["amount_hoje"])
    # a soma na base de hoje é a da resposta nova, sem a volta à época
    assert _anos(soma_por_ano(hoje), "DDDD3") == {2019: 0.9, 2022: 0.4, 2023: 0.4, 2026: 0.6}


def test_sem_fotos_o_quadro_vazio_ja_tem_a_coluna_de_hoje():
    ev = pb.na_base_da_data(pb.eventos_das_fotos([NOVA_D]), pd.DataFrame(columns=pb.COLUNAS))
    assert ev["amount_hoje"].tolist() == ev["amount"].tolist()


# --------------------------------------------------------------------------
# a base do fim do ano: desdobramento no mesmo ano, depois da data-ex
# (achado do Codex no PR #820)
# --------------------------------------------------------------------------

def test_ultimo_pregao_do_ano_recua_o_fim_de_semana():
    assert pb.ultimo_pregao_do_ano(2022) == date(2022, 12, 30)  # sexta
    assert pb.ultimo_pregao_do_ano(2023) == date(2023, 12, 29)  # 30 é sábado
    assert pb.ultimo_pregao_do_ano(2018) == date(2018, 12, 28)  # 30 é domingo


def _ev(*linhas):
    return pd.DataFrame([{"ticker": tk, "ex_date": pd.Timestamp(ex) if ex else pd.NaT,
                          "amount": a} for tk, ex, a in linhas])


@pytest.mark.parametrize("data_com, fator, esperado", [
    (date(2023, 6, 1), 2.0, 0.5),      # depois da data-ex, no mesmo ano: divide
    (date(2023, 3, 10), 2.0, 0.5),     # na própria data-ex: quem recebe tem as novas
    (date(2023, 3, 9), 2.0, 1.0),      # antes: já estava no valor declarado
    (date(2023, 12, 29), 2.0, 1.0),    # no último pregão: fica ex só em 2024
    (date(2024, 2, 1), 2.0, 1.0),      # ano seguinte: fora do fechamento de 2023
    (date(2023, 9, 1), 0.1, 10.0),     # grupamento 10 para 1
    (date(2023, 9, 1), 1.1, 0.909091),  # bonificação de 10%
])
def test_na_base_do_fim_do_ano_so_conta_o_evento_entre_a_data_ex_e_o_fechamento(
        data_com, fator, esperado):
    s = pb.na_base_do_fim_do_ano(_ev(("XXXX3", "2023-03-10", 1.0)),
                                 {"XXXX3": [(data_com, fator)]})
    assert s.tolist() == [pytest.approx(esperado)]


def test_na_base_do_fim_do_ano_multiplica_os_eventos_e_ignora_outro_ticker():
    acoes = {"XXXX3": [(date(2023, 5, 1), 2.0), (date(2023, 8, 1), 3.0)]}
    s = pb.na_base_do_fim_do_ano(_ev(("XXXX3", "2023-03-10", 6.0),
                                     ("xxxx3", "2023-06-01", 6.0),
                                     ("YYYY3", "2023-03-10", 6.0),
                                     ("XXXX3", None, 6.0)), acoes)
    assert s.tolist() == [1.0, 2.0, 6.0, 6.0]



def _ev_hoje(*linhas):
    """Como :func:`_ev`, com ``amount_hoje`` (o valor da foto mais nova)."""
    return pd.DataFrame([{"ticker": tk, "ex_date": pd.Timestamp(ex), "amount": a,
                          "amount_hoje": h} for tk, ex, a, h in linhas])


def test_trava_so_aceita_o_fator_do_ano_que_a_propria_brapi_aplicou():
    acoes = {"XXXX3": [(date(2023, 6, 1), 2.0), (date(2024, 5, 1), 3.0)],
             "ZZZZ3": [(date(2023, 6, 1), 0.001)]}
    s = pb.na_base_do_fim_do_ano(_ev_hoje(
        # a brapi dividiu por 2 x 3: confirma o desdobramento de 2023
        ("XXXX3", "2023-03-10", 6.0, 1.0),
        # dentro da tolerância de 2%
        ("XXXX3", "2023-04-10", 6.0, 1.015),
        # a brapi não aplicou o desdobramento ao provento: fica como estava
        ("XXXX3", "2023-05-10", 6.0, 2.0),
        # grupamento de 1.000 para 1 que a brapi lista e não aplicou
        ("ZZZZ3", "2023-03-10", 0.5, 0.5),
        # sem valor de hoje, não há como confirmar
        ("ZZZZ3", "2023-04-10", 0.5, None)), acoes)
    assert s.tolist() == [3.0, 3.0, 6.0, 0.5, 0.5]
    assert s.attrs["sem_confirmacao"] == 3


def test_sem_evento_no_ano_a_trava_nao_conta_nada():
    s = pb.na_base_do_fim_do_ano(_ev_hoje(("XXXX3", "2023-03-10", 6.0, 1.0)),
                                 {"XXXX3": [(date(2024, 5, 1), 3.0)]})
    assert s.tolist() == [6.0] and s.attrs["sem_confirmacao"] == 0

_PROVENTO_DO_ANO = _item(0.2, "2022-05-02", "2022-05-20")  # declarado só depois de 14/11
#: A resposta nova com o desdobramento 2 para 1 de 01/06/2022 (data com).
NOVA_S = ("DDDD3", _DEPOIS, "DDDD3", {
    "cashDividends": NOVA_D[3]["cashDividends"] + [_PROVENTO_DO_ANO],
    "stockDividends": [{"label": "DESDOBRAMENTO", "factor": 2,
                        "lastDatePrior": "2022-06-01T00:00:00Z"}],
})


def test_desdobramento_no_mesmo_ano_poe_o_provento_com_par_na_base_do_fim_do_ano():
    ev = pb.eventos_na_base_da_data([NOVA_S], [REF_D])

    marco = ev[ev["ex_date"] == pd.Timestamp("2022-03-10")]
    assert sorted(marco["amount"]) == [0.3, 0.5]        # base da data
    assert sorted(marco["amount_ano"]) == [0.15, 0.25]  # base de 30/12/2022
    # sem par: a brapi já o dividiu pelo desdobramento, dividir de novo
    # contaria o evento duas vezes
    maio = ev[ev["ex_date"] == pd.Timestamp("2022-05-02")]
    assert maio["amount_ano"].tolist() == maio["amount"].tolist() == [0.2]
    assert ev.attrs["valor_no_fim_do_ano"] == 2
    assert _anos(soma_por_ano(pb.valor_da_soma_anual(ev), data="ex_date"), "DDDD3") == {
        2022: 0.6, 2023: 0.4, 2026: 0.6}
    assert _anos(soma_por_ano(ev, data="ex_date"), "DDDD3")[2022] == 1.0



def test_fator_do_ano_que_a_brapi_nao_aplicou_deixa_a_base_da_data():
    # a foto lista um grupamento de 100 para 1 que o valor dos proventos não
    # mostra (a brapi dividiu o de março por 2, não multiplicou por 100)
    nova = ("DDDD3", _DEPOIS, "DDDD3", {
        **NOVA_S[3], "stockDividends": [{"label": "GRUPAMENTO", "factor": 0.01,
                                         "lastDatePrior": "2022-06-01T00:00:00Z"}]})
    ev = pb.eventos_na_base_da_data([nova], [REF_D])

    marco = ev[ev["ex_date"] == pd.Timestamp("2022-03-10")]
    assert sorted(marco["amount_ano"]) == sorted(marco["amount"]) == [0.3, 0.5]
    assert ev.attrs["valor_no_fim_do_ano"] == 0
    assert ev.attrs["fim_do_ano_sem_confirmacao"] == 2
    assert _anos(soma_por_ano(pb.valor_da_soma_anual(ev), data="ex_date"), "DDDD3")[2022] == 1.0

def test_eventos_do_armazem_leva_a_base_do_fim_do_ano_e_o_banco_fica(monkeypatch):
    monkeypatch.setattr(pd, "read_sql_query",
                        lambda sql, conn, params=None: pd.DataFrame(
                            [_linha_banco("DDDD3", 0.9, "2019-06-10", "2019-07-10")]))

    ev = pb.eventos_do_armazem(_ConnDuasFotos([NOVA_S], [REF_D]))

    assert ev["amount_ano"].notna().all()
    banco = ev[ev["ex_date"] == pd.Timestamp("2019-06-10")]
    assert banco["amount_ano"].tolist() == [0.9]
    assert ev.attrs["valor_no_fim_do_ano"] == 2
    assert _anos(soma_por_ano(pb.valor_da_soma_anual(ev), data="ex_date"), "DDDD3") == {
        2019: 0.9, 2022: 0.6, 2023: 0.4, 2026: 0.6}


def test_valor_da_soma_anual_sem_a_coluna_devolve_o_mesmo_quadro():
    ev = pb.eventos_das_fotos([NOVA_D])
    assert pb.valor_da_soma_anual(ev) is ev
    assert pb.valor_da_soma_anual(None) is None


def test_payload_publicado_na_base_da_data():
    pub = _publicador()
    p = pub.montar_payload([NOVA_D], datetime(2026, 11, 29, tzinfo=timezone.utc), [REF_D])

    assert p["por_ticker"]["DDDD3"] == {"foto_em": "2026-11-28",
                                        "anos": {"2022": 0.8, "2023": 0.4, "2026": 0.6}}
    assert p["base_da_data"] == {"valor_da_referencia": 2, "sem_referencia": 2,
                                 "valor_mudou": 2}
    assert "14/11/2026" in p["metodo"]


def test_main_le_as_duas_fotos_so_leitura(tmp_path, armazem, capsys):
    pub = _publicador()
    nova = (NOVA_D[0], datetime.now(timezone.utc) - timedelta(days=1)) + NOVA_D[2:]
    armazem["armazem"] = falso = _ArmazemFalso([nova])
    falso.execute = _ConnDuasFotos([nova], [REF_D]).execute
    saida = tmp_path / "p.json.gz"

    assert pub.main(["--saida", str(saida)]) == 0

    with gzip.open(saida, "rb") as fh:
        assert json.loads(fh.read())["por_ticker"]["DDDD3"]["anos"]["2022"] == 0.8


# --------------------------------------------------------------------------
# o publicador
# --------------------------------------------------------------------------

def _publicador():
    from scripts import publish_proventos_b3 as pub
    return pub


def test_payload_cobre_quem_so_amortizou_com_anos_vazios():
    pub = _publicador()
    so_amortizou = _foto("CCCC11", [_item(1.0, "2024-05-02", "2024-05-20",
                                           label="AMORTIZAÇÃO")],
                         quando=datetime(2026, 10, 18, 3, tzinfo=timezone.utc))
    agora = datetime(2026, 10, 21, tzinfo=timezone.utc)

    p = pub.montar_payload([FOTO_A, so_amortizou], agora)

    assert p["n_tickers"] == 2 and p["n_com_renda"] == 1
    assert p["foto_mais_nova"] == "2026-10-20"
    assert p["por_ticker"]["AAAA3"] == {"foto_em": "2026-10-20",
                                        "anos": {"2023": 0.1, "2024": 1.4}}
    assert p["por_ticker"]["CCCC11"] == {"foto_em": "2026-10-18", "anos": {}}
    assert p["gerado_em"] == "2026-10-21T00:00:00+00:00"


def test_recusa_coleta_parada_ou_vazia():
    pub = _publicador()
    hoje = date(2026, 10, 30)
    em_dia = {"n_tickers": 1, "foto_mais_nova": "2026-10-20"}
    velha = {"n_tickers": 1, "foto_mais_nova": "2026-10-19"}

    assert pub.foto_velha(em_dia, hoje) is None
    assert "11 dias" in pub.foto_velha(velha, hoje)
    assert pub.foto_velha({"n_tickers": 0, "foto_mais_nova": None}, hoje)


def test_arquivo_gravado_e_o_que_a_leitura_le(tmp_path, monkeypatch, banco):
    from core.inteligencia_ativos import arquivo_publicado

    pub = _publicador()
    caminho = tmp_path / "proventos_b3.json.gz"
    payload = pub.montar_payload([FOTO_A], datetime(2026, 10, 21, tzinfo=timezone.utc))

    pub.serializar(payload, caminho)
    primeiro = caminho.read_bytes()
    pub.serializar(payload, caminho)
    assert caminho.read_bytes() == primeiro  # mesmo conteudo, mesmos bytes

    lido = arquivo_publicado.ler(str(caminho), "proventos_b3")
    monkeypatch.setattr(pb, "carregar", lambda: lido)
    assert _anos(pb.renda_anual(["AAAA3"]), "AAAA3") == {2023: 0.1, 2024: 1.4}
    assert banco == []


class _ArmazemFalso:
    def __init__(self, fotos):
        self.fotos, self.sqls = fotos, []

    def connect(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        self.sqls.append(str(sql))
        fotos = self.fotos

        class _R:
            def fetchall(self):
                return fotos
        return _R()


@pytest.fixture
def armazem(monkeypatch):
    import sqlalchemy

    from scripts import publish_fii_selection_from_local as origem

    estado = {}

    def _create_engine(url, *a, **k):
        return estado["armazem"]

    monkeypatch.setattr(sqlalchemy, "create_engine", _create_engine)
    monkeypatch.setattr(origem, "_warehouse_url", lambda: "postgresql://armazem-falso")
    return estado


def test_main_publica_so_leitura(tmp_path, armazem, capsys):
    pub = _publicador()
    ontem = datetime.now(timezone.utc) - timedelta(days=1)
    armazem["armazem"] = falso = _ArmazemFalso([_foto("AAAA3", FOTO_A[3]["cashDividends"],
                                                      quando=ontem)])
    saida = tmp_path / "p.json.gz"

    assert pub.main(["--saida", str(saida)]) == 0

    assert falso.sqls[0] == "SET TRANSACTION READ ONLY"
    with gzip.open(saida, "rb") as fh:
        assert json.loads(fh.read())["por_ticker"]["AAAA3"]["anos"] == {"2023": 0.1,
                                                                       "2024": 1.4}
    assert json.loads(capsys.readouterr().out)["n_com_renda"] == 1


def test_main_nao_grava_sobre_coleta_parada(tmp_path, armazem, capsys):
    pub = _publicador()
    velha = datetime.now(timezone.utc) - timedelta(days=pub.FOTO_MAXIMA_DIAS + 5)
    armazem["armazem"] = _ArmazemFalso([_foto("AAAA3", FOTO_A[3]["cashDividends"],
                                              quando=velha)])
    saida = tmp_path / "p.json.gz"

    assert pub.main(["--saida", str(saida)]) == 1

    assert not saida.exists()
    assert "erro" in json.loads(capsys.readouterr().out)


# --------------------------------------------------------------------------
# nenhum leitor volta a somar a coluna crua
# --------------------------------------------------------------------------

@pytest.mark.parametrize("rel", [
    "core/market_read.py",
    "core/portfolio/adapters/fii.py",
    "scripts/publish_valuation_historico.py",
])
def test_leitores_nao_somam_market_dividends_cru(rel):
    fonte = (ROOT / rel).read_text(encoding="utf-8")
    assert not re.search(r"(?i)\b(sum|min)\s*\(\s*(\w+\.)?amount\s*\)", fonte), rel


def test_leitores_anuais_passam_pela_mesma_fonte():
    fonte = (ROOT / "core/market_read.py").read_text(encoding="utf-8")
    for nome in ("load_demonstracoes", "load_demonstracoes_batch", "load_dividendos_anuais"):
        corpo = fonte.split(f"def {nome}(", 1)[1].split("\ndef ", 1)[0]
        assert "_renda_anual(" in corpo, nome


# --------------------------------------------------------------------------
# a resposta velha da brapi chega a quem lê Dividendos das demonstrações
# --------------------------------------------------------------------------

def test_patch5_registra_a_resposta_velha_em_restricoes(monkeypatch):
    import views.portfolio_b3 as view

    avisos = []
    monkeypatch.setattr(view, "aviso_lacuna", lambda msg, **k: avisos.append((msg, k)))
    hoje = date.today()
    velha = pd.DataFrame({"Dividendos": [1.0]})
    velha.attrs.update(fonte=pb.FONTE_ARQUIVO, foto_em={
        "AAAA3": (hoje - timedelta(days=pb.FOTO_MAXIMA_DIAS + 1)).isoformat()})
    nova = pd.DataFrame({"Dividendos": [1.0]})
    nova.attrs.update(fonte=pb.FONTE_ARQUIVO, foto_em={"BBBB4": hoje.isoformat()})
    do_banco = pd.DataFrame({"Dividendos": [1.0]})
    do_banco.attrs.update(fonte=pb.FONTE_BANCO, foto_em={})

    view._avisar_proventos_velhos({"AAAA3": velha, "BBBB4": nova, "CCCC3": do_banco,
                                   "DDDD3": pd.DataFrame()})

    assert len(avisos) == 1
    msg, k = avisos[0]
    assert f"{pb.FOTO_MAXIMA_DIAS + 1} dias sem renovação" in msg
    assert k == {"codigo": "tela.portfolio_b3.proventos_foto_velha", "entidade": "AAAA3"}


def _lote_com_uma_resposta_velha(hoje):
    velha = pd.DataFrame({"Dividendos": [1.0]})
    velha.attrs.update(fonte=pb.FONTE_ARQUIVO, foto_em={
        "AAAA3": (hoje - timedelta(days=pb.FOTO_MAXIMA_DIAS + 1)).isoformat()})
    no_limite = pd.DataFrame({"Dividendos": [1.0]})
    no_limite.attrs.update(fonte=pb.FONTE_ARQUIVO, foto_em={
        "BBBB4": (hoje - timedelta(days=pb.FOTO_MAXIMA_DIAS)).isoformat()})
    do_banco = pd.DataFrame({"Dividendos": [1.0]})
    do_banco.attrs.update(fonte=pb.FONTE_BANCO, foto_em={})
    return {"AAAA3": velha, "BBBB4": no_limite, "CCCC3": do_banco, "DDDD3": pd.DataFrame()}


def test_fotos_velhas_lista_so_a_resposta_que_passou_do_limite():
    hoje = date(2026, 10, 29)
    velhas = pb.fotos_velhas(_lote_com_uma_resposta_velha(hoje), hoje)

    assert [tk for tk, _ in velhas] == ["AAAA3"]
    dia = hoje - timedelta(days=pb.FOTO_MAXIMA_DIAS + 1)
    assert velhas[0][1] == (f"Proventos de AAAA3: a resposta mais nova da brapi é de "
                            f"{dia:%d/%m/%Y}, {pb.FOTO_MAXIMA_DIAS + 1} dias sem renovação.")
    assert pb.fotos_velhas({}) == [] and pb.fotos_velhas(None) == []


