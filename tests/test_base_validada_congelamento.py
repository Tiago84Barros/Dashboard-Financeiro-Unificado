"""Congelamento da versão: do relatório ao plano, sem banco (dado sintético)."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from core.base_validada import congelamento as K
from core.base_validada import inventario
from core.base_validada import versao as V
from scripts import validar_base as VB

CORTE = date(2026, 12, 1)


def _chk(nome, status="aviso", excluidos=(), dias=()):
    return {"nome": nome, "status": status, "resumo": "x",
            "excluidos": [{"chave": c, "motivo": "m"} for c in excluidos],
            "dias": [{"chave": c, "data": d, "acao": a, "motivo": "m"} for c, d, a in dias]}


def test_exclusoes_vao_para_as_tabelas_de_destino():
    ex = K.exclusoes_por_tabela([
        _chk("Cruzamento B3: brapi × COTAHIST", excluidos=["AAAA3"]),
        _chk("Saltos: EUA (yfinance)", dias=[("ZZZ", "2020-01-02", "tirar"),
                                             ("YYY", "2021-03-04", "quebra")]),
        _chk("Datas: velas mensais da brapi carimbadas no dia 1", excluidos=["grupo/dia 1"]),
        _chk("BOVA11 × IBOV", status="passou"),
    ])
    assert set(ex) == {"market.historical_prices", "market.price_adjustment_factor",
                       "market_us.prices_daily"}
    assert ex["market.historical_prices"][0]["chave"] == "AAAA3"
    assert {e["acao"] for e in ex["market_us.prices_daily"]} == {"tirar", "quebra"}


def test_exclusao_sem_destino_faz_o_congelamento_falhar():
    with pytest.raises(V.BaseNaoValidada, match="Checagem nova"):
        K.exclusoes_por_tabela([_chk("Checagem nova", excluidos=["X"])])


def test_destinos_estao_no_inventario():
    for destinos in K.DESTINO_EXCLUSOES.values():
        assert set(destinos) <= set(inventario.POR_NOME)


def test_toda_checagem_do_mapa_existe_no_roteiro():
    """Nome renomeado no roteiro deixaria a exclusão sem destino: o mapa segue o código."""
    fonte = Path(VB.__file__).read_text(encoding="utf-8")
    for nome in [*K.DESTINO_EXCLUSOES, *K.SO_REGISTRO]:
        assert f'"{nome}"' in fonte, nome


def test_relatorio_sintetico_com_todos_os_destinos():
    rel = [_chk(n, excluidos=["SINT1"]) for n in K.DESTINO_EXCLUSOES]
    rel += [_chk(n, excluidos=["grupo"]) for n in K.SO_REGISTRO]
    ex = K.exclusoes_por_tabela(rel)
    esperadas = {t for ds in K.DESTINO_EXCLUSOES.values() for t in ds}
    assert set(ex) == esperadas


def _imp(**mudou):
    base = {"market.dividends": [10, "1"], "market_us.prices_daily": [20, "2"]}
    return {**base, **mudou}


def test_impressao_igual_libera():
    K.conferir_impressoes({"impressoes": {"inicio": _imp(), "fim": _imp()}}, _imp())


def test_impressao_ausente_ou_mudada_recusa():
    with pytest.raises(V.BaseNaoValidada, match="não guarda a impressão"):
        K.conferir_impressoes({}, _imp())
    mudou = _imp(**{"market.dividends": [11, "9"]})
    with pytest.raises(V.BaseNaoValidada, match="durante a validação"):
        K.conferir_impressoes({"impressoes": {"inicio": _imp(), "fim": mudou}}, mudou)
    with pytest.raises(V.BaseNaoValidada, match="desde a validação.*market.dividends"):
        K.conferir_impressoes({"impressoes": {"inicio": _imp(), "fim": _imp()}},
                              {**_imp(), "market.dividends": (11, "9")})


def test_impressoes_medem_todo_o_inventario_ate_o_corte(monkeypatch):
    vistos = []
    monkeypatch.setattr(V, "medir", lambda con, f, filtro: (vistos.append((f, filtro)), (1, "0"))[1])
    monkeypatch.setattr(K, "_existe", lambda con, t: True)
    imp = K.impressoes(None, CORTE)
    assert set(imp) == set(inventario.POR_NOME)
    assert all("NOT" not in filtro for _, filtro in vistos)
    com_data = {t.nome for t in inventario.TABELAS if t.coluna_data}
    assert all("2026-12-01" in filtro for f, filtro in vistos if f in com_data)
    # o mapa de trocas de código também é impresso: troca nova depois da
    # validação barra o congelamento (achado do Codex no PR #1000)
    assert dict(vistos)["market.ticker_alias"] == "TRUE"


def test_troca_de_codigo_nova_barra_o_congelamento():
    imp = {t.nome: [1, "0"] for t in inventario.TABELAS}
    agora = {**imp, "market.ticker_alias": [2, "7"]}
    with pytest.raises(V.BaseNaoValidada, match="ticker_alias"):
        K.conferir_impressoes({"impressoes": {"inicio": imp, "fim": imp}}, agora)


def test_tabela_ausente_nao_derruba_a_validacao_mas_barra_o_congelamento(monkeypatch):
    monkeypatch.setattr(V, "medir", lambda con, f, filtro: (1, "0"))
    monkeypatch.setattr(K, "_existe", lambda con, t: "saidas_av" not in t)
    imp = K.impressoes(None, CORTE)
    assert imp["market_us.saidas_av_busca"] is None
    with pytest.raises(V.BaseNaoValidada, match="inexistente.*saidas_av_busca"):
        K.conferir_impressoes({"impressoes": {"inicio": imp, "fim": imp}}, imp)


def test_plano_cobre_o_inventario_com_nomes_validos():
    ex = {"market.dividends": [{"chave": "AAAA3", "motivo": "m"}]}
    p = K.plano("base_2026-12-01", CORTE, ex)
    assert set(p) == set(inventario.POR_NOME)
    for nome, t in p.items():
        assert V._IDENT_OK.match(t["fisica"])
        assert len(t["fisica"].split(".")[1]) <= 63  # limite de identificador do Postgres
        assert t["copia"] == inventario.POR_NOME[nome].copiar
        assert ("base_validada." in t["fisica"]) == t["copia"]
    assert "AAAA3" in p["market.dividends"]["filtro"]


def _relatorio(tmp_path, monkeypatch, grupos, corte=CORTE):
    monkeypatch.setattr(VB, "DIR_RELATORIOS", tmp_path)
    (tmp_path / f"{corte}.json").write_text(
        json.dumps({"corte": str(corte), "grupos": grupos,
                    "regras": VB.impressao_das_regras()}), encoding="utf-8")


def test_congelar_exige_relatorio_completo(tmp_path, monkeypatch):
    monkeypatch.setattr(VB, "DIR_RELATORIOS", tmp_path)
    with pytest.raises(V.BaseNaoValidada, match="relatório completo"):
        VB.congelar("base_2026-12-01", CORTE, [], False)
    _relatorio(tmp_path, monkeypatch, {"datas": [_chk("a", "passou")]})
    with pytest.raises(V.BaseNaoValidada, match="não tem as checagens"):
        VB.congelar("base_2026-12-01", CORTE, [], False)


def test_congelar_recusa_bloqueio_sem_aceite_antes_do_banco(tmp_path, monkeypatch):
    grupos = {g: [_chk(g, "passou")] for g in VB.CHECAGENS}
    grupos["horizonte"] = [_chk("Horizonte", "reprovou")]
    _relatorio(tmp_path, monkeypatch, grupos)
    monkeypatch.setattr(VB, "_engine", lambda: pytest.fail("não devia abrir o banco"))
    with pytest.raises(V.BaseNaoValidada, match="Horizonte"):
        VB.congelar("base_2026-12-01", CORTE, [], False)
    with pytest.raises(V.BaseNaoValidada, match="não está no relatório"):
        VB.congelar("base_2026-12-01", CORTE, ["Outra=ok"], False)


def test_aceite_precisa_de_justificativa():
    assert VB._aceites(["Horizonte=avaliado"]) == {"Horizonte": "avaliado"}
    with pytest.raises(V.BaseNaoValidada):
        VB._aceites(["Horizonte="])


class _DbFalso:
    def __init__(self):
        self.sqls = []

    def df(self, sql, **p):
        self.sqls.append((sql, p))
        if "source, count" in sql:
            return pd.DataFrame({"source": [], "n": []})
        if "count(" in sql:
            return pd.DataFrame({"n": [0]})
        return pd.DataFrame({"date": pd.to_datetime(["2026-11-30"])})


def test_datas_olham_so_ate_o_corte_e_o_futuro_e_depois_de_hoje():
    db = _DbFalso()
    ctx = {"cal_b3": (None, set()), "cal_us": (None, set())}
    out = VB.ck_datas(db, CORTE, ctx)
    distintas = [s for s, _ in db.sqls if "select distinct" in s]
    assert distintas and all("<= :c" in s for s in distintas)
    futuras = [s for s, _ in db.sqls if "current_date" in s]
    assert len(futuras) == len(distintas)
    assert any(r.nome == "Datas: preço com data depois de hoje" and r.status == "passou"
               for r in out)


def test_etf_e_indice_comparados_no_mesmo_ultimo_pregao():
    import pandas as pd
    a = pd.DataFrame({"date": pd.bdate_range("2026-11-02", "2026-12-15"), "close": 1.0})
    b = pd.DataFrame({"date": pd.bdate_range("2026-11-02", "2026-12-18"), "close": 1.0})
    a2, b2 = VB._ate_fim_comum(a, b)
    assert a2["date"].max() == b2["date"].max() == pd.Timestamp("2026-12-15")


class _ConCongelar:
    def __init__(self):
        self.commits = 0

    def execution_options(self, **k):
        return self

    def execute(self, *a, **k):
        return self

    def scalar(self):
        return 0

    def commit(self):
        self.commits += 1

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_manifesto_que_nao_grava_desfaz_as_copias(tmp_path, monkeypatch):
    """Escrita do manifesto falhou: nada é commitado, e o congelamento pode ser repetido."""
    grupos = {g: [_chk(g, "passou")] for g in VB.CHECAGENS}
    _relatorio(tmp_path, monkeypatch, grupos)
    con = _ConCongelar()
    monkeypatch.setattr(VB, "_engine", lambda: type("E", (), {"connect": lambda s: con})())
    monkeypatch.setattr(K, "impressoes", lambda c, corte: {})
    monkeypatch.setattr(K, "conferir_impressoes", lambda rel, agora: None)
    monkeypatch.setattr(V, "medir", lambda c, t, f: (1, "0"))
    monkeypatch.setattr(V, "caminho", lambda nome: tmp_path / "v" / f"{nome}.json")

    def falha(*a, **k):
        raise OSError("disco cheio")
    monkeypatch.setattr(V, "gravar", falha)
    monkeypatch.setattr(V, "marcar_vigente", lambda n: pytest.fail("não devia virar vigente"))
    with pytest.raises(OSError):
        VB.congelar("base_2026-12-01", CORTE, [], True)
    assert con.commits == 0


def test_sobrevivencia_so_ve_preco_ate_o_corte(monkeypatch):
    class Db(_DbFalso):
        def df(self, sql, **p):
            self.sqls.append((sql, p))
            if "to_regclass" in sql:
                return pd.DataFrame({"t": [True]})
            if "delisted_date" in sql:
                return pd.DataFrame(columns=["ticker", "data_saida", "ultima_data"])
            return pd.DataFrame(columns=["ticker", "ultima_data"])
    monkeypatch.setattr(VB, "saidas_b3", lambda: pd.DataFrame(
        {"ticker": ["VELHA3", "NOVA3"], "data_saida": ["2020-01-02", "2026-12-20"]}))
    vistas = []
    real = VB.C.checar_sobrevivencia
    monkeypatch.setattr(VB.C, "checar_sobrevivencia",
                        lambda s, u, **k: vistas.append(s) or real(s, u, **k))
    db = Db()
    VB.ck_sobrevivencia(db, CORTE, {})
    precos = [s for s, _ in db.sqls if "prices_daily" in s or "b3_security_history" in s]
    assert precos and all(":c" in s for s in precos)
    assert all("month_date <= :c" in s for s, _ in db.sqls if "saidas_av" in s and "max(" in s)
    assert list(vistas[-1]["ticker"]) == ["VELHA3"]  # saída depois do corte fica fora


def test_preco_invalido_esta_no_mapa_de_destino():
    for t in ("market.b3_security_history", "market.fii_b3_security_history",
              "market_us.prices_daily", "market_us.prices_monthly"):
        assert any(t in v for k, v in K.DESTINO_EXCLUSOES.items() if k.startswith("Preço inválido"))


def test_defeito_do_diario_eua_vai_ao_mensal():
    mensal = pd.DataFrame({"symbol": ["X"] * 3 + ["Y"] * 2,
                           "month_end": ["2020-01-31", "2020-02-28", "2020-03-31",
                                         "2020-01-31", "2020-02-28"]})
    dias = [{"chave": "X", "data": "2020-01-31", "acao": "tirar", "motivo": "vai e volta"},
            {"chave": "X", "data": "2020-01-15", "acao": "tirar", "motivo": "meio do mês"},
            {"chave": "Y", "data": "2020-02-10", "acao": "quebra", "motivo": "escala"}]
    out = {(e["chave"], e["data"], e["acao"]) for e in K.propagar_ao_mensal(dias, mensal)}
    assert out == {("X", "2020-01-31", "tirar"), ("X", "2020-02-28", "quebra"),
                   ("Y", "2020-02-28", "quebra")}


def test_leitor_fica_so_leitura_mesmo_sem_temp_file_limit():
    class Con:
        def __init__(self):
            self.sqls, self.ro = [], "off"

        def execute(self, sql):
            s = str(sql)
            self.sqls.append(s)
            if "temp_file_limit" in s:
                raise PermissionError("sem permissão")
            if "READ ONLY" in s:
                self.ro = "on"
            return self

        def scalar(self):
            return self.ro

        def rollback(self):
            self.ro = "off"  # o rollback desfaz o que a transação mudou

        def commit(self):
            pass

    con = Con()
    VB.Leitor(type("E", (), {"connect": lambda s: con})())
    assert con.ro == "on"
    assert con.sqls.index(next(s for s in con.sqls if "READ ONLY" in s)) > 0


def test_ajustado_eua_e_checado_alem_do_bruto():
    """Defeito só no ajustado (o que o mensal e o painel usam) não passa calado."""
    class Db:
        def __init__(self):
            self.sqls = []
            self.con = type("C", (), {"rollback": lambda s: None})()

        def df(self, sql, **kw):
            self.sqls.append(sql)
            if "count(distinct" in sql:
                return pd.DataFrame({"n": [1]})
            if "select distinct" in sql:
                return pd.DataFrame({"a": ["X"]})
            if "split_date" in sql:
                return pd.DataFrame({"ticker": [], "date": []})
            return pd.DataFrame({"ticker": [], "date": [], "close": [],
                                 "r": [], "r_seguinte": []})

    db = Db()
    out = VB.ck_saltos(db, date(2026, 12, 1), {"ev_b3": pd.DataFrame({"ticker": [], "date": []})})
    nomes = {r.nome for r in out}
    assert "Saltos: EUA ajustado (yfinance)" in nomes
    assert "Saltos: EUA ajustado (yfinance)" in K.DESTINO_EXCLUSOES
    assert any("lag(coalesce(adjusted_close, close))" in s for s in db.sqls)
    inval = [s for s in db.sqls if "is null" in s and "prices_" in s]
    assert len(inval) == 2 and all("coalesce(adjusted_close, close) <= 0" in s for s in inval)


def test_relatorio_de_outras_regras_nao_congela(tmp_path, monkeypatch):
    grupos = {g: [_chk(g, "passou")] for g in VB.CHECAGENS}
    _relatorio(tmp_path, monkeypatch, grupos)
    j = json.loads((tmp_path / f"{CORTE}.json").read_text(encoding="utf-8"))
    j["regras"] = "0" * 64  # gerado antes de uma checagem nova entrar
    (tmp_path / f"{CORTE}.json").write_text(json.dumps(j), encoding="utf-8")
    monkeypatch.setattr(VB, "_engine", lambda: pytest.fail("não devia abrir o banco"))
    with pytest.raises(V.BaseNaoValidada, match="outra versão das regras"):
        VB.congelar("base_2026-12-01", CORTE, [], False)


def test_impressao_das_regras_ignora_fim_de_linha(tmp_path):
    for i, nome in enumerate(VB.ARQUIVOS_DAS_REGRAS):
        (tmp_path / nome).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / nome).write_bytes(f"x = {i}\n".encode())
    a = VB.impressao_das_regras(tmp_path)
    for nome in VB.ARQUIVOS_DAS_REGRAS:
        (tmp_path / nome).write_bytes((tmp_path / nome).read_bytes().replace(b"\n", b"\r\n"))
    assert VB.impressao_das_regras(tmp_path) == a
    (tmp_path / VB.ARQUIVOS_DAS_REGRAS[1]).write_bytes(b"x = 99\n")
    assert VB.impressao_das_regras(tmp_path) != a


def test_copias_anteriores_mais_nova_primeiro_sem_repetir_fisica():
    t = "market.dividends"
    ms = [{"nome": "base_2026-12-18", "aprovada": True,
           "tabelas": {t: {"copia": True, "fisica": "base_validada.v2026_12_18__market__dividends"}}},
          {"nome": "base_2026-12-19", "aprovada": True,
           "tabelas": {t: {"copia": True, "fisica": "base_validada.v2026_12_18__market__dividends"}}},
          {"nome": "base_2026-12-20", "aprovada": True,
           "tabelas": {t: {"copia": True, "fisica": "base_validada.v2026_12_20__market__dividends"}}},
          {"nome": "base_2026-12-21", "aprovada": True,
           "tabelas": {t: {"copia": False, "fisica": t}}}]
    assert K.copias_anteriores(t, ms) == [
        ("base_2026-12-20", "base_validada.v2026_12_20__market__dividends"),
        ("base_2026-12-19", "base_validada.v2026_12_18__market__dividends")]


class _ConReuso(_ConCongelar):
    """Registra o SQL; só a cópia antiga de market.dividends existe."""

    def __init__(self):
        super().__init__()
        self.sqls: list[str] = []
        self._ult = ""

    def execute(self, sql, params=None, **k):
        self.sqls.append(str(sql))
        self._ult = (params or {}).get("t", "")
        return self

    def scalar(self):
        return self._ult == "base_validada.vantiga__market__dividends"


def test_congelar_reaproveita_copia_igual_e_nao_copia_de_novo(tmp_path, monkeypatch):
    grupos = {g: [_chk(g, "passou")] for g in VB.CHECAGENS}
    _relatorio(tmp_path, monkeypatch, grupos)
    con = _ConReuso()
    monkeypatch.setattr(VB, "_engine", lambda: type("E", (), {"connect": lambda s: con})())
    monkeypatch.setattr(K, "impressoes", lambda c, corte: {})
    monkeypatch.setattr(K, "conferir_impressoes", lambda rel, agora: None)
    monkeypatch.setattr(V, "medir", lambda c, t, f: (1, "0"))
    monkeypatch.setattr(V, "caminho", lambda nome: tmp_path / "v" / f"{nome}.json")
    monkeypatch.setattr(K, "copias_anteriores", lambda tab: (
        [("base_antiga", "base_validada.vantiga__market__dividends")]
        if tab == "market.dividends" else []))
    gravados = {}
    monkeypatch.setattr(V, "gravar", lambda m, tornar_vigente=False: gravados.setdefault(
        "m", m) and tmp_path / "m.json")
    monkeypatch.setattr(V, "marcar_vigente", lambda n: None)
    assert VB.congelar("base_2026-12-01", CORTE, [], True) == 0
    t = gravados["m"]["tabelas"]["market.dividends"]
    assert t["fisica"] == "base_validada.vantiga__market__dividends"
    assert t["reaproveitada_de"] == "base_antiga"
    criadas = [s for s in con.sqls if s.startswith("CREATE TABLE")]
    assert criadas and not any("market__dividends" in s for s in criadas)
    # tabela sem cópia anterior continua copiada
    hp = gravados["m"]["tabelas"]["market.historical_prices"]
    assert "reaproveitada_de" not in hp and any(hp["fisica"] in s for s in criadas)


def test_copia_anterior_diferente_nao_e_reaproveitada(monkeypatch):
    class Con:
        def execute(self, *a, **k):
            return self

        def scalar(self):
            return True
    medidas = {"base_validada.va": (10, "1"), "base_validada.vb": (9, "1")}
    monkeypatch.setattr(V, "medir", lambda c, f, filtro: medidas[f])
    ant = [("base_a", "base_validada.va"), ("base_b", "base_validada.vb")]
    assert K.copia_reaproveitavel(Con(), "true", (9, "1"), ant) == ("base_b", "base_validada.vb")
    assert K.copia_reaproveitavel(Con(), "true", (9, "2"), ant) is None
