"""Montadores da aba Tabelas do Controle Financeiro (consulta, conciliação, extratos).

Só dado sintético. As fontes do módulo da API são trocadas; nada toca banco nem rede.
O leitor de lançamentos falso aplica o filtro de verdade (``core.controle._filtrar_transacoes``),
então o teste exercita a mesma semântica do leitor real.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

import api.controle_financeiro_payload as cf
from api.comum import TelaIndisponivel
from core.controle import _filtrar_transacoes
from core.controle_financeiro_painel import LIMITE_TABELA
from tests.test_api_controle_financeiro_payload import _controle

HOJE = date(2026, 12, 15)


def _lanc(i, tipo_fluxo="expense", valor=-100.0, data=date(2026, 12, 3), categoria="Moradia",
          conta="Conta Corrente", fatura=False, descricao=None):
    return {
        "id": f"l{i}", "descricao": descricao or f"Lançamento {i}", "valor": valor,
        "data": data, "data_fmt": data.strftime("%d/%m/%Y"), "tipo": "x",
        "tipo_fluxo": tipo_fluxo,
        "tipo_label": {"income": "entrada", "expense": "saída", "investment": "investimento",
                       "transfer": "transferência"}[tipo_fluxo],
        "categoria": categoria, "conta": conta, "eh_fatura_cartao": fatura,
        "ano": data.year, "mes": data.month, "dia": data.day,
    }


def _lancamentos():
    return [
        _lanc(1, "income", 5000.0, date(2026, 12, 5), "Salário", descricao="Salário dezembro"),
        _lanc(2, "expense", -1500.0, date(2026, 12, 3), "Moradia", descricao="Aluguel"),
        _lanc(3, "expense", -300.0, date(2026, 12, 3), "Mercado", descricao="Mercado do bairro"),
        _lanc(4, "investment", -1000.0, date(2026, 12, 10), "Aporte", descricao="Aporte mensal"),
        _lanc(5, "expense", -80.0, date(2026, 12, 12), "Lazer", fatura=True, descricao="Cinema"),
        _lanc(6, "income", 4800.0, date(2026, 11, 5), "Salário", descricao="Salário novembro"),
        _lanc(7, "expense", -1500.0, date(2025, 12, 3), "Moradia", descricao="Aluguel 2025"),
    ]


@pytest.fixture
def lancamentos(monkeypatch):
    estado = {"txs": _lancamentos(), "pedidos": []}

    def leitor(tipo="Todos", categoria="Todas", ano=None, mes=None, dia=None, texto="",
               incluir_fatura_cartao=False):
        estado["pedidos"].append({"tipo": tipo, "categoria": categoria, "ano": ano, "mes": mes,
                                  "dia": dia, "texto": texto,
                                  "incluir_fatura_cartao": incluir_fatura_cartao})
        if isinstance(estado["txs"], Exception):
            raise estado["txs"]
        return _filtrar_transacoes(estado["txs"], tipo, categoria, ano, mes, dia, texto,
                                   incluir_fatura_cartao)

    monkeypatch.setattr(cf, "get_transacoes_filtradas_estrito", leitor)
    return estado


# ── /tabelas ─────────────────────────────────────────────────────────────────

def test_caminho_feliz_devolve_filtros_opcoes_kpis_e_linhas(lancamentos):
    r = cf.montar_tabelas()
    assert set(r) == {"filtros", "opcoes", "kpis", "linhas", "total", "limite", "meta", "avisos"}
    # Ano omitido = o mais recente com lançamento: 2026.
    assert r["filtros"] == {"tipo": "Todos", "categoria": "Todas", "ano": 2026, "mes": None,
                            "dia": None, "texto": "", "incluir_fatura": False}
    assert r["opcoes"] == {
        "categorias": ["Aporte", "Lazer", "Mercado", "Moradia", "Salário"],  # inclui a fatura
        "anos": [2026, 2025], "dias": []}
    # Fatura de cartão fica fora por padrão: 6 lançamentos de 2026 menos o cinema = 5.
    assert r["total"] == 5 and r["limite"] == LIMITE_TABELA and len(r["linhas"]) == 5
    assert r["kpis"] == {
        "total_filtrado": {"valor": 5000.0 + 1500.0 + 300.0 + 1000.0 + 4800.0, "quantidade": 5},
        "entradas": 9800.0, "saidas": 1800.0, "investimentos": 1000.0}
    assert r["avisos"] == []
    json.dumps(r)


def test_total_filtrado_e_a_quantidade_acompanham_as_linhas(lancamentos):
    r = cf.montar_tabelas(ano=2026, mes=12)
    assert r["kpis"]["total_filtrado"] == {"valor": 7800.0, "quantidade": 4}
    assert r["total"] == len(r["linhas"]) == 4


def test_linha_tem_o_formato_do_dashboard_mais_os_ids(lancamentos):
    linha = cf.montar_tabelas(ano=2026, mes=12, dia=5)["linhas"][0]
    assert linha == {"id": "l1", "data": "2026-12-05", "descricao": "Salário dezembro",
                     "categoria": "Salário", "tipo": "entrada", "tom": "positivo",
                     "valor": 5000.0, "conta": "Conta Corrente",
                     "categoria_id": None, "conta_id": None}


def test_linha_leva_os_ids_de_categoria_e_conta():
    """Nomes de categoria se repetem ("Outros"): o editor parte do id que a linha traz."""
    tx = {"id": "l9", "data": "2026-12-05", "descricao": "Compra teste", "valor": -10.0,
          "tipo": "despesa", "categoria": "Outros", "categoria_id": "c-o2",
          "conta": "Conta Teste", "conta_id": "k-1"}
    linha = cf._linha_tabela(tx)
    assert linha["categoria_id"] == "c-o2" and linha["conta_id"] == "k-1"
    assert {k: v for k, v in linha.items() if k not in ("categoria_id", "conta_id")} \
        == cf._linha_lancamento(tx)


def test_ano_omitido_e_o_mais_recente_e_todos_nao_filtra(lancamentos):
    assert cf.montar_tabelas()["filtros"]["ano"] == 2026
    r = cf.montar_tabelas(ano="todos")
    assert r["filtros"]["ano"] is None
    assert {x["data"][:4] for x in r["linhas"]} == {"2025", "2026"}
    assert lancamentos["pedidos"][-1]["ano"] is None
    assert cf.montar_tabelas(ano=2025)["filtros"]["ano"] == 2025


def test_ano_desconhecido_cai_no_mais_recente(lancamentos):
    assert cf.montar_tabelas(ano=1999)["filtros"]["ano"] == 2026


def test_sem_nenhum_lancamento_ano_e_none_e_nao_e_falha(lancamentos):
    lancamentos["txs"] = []
    r = cf.montar_tabelas()
    assert r["filtros"]["ano"] is None
    assert r["linhas"] == [] and r["total"] == 0
    assert r["opcoes"] == {"categorias": [], "anos": [], "dias": []}
    assert r["kpis"]["total_filtrado"] == {"valor": 0.0, "quantidade": 0}


def test_filtros_normalizados_sao_devolvidos_como_aplicados(lancamentos):
    r = cf.montar_tabelas(categoria="Inexistente", ano=2026, mes=13, dia=31)
    assert r["filtros"]["categoria"] == "Todas"
    assert r["filtros"]["mes"] is None and r["filtros"]["dia"] is None
    # O leitor recebeu os valores normalizados, não os pedidos.
    pedido = lancamentos["pedidos"][-1]
    assert (pedido["categoria"], pedido["mes"], pedido["dia"]) == ("Todas", None, None)


def test_dia_sem_lancamento_cai_em_todos_e_dia_com_lancamento_vale(lancamentos):
    assert cf.montar_tabelas(ano=2026, mes=12, dia=20)["filtros"]["dia"] is None
    r = cf.montar_tabelas(ano=2026, mes=12, dia=3)
    assert r["filtros"]["dia"] == 3
    assert r["opcoes"]["dias"] == [3, 5, 10, 12]
    assert {x["id"] for x in r["linhas"]} == {"l2", "l3"}


def test_dia_sem_mes_nao_vale(lancamentos):
    r = cf.montar_tabelas(ano=2026, dia=3)
    assert r["filtros"]["dia"] is None and r["opcoes"]["dias"] == []


def test_tipo_recorta_a_tabela_e_nao_os_cartoes(lancamentos):
    r = cf.montar_tabelas(tipo="Despesas", ano=2026, mes=12)
    assert [x["id"] for x in r["linhas"]] == ["l2", "l3"]
    assert r["kpis"]["total_filtrado"] == {"valor": 1800.0, "quantidade": 2}
    # Entradas e Investimentos seguem mostrando o período inteiro.
    assert (r["kpis"]["entradas"], r["kpis"]["saidas"], r["kpis"]["investimentos"]) == (
        5000.0, 1800.0, 1000.0)
    assert r["filtros"]["tipo"] == "Despesas"
    # O leitor recebeu "Todos" (o tipo recorta só a tabela).
    assert lancamentos["pedidos"][-1]["tipo"] == "Todos"


def test_tipo_desconhecido_vira_todos(lancamentos):
    assert cf.montar_tabelas(tipo="Outro")["filtros"]["tipo"] == "Todos"


def test_texto_busca_na_descricao_e_e_devolvido(lancamentos):
    r = cf.montar_tabelas(ano=2026, texto="mercado")
    assert [x["id"] for x in r["linhas"]] == ["l3"]
    assert r["filtros"]["texto"] == "mercado"


def test_incluir_fatura_so_vale_para_as_linhas_nunca_para_as_opcoes(lancamentos):
    sem = cf.montar_tabelas(ano=2026, mes=12)
    com = cf.montar_tabelas(ano=2026, mes=12, incluir_fatura=True)
    assert "l5" not in {x["id"] for x in sem["linhas"]}
    assert "l5" in {x["id"] for x in com["linhas"]}
    assert com["filtros"]["incluir_fatura"] is True
    assert sem["opcoes"] == com["opcoes"]
    # A leitura das opções sempre pede a fatura; a das linhas segue o pedido.
    pedidos = lancamentos["pedidos"]
    assert pedidos[-2]["incluir_fatura_cartao"] is True and pedidos[-1]["incluir_fatura_cartao"] is True
    assert pedidos[-4]["incluir_fatura_cartao"] is True and pedidos[-3]["incluir_fatura_cartao"] is False


def test_corte_em_200_linhas_com_total_real(lancamentos):
    lancamentos["txs"] = [_lanc(i, "expense", -10.0, date(2026, 12, 3)) for i in range(250)]
    r = cf.montar_tabelas()
    assert len(r["linhas"]) == LIMITE_TABELA == 200
    assert r["total"] == 250 and r["limite"] == 200
    # O KPI soma tudo, não só as 200 exibidas.
    assert r["kpis"]["total_filtrado"] == {"valor": 2500.0, "quantidade": 250}
    assert r["kpis"]["saidas"] == 2500.0


def test_leitor_estrito_falhando_levanta_tela_indisponivel_nunca_lista_vazia(lancamentos):
    lancamentos["txs"] = RuntimeError("senha=segredo no banco")
    with pytest.raises(TelaIndisponivel) as e:
        cf.montar_tabelas()
    assert "segredo" not in str(e.value) and str(e.value)


def test_falha_so_na_leitura_filtrada_tambem_e_tela_indisponivel(monkeypatch, lancamentos):
    base = cf.get_transacoes_filtradas_estrito
    chamadas = []

    def leitor(**k):
        chamadas.append(k)
        if len(chamadas) == 2:  # a 1ª leitura (opções) funciona; a das linhas falha
            raise RuntimeError("falha")
        return base(**k)

    monkeypatch.setattr(cf, "get_transacoes_filtradas_estrito", leitor)
    with pytest.raises(TelaIndisponivel):
        cf.montar_tabelas()


def test_decimal_e_date_nao_quebram_o_json(lancamentos):
    lancamentos["txs"] = [_lanc(1, "expense", Decimal("-10.50")), _lanc(2, "income", Decimal("20"))]
    r = cf.montar_tabelas()
    json.dumps(r)
    assert r["linhas"][0]["valor"] == -10.5
    assert r["kpis"]["entradas"] == 20.0 and r["kpis"]["saidas"] == 10.5
    assert isinstance(r["kpis"]["entradas"], float)
    assert isinstance(r["kpis"]["total_filtrado"]["valor"], float)


# ── /conciliacao ─────────────────────────────────────────────────────────────

@pytest.fixture
def base(monkeypatch):
    estado = {"controle": _controle(transacoes=[])}

    def get_controle(ano, mes):
        if isinstance(estado["controle"], Exception):
            raise estado["controle"]
        return estado["controle"]

    monkeypatch.setattr(cf, "get_controle", get_controle)
    return estado


def _par(i, manual=date(2026, 12, 3), importado=date(2026, 12, 4), valor=-250.0, conta="Conta A"):
    m = _lanc(f"m{i}", "expense", valor, manual, conta=conta, descricao=f"Mercado manual {i}")
    m["source"] = "manual"
    x = _lanc(f"i{i}", "expense", valor, importado, conta=conta, descricao=f"MERCADO EXTRATO {i}")
    x["source"] = "import"
    return [m, x]


def test_conciliacao_sem_pares(base):
    r = cf.montar_conciliacao(2026, 12)
    assert r == {"pares": [], "total": 0.0, "tolerancia_dias": 3, "avisos": [],
                 "meta": {"fonte_rotulo": "Dados reais", "fonte_tom": "positivo"}}


def test_conciliacao_devolve_o_par_com_datas_iso(base):
    base["controle"] = _controle(transacoes=_par(1))
    r = cf.montar_conciliacao(2026, 12)
    assert r["total"] == 250.0 and r["tolerancia_dias"] == 3
    assert r["pares"] == [{
        "valor": 250.0, "conta": "Conta A", "dias": 1,
        "manual": {"data": "2026-12-03", "descricao": "Mercado manual 1"},
        "importado": {"data": "2026-12-04", "descricao": "MERCADO EXTRATO 1"}}]
    json.dumps(r)


def test_conciliacao_soma_o_valor_dos_pares_e_ignora_o_que_nao_casa(base):
    nao_casa = _lanc("z", "expense", -999.0, date(2026, 12, 20), conta="Outra")
    nao_casa["source"] = "manual"
    base["controle"] = _controle(
        transacoes=_par(1, valor=-250.0) + _par(2, valor=-100.5, conta="Conta B") + [nao_casa])
    r = cf.montar_conciliacao(2026, 12)
    assert len(r["pares"]) == 2 and r["total"] == pytest.approx(350.5)


def test_conciliacao_base_falhando_vira_tela_indisponivel_sem_detalhe(base):
    base["controle"] = RuntimeError("senha=segredo")
    with pytest.raises(TelaIndisponivel) as e:
        cf.montar_conciliacao(2026, 12)
    assert "segredo" not in str(e.value)


def test_conciliacao_sem_chave_transacoes_nao_quebra(base):
    base["controle"] = {"receitas": 0.0, "despesas": 0.0}
    assert cf.montar_conciliacao(2026, 12)["pares"] == []


# ── /extratos ────────────────────────────────────────────────────────────────

def _mov(i, banco="Banco A", direcao="saida", valor=Decimal("-50.00"), status="pendente",
         confirmada="", nome="", sugerida=None, data=date(2026, 12, 2)):
    return {"id": f"e{i}", "banco": banco, "direcao": direcao, "valor": valor,
            "status_classificacao": status, "data_movimento": data,
            "descricao_original": f"PAGAMENTO {i}", "categoria_confirmada_nome": confirmada,
            "categoria_nome": nome, "categoria_sugerida_texto": sugerida}


@pytest.fixture
def extratos(monkeypatch):
    estado = {"rows": [], "pedidos": []}

    def leitor(status=None, ano=None, mes=None, banco=None, limit=250):
        estado["pedidos"].append({"status": status, "ano": ano, "mes": mes, "banco": banco,
                                  "limit": limit})
        if isinstance(estado["rows"], Exception):
            raise estado["rows"]
        return estado["rows"]

    monkeypatch.setattr(cf, "_leitor_extratos", lambda: leitor)
    return estado


def test_extratos_modulo_indisponivel(monkeypatch):
    monkeypatch.setattr(cf, "_leitor_extratos", lambda: None)
    r = cf.montar_extratos()
    assert r["disponivel"] is False
    assert r["aviso"] == "Os extratos bancários não estão disponíveis no momento."
    assert r["linhas"] == [] and r["total"] == 0
    assert r["opcoes"] == {"bancos": [], "direcoes": [], "categorias": []}
    json.dumps(r)


def test_leitor_extratos_devolve_none_quando_o_import_falha(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "core.bank_statement_import", None)  # import -> ImportError
    assert cf._leitor_extratos() is None


def test_extratos_lista_vazia_e_disponivel(extratos):
    r = cf.montar_extratos()
    assert r["disponivel"] is True and r["aviso"] is None
    assert r["linhas"] == [] and r["total"] == 0 and r["limite"] == 400


def test_extratos_caminho_feliz_com_linhas_e_opcoes(extratos):
    extratos["rows"] = [
        _mov(1, banco="Banco B", direcao="entrada", valor=Decimal("1200.00"),
             status="confirmada", confirmada="Salário"),
        _mov(2, sugerida="Mercado", status="sugerida"),
        _mov(3, nome="Moradia", status="confirmada"),
    ]
    r = cf.montar_extratos()
    assert r["disponivel"] is True and r["aviso"] is None
    assert r["opcoes"] == {"bancos": ["Banco A", "Banco B"], "direcoes": ["entrada", "saida"],
                           "categorias": ["Mercado", "Moradia", "Salário"]}
    assert r["total"] == 3 and r["limite"] == 400
    assert r["linhas"][0] == {"id": "e1", "data": "2026-12-02", "banco": "Banco B",
                              "descricao": "PAGAMENTO 1", "direcao": "entrada",
                              "categoria": "Salário", "status": "confirmada", "valor": 1200.0,
                              "categoria_id": None}
    assert r["linhas"][1]["categoria"] == "Mercado"
    json.dumps(r)


def test_linha_extrato_categoria_id_confirmada_vale_primeiro():
    base = {"id": "e9", "descricao_original": "X", "valor": 1.0}
    assert cf._linha_extrato({**base, "categoria_id": "c-sug"})["categoria_id"] == "c-sug"
    assert cf._linha_extrato({**base, "categoria_id": "c-sug",
                              "categoria_confirmada_id": "c-conf"})["categoria_id"] == "c-conf"
    assert cf._linha_extrato(base)["categoria_id"] is None


def test_extratos_repassa_status_ano_mes_e_limite_400(extratos):
    cf.montar_extratos(status="sugerida", ano=2026, mes=12)
    assert extratos["pedidos"] == [{"status": "sugerida", "ano": 2026, "mes": 12, "banco": None,
                                    "limit": 400}]


def test_extratos_filtra_por_banco_direcao_e_categoria(extratos):
    extratos["rows"] = [
        _mov(1, banco="Banco A", direcao="saida", nome="Moradia"),
        _mov(2, banco="Banco B", direcao="saida", nome="Moradia"),
        _mov(3, banco="Banco A", direcao="entrada", nome="Salário"),
    ]
    assert [x["id"] for x in cf.montar_extratos(banco="Banco A")["linhas"]] == ["e1", "e3"]
    assert [x["id"] for x in cf.montar_extratos(direcao="entrada")["linhas"]] == ["e3"]
    assert [x["id"] for x in cf.montar_extratos(categoria="Moradia")["linhas"]] == ["e1", "e2"]
    r = cf.montar_extratos(banco="Banco A", categoria="Moradia")
    assert [x["id"] for x in r["linhas"]] == ["e1"] and r["total"] == 1
    # As opções vêm das linhas lidas, não das filtradas.
    assert r["opcoes"]["bancos"] == ["Banco A", "Banco B"]


def test_extratos_filtro_fora_das_opcoes_cai_em_todos_e_e_devolvido(extratos):
    extratos["rows"] = [_mov(1, nome="Moradia"), _mov(2, banco="Banco B", nome="Mercado")]
    r = cf.montar_extratos(banco="Banco Z", direcao="x", categoria="Y", status="confirmada")
    assert r["total"] == 2
    assert r["filtros"] == {"status": "confirmada", "banco": "Todos", "direcao": "Todos",
                            "categoria": "Todas"}


def test_extratos_status_pendente_sem_categoria_aparece_como_pendente(extratos):
    extratos["rows"] = [_mov(1)]
    assert cf.montar_extratos()["linhas"][0]["categoria"] == "Pendente"


def test_extratos_valor_ausente_e_none_e_nao_zero(extratos):
    extratos["rows"] = [_mov(1, valor=None)]
    assert cf.montar_extratos()["linhas"][0]["valor"] is None


def test_extratos_leitura_falhando_vira_tela_indisponivel_sem_detalhe(extratos):
    extratos["rows"] = RuntimeError("senha=segredo")
    with pytest.raises(TelaIndisponivel) as e:
        cf.montar_extratos()
    assert "segredo" not in str(e.value) and str(e.value)


# ── /base ────────────────────────────────────────────────────────────────────

def test_base_marca_tabelas_como_disponivel(monkeypatch):
    monkeypatch.setattr(cf, "get_cashflow_mensal_estrito", lambda: [])
    secoes = {s["id"]: s["disponivel"] for s in cf.montar_base(HOJE)["secoes"]}
    assert secoes["tabelas"] is True
    assert [k for k, v in secoes.items() if v] == [
        "dashboard", "analises", "tabelas", "cartao_credito", "ipca_pessoal_v2", "casa_financiada"]


# ── Leitura sem DDL e selo de procedência (achados do Codex no PR da aba Tabelas) ──

class _Resultado:
    def __init__(self, escalar=None, linhas=()):
        self._escalar, self._linhas = escalar, list(linhas)

    def scalar(self):
        return self._escalar

    def fetchall(self):
        return self._linhas


class _Conexao:
    def __init__(self, tabela_existe=True):
        self.sql: list[str] = []
        self.tabela_existe = tabela_existe

    def execute(self, stmt, params=None):
        texto = str(stmt)
        self.sql.append(texto)
        if "to_regclass" in texto:
            return _Resultado(escalar="bank_statement_movements" if self.tabela_existe else None)
        return _Resultado()


class _Motor:
    def __init__(self, conn):
        self.conn = conn

    def begin(self):
        conn = self.conn

        class _Ctx:
            def __enter__(self_):
                return conn

            def __exit__(self_, *a):
                return False
        return _Ctx()


def _leitor_real(monkeypatch, conn):
    import core.bank_statement_import as bsi
    monkeypatch.setattr(bsi.settings, "MOCK_MODE", False)
    monkeypatch.setattr(bsi.settings, "OWNER_USER_ID", "00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(bsi, "get_engine", lambda: _Motor(conn))
    monkeypatch.setattr(bsi, "_schema_initialized", False)
    return bsi


def test_leitor_da_api_nao_roda_ddl_so_select(monkeypatch):
    conn = _Conexao()
    bsi = _leitor_real(monkeypatch, conn)
    assert cf._leitor_extratos()(status="Todos", ano=None, mes=None, limit=10) == []
    ddl = [s for s in conn.sql if any(k in s.upper() for k in ("CREATE ", "ALTER ", "DROP "))]
    assert ddl == []
    assert bsi._schema_initialized is False
    assert any("FROM bank_statement_movements" in s for s in conn.sql)


def test_leitor_da_api_sem_a_tabela_devolve_lista_vazia_sem_criar(monkeypatch):
    conn = _Conexao(tabela_existe=False)
    _leitor_real(monkeypatch, conn)
    assert cf._leitor_extratos()(status="Todos", ano=None, mes=None, limit=10) == []
    assert not any("SELECT\n" in s or "FROM bank_statement_movements" in s for s in conn.sql)
    assert not any("CREATE " in s.upper() for s in conn.sql)


def test_leitor_da_view_continua_criando_as_tabelas(monkeypatch):
    conn = _Conexao()
    bsi = _leitor_real(monkeypatch, conn)
    bsi.get_bank_statement_review_rows(status="Todos", limit=10)
    assert any("CREATE " in s.upper() for s in conn.sql)


def test_tabelas_em_modo_mock_traz_selo_de_modo_mock(monkeypatch):
    monkeypatch.setattr(cf.settings, "MOCK_MODE", True)
    monkeypatch.setattr(cf, "_ler_lancamentos", lambda **kw: [])
    r = cf.montar_tabelas()
    assert r["meta"] == {"fonte_rotulo": "Modo mock", "fonte_tom": "alerta"}
    json.dumps(r)


def test_tabelas_com_dado_real_traz_selo_de_dados_reais(monkeypatch):
    monkeypatch.setattr(cf.settings, "MOCK_MODE", False)
    monkeypatch.setattr(cf, "_ler_lancamentos", lambda **kw: [])
    assert cf.montar_tabelas()["meta"] == {"fonte_rotulo": "Dados reais", "fonte_tom": "positivo"}
