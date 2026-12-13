"""Cópias de provento em ``market.dividends`` e as duas bases do valor.

Desde a coleta de 14/11/2026 a brapi devolve o provento antigo dividido pelos
desdobramentos posteriores. A tabela é única por (ticker, event_date, tipo,
valor), então o valor novo entrava ao lado do velho e a soma crua contava o
provento duas vezes. A trava do gravador e a quarentena usam a mesma regra
(``core.proventos_b3.copias_de_evento_conhecido``); os testes de equivalência
abaixo provam que os dois caminhos marcam as mesmas linhas.

O DY dos 12 meses divide pelo preço de hoje e soma o valor na base de hoje; a
soma por ano divide pelo fechamento da época e soma o valor na base da data.

Tickers e valores aqui são sintéticos.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from core import proventos_b3 as pb
from data_pipeline.market import ingest as ig
from data_pipeline.market import repository as repo
from scripts import quarentena_proventos_copias as quar

HOJE = dt.date(2026, 11, 30)
EX_ATE = HOJE - dt.timedelta(days=pb.JANELA_CORRECAO_DIAS)


def _linha(amount, ex="2022-03-10", pay="2022-04-15", ticker="AAAA3", tipo="JCP", **extra):
    return {"ticker": ticker, "type": tipo, "ex_date": ex, "payment_date": pay,
            "amount": amount, **extra}


# ── a regra única ───────────────────────────────────────────────────────────

def test_valor_dividido_de_provento_antigo_e_copia():
    assert pb.copias_de_evento_conhecido([_linha(0.5)], [_linha(0.25)], EX_ATE) == [True]


def test_a_linha_que_repete_a_gravada_so_renova():
    assert pb.copias_de_evento_conhecido([_linha(0.5)], [_linha(0.5)], EX_ATE) == [False]
    # a seis casas: o float do banco não cria cópia de si mesmo
    assert pb.copias_de_evento_conhecido([_linha(0.345525)], [_linha(0.3455250000001)],
                                         EX_ATE) == [False]


def test_pagamento_mudado_tambem_e_copia_do_mesmo_provento():
    assert pb.copias_de_evento_conhecido(
        [_linha(0.5)], [_linha(0.5, pay="2022-04-20")], EX_ATE) == [True]


def test_mais_linhas_chegando_que_gravadas_nao_marca_nada():
    """Duas declarações na mesma data-ex contra uma gravada: pode ser provento
    novo, e a regra não adivinha qual das duas é a cópia."""
    chegam = [_linha(0.25), _linha(0.1)]
    assert pb.copias_de_evento_conhecido([_linha(0.5)], chegam, EX_ATE) == [False, False]


def test_data_ex_na_janela_de_correcao_passa():
    recente = (EX_ATE + dt.timedelta(days=1)).isoformat()
    antiga = (EX_ATE - dt.timedelta(days=1)).isoformat()
    assert pb.copias_de_evento_conhecido(
        [_linha(0.5, ex=recente)], [_linha(0.4, ex=recente)], EX_ATE) == [False]
    assert pb.copias_de_evento_conhecido(
        [_linha(0.5, ex=antiga)], [_linha(0.4, ex=antiga)], EX_ATE) == [True]


def test_provento_sem_linha_gravada_ou_sem_data_ex_passa():
    assert pb.copias_de_evento_conhecido([], [_linha(0.25)], EX_ATE) == [False]
    assert pb.copias_de_evento_conhecido(
        [_linha(0.5, ticker="BBBB3")], [_linha(0.25)], EX_ATE) == [False]
    assert pb.copias_de_evento_conhecido(
        [_linha(0.5, ex=None)], [_linha(0.25, ex=None)], EX_ATE) == [False]


def test_tipo_e_ticker_sem_diferenca_de_caixa():
    assert pb.copias_de_evento_conhecido(
        [_linha(0.5, ticker="aaaa3", tipo="jcp")], [_linha(0.25)], EX_ATE) == [True]


# ── a quarentena ────────────────────────────────────────────────────────────

def _tabela():
    antes, depois = "2026-07-01", "2026-11-14"
    recente = (EX_ATE + dt.timedelta(days=5)).isoformat()
    return [
        _linha(0.5, id=1, created_at=antes),
        _linha(0.25, id=2, created_at=depois),                       # cópia
        _linha(0.8, ex="2023-08-01", pay="2023-08-20", id=3, created_at=antes),
        _linha(0.8, ex="2023-08-01", pay="2023-08-20", id=4, created_at=depois),  # igual
        _linha(0.3, ex="2021-05-02", pay="2021-05-30", id=5, created_at=antes),
        _linha(0.1, ex="2021-05-02", pay="2021-05-30", id=6, created_at=depois),
        _linha(0.05, ex="2021-05-02", pay="2021-06-30", id=7, created_at=depois),
        _linha(0.6, ex="2018-02-01", pay="2018-03-01", id=8, created_at=depois),  # novo
        _linha(0.9, ex=recente, pay=recente, id=9, created_at=antes),
        _linha(0.7, ex=recente, pay=recente, id=10, created_at=depois),  # janela
    ]


def test_quarentena_move_so_a_copia_e_conta_o_que_fica():
    mover, cont = quar.classificar(_tabela(), hoje=HOJE)
    assert mover == [2]
    assert cont == {"linhas_novas": 6, "movidas": 1, "ficam_provento_novo": 1,
                    "ficam_mais_novas_que_velhas": 2, "ficam_janela_de_correcao": 1,
                    "ficam_outros": 1}


def test_quarentena_corta_pelo_dia_da_coleta_e_aceita_datetime():
    linhas = _tabela()
    for r in linhas:
        r["created_at"] = dt.datetime.fromisoformat(r["created_at"] + "T03:00:00+00:00")
    assert quar.classificar(linhas, hoje=HOJE)[0] == [2]


def test_quarentena_sem_aplicar_nao_escreve(monkeypatch):
    import sqlalchemy

    class _Conn:
        def __init__(self):
            self.sqls = []

        def execute(self, sql, params=None):
            self.sqls.append(str(sql))

            class _R:
                def fetchall(self_inner):
                    return [tuple(r[c] for c in quar._CAMPOS) for r in _tabela()]
            return _R()

    conn = _Conn()

    class _Ctx:
        def __enter__(self):
            return conn

        def __exit__(self, *a):
            return False

    class _Engine:
        def begin(self):
            return _Ctx()

    monkeypatch.setattr(sqlalchemy, "create_engine", lambda url: _Engine())
    import scripts.publish_fii_selection_from_local as pf
    monkeypatch.setattr(pf, "_warehouse_url", lambda: "postgresql://sintetico")
    assert quar.main(["--warehouse"]) == 0
    assert all(s.lstrip().upper().startswith("SELECT") for s in conn.sqls)


def test_aplicar_exige_o_armazem(capsys):
    assert quar.main(["--aplicar"]) == 2


# ── a trava do gravador ─────────────────────────────────────────────────────

class _ConnGravados:
    def __init__(self, gravados):
        self.gravados, self.params = gravados, []

    def execute(self, sql, params=None):
        self.params.append(params)
        linhas = [tuple(r[c] for c in ("ticker", "type", "ex_date", "payment_date", "amount"))
                  for r in self.gravados if r["ticker"] in (params or {}).get("t", [])]

        class _R:
            def fetchall(self_inner):
                return linhas
        return _R()


def test_trava_tira_a_copia_e_deixa_o_resto_do_lote():
    conn = _ConnGravados([_linha(0.5)])
    lote = [_linha(0.25), _linha(0.8, ex="2023-08-01", pay="2023-08-20"),
            _linha(0.6, ex="2026-11-20", pay="2026-12-10")]
    assert repo._sem_copia_de_provento_conhecido(conn, lote, hoje=HOJE) == lote[1:]
    assert conn.params == [{"t": ["AAAA3"]}]


def test_trava_e_quarentena_marcam_as_mesmas_linhas():
    """Equivalência dos dois caminhos: o que a quarentena tira da tabela é o
    que a trava não deixaria entrar, linha a linha."""
    tabela = _tabela()
    velhas = [r for r in tabela if r["created_at"] < pb.CORTE_BASE_DE_HOJE]
    novas = [r for r in tabela if r["created_at"] >= pb.CORTE_BASE_DE_HOJE]
    passam = repo._sem_copia_de_provento_conhecido(_ConnGravados(velhas), novas, hoje=HOJE)
    barradas = [r["id"] for r in novas if r not in passam]
    assert barradas == quar.classificar(tabela, hoje=HOJE)[0]


def test_upsert_de_dividends_passa_pela_trava(monkeypatch):
    vistos = []
    monkeypatch.setattr(repo, "_sem_copia_de_provento_conhecido",
                        lambda conn, rows: vistos.append(rows) or [])
    assert repo._upsert(object(), "dividends", [_linha(0.25, event_date="2022-04-15")]) == 0
    assert len(vistos) == 1


def test_tabela_sem_gravados_nao_compara():
    lote = [_linha(0.25)]
    assert repo._sem_copia_de_provento_conhecido(_ConnGravados([]), lote, hoje=HOJE) == lote


# ── as duas bases no reprocesso ─────────────────────────────────────────────

DATA_PRECO = dt.date(2026, 11, 27)


def test_doze_meses_somam_o_valor_de_hoje():
    """Provento de antes de um desdobramento de 2:1 dentro da janela: na base
    da data vale 1,0; na de hoje, 0,5. O preço de hoje já é o depois do
    desdobramento, então o DY dos 12 meses soma 0,5."""
    ev = [(dt.date(2026, 3, 30), dt.date(2026, 3, 10), 1.0, 0.5),
          (dt.date(2026, 9, 30), dt.date(2026, 9, 10), 0.4, 0.4),
          (dt.date(2024, 9, 30), dt.date(2024, 9, 10), 2.0, 1.0)]   # fora da janela
    assert ig._renda_12_meses(ev, DATA_PRECO) == pytest.approx(0.9)


def test_doze_meses_com_item_de_tres_posicoes_usa_o_unico_valor():
    ev = [(dt.date(2026, 3, 30), dt.date(2026, 3, 10), 1.0)]
    assert ig._valor_de_hoje(ev[0]) == 1.0
    assert ig._renda_12_meses(ev, DATA_PRECO) == 1.0


def test_doze_meses_sem_data_ex_ou_sem_pregao_fica_desconhecido():
    com_buraco = [(dt.date(2026, 3, 30), dt.date(2026, 3, 10), 1.0, 0.5),
                  (dt.date(2026, 6, 30), None, 0.2, 0.2)]
    assert ig._renda_12_meses(com_buraco, DATA_PRECO) is None
    assert ig._renda_12_meses([(None, dt.date(2026, 3, 10), 1.0, 0.5)], None) is None
    assert ig._renda_12_meses([], DATA_PRECO) is None


def test_eventos_de_renda_levam_as_duas_bases(monkeypatch):
    import core.proventos_b3 as mod

    quadro = pd.DataFrame([
        {"ticker": "aaaa3", "event_date": pd.Timestamp("2026-03-30"),
         "ex_date": pd.Timestamp("2026-03-10"), "amount": 1.0, "amount_hoje": 0.5},
        {"ticker": "AAAA3", "event_date": pd.Timestamp("2019-07-10"),
         "ex_date": pd.NaT, "amount": 0.9, "amount_hoje": 0.9},
    ])
    monkeypatch.setattr(mod, "eventos_do_armazem", lambda conn: quadro)
    # Banco com as fotos: a pergunta mora em core.b3_validation (ponto único).
    import core.b3_validation as bv
    monkeypatch.setattr(bv, "payloads_brutos_presentes", lambda conn: True)

    class _Conn:
        pass

    ev, fonte = ig._eventos_de_renda(_Conn())
    assert fonte == ig.FONTE_PROVENTOS_FOTO
    assert ev == {"AAAA3": [(dt.date(2026, 3, 30), dt.date(2026, 3, 10), 1.0, 0.5),
                            (dt.date(2019, 7, 10), None, 0.9, 0.9)]}
    # a soma por ano lê o terceiro valor; a dos 12 meses, o quarto
    assert [amt for _d, _ex, amt, *_h in ev["AAAA3"]] == [1.0, 0.9]
    assert [ig._valor_de_hoje(e) for e in ev["AAAA3"]] == [0.5, 0.9]
