"""ticker -> codigo_cvm por ano do FCA (offline, sem banco)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

import core.cvm_cadastro as cad
from data_pipeline.market import ticker_cvm_historico as th

_CAD = (
    "CNPJ_CIA;DENOM_SOCIAL;DENOM_COMERC;DT_REG;SIT;CD_CVM;SETOR_ATIV;TP_MERC\n"
    "11.111.111/0001-11;EMPRESA UM SA;UM;2000-01-01;ATIVO;111;Setor;Bolsa\n"
    "22.222.222/0001-22;EMPRESA DOIS SA;DOIS;2000-01-01;CANCELADA;222;Setor;Bolsa\n"
).encode("latin-1")

_CAB = ("CNPJ_Companhia;Data_Referencia;Versao;ID_Documento;Nome_Empresarial;Valor_Mobiliario;"
        "Sigla_Classe_Acao_Preferencial;Classe_Acao_Preferencial;Codigo_Negociacao;"
        "Composicao_BDR_Unit;Mercado;Sigla_Entidade_Administradora;Entidade_Administradora;"
        "Data_Inicio_Negociacao;Data_Fim_Negociacao;Segmento\n")


def _fca(*linhas: str) -> bytes:
    return (_CAB + "\n".join(linhas) + "\n").encode("latin-1")


def _roda(fca: bytes, ano: int = 2020):
    return th.linhas_do_ano(fca, cad.parse_cad(_CAD), ano, url="http://x/fca.zip",
                            cad_sha="abc", coletado=datetime(2026, 12, 11, tzinfo=timezone.utc))


def test_observacao_leva_codigo_janela_e_procedencia():
    fca = _fca("11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;"
               "2010-05-03;;Novo Mercado")
    linhas, sobras = _roda(fca)
    (lin,) = linhas
    assert (lin["ticker"], lin["codigo_cvm"], lin["ano_fca"]) == ("UMMM3", 111, 2020)
    assert lin["data_inicio_negociacao"] == "2010-05-03" and lin["data_fim_negociacao"] is None
    assert lin["fca_data_referencia"] == "2020-01-01" and lin["fca_id_documento"] == "900"
    assert lin["source_url"] == "http://x/fca.zip" and lin["cad_sha256"] == "abc"
    assert lin["archive_sha256"] == th.sha256(fca)
    assert sobras == {"sem_cadastro": 0, "agrupadas": 0}


def test_cnpj_fora_do_cadastro_nao_vira_codigo_e_e_contado():
    fca = _fca("99.999.999/0001-99;2020-01-01;1;1;ZZ;Ações Ordinárias;;;ZZZZ3;;Bolsa;B3;B3;;;")
    linhas, sobras = _roda(fca)
    assert linhas == [] and sobras["sem_cadastro"] == 1


def test_ticker_repetido_agrupa_janelas_e_fim_aberto_prevalece():
    # relistagem: a janela antiga fechou, a nova segue aberta -> fim None, nada inventado
    fca = _fca(
        "11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;2011-10-03;2018-09-27;Basico",
        "11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;2018-09-28;;Novo Mercado",
    )
    linhas, sobras = _roda(fca)
    (lin,) = linhas
    assert lin["data_inicio_negociacao"] == "2011-10-03" and lin["data_fim_negociacao"] is None
    assert len(lin["janelas_negociacao"]) == 2
    assert sobras["agrupadas"] == 1
    assert lin["segmento"] == "Basico | Novo Mercado"


def test_todas_as_janelas_fechadas_usa_o_maior_fim():
    fca = _fca(
        "22.222.222/0001-22;2020-01-01;1;5;DOIS;Ações Ordinárias;;;DOIS3;;Bolsa;B3;B3;2005-01-03;2010-01-01;",
        "22.222.222/0001-22;2020-01-01;1;5;DOIS;Ações Ordinárias;;;DOIS3;;Bolsa;B3;B3;2011-01-03;2019-06-30;",
    )
    (lin,), _ = _roda(fca)
    assert (lin["data_inicio_negociacao"], lin["data_fim_negociacao"]) == ("2005-01-03", "2019-06-30")


def test_linha_de_balcao_sem_inicio_nao_abre_nem_fecha_a_janela():
    fca = _fca(
        "22.222.222/0001-22;2020-01-01;1;5;DOIS;Ações Ordinárias;;;DOIS3;;Bolsa;B3;B3;1977-07-20;2020-01-11;",
        "22.222.222/0001-22;2020-01-01;1;5;DOIS;Ações Ordinárias;;;DOIS3;;Balcão;B3;B3;;;",
    )
    (lin,), _ = _roda(fca)
    assert (lin["data_inicio_negociacao"], lin["data_fim_negociacao"]) == ("1977-07-20", "2020-01-11")
    assert lin["mercado"] == "Balcão | Bolsa"


def test_mesmo_ticker_em_duas_empresas_fica_nas_duas():
    # codigo reaproveitado: as duas observacoes ficam; quem consome decide pela data
    fca = _fca(
        "11.111.111/0001-11;2020-01-01;1;1;UM;Ações Ordinárias;;;ABCD3;;Bolsa;B3;B3;2010-01-01;2012-01-01;",
        "22.222.222/0001-22;2020-01-01;1;2;DOIS;Ações Ordinárias;;;ABCD3;;Bolsa;B3;B3;2015-01-01;;",
    )
    linhas, _ = _roda(fca)
    assert sorted(lin["codigo_cvm"] for lin in linhas) == [111, 222]


def test_debenture_e_ticker_invalido_ficam_de_fora():
    fca = _fca(
        "11.111.111/0001-11;2020-01-01;1;1;UM;Debêntures;;;UMMM3;;Bolsa;B3;B3;;;",
        "11.111.111/0001-11;2020-01-01;1;1;UM;Ações Ordinárias;;;;;Bolsa;B3;B3;;;",
    )
    assert _roda(fca)[0] == []


def test_filtro_do_mapa_corrente_e_do_historico_e_o_mesmo():
    fca = _fca(
        "11.111.111/0001-11;2020-01-01;1;1;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;;;",
        "11.111.111/0001-11;2020-01-01;1;1;UM;Debêntures;;;UMMM9;;Bolsa;B3;B3;;;",
        "11.111.111/0001-11;2020-01-01;1;1;UM;Units;;;UMMM11;;Bolsa;B3;B3;;;",
    )
    a = {r["ticker"] for r in cad.parse_fca_valmob(fca)}
    b = {r["ticker"] for r in cad.parse_fca_valmob_detalhado(fca)}
    assert a == b == {"UMMM3", "UMMM11"}


def test_datas_malformadas_viram_none():
    fca = _fca("11.111.111/0001-11;2020-01-01;1;1;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;"
               "32/13/2010;;")
    (lin,), _ = _roda(fca)
    assert lin["data_inicio_negociacao"] is None and lin["data_fim_negociacao"] is None


def test_upsert_cobre_todas_as_colunas_menos_a_chave():
    sql = th._sql_upsert()
    assert "ON CONFLICT (ticker, ano_fca, codigo_cvm)" in sql
    assert "janelas_negociacao = EXCLUDED.janelas_negociacao" in sql
    assert "ticker = EXCLUDED.ticker" not in sql
    for c in th._CAMPOS:
        assert c in th.DDL[0]


def test_recusa_destino_que_nao_e_o_armazem_local():
    from sqlalchemy import create_engine
    eng = create_engine("postgresql://u:p@db.supabase.co:5432/postgres")
    with pytest.raises(Exception):
        th.ingerir_ano(eng, 2020, _fca(), cad.parse_cad(_CAD), cad_sha="x")


def test_cada_ligacao_declara_a_regra_que_a_fez():
    fca = _fca("11.111.111/0001-11;2020-01-01;1;1;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;;;")
    (lin,), _ = _roda(fca)
    assert lin["regra_ligacao"] == th.REGRA == "fca_cnpj_igual_cadastro"


def test_janelas_ficam_como_lista_e_o_lote_serializa_um_array():
    fca = _fca(
        "11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;2011-10-03;2018-09-27;",
        "11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;UMMM3;;Bolsa;B3;B3;2018-09-28;;",
    )
    (lin,), _ = _roda(fca)
    assert isinstance(lin["janelas_negociacao"], list)
    carga = json.loads(json.dumps([lin], ensure_ascii=False))
    assert isinstance(carga[0]["janelas_negociacao"], list)  # nao uma string JSON


def _engine_do_armazem_ou_pula():
    from sqlalchemy import create_engine, text

    from scripts.construir_memoria_mercado import warehouse_url
    try:
        eng = create_engine(warehouse_url(), connect_args={"connect_timeout": 3})
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        pytest.skip("armazem local indisponivel")
    return eng


def test_ida_e_volta_no_banco_guarda_array_jsonb():
    """Grava pela mesma SQL de producao numa transacao que e desfeita."""
    from sqlalchemy import text
    eng = _engine_do_armazem_ou_pula()
    fca = _fca(
        "11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;ZZTS3;;Bolsa;B3;B3;2011-10-03;2018-09-27;",
        "11.111.111/0001-11;2020-01-01;2;900;UM;Ações Ordinárias;;;ZZTS3;;Bolsa;B3;B3;2018-09-28;;",
    )
    linhas, _ = _roda(fca)
    with eng.connect() as conn:
        tx = conn.begin()
        try:
            th.garantir_schema(conn)
            conn.execute(text(th._sql_upsert()), {"linhas": json.dumps(linhas, ensure_ascii=False)})
            tipo, n = conn.execute(text(
                f"SELECT jsonb_typeof(janelas_negociacao), jsonb_array_length(janelas_negociacao) "
                f"FROM {th.TABELA} WHERE ticker = 'ZZTS3'")).one()
        finally:
            tx.rollback()
    assert (tipo, n) == ("array", 2)


def test_resumo_pula_quando_a_tabela_nao_existe():
    from unittest.mock import MagicMock

    from scripts.ingerir_ticker_cvm_historico import resumo_do_armazem
    engine = MagicMock()
    conn = engine.connect.return_value.__enter__.return_value
    conn.execute.return_value.scalar.return_value = None
    assert resumo_do_armazem(engine) is None
    assert conn.execute.call_count == 1  # nao tentou consultar a tabela


def test_resumo_no_armazem_sem_a_tabela_nao_estoura():
    from sqlalchemy import text
    eng = _engine_do_armazem_ou_pula()
    from scripts.ingerir_ticker_cvm_historico import resumo_do_armazem
    with eng.connect() as c:
        assert c.execute(text("SELECT to_regclass('market.tabela_que_nao_existe_zz')")).scalar() is None
    r = resumo_do_armazem(eng)
    assert r is None or r["linhas"] >= 0
