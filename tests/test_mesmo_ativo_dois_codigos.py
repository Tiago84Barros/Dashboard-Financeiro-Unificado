"""Um papel com dois códigos conta uma vez só na carteira.

Em 19/12/2026 a Rico gravou como PIER11 (tipo ``fii``) o FIP-IE que a custódia
da B3 grava como 4606422UNA. Eram dois ``asset_id``: as mesmas cotas somaram
duas vezes, e a segunda inflou a classe FII. O código que aparece na tela é o da
corretora, PIER11. Quantidades e valores são fictícios.
"""
from __future__ import annotations

import importlib
import re
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

import core.investimentos as inv
from core import carteira_tabela
from core.mesmo_ativo import (
    CODIGO_NA_B3,
    codigo_unico,
    nome_unico,
    pares_suspeitos,
    sql_codigo_unico,
    texto_do_par,
)
from tests.apoio_armazem import opcoes_conexao, schema_descartavel
from tests.test_carteira_encerrada_pela_movimentacao import _DDL
from tests.test_carteira_encerrada_pela_movimentacao import SCHEMA as _SCHEMA_DDL

RAIZ = Path(__file__).resolve().parents[1]
SCHEMA = schema_descartavel("app4_mesmo_ativo_teste")
U = str(uuid.uuid4())
NOME_RICO = "PIER11 - Pátria Infra Energia Core (FIP-IE)"

# (ticker, classe, sistema, fonte, data, quantidade, valor, tipo, nome)
_FOTOS = [
    ("4606422UNA", "fixed_income", "app4", "b3_posicao", "2021-10-27", 10, 1000.0,
     "fundo_rf", "CFF - CLASSE A INFRAESTRUTURA"),
    ("PIER11", "reit", "open_finance", "pluggy_rico", "2021-12-19", 10, 1010.0,
     "fii", NOME_RICO),
    ("ABCD11", "reit", "app4", "b3_posicao", "2021-10-27", 5, 500.0, "fii", "FII ABCD"),
]


def _banco(fotos):
    try:
        from scripts.publish_fii_selection_from_local import _warehouse_url

        motor = create_engine(_warehouse_url(), connect_args=opcoes_conexao(SCHEMA))
        with motor.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
            for ddl in _DDL:
                conn.execute(text(ddl.replace(_SCHEMA_DDL, SCHEMA)))
    except Exception as exc:  # noqa: BLE001 - sem armazém, não medimos
        pytest.skip(f"armazém local indisponível: {exc}")
    ids: dict[str, str] = {}
    with motor.begin() as conn:
        for ticker, classe, sistema, fonte, data, qtd, vm, tipo, nome in fotos:
            if ticker not in ids:
                ids[ticker] = str(uuid.uuid4())
                conn.execute(text("INSERT INTO assets VALUES (:i, :t, :c, 'other', 'BRL')"),
                             {"i": ids[ticker], "t": ticker, "c": classe})
            ativo = ids[ticker]
            conn.execute(text("""
                INSERT INTO portfolio_position_snapshots
                    (user_id, asset_id, source_system, source_table, source_id,
                     report_date, quantity, market_value, asset_type, asset_name,
                     currency, country)
                VALUES (:u, :a, :s, :f, :t, :d, :q, :v, :tp, :n, 'BRL', 'BR')
            """), {"u": U, "a": ativo, "s": sistema, "f": fonte, "t": ticker,
                   "d": data, "q": qtd, "v": vm, "tp": tipo, "n": nome})
    return motor


@pytest.fixture()
def abrir():
    motores = []

    def _abrir(fotos):
        motores.append(_banco(fotos))
        return motores[-1]

    yield _abrir
    for motor in motores:
        with motor.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        motor.dispose()


def test_carteira_de_hoje_e_curva_contam_o_fundo_uma_vez(abrir):
    with abrir(_FOTOS).connect() as conn:
        linhas = conn.execute(text(inv._SQL_POSICOES_SNAPSHOT), {"uid": U}).fetchall()
        curva = {str(r.mes): float(r.valor_mercado) for r in
                 conn.execute(text(inv._SQL_EVOLUCAO_SNAPSHOTS), {"uid": U})}

    # Fica a foto mais nova, no cadastro que a custódia da B3 usa.
    assert {inv._base_ticker(r.ticker): float(r.market_value) for r in linhas} == {
        "PIER11": 1010.0, "ABCD11": 500.0}
    assert curva == {"2021-10-27": 1500.0, "2021-12-19": 1510.0}

    classes = {p["ticker"]: (p["classe"], p["valor_mercado"])
               for p in inv._montar_carteira_snapshot(linhas)["posicoes"]}
    assert classes == {"PIER11": ("FIP", 1010.0), "ABCD11": ("FII", 500.0)}


def test_sem_o_codigo_da_b3_no_cadastro_a_posicao_nao_some(abrir):
    with abrir(_FOTOS[1:2]).connect() as conn:
        linhas = conn.execute(text(inv._SQL_POSICOES_SNAPSHOT), {"uid": U}).fetchall()

    assert [(r.ticker, float(r.market_value)) for r in linhas] == [("PIER11", 1010.0)]


def test_as_duas_consultas_partem_da_mesma_foto_normalizada():
    for sql in (inv._SQL_POSICOES_SNAPSHOT, inv._SQL_EVOLUCAO_SNAPSHOTS,
                inv._SQL_POSICOES_SNAPSHOT_SEM_MOVIMENTACAO,
                inv._SQL_EVOLUCAO_SNAPSHOTS_SEM_MOVIMENTACAO):
        assert sql.count(inv._CTE_FOTOS_NORMALIZADAS) == 1


NOME_B3 = "4606422UNA - FUNDO TESTE EM PARTICIPACOES"


@pytest.mark.parametrize("ticker, nome", [
    *((t, None) for t in [*CODIGO_NA_B3, "4606422UNA", "BBAS3F", "MXRF11F", "ABCD11",
                          " pier11 "]),
    ("CFF", NOME_B3), ("CFF", NOME_B3.lower()), ("CFF", "5082123CA1 - OUTRO FUNDO"),
    ("CFF", "9999999XX1 - OUTRO FUNDO"),
    ("CFF", None), ("ABCD11", "FUNDO QUE CITA 4606422UNA - X"),
])
def test_regras_de_ticker_em_python_e_sql_concordam(ticker, nome):
    with create_engine("sqlite://").connect() as conn:
        em_sql = conn.execute(text(
            "SELECT " + inv._SQL_TICKER_BASE + " FROM (SELECT :t AS ticker, :n AS name) a"),
            {"t": ticker, "n": nome}).scalar()
    assert inv._base_ticker(ticker, nome) == em_sql
    if nome is None:
        assert carteira_tabela.ticker_base(ticker) == em_sql


def test_o_codigo_que_aparece_e_o_da_corretora():
    assert codigo_unico("4606422UNA") == codigo_unico("PIER11") == "PIER11"
    assert codigo_unico("CFF", NOME_B3) == "PIER11"
    # O ticker genérico sozinho serve a qualquer fundo: não se adivinha.
    assert codigo_unico("CFF") == codigo_unico("CFF", "9999999XX1 - OUTRO") == "CFF"
    assert nome_unico(NOME_B3) == "PIER11 - FUNDO TESTE EM PARTICIPACOES"
    assert "PIER11" in sql_codigo_unico("x")


def _ev(ticker, nome, dia, valor, ext):
    return {"ticker": ticker, "nome": nome, "payment_date": dia, "tipo": "reit_income",
            "total_amount": valor, "external_id": ext}


def test_rendimento_gravado_pela_b3_e_pela_corretora_conta_uma_vez():
    from core.proventos import _unificar_fracionario

    r = _unificar_fracionario([
        _ev("PIER11", "PIER11", "2021-01-15", 12.5, "open_f1"),
        _ev("CFF", NOME_B3, "2021-01-15", 12.5, "b3mov-1"),     # o mesmo pagamento
        _ev("CFF", NOME_B3, "2020-12-15", 12.5, "b3mov-2"),     # só a B3 tem
        _ev("CFF", "9999999XX1 - OUTRO", "2021-01-15", 12.5, "b3mov-3"),
    ])
    assert [(e["ticker"], e["payment_date"], e["external_id"]) for e in r] == [
        ("PIER11", "2021-01-15", "b3mov-1"), ("PIER11", "2020-12-15", "b3mov-2"),
        ("CFF", "2021-01-15", "b3mov-3")]
    # Um nome só para o ativo, sem o código da B3.
    assert {e["nome"] for e in r if e["ticker"] == "PIER11"} == {
        "PIER11 - FUNDO TESTE EM PARTICIPACOES"}


def test_fracionario_continua_sem_dar_nome_ao_papel():
    from core.proventos import _unificar_fracionario

    r = _unificar_fracionario([
        _ev("AAAA3F", "EMPRESA TESTE FRAC", "2021-01-15", 1.0, "x1"),
        _ev("AAAA3", "EMPRESA TESTE", "2021-02-15", 2.0, "x2"),
    ])
    assert {(e["ticker"], e["nome"]) for e in r} == {("AAAA3", "EMPRESA TESTE")}


@pytest.mark.parametrize("tipo", ["fii", "reit", "fundo_rf", "fixed_income"])
def test_fip_rotulado_como_fii_pela_fonte_continua_fip(tipo):
    assert inv._class_key_from_snapshot(tipo, "XPTO11", "BR", NOME_RICO) == "fip"
    assert inv._class_key_from_snapshot("fii", "ABCD11", "BR", "FII ABCD") == "fii"



# ── Aviso de par suspeito ─────────────────────────────────────────────────────

def _pos(ticker, qtd, valor, foto="2021-12-19"):
    return {"ticker": ticker, "quantidade": qtd, "valor_mercado": valor,
            "snapshot_report_date": foto}


@pytest.mark.parametrize("a, b, suspeito", [
    (_pos("AAAA11", 10, 1000.0), _pos("999UNA", 10, 1010.0), True),
    (_pos("AAAA11", 10, 1000.0), _pos("999UNA", 11, 1010.0), False),  # quantidade
    (_pos("AAAA11", 10, 1000.0), _pos("999UNA", 10, 1200.0), False),  # valor
    (_pos("AAAA11", 0, 0.0), _pos("999UNA", 0, 0.0), False),          # sem posição
    (_pos("AAAA11", 10, 1000.0, None), _pos("999UNA", 10, 1010.0), True),
    (_pos("AAAA11", 10, 1000.0, None), _pos("999UNA", 10, 1010.0, None), False),
])
def test_par_suspeito_pede_quantidade_igual_e_valor_proximo(a, b, suspeito):
    assert bool(pares_suspeitos([a, b])) is suspeito


def test_texto_do_par_diz_quanto_pode_sobrar():
    texto = texto_do_par(_pos("AAAA11", 1234, 45678.9), _pos("999UNA", 1234, 45000.5))
    assert "AAAA11 e 999UNA" in texto and "(1.234)" in texto
    assert "R$ 45.000,50" in texto and "nada foi descontado" in texto


_PAR = [
    ("999UNA", "fixed_income", "app4", "b3_posicao", "2021-10-27", 10, 1000.0,
     "fundo_rf", "FUNDO XPTO"),
    ("XPTO11", "reit", "open_finance", "pluggy_rico", "2021-12-19", 10, 1010.0,
     "fii", "XPTO11"),
]
# O mesmo extrato listou os dois em outra data: são dois papéis.
_LADO_A_LADO = [
    (t, c, "app4", "xp_consolidado", "2021-08-31", 7, 700.0, tp, n)
    for t, c, _s, _f, _d, _q, _v, tp, n in _PAR
]


@pytest.mark.parametrize("fotos, avisa", [(_PAR, True), (_PAR + _LADO_A_LADO, False)])
def test_carteira_avisa_o_par_e_nao_mexe_no_total(abrir, fotos, avisa):
    with abrir(fotos).connect() as conn:
        linhas = conn.execute(text(inv._SQL_POSICOES_SNAPSHOT), {"uid": U}).fetchall()
        carteira = inv._montar_carteira_snapshot(linhas)
        inv._avisar_codigos_repetidos(conn, U, carteira)

    assert carteira["total_mercado"] == 2010.0
    assert len(carteira["posicoes"]) == 2
    avisos = carteira.get("avisos_codigos_repetidos", [])
    assert len(avisos) == int(avisa)
    assert all(a in carteira["avisos_dados"] for a in avisos)


def test_montagem_da_carteira_passa_pelo_aviso():
    import inspect

    assert "_avisar_codigos_repetidos(conn, owner, carteira)" in inspect.getsource(
        inv._carteira_snapshot_consolidada)


# O que o usuário digita fica gravado pelo código do dia. Quem salvou antes da
# troca tem a linha em 4606422UNA; a tela, agora, salva e apaga PIER11.
_DECLARACOES = {
    "custo": ("core.precos_medios_manuais", "investment_manual_costs",
              "074_preco_medio_informado.sql", "average_price", "preco_medio", (20.0,)),
    "abertura": ("core.posicao_anterior", "investment_opening_positions",
                 "080_posicao_anterior_extrato.sql", "total_cost", "custo_total",
                 (10.0, 20.0)),
}


@pytest.fixture(params=_DECLARACOES)
def declaracao(request, abrir, monkeypatch):
    modulo, tabela, ddl, coluna, campo, valores = _DECLARACOES[request.param]
    mod = importlib.import_module(modulo)
    motor = abrir([])
    inteiro = (RAIZ / "supabase_unificado" / "schema" / ddl).read_text(encoding="utf-8")
    criar = re.search(rf"CREATE TABLE IF NOT EXISTS {tabela} \(.*?\n\);", inteiro, re.S)
    with motor.begin() as conn:
        conn.exec_driver_sql(criar.group(0))
    monkeypatch.setattr(mod, "get_engine", lambda: motor)
    # A política RLS do DDL usa ``auth.uid()``, que só existe no Supabase.
    monkeypatch.setattr(mod, "garantir_tabela", lambda conn: None, raising=False)

    def gravar_direto(ticker, valor, quando):
        extra = ("quantity, ", "10, ") if coluna == "total_cost" else ("", "")
        with motor.begin() as conn:
            conn.execute(text(f"""
                INSERT INTO {tabela} (user_id, ticker, {extra[0]}{coluna}, updated_at)
                VALUES (:u, :t, {extra[1]}:v, :q)
            """), {"u": U, "t": ticker, "v": valor, "q": quando})

    def tickers():
        with motor.connect() as conn:
            return sorted(conn.execute(text(f"SELECT ticker FROM {tabela}")).scalars())

    return mod, gravar_direto, tickers, campo, valores


def test_editar_declaracao_antiga_nao_deixa_duas_linhas(declaracao):
    mod, gravar_direto, tickers, campo, valores = declaracao
    gravar_direto("4606422UNA", 5.0, "2026-01-01")
    gravar_direto("ABCD11", 7.0, "2026-01-01")

    mod.salvar(U, "PIER11", *valores)

    assert tickers() == ["ABCD11", "PIER11"]
    assert {t: d[campo] for t, d in mod.listar(U).items()} == {
        "PIER11": 20.0, "ABCD11": 7.0}


def test_apagar_declaracao_alcanca_o_codigo_antigo(declaracao):
    mod, gravar_direto, tickers, _, _ = declaracao
    gravar_direto("4606422UNA", 5.0, "2026-01-01")
    gravar_direto("ABCD11", 7.0, "2026-01-01")

    assert mod.remover(U, "PIER11") is True
    assert tickers() == ["ABCD11"]
    assert mod.remover(U, "PIER11") is False


@pytest.mark.parametrize("ordem", [("4606422UNA", "PIER11"), ("PIER11", "4606422UNA")])
def test_com_as_duas_linhas_vale_a_mais_recente(declaracao, ordem):
    mod, gravar_direto, _, campo, _ = declaracao
    velho, novo = ordem
    # A mais nova entra primeiro: sem ordem definida, a leitura a perderia.
    gravar_direto(novo, 9.0, "2026-02-01")
    gravar_direto(velho, 5.0, "2026-01-01")

    assert mod.listar(U)["PIER11"][campo] == 9.0


def test_fundo_da_vinci_aparece_com_o_nome_da_corretora():
    """Só a B3 tem código para ele; a corretora mostra o nome do fundo."""
    from core.precos_medios_manuais import normalizar_ticker

    gravado = "CFF — VINCI CAPITAL PARTNERS IV ADVISORY FUNDO DE INVESTIMENTO EM PARTICIPACOES"
    for ticker in ("5082123CA1", "VINCI-IV"):
        # A chave do preço médio digitado é a mesma da posição.
        assert inv._base_ticker(ticker) == normalizar_ticker(ticker) == "VINCI-IV"
        nome = inv._nome_exibicao(gravado, ticker, "fundo_rf")
        assert nome.startswith("Vinci Capital Partners IV - Classe A")
        assert nome_unico(nome, ticker) == nome
        assert inv._class_key_from_snapshot("fixed_income", ticker, "BR", None) == "fip"
    assert nome_unico("5082123CA1 - VINCI", "CFF") == nome
    assert nome_unico("OUTRO FUNDO", "ABCD11") == "OUTRO FUNDO"


def test_trend_pe_xix_aparece_com_o_nome_da_corretora_e_segue_renda_fixa():
    """O nome na XP cita o FIP da Vinci, mas o fundo é de renda fixa."""
    from core.precos_medios_manuais import normalizar_ticker

    na_xp = "Vinci Capital Partners IV FIP Classe A - Trend PE XIX FIC FI RL"
    for ticker in ("50786035000176", "TREND-PE-XIX"):
        assert inv._base_ticker(ticker) == normalizar_ticker(ticker) == "TREND-PE-XIX"
        for gravado in ("TREND PE XIX FIC FI RL", na_xp):
            assert inv._nome_exibicao(gravado, ticker, "fundo_rf") == na_xp
            for tipo in ("fixed_income", "fundo_rf"):
                assert inv._class_key_from_snapshot(tipo, ticker, "BR", gravado) == "fundo_rf"
    # A exceção é só dele: outro fundo com FIP no nome continua FIP.
    assert inv.eh_fip("ABCD", na_xp)


@pytest.mark.parametrize("tipo", ["fundo_rf", "fixed_income"])
def test_declaracao_do_ir_mantem_o_nome_oficial_do_trend_pe_xix(tipo):
    from core.irpf_declaracao import _posicao, bens_posicao_consolidada

    linha = ("2025-12-31", "50786035000176", "TREND PE XIX FIC FI RL", tipo, 10, 1000,
             "CORRETORA", "b3_posicao", "id-1")
    bem, = bens_posicao_consolidada([_posicao(linha)], 2025, {})
    assert bem["tipo"] == ("fundo" if tipo == "fundo_rf" else "renda_fixa")
    assert "TREND PE XIX FIC FI RL" in bem["discriminacao"]
    assert "TREND-PE-XIX" not in bem["discriminacao"]


def test_declaracao_do_ir_mantem_o_nome_oficial_do_fundo_da_vinci():
    """O rótulo do app não entra no texto do bem."""
    from core.irpf_declaracao import _posicao, bens_posicao_consolidada

    oficial = "VINCI CAPITAL PARTNERS IV ADVISORY FUNDO DE INVESTIMENTO EM PARTICIPACOES"
    linha = ("2025-12-31", "5082123CA1", f"CFF - {oficial}", "fundo_rf", 10, 1000,
             "CORRETORA", "b3_posicao", "id-1")
    bem, = bens_posicao_consolidada([_posicao(linha)], 2025, {})
    assert bem["tipo"] == "fip"
    assert oficial in bem["discriminacao"]
    assert "VINCI-IV" not in bem["discriminacao"]
