# -*- coding: utf-8 -*-
"""ITR da CVM: trimestre x acumulado, procedencia e recusa de destino (sem banco)."""
import io
import json
import sys
import zipfile
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine

from data_pipeline.market import cvm_itr_trimestral as m

_CAB = "CNPJ_CIA;DT_REFER;VERSAO;DENOM_CIA;CD_CVM;CATEG_DOC;ID_DOC;DT_RECEB;LINK_DOC"
_ITEM = ("CD_CVM;DT_REFER;ORDEM_EXERC;DT_INI_EXERC;CD_CONTA;DS_CONTA;VL_CONTA;ESCALA_MOEDA")


def _csv(cabecalho, linhas):
    return (cabecalho + "\n" + "\n".join(linhas) + "\n").encode("latin1")


def _zip(ano=2022):
    cab = _csv(_CAB, [
        f"1;{ano}-03-31;1;AAA;100;ITR;1;{ano}-05-10;x",
        f"1;{ano}-06-30;1;AAA;100;ITR;2;{ano}-08-10;x",
        f"1;{ano}-06-30;2;AAA;100;ITR;3;{ano}-09-15;x",   # reapresentacao
        f"2;{ano}-06-30;1;BBB;200;ITR;4;{ano}-08-12;x",   # so individual
    ])
    t1, t2 = f"{ano}-03-31", f"{ano}-06-30"
    dre_con = _csv(_ITEM, [
        # 1T: trimestre e acumulado coincidem (uma coluna so)
        f"100;{t1};ÚLTIMO;{ano}-01-01;3.01;Receita;100;MIL",
        f"100;{t1};ÚLTIMO;{ano}-01-01;3.11;Lucro;10;MIL",
        # 2T: trimestre isolado (abr-jun) e acumulado do ano (jan-jun)
        f"100;{t2};ÚLTIMO;{ano}-04-01;3.01;Receita;120;MIL",
        f"100;{t2};ÚLTIMO;{ano}-01-01;3.01;Receita;220;MIL",
        f"100;{t2};ÚLTIMO;{ano}-04-01;3.11;Lucro;12;MIL",
        f"100;{t2};ÚLTIMO;{ano}-01-01;3.11;Lucro;22;MIL",
        f"100;{t2};PENÚLTIMO;{ano - 1}-01-01;3.01;Receita;999;MIL",
        f"100;{t2};ÚLTIMO;{ano}-04-01;3.99.01.01;ON;0.5;UNIDADE",
    ])
    dre_ind = _csv(_ITEM, [
        f"200;{t2};ÚLTIMO;{ano}-04-01;3.01;Receita;7;UNIDADE",
        f"200;{t2};ÚLTIMO;{ano}-01-01;3.01;Receita;15;UNIDADE",
    ])
    bpa = _csv(_ITEM, [
        f"100;{t2};ÚLTIMO;;1;Ativo Total;5000;MIL",
        f"100;{t2};ÚLTIMO;;1.01;Ativo Circulante;1500;MIL",
    ])
    bpp = _csv(_ITEM, [
        f"100;{t2};ÚLTIMO;;2.01;Passivo Circulante;900;MIL",
        f"100;{t2};ÚLTIMO;;2.03;Patrimonio Liquido;2000;MIL",
    ])
    dfc = _csv(_ITEM, [
        f"100;{t2};ÚLTIMO;{ano}-01-01;6.01;Caixa das Operacoes;300;MIL",
        f"100;{t2};ÚLTIMO;{ano}-01-01;6.02;Caixa de Investimentos;-200;MIL",
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"itr_cia_aberta_{ano}.csv", cab)
        z.writestr(f"itr_cia_aberta_DRE_con_{ano}.csv", dre_con)
        z.writestr(f"itr_cia_aberta_DRE_ind_{ano}.csv", dre_ind)
        z.writestr(f"itr_cia_aberta_BPA_con_{ano}.csv", bpa)
        z.writestr(f"itr_cia_aberta_BPP_con_{ano}.csv", bpp)
        z.writestr(f"itr_cia_aberta_DFC_MD_con_{ano}.csv", dfc)
    return buf.getvalue()


def _por_data(ano=2022):
    return {(t.cd_cvm, t.period_end_date.date().isoformat()): t
            for t in m.ler_trimestres(_zip(ano), ano)}


def test_trimestre_isolado_e_acumulado_ficam_lado_a_lado():
    t = _por_data()[(100, "2022-06-30")]
    assert t.valores["revenue"] == 120_000.0          # abr-jun
    assert t.valores["revenue_ytd"] == 220_000.0      # jan-jun
    assert t.valores["net_income"] == 12_000.0
    assert t.valores["net_income_ytd"] == 22_000.0
    assert t.ytd_months == 6 and t.ytd_start_date.date().isoformat() == "2022-01-01"


def test_primeiro_trimestre_tem_as_duas_colunas_iguais():
    t = _por_data()[(100, "2022-03-31")]
    assert t.valores["revenue"] == t.valores["revenue_ytd"] == 100_000.0
    assert t.ytd_months == 3


def test_balanco_e_posicao_na_data_e_caixa_so_acumulado():
    v = _por_data()[(100, "2022-06-30")].valores
    assert v["total_assets"] == 5_000_000.0 and v["equity"] == 2_000_000.0
    assert v["total_liabilities"] == 3_000_000.0
    assert v["current_assets"] == 1_500_000.0 and v["current_liabilities"] == 900_000.0
    assert v["operating_cash_flow_ytd"] == 300_000.0
    assert v["investing_cash_flow_ytd"] == -200_000.0
    assert v["financing_cash_flow_ytd"] is None       # nao veio: NULL, nunca estimado


def test_lpa_e_por_acao_sem_escala_e_penultimo_e_ignorado():
    v = _por_data()[(100, "2022-06-30")].valores
    assert v["eps_on"] == 0.5
    assert v["revenue"] != 999_000.0


def test_so_individual_entra_quando_nao_ha_consolidado():
    t = _por_data()[(200, "2022-06-30")]
    assert t.consolidado is False
    assert t.valores["revenue"] == 7.0 and t.valores["revenue_ytd"] == 15.0
    assert _por_data()[(100, "2022-06-30")].consolidado is True


def test_nao_existe_quarto_trimestre_nem_valor_derivado():
    datas = {d for (_, d) in _por_data()}
    assert "2022-12-31" not in datas
    assert not any("q4" in c or "4t" in c for c in m.COLUNAS_VALOR)


def test_procedencia_primeira_e_ultima_entrega_e_versoes():
    t = _por_data()[(100, "2022-06-30")]
    assert t.first_delivered_at.date().isoformat() == "2022-08-10"
    assert t.last_delivered_at.date().isoformat() == "2022-09-15"
    assert t.versions == 2


def test_linhas_levam_fonte_hash_e_parser():
    zb = _zip()
    linhas = m.linhas_do_ano(zb, 2022, url="u", coletado=datetime(2026, 12, 11, tzinfo=timezone.utc))
    assert len(linhas) == 3
    for x in linhas:
        assert x["source"] == "cvm_itr" and x["source_url"] == "u"
        assert len(x["archive_sha256"]) == 64 and x["parser_version"] == m.PARSER_VERSION
        assert set(m.COLUNAS_VALOR) <= set(x)
    json.dumps(linhas)  # serializavel para o jsonb


def test_filtro_de_companhias():
    t = m.ler_trimestres(_zip(), 2022, {200})
    assert {x.cd_cvm for x in t} == {200}


def test_ligacao_de_contas_e_a_mesma_da_dfp():
    """Uma so funcao liga conta a coluna: o ITR nao tem mapeamento proprio."""
    from data_pipeline.market import cvm_dfp_anual as dfp
    assert m.mapear_contas is dfp.mapear_contas


def test_recusa_destino_que_nao_e_o_armazem_local():
    eng = create_engine("postgresql+psycopg2://u:p@db.supabase.co:5432/postgres")
    with pytest.raises(Exception):
        m.ingerir_ano(eng, 2022, _zip())


def test_coluna_de_um_mes_zerada_nao_vira_o_trimestre():
    """O arquivo traz, em certos casos, uma coluna de 1 mês com valor 0 além do trimestre."""
    ano = 2016
    cab = _csv(_CAB, [f"1;{ano}-03-31;1;AAA;100;ITR;1;{ano}-05-10;x"])
    dre = _csv(_ITEM, [
        f"100;{ano}-03-31;ÚLTIMO;{ano}-01-01;3.01;Receita;6383;MIL",
        f"100;{ano}-03-31;ÚLTIMO;{ano}-03-01;3.01;Receita;0;MIL",
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"itr_cia_aberta_{ano}.csv", cab)
        z.writestr(f"itr_cia_aberta_DRE_con_{ano}.csv", dre)
    t = m.ler_trimestres(buf.getvalue(), ano)[0]
    assert t.valores["revenue"] == 6_383_000.0
    assert t.valores["revenue_ytd"] == 6_383_000.0
    assert t.ytd_months == 3


# --- script de carga: piso de disco e atualizacao do cache (achados do Codex) -----------

def _script(monkeypatch, tmp_path, *, livre, zip_em_cache=b"zip"):
    """Importa o script com tudo de fora trocado: sem banco, sem rede, sem disco real."""
    from unittest.mock import MagicMock

    import scripts.ingerir_itr_cvm as s
    from data_pipeline.market import b3_precos

    medidas = iter(livre)
    chamadas = {"ingerir": 0, "baixar": 0}
    monkeypatch.setattr(s, "livre_gb", lambda _c: next(medidas))
    monkeypatch.setattr(s, "create_engine", lambda *_a, **_k: MagicMock())
    monkeypatch.setattr(s, "warehouse_url", lambda: "postgresql://local")
    monkeypatch.setattr(b3_precos, "exigir_local", lambda _e: None)
    monkeypatch.setattr(s, "pastas_de_cache", lambda: [tmp_path / "cache"])
    monkeypatch.setattr(s.itr, "achar_zip", lambda _ano, _p: zip_em_cache)
    monkeypatch.setattr(s.itr, "linhas_do_ano", lambda *_a, **_k: [])

    def _ingerir(_e, ano, _zb, **_k):
        chamadas["ingerir"] += 1
        return {"ano": ano, "linhas": 0}

    def _baixar(_ano, **_k):
        chamadas["baixar"] += 1
        return b"novo"

    monkeypatch.setattr(s.itr, "ingerir_ano", _ingerir)
    monkeypatch.setattr(s.itr, "baixar_zip", _baixar)
    return s, chamadas


def test_disco_baixo_para_antes_de_gravar_mesmo_com_zip_em_cache(monkeypatch, tmp_path):
    # 1a medida (inicio) ok; 2a (antes de gravar o ano, ZIP ja no cache) abaixo do piso.
    s, ch = _script(monkeypatch, tmp_path, livre=[10.0, 3.0])
    monkeypatch.setattr(sys, "argv", ["x", "--apply", "--anos", "2020"])
    assert s.main() == 2
    assert ch["ingerir"] == 0


def test_disco_baixo_depois_de_baixar_para_antes_de_gravar(monkeypatch, tmp_path):
    # inicio ok, antes de baixar ok, DEPOIS de baixar o ZIP o piso foi cruzado.
    s, ch = _script(monkeypatch, tmp_path, livre=[10.0, 10.0, 3.0], zip_em_cache=None)
    monkeypatch.setattr(sys, "argv", ["x", "--apply", "--anos", "2020"])
    assert s.main() == 2
    assert ch["baixar"] == 1 and ch["ingerir"] == 0


def test_atualizar_baixa_de_novo_e_substitui_a_copia_local(monkeypatch, tmp_path):
    s, ch = _script(monkeypatch, tmp_path, livre=[10.0, 10.0])
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "itr_cia_aberta_2020.zip").write_bytes(b"velho")
    monkeypatch.setattr(sys, "argv", ["x", "--atualizar", "--anos", "2020"])
    assert s.main() == 0
    assert ch["baixar"] == 1
    assert (cache / "itr_cia_aberta_2020.zip").read_bytes() == b"novo"


def test_sem_atualizar_o_cache_e_usado_e_nada_e_baixado(monkeypatch, tmp_path):
    s, ch = _script(monkeypatch, tmp_path, livre=[10.0])
    monkeypatch.setattr(sys, "argv", ["x", "--anos", "2020"])
    assert s.main() == 0
    assert ch["baixar"] == 0


def test_atualizar_nao_combina_com_cache_apenas(monkeypatch, tmp_path):
    s, _ = _script(monkeypatch, tmp_path, livre=[10.0])
    monkeypatch.setattr(sys, "argv", ["x", "--atualizar", "--cache-apenas"])
    with pytest.raises(SystemExit):
        s.main()
