# -*- coding: utf-8 -*-
"""DFP anual da CVM: ligacao de contas, procedencia e recusa de destino (sem banco)."""
import io
import json
import zipfile
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine

from data_pipeline.market import cvm_dfp_anual as m

_CAB = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;CATEG_DOC;ID_DOC;DT_RECEB;LINK_DOC"
_ITEM = "CD_CVM;ORDEM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ESCALA_MOEDA"


def _csv(cabecalho, linhas):
    return (cabecalho + "\n" + "\n".join(linhas) + "\n").encode("latin1")


def _zip(ano=2022):
    cab = _csv(_CAB, [
        f"1;{ano}-12-31;1;AAA;100;DFP;1;{ano + 1}-03-01;x",
        f"1;{ano}-12-31;2;AAA;100;DFP;2;{ano + 1}-05-20;x",   # reapresentacao
        f"2;{ano}-06-30;1;BBB;200;DFP;3;{ano}-09-01;x",
    ])
    dre = _csv(_ITEM, [
        "100;ÚLTIMO;3.01;Receita;1000;MIL",
        "100;ÚLTIMO;3.03;Resultado Bruto;400;MIL",
        "100;ÚLTIMO;3.05;EBIT;250;MIL",
        "100;ÚLTIMO;3.11;Lucro do periodo;120;MIL",
        "100;PENÚLTIMO;3.01;Receita;999;MIL",
        "100;ÚLTIMO;3.99.01.01;ON;1,5;UNIDADE".replace(",", "."),
        "200;ÚLTIMO;3.01;Receita;10;UNIDADE",
        "200;ÚLTIMO;3.11;Lucro do periodo;-3;UNIDADE",
    ])
    bpa = _csv(_ITEM, [
        "100;ÚLTIMO;1;Ativo Total;5000;MIL",
        "100;ÚLTIMO;1.01;Ativo Circulante;1500;MIL",
    ])
    bpp = _csv(_ITEM, [
        "100;ÚLTIMO;2.01;Passivo Circulante;900;MIL",
        "100;ÚLTIMO;2.03;Patrimonio Liquido;2000;MIL",
    ])
    dfc = _csv(_ITEM, [
        "100;ÚLTIMO;6.01;Caixa das Operacoes;300;MIL",
        "100;ÚLTIMO;6.02;Caixa de Investimentos;-200;MIL",
        "100;ÚLTIMO;6.03;Caixa de Financiamentos;-50;MIL",
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"dfp_cia_aberta_{ano}.csv", cab)
        z.writestr(f"dfp_cia_aberta_DRE_con_{ano}.csv", dre)
        z.writestr(f"dfp_cia_aberta_BPA_con_{ano}.csv", bpa)
        z.writestr(f"dfp_cia_aberta_BPP_con_{ano}.csv", bpp)
        z.writestr(f"dfp_cia_aberta_DFC_MD_con_{ano}.csv", dfc)
    return buf.getvalue()


def test_mapeia_contas_para_o_vocabulario_do_armazem_em_reais():
    e = {x.cd_cvm: x for x in m.ler_exercicios(_zip(), 2022)}[100]
    v = e.valores
    assert v["revenue"] == 1_000_000.0          # MIL -> R$
    assert v["gross_profit"] == 400_000.0
    assert v["ebit"] == 250_000.0
    assert v["net_income"] == 120_000.0
    assert v["total_assets"] == 5_000_000.0
    assert v["equity"] == 2_000_000.0
    assert v["total_liabilities"] == 3_000_000.0   # ativo - PL
    assert v["current_assets"] == 1_500_000.0
    assert v["operating_cash_flow"] == 300_000.0
    assert v["investing_cash_flow"] == -200_000.0
    assert v["financing_cash_flow"] == -50_000.0
    assert v["eps_on"] == 1.5                   # LPA nao leva escala
    assert v["eps_pn"] is None


def test_o_que_a_cvm_nao_entrega_fica_nulo_e_nao_e_estimado():
    e = {x.cd_cvm: x for x in m.ler_exercicios(_zip(), 2022)}[200]
    assert e.valores["revenue"] == 10.0
    assert e.valores["net_income"] == -3.0
    for c in ("total_assets", "equity", "operating_cash_flow", "gross_profit"):
        assert e.valores[c] is None
    # colunas que nao batem com a definicao do armazem nao existem na tabela
    for c in ("ebitda", "capex", "free_cash_flow", "cash", "gross_debt", "net_debt"):
        assert c not in m.COLUNAS_VALOR


def test_procedencia_primeira_entrega_ultima_entrega_e_versoes():
    e = {x.cd_cvm: x for x in m.ler_exercicios(_zip(), 2022)}
    a, b = e[100], e[200]
    assert a.first_delivered_at.date().isoformat() == "2023-03-01"   # quando o mercado viu
    assert a.last_delivered_at.date().isoformat() == "2023-05-20"
    assert a.versions == 2
    assert b.versions == 1
    # exercicio nao calendario: vale a DT_REFER, nao o ano do arquivo
    assert b.period_end_date.date().isoformat() == "2022-06-30"


def test_linhas_levam_fonte_hash_url_e_data_da_coleta_e_sao_json():
    quando = datetime(2026, 12, 11, tzinfo=timezone.utc)
    linhas = m.linhas_do_ano(_zip(), 2022, url="https://x/dfp.zip", coletado=quando)
    assert len(linhas) == 2
    for ln in linhas:
        assert ln["source"] == "cvm_dfp" and ln["source_url"] == "https://x/dfp.zip"
        assert len(ln["archive_sha256"]) == 64
        assert ln["collected_at"].startswith("2026-12-11")
        assert ln["parser_version"] == m.PARSER_VERSION
        json.dumps(ln)   # nada de NaN/Timestamp que quebre o jsonb


def test_filtrar_por_codigo_le_so_o_pedido():
    assert [x.cd_cvm for x in m.ler_exercicios(_zip(), 2022, {200})] == [200]


def test_chave_unica_por_empresa_e_exercicio_torna_a_carga_repetivel():
    sql = m._sql_upsert()
    assert "ON CONFLICT (cd_cvm, year) DO UPDATE" in sql
    assert "PRIMARY KEY (cd_cvm, year)" in " ".join(m.DDL[0].split())


def test_destino_que_nao_e_local_e_recusado_antes_de_qualquer_coisa():
    nuvem = create_engine("postgresql://u:p@db.abcdef.supabase.co:5432/postgres")
    with pytest.raises(Exception):
        m.ingerir_ano(nuvem, 2022, _zip())


def _zip_duas_datas_base(ano=2022):
    """Empresa 300 com duas datas-base no mesmo ZIP (troca de fim de exercício)."""
    cab = _csv(_CAB, [
        f"3;{ano}-03-31;1;CCC;300;DFP;7;{ano}-04-10;x",
        f"3;{ano}-12-31;1;CCC;300;DFP;8;{ano + 1}-03-05;x",
    ])
    item = "CD_CVM;DT_REFER;ORDEM_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ESCALA_MOEDA"
    dre = _csv(item, [
        f"300;{ano}-03-31;ÚLTIMO;3.01;Receita;111;MIL",
        f"300;{ano}-12-31;ÚLTIMO;3.01;Receita;999;MIL",
        f"300;{ano}-03-31;ÚLTIMO;3.11;Lucro do periodo;11;MIL",   # só na data velha
    ])
    bpa = _csv(item, [
        f"300;{ano}-03-31;ÚLTIMO;1;Ativo Total;1;MIL",
        f"300;{ano}-12-31;ÚLTIMO;1;Ativo Total;7000;MIL",
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"dfp_cia_aberta_{ano}.csv", cab)
        z.writestr(f"dfp_cia_aberta_DRE_con_{ano}.csv", dre)
        z.writestr(f"dfp_cia_aberta_BPA_con_{ano}.csv", bpa)
    return buf.getvalue()


def test_duas_datas_base_no_mesmo_zip_nao_misturam_periodos():
    """Achado do Codex no PR 870: valores e procedência de UMA data-base só."""
    e = {x.cd_cvm: x for x in m.ler_exercicios(_zip_duas_datas_base(), 2022)}[300]
    assert str(e.period_end_date.date()) == "2022-12-31"
    assert e.valores["revenue"] == 999_000.0          # da data-base recente
    assert e.valores["total_assets"] == 7_000_000.0
    assert e.valores["net_income"] is None             # conta só da data antiga: não vaza
    assert e.versions == 1                              # só a entrega da data-base escolhida
    assert str(e.first_delivered_at.date()) == "2023-03-05"
    assert str(e.last_delivered_at.date()) == "2023-03-05"
