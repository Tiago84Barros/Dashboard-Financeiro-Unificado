# -*- coding: utf-8 -*-
"""Historico de preco das vivas ligadas: escopo, retomada, disco e reversao."""
from __future__ import annotations

from contextlib import contextmanager

from scripts import ingerir_precos_ativos_vivos_us as ing
from scripts import ligar_ativos_vivos_ao_ranking_us as lig


class _Res:
    def __init__(self, rows=(), rowcount=0, valor=None):
        self._rows, self.rowcount, self._valor = list(rows), rowcount, valor

    def scalar(self):
        return self._valor

    def __iter__(self):
        return iter(self._rows)


class _Conn:
    def __init__(self, respostas=()):
        self.respostas, self.chamadas = list(respostas), []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.chamadas.append((sql, params))
        for chave, resp in self.respostas:
            if chave in sql:
                return resp
        return _Res()


class _Eng:
    def __init__(self, conn):
        self.conn = conn

    @contextmanager
    def begin(self):
        yield self.conn

    @contextmanager
    def connect(self):
        yield self.conn


class _Prov:
    source_name = "yfinance"

    def __init__(self, barras):
        self.barras, self._cache = barras, {}
        self.baixados = []

    def get_prices_daily(self, s, a=None, b=None):
        self.baixados.append(s)
        return self.barras.get(s, [])

    def get_dividends(self, *a):
        return []

    def get_splits(self, *a):
        return []


def _barra(d, c=10.0):
    return {"date": d, "open": c, "high": c, "low": c, "close": c, "adjClose": c, "volume": 1}


def _setup(monkeypatch, prontos, barras, livre=50.0):
    conn = _Conn([
        ("to_regclass", _Res(valor="x")),
        (f"SELECT symbol FROM {lig.TABELA_BACKUP}", _Res([("AAA",), ("BBB",), ("CCC",)])),
        ("concluido_em IS NOT NULL", _Res([(p,) for p in prontos])),
    ])
    prov = _Prov(barras)
    monkeypatch.setattr(ing, "YFinanceProvider", lambda: prov)
    monkeypatch.setattr(ing, "livre_gb", lambda: livre)
    monkeypatch.setattr(ing.time, "sleep", lambda s: None)
    monkeypatch.setattr(ing.repo, "upsert_prices_daily", lambda c, s, r, source: len(r))
    monkeypatch.setattr(ing.repo, "upsert_dividends", lambda *a, **k: 0)
    monkeypatch.setattr(ing.repo, "upsert_splits", lambda *a, **k: 0)
    return _Eng(conn), conn, prov


def test_aplicar_so_baixa_quem_falta_e_conta_quem_o_yahoo_nao_tem(monkeypatch):
    eng, conn, prov = _setup(monkeypatch, {"AAA"},
                             {"BBB": [_barra("2020-01-02"), _barra("2020-01-03")]})
    r = ing.aplicar(eng, "k", lote=25, pausa=0, limite=None)
    assert prov.baixados == ["BBB", "CCC"]          # AAA ja concluido: nao baixa de novo
    assert r["feitos"] == 1 and r["sem_preco_no_yahoo"] == 1
    assert r["barras_gravadas"] == 2 and r["sem_preco"] == ["CCC"]


def test_aplicar_para_quando_o_disco_cai_abaixo_do_piso(monkeypatch):
    eng, conn, prov = _setup(monkeypatch, set(), {}, livre=ing.PISO_DISCO_GB - 0.1)
    r = ing.aplicar(eng, "k", lote=25, pausa=0, limite=None)
    assert r["parou"] == "disco abaixo do piso" and prov.baixados == []


def test_baixar_guarda_o_estado_antes_de_escrever(monkeypatch):
    eng, conn, prov = _setup(monkeypatch, set(), {"AAA": [_barra("2020-01-02")]})
    ing.baixar_simbolo(eng, prov, "k", "AAA")
    sqls = [s for s, _ in conn.chamadas]
    i_linhas = next(i for i, s in enumerate(sqls) if ing.TAB_LINHAS in s)
    i_marca = next(i for i, s in enumerate(sqls) if "SET concluido_em" in s)
    assert i_linhas < i_marca
    assert any("ON CONFLICT DO NOTHING" in s for s in sqls)   # o "antes" nunca e sobrescrito


def test_desfazer_restaura_o_diario_e_refaz_o_derivado(monkeypatch):
    chamadas = []
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)]))])
    monkeypatch.setattr(ing, "derive_prices_monthly",
                        lambda e, simbolos=None: chamadas.append(("mensal", simbolos)) or {})
    r = ing.desfazer(_Eng(conn), "k")
    sqls = [s for s, _ in conn.chamadas]
    apaga = next(i for i, s in enumerate(sqls) if "DELETE FROM market_us.prices_daily" in s)
    volta = next(i for i, s in enumerate(sqls) if f"FROM {ing.TAB_LINHAS}" in s)
    assert apaga < volta
    assert any("SET first_trade_date = b.first_trade_antes" in s for s in sqls)
    assert chamadas == [("mensal", ["AAA"])] and r["desfeito"] is True


def test_derivar_so_antecipa_first_trade_date_e_fica_na_coorte(monkeypatch):
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)])),
                  ("UPDATE market_us.assets", _Res(rowcount=1))])
    monkeypatch.setattr(ing, "derive_prices_monthly", lambda e, simbolos=None: {"ok": True})
    r = ing.derivar(_Eng(conn), "k")
    upd = next(s for s, _ in conn.chamadas if "UPDATE market_us.assets" in s)
    assert "m.dmin < a.first_trade_date" in upd and "a.symbol = ANY(:s)" in upd
    mcap = [p for s, p in conn.chamadas if "market_cap_history" in s]
    assert mcap and mcap[0] == {"simbolos": ["AAA"]}
    assert r["first_trade_date_alterados"] == 1


def test_derivar_so_toca_quem_tem_backup_concluido_para_o_desfazer_cobrir(monkeypatch):
    """Simbolo da coorte sem preco na Yahoo nao tem backup: o derivar nao pode mexer nele."""
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)])),
                  ("UPDATE market_us.assets", _Res(rowcount=1))])
    monkeypatch.setattr(ing, "derive_prices_monthly", lambda e, simbolos=None: {"ok": True})
    ing.derivar(_Eng(conn), "k")
    sel = next(s for s, _ in conn.chamadas if "FROM market_us.precos_vivas_backup" in s)
    assert "concluido_em IS NOT NULL" in sel and "desfeito_em IS NULL" in sel
    assert not any("ligacao_vivas_backup" in s and "SELECT symbol" in s for s, _ in conn.chamadas)
