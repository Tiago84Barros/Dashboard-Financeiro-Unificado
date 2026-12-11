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
        (f"SELECT DISTINCT symbol FROM {lig.TABELA_BACKUP}", _Res([("AAA",), ("BBB",), ("CCC",)])),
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
    assert any("SET first_trade_date = x.first_trade_date" in s and "x.asset_id = a.id" in s
               for s in sqls)
    assert chamadas == [("mensal", ["AAA"])] and r["desfeito"] is True


def test_derivar_so_antecipa_first_trade_date_e_fica_na_coorte(monkeypatch):
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)])),
                  ("UPDATE market_us.assets", _Res(rowcount=1))])
    monkeypatch.setattr(ing, "derive_prices_monthly", lambda e, simbolos=None: {"ok": True})
    r = ing.derivar(_Eng(conn), "k")
    upd = next(s for s, _ in conn.chamadas if "UPDATE market_us.assets" in s)
    assert "m.dmin < a.first_trade_date" in upd and "a.symbol = ANY(:s)" in upd
    mcap = [p for s, p in conn.chamadas if "INSERT INTO market_us.market_cap_history" in s]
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
    assert not any(s.lstrip().startswith("SELECT") and "ligacao_vivas_backup" in s
                   for s, _ in conn.chamadas)


def test_derivar_sem_simbolo_nao_deriva_o_armazem_inteiro(monkeypatch):
    """P1 do Codex: lista vazia em derive_prices_monthly significa 'sem filtro'."""
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([]))])
    chamadas = []
    monkeypatch.setattr(ing, "derive_prices_monthly",
                        lambda e, simbolos=None: chamadas.append(simbolos) or {})
    r = ing.derivar(_Eng(conn), "chave-desconhecida")
    assert chamadas == [] and r["simbolos"] == 0
    assert not any("UPDATE market_us.assets" in s or "market_cap_history" in s
                   for s, _ in conn.chamadas)


def test_refazer_derivados_com_lista_vazia_nao_faz_nada(monkeypatch):
    chamadas = []
    monkeypatch.setattr(ing, "derive_prices_monthly",
                        lambda e, simbolos=None: chamadas.append(simbolos) or {})
    conn = _Conn()
    r = ing.refazer_derivados(_Eng(conn), [], marcar_run_key="k")
    assert chamadas == [] and conn.chamadas == [] and r["mensal"] is None


def test_baixar_guarda_as_linhas_de_splits_e_nao_so_os_ids(monkeypatch):
    """P2 do Codex: o upsert de split atualiza no mesmo id; o id sozinho nao volta."""
    eng, conn, prov = _setup(monkeypatch, set(), {"AAA": [_barra("2020-01-02")]})
    ing.baixar_simbolo(eng, prov, "k", "AAA")
    sqls = [s for s, _ in conn.chamadas]
    guarda = next(i for i, s in enumerate(sqls) if f"INSERT INTO {ing.TAB_SPLITS}" in s)
    marca = next(i for i, s in enumerate(sqls) if "SET concluido_em" in s)
    assert guarda < marca and "numerator" in sqls[guarda]


def test_desfazer_devolve_a_linha_original_do_split(monkeypatch):
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)]))])
    monkeypatch.setattr(ing, "derive_prices_monthly", lambda e, simbolos=None: {})
    ing.desfazer(_Eng(conn), "k")
    sqls = [s for s, _ in conn.chamadas]
    volta = next(s for s in sqls if "INSERT INTO market_us.splits" in s)
    assert f"FROM {ing.TAB_SPLITS}" in volta and "DO UPDATE SET" in volta
    assert "numerator = EXCLUDED.numerator" in volta


def test_desfazer_so_marca_desfeito_depois_de_refazer_mensal_e_mcap(monkeypatch):
    """P2 do Codex: queda no meio nao pode deixar o simbolo 'desfeito' sem o derivado."""
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)]))])
    ordem = []
    monkeypatch.setattr(ing, "derive_prices_monthly",
                        lambda e, simbolos=None: ordem.append("mensal") or {})
    r = ing.desfazer(_Eng(conn), "k")
    sqls = [s for s, _ in conn.chamadas]
    marca = [i for i, s in enumerate(sqls) if "SET desfeito_em = NOW()" in s]
    mcap = [i for i, s in enumerate(sqls) if "INSERT INTO market_us.market_cap_history" in s]
    assert len(marca) == 1 and mcap and mcap[0] < marca[0]
    assert ordem == ["mensal"] and r["desfeito"] is True


def test_desfazer_interrompido_no_mensal_fica_pendente_e_retoma(monkeypatch):
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)]))])

    def quebra(e, simbolos=None):
        raise RuntimeError("queda")

    monkeypatch.setattr(ing, "derive_prices_monthly", quebra)
    try:
        ing.desfazer(_Eng(conn), "k")
    except RuntimeError:
        pass
    assert not any("SET desfeito_em = NOW()" in s for s, _ in conn.chamadas)


def test_mcap_restrito_remove_fossil_so_da_coorte_na_mesma_transacao():
    """P2 do Codex: o upsert restrito tambem tem de tirar a linha que a regra nao produz mais."""
    conn = _Conn([("ingested_at >= NOW()", _Res(valor=8)),
                  ("SELECT COUNT(*)", _Res(valor=10)),
                  ("DELETE FROM market_us.market_cap_history", _Res(rowcount=2))])
    r = lig.refazer_mcap_restrito(conn, ["AAA", "BBB"])
    dele = [(s, p) for s, p in conn.chamadas if "DELETE FROM market_us.market_cap_history" in s]
    assert len(dele) == 1 and "symbol = ANY(:s)" in dele[0][0] and "ingested_at < NOW()" in dele[0][0]
    assert dele[0][1]["s"] == ["AAA", "BBB"] and r["fosseis_removidos"] == 2


def test_mcap_restrito_nao_apaga_se_a_regeneracao_for_pequena_demais():
    conn = _Conn([("ingested_at >= NOW()", _Res(valor=1)),
                  ("SELECT COUNT(*)", _Res(valor=10))])
    r = lig.refazer_mcap_restrito(conn, ["AAA"])
    assert r["fosseis_removidos"] == 0
    assert not any("DELETE FROM" in s for s, _ in conn.chamadas)


def test_mcap_restrito_lista_vazia_nao_toca_o_banco():
    conn = _Conn()
    assert lig.refazer_mcap_restrito(conn, [])["upsert"] == 0 and conn.chamadas == []


def test_coorte_pede_simbolos_distintos():
    """P1 do Codex: o mesmo simbolo em duas bolsas nao pode ser baixado duas vezes."""
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT DISTINCT symbol", _Res([("AAA",)]))])
    assert ing.simbolos_da_coorte(conn, "k") == ["AAA"]
    assert any("SELECT DISTINCT symbol" in s for s, _ in conn.chamadas)


def test_backup_ja_existente_nao_ganha_linhas_novas(monkeypatch):
    """O 2o download do mesmo simbolo nao copia o que o 1o acabou de gravar."""
    eng, conn, prov = _setup(monkeypatch, set(), {"AAA": [_barra("2020-01-02")]})
    conn.respostas.insert(0, (f"SELECT 1 FROM {ing.TAB_SIMBOLOS}", _Res(valor=1)))
    ing.baixar_simbolo(eng, prov, "k", "AAA")
    sqls = [s for s, _ in conn.chamadas]
    assert not any(s.lstrip().startswith("INSERT INTO") and "precos_vivas" in s for s in sqls)


def test_backup_do_first_trade_date_e_por_asset_id_e_so_da_coorte(monkeypatch):
    """P2 do Codex: LIMIT 1 por simbolo espalhava uma data por todas as bolsas."""
    eng, conn, prov = _setup(monkeypatch, set(), {"AAA": [_barra("2020-01-02")]})
    ing.baixar_simbolo(eng, prov, "k", "AAA")
    ins = next(s for s, _ in conn.chamadas if f"INSERT INTO {ing.TAB_ASSETS}" in s)
    assert "a.id" in ins and lig.TABELA_BACKUP in ins


def test_desfazer_restaura_first_trade_date_por_asset_id_e_o_legado_so_sem_tabela(monkeypatch):
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)]))])
    monkeypatch.setattr(ing, "derive_prices_monthly", lambda e, simbolos=None: {})
    ing.desfazer(_Eng(conn), "k")
    legado = next(s for s, _ in conn.chamadas if "SET first_trade_date = b.first_trade_antes" in s)
    assert "NOT EXISTS" in legado and ing.TAB_ASSETS in legado   # nao sobrescreve quem tem por asset


def test_derivar_so_antecipa_assets_da_coorte(monkeypatch):
    conn = _Conn([("to_regclass", _Res(valor="x")),
                  ("SELECT symbol FROM market_us.precos_vivas_backup", _Res([("AAA",)])),
                  ("UPDATE market_us.assets", _Res(rowcount=1))])
    monkeypatch.setattr(ing, "derive_prices_monthly", lambda e, simbolos=None: {"ok": True})
    ing.derivar(_Eng(conn), "k")
    upd = next(s for s, _ in conn.chamadas if "UPDATE market_us.assets" in s)
    assert lig.TABELA_BACKUP in upd and "a.id IN" in upd
