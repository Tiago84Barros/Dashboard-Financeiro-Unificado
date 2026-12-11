# -*- coding: utf-8 -*-
"""Ligar so as empresas vivas da rodada `--alvo ativos` ao ranking (escopo fechado)."""
from __future__ import annotations

from contextlib import contextmanager

from data_pipeline.us import enrichment
from scripts import ligar_ativos_vivos_ao_ranking_us as lig


class _Res:
    def __init__(self, rows=(), rowcount=0, valor=None):
        self._rows, self.rowcount, self._valor = list(rows), rowcount, valor

    def scalar(self):
        return self._valor

    def mappings(self):
        return self

    def all(self):
        return self._rows

    def __iter__(self):
        return iter(self._rows)

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, respostas):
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


def _linha_ativo(i, company_id, symbol):
    # colunas que `classify_assets` le de cada ativo
    return {"id": i, "company_id": company_id, "symbol": symbol,
            "security_type": "common", "sector": "Services", "industry": "Software",
            "name": f"Empresa {symbol}", "is_reit": False,
            "is_investment_company": False, "reit_election": False,
            "has_income": True, "has_balance": True, "has_cashflow": True,
            "has_revenue": True}


def _eng_classificacao():
    ativos = [_linha_ativo(1, 10, "AAA"),          # fora da coorte, ja vinculado
              _linha_ativo(2, 20, "BBB"),          # na coorte
              _linha_ativo(3, 20, "BBBX")]         # mesma emissora, menor giro
    conn = _Conn([
        ("LEFT JOIN market_us.companies", _Res(ativos)),
        ("FROM market_us.prices_daily", _Res([("BBB", 9e7), ("BBBX", 1e5), ("AAA", 5e6)])),
    ])
    return _Eng(conn), conn


def _atualizacoes_de_status(conn):
    ups = [p for s, p in conn.chamadas if "SET analysis_status" in s]
    return {u["id"]: u["status"] for lote in ups for u in lote}


def test_classify_sem_ids_continua_global_e_faz_o_vinculo_por_simbolo():
    eng, conn = _eng_classificacao()
    enrichment.classify_assets(eng)
    assert any("WITH statement_map" in s for s, _ in conn.chamadas)
    assert set(_atualizacoes_de_status(conn)) == {1, 2, 3}


def test_classify_com_ids_so_escreve_nos_ids_e_nao_refaz_o_vinculo():
    eng, conn = _eng_classificacao()
    enrichment.classify_assets(eng, ids={2, 3})
    assert not any("WITH statement_map" in s for s, _ in conn.chamadas)
    assert set(_atualizacoes_de_status(conn)) == {2, 3}


def test_classify_restrito_equivale_ao_global_nos_ativos_da_coorte():
    eng_g, conn_g = _eng_classificacao()
    enrichment.classify_assets(eng_g)
    eng_r, conn_r = _eng_classificacao()
    enrichment.classify_assets(eng_r, ids={2, 3})
    g, r = _atualizacoes_de_status(conn_g), _atualizacoes_de_status(conn_r)
    assert {i: g[i] for i in (2, 3)} == r
    # uma companhia, um ticker elegivel: o de maior giro fica, o irmao sai
    assert r == {2: "eligible", 3: "excluded"}


def test_classify_com_ids_vazio_nao_grava_nada():
    eng, conn = _eng_classificacao()
    enrichment.classify_assets(eng, ids=set())
    assert not any("SET analysis_status" in s for s, _ in conn.chamadas)


def test_simbolo_da_demonstracao_e_o_de_maior_giro_do_mesmo_cik():
    cands = [{"company_id": 20, "symbol": "BBB"}, {"company_id": 20, "symbol": "BBBX"},
             {"company_id": 30, "symbol": "CCC"}]
    r = lig.escolher_simbolos(cands, {"BBB": 9e7, "BBBX": 1e5, "CCC": None})
    assert r == {20: "BBB", 30: "CCC"}


def test_valor_de_mercado_restrito_mantem_a_regra_e_so_filtra_simbolos():
    sql = lig.sql_mcap_restrito()
    assert enrichment._SQL_MARKET_CAP_UPSERT.split("WHERE p.adjusted_close > 0")[0] in sql
    assert "AND p.symbol = ANY(:simbolos)" in sql
    # a limpeza de fosseis e global e nao entra aqui
    assert "DELETE" not in sql


def test_aplicar_sem_candidatos_nao_grava():
    conn = _Conn([])
    r = lig.aplicar(_Eng(conn), "us_ativos_cik_x")
    assert r["aplicado"] is False
    assert not any(s.strip().startswith(("UPDATE", "INSERT", "CREATE")) for s, _ in conn.chamadas)


def test_aplicar_recusa_se_ja_ha_valor_de_mercado_dos_simbolos():
    cand = {"asset_id": 2, "symbol": "BBB", "company_id": 20, "cik": "0000000020",
            "analysis_status": "unresolved", "status_reason": "x",
            "classified_at": None, "updated_at": None}
    conn = _Conn([
        ("lpad(substring", _Res([cand])),
        ("FROM market_us.market_cap_history WHERE symbol", _Res(valor=5)),
    ])
    r = lig.aplicar(_Eng(conn), "us_ativos_cik_x")
    assert r["aplicado"] is False and r["mcap_ja_existente"] == 5
    assert not any(s.strip().startswith(("UPDATE", "INSERT")) for s, _ in conn.chamadas)


def test_desfazer_sem_backup_nao_faz_nada():
    conn = _Conn([])
    assert lig.desfazer(_Eng(conn), "us_ativos_cik_x")["desfeito"] is False
    assert not any(s.strip().startswith(("UPDATE", "DELETE")) for s, _ in conn.chamadas)


def test_desfazer_devolve_o_estado_anterior_e_so_apaga_o_derivado_da_coorte():
    linha = {"run_key": "r", "asset_id": 2, "symbol": "BBB", "company_id": 20,
             "status_antes": "unresolved", "motivo_antes": "sem vínculo CIK/demonstrações",
             "classified_at_antes": None, "updated_at_antes": None}
    conn = _Conn([("FROM market_us.ligacao_vivas_backup", _Res([linha]))])
    r = lig.desfazer(_Eng(conn), "r")
    assert r["desfeito"] is True and r["ativos"] == 1
    sqls = [s for s, _ in conn.chamadas]
    assert any("SET company_id = NULL" in s for s in sqls)
    dele = [(s, p) for s, p in conn.chamadas if s.strip().startswith("DELETE")]
    assert len(dele) == 1 and "market_cap_history" in dele[0][0]
    assert dele[0][1] == {"s": ["BBB"], "f": lig.FONTE_MCAP}


def test_simbolo_da_demonstracao_ignora_classe_adicional_mesmo_com_giro_maior():
    # ABCP e classe adicional de ABC: a classificacao o exclui qualquer que seja o
    # giro, entao as demonstracoes tem de ficar com ABC.
    cands = [{"company_id": 40, "symbol": "ABC"}, {"company_id": 40, "symbol": "ABCP"}]
    assert lig.escolher_simbolos(cands, {"ABC": 1e5, "ABCP": 9e7}) == {40: "ABC"}


def test_coorte_aceita_uma_execucao_por_run_key_com_o_mesmo_prefixo():
    # a ingestao grava `..._AAAAMMDD_HHMMSS`: piloto e carga cheia do mesmo dia nao
    # se atropelam, e a coorte junta as janelas de todas
    assert "LIKE" in lig.SQL_COORTE and "r.run_key = :run" in lig.SQL_COORTE
    assert "DISTINCT" in lig.SQL_COORTE


def test_reaplicar_depois_de_desfazer_reativa_o_backup(monkeypatch):
    cand = {"asset_id": 2, "symbol": "BBB", "company_id": 20, "cik": "0000000020",
            "analysis_status": "unresolved", "status_reason": "x",
            "classified_at": None, "updated_at": None}
    conn = _Conn([("lpad(substring", _Res([cand]))])
    monkeypatch.setattr(lig.enrichment, "classify_assets",
                        lambda eng, ids=None: {"statuses": {}})
    lig.aplicar(_Eng(conn), "us_ativos_cik_x")
    ins = [s for s, _ in conn.chamadas if "INSERT INTO market_us.ligacao_vivas_backup" in s]
    assert len(ins) == 1
    assert "DO UPDATE SET" in ins[0] and "desfeito_em = NULL" in ins[0]
    assert "DO NOTHING" not in ins[0]


def test_aplicar_retoma_quando_o_vinculo_gravou_e_a_classificacao_falhou(monkeypatch):
    # sem candidatos (ja ligados), mas o backup tem ativos ainda `unresolved`
    conn = _Conn([("to_regclass", _Res(valor="market_us.ligacao_vivas_backup")),
                  ("ligacao_vivas_backup b", _Res([(2,), (3,)]))])
    vistos = {}
    monkeypatch.setattr(lig.enrichment, "classify_assets",
                        lambda eng, ids=None: vistos.update(ids=ids) or {"statuses": {}})
    r = lig.aplicar(_Eng(conn), "us_ativos_cik_x")
    assert r["aplicado"] is True and r["retomada"] is True
    assert vistos["ids"] == {2, 3}
    # so classifica: nenhum vinculo, simbolo nem valor de mercado e regravado
    assert not any(s.strip().startswith(("UPDATE", "INSERT", "CREATE")) for s, _ in conn.chamadas)


def test_candidatos_so_de_ativo_vivo_e_nao_deslistado():
    # o erro `cik_sem_empresa` nao prova que o ativo vive: `log_unlinked_assets`
    # registra todo ativo sem vinculo, deslistado inclusive
    assert "a.is_active" in lig.SQL_CANDIDATOS
    assert "NOT a.is_delisted" in lig.SQL_CANDIDATOS


def test_coorte_da_ingestao_so_de_ativo_vivo_e_nao_deslistado():
    from scripts import ingerir_fundamentos_deslistadas_por_cik_us as ing
    sql = ing._SQL_ATIVOS
    assert "JOIN market_us.assets a ON a.symbol = e.symbol" in sql
    assert "a.is_active" in sql and "NOT a.is_delisted" in sql
    assert "a.company_id IS NULL" in sql


def test_aplicar_guarda_os_ids_dos_erros_que_fechou(monkeypatch):
    cand = {"asset_id": 2, "symbol": "BBB", "company_id": 20, "cik": "0000000020",
            "analysis_status": "unresolved", "status_reason": "x",
            "classified_at": None, "updated_at": None}
    conn = _Conn([("lpad(substring", _Res([cand])),
                  ("RETURNING id, symbol", _Res([(11, "BBB")]))])
    monkeypatch.setattr(lig.enrichment, "classify_assets",
                        lambda eng, ids=None: {"statuses": {}})
    r = lig.aplicar(_Eng(conn), "us_ativos_cik_x")
    assert r["erros_fechados"] == 1
    guarda = [p for s, p in conn.chamadas if "SET erros_fechados" in s]
    assert guarda == [{"ids": [11], "r": "us_ativos_cik_x", "s": "BBB"}]
    # a coluna entra tambem na tabela criada antes dela existir
    assert any("ADD COLUMN IF NOT EXISTS erros_fechados" in s for s, _ in conn.chamadas)


def _linha_backup(erros):
    return {"run_key": "r", "asset_id": 2, "symbol": "BBB", "company_id": 20,
            "status_antes": "unresolved", "motivo_antes": "x",
            "classified_at_antes": None, "updated_at_antes": None,
            "erros_fechados": erros}


def test_desfazer_reabre_so_os_erros_que_o_aplicar_fechou():
    conn = _Conn([("FROM market_us.ligacao_vivas_backup", _Res([_linha_backup([11])]))])
    r = lig.desfazer(_Eng(conn), "r")
    reabre = [(s, p) for s, p in conn.chamadas if "SET resolved = FALSE" in s]
    assert len(reabre) == 1
    sql, params = reabre[0]
    assert "id = ANY(:i)" in sql and "symbol = ANY" not in sql   # nada de erro antigo do simbolo
    assert params == {"i": [11]}
    assert r["ativos_sem_registro_de_erros"] == 0


def test_desfazer_de_backup_sem_registro_de_erros_nao_reabre_nenhum():
    conn = _Conn([("FROM market_us.ligacao_vivas_backup", _Res([_linha_backup(None)]))])
    r = lig.desfazer(_Eng(conn), "r")
    assert not any("SET resolved = FALSE" in s for s, _ in conn.chamadas)
    assert r["erros_reabertos"] == 0 and r["ativos_sem_registro_de_erros"] == 1


def test_coorte_so_conta_execucao_finalizada():
    # sem `finished_at` a janela nao tem teto e engoliria as execucoes seguintes
    assert "r.finished_at IS NOT NULL" in lig.SQL_COORTE
    assert "COALESCE(r.finished_at" not in lig.SQL_COORTE


def test_execucao_nao_finalizada_barra_o_aplicar_sem_gravar_nada():
    conn = _Conn([("r.finished_at IS NULL", _Res([("us_ativos_cik_20261211_101500",)]))])
    r = lig.aplicar(_Eng(conn), "us_ativos_cik_20261211")
    assert r["aplicado"] is False
    assert r["execucoes"] == ["us_ativos_cik_20261211_101500"]
    sqls = " ".join(s for s, _ in conn.chamadas)
    assert "INSERT" not in sqls and "UPDATE" not in sqls


def test_planejar_com_execucao_aberta_devolve_coorte_vazia():
    conn = _Conn([("r.finished_at IS NULL", _Res([("us_ativos_cik_x_1",)]))])
    p = lig.planejar(conn, "us_ativos_cik_x")
    assert p["nao_finalizadas"] == ["us_ativos_cik_x_1"]
    assert p["coorte"] == [] and p["candidatos"] == []
