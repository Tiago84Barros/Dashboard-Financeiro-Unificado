"""H6b-3: o provento passa a ser "conhecido" na divulgacao do informe da CVM.

A H6b-2 cortava por ``market.dividends.created_at``, que e a data da NOSSA carga
(a tabela comeca em jun/2026): toda decisao anterior saia sem renda. Aqui o corte
usa ``conhecimento_dos_proventos``, ponto unico lido por ``_load_dividendos_gravados``
(e, portanto, por ``run_pit_validation`` e por ``scripts/medir_safras_fii.py``).
"""
from __future__ import annotations

import pandas as pd
import pytest

from data_pipeline.market import fii_pit
from data_pipeline.market.fii_pit import (
    _FILTRO_INFORME_MENSAL,
    SEM_DATA_VERIFICADA,
    _dividendos_conhecidos_em,
    aviso_gravacao_tardia,
    conhecimento_dos_proventos,
)


def _utc(texto: str) -> pd.Timestamp:
    return pd.Timestamp(texto, tz="UTC")


def _gravados(*linhas) -> pd.DataFrame:
    return pd.DataFrame(
        [{"ticker": t, "type": tipo, "ex_date": ex, "event_date": None,
          "payment_date": pg, "amount": 1.0, "created_at": _utc("2026-06-22")}
         for t, tipo, ex, pg in linhas])


def _informes(*linhas) -> pd.DataFrame:
    return pd.DataFrame([{"ticker": t, "mes": m, "knowledge_at": _utc(k)}
                         for t, m, k in linhas])


def test_usa_o_informe_do_mes_do_evento():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    inf = _informes(("AAAA11", "2020-03-01", "2020-04-15"))
    out = conhecimento_dos_proventos(g, inf)
    assert out["conhecido_em"].iloc[0] == _utc("2020-04-15")
    assert out["conhecido_por"].iloc[0] == "informe_do_mes"


def test_republicacao_do_informe_vale_a_primeira_data():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    inf = _informes(("AAAA11", "2020-03-01", "2020-06-30"),
                    ("AAAA11", "2020-03-15", "2020-04-15"))
    out = conhecimento_dos_proventos(g, inf)
    assert out["conhecido_em"].iloc[0] == _utc("2020-04-15")


def test_sem_informe_do_mes_vale_o_primeiro_informe_posterior():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    inf = _informes(("AAAA11", "2020-01-01", "2020-02-10"),   # anterior: nao vale
                    ("AAAA11", "2020-05-01", "2020-06-12"),
                    ("AAAA11", "2020-04-01", "2020-07-30"))   # entrega atrasada
    out = conhecimento_dos_proventos(g, inf)
    # o minimo entre os meses posteriores (abril 07-30, maio 06-12), nao o do mes seguinte
    assert out["conhecido_em"].iloc[0] == _utc("2020-06-12")
    assert out["conhecido_por"].iloc[0] == "informe_posterior"


def test_sem_nenhum_informe_fica_sem_data_e_nunca_entra():
    """Nenhuma data estimada no caminho verificado: sem informe, sem conhecimento."""
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"),
                  ("BBBB11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    inf = _informes(("BBBB11", "2020-01-01", "2020-02-10"))   # so anterior
    out = conhecimento_dos_proventos(g, inf)
    assert out["conhecido_em"].isna().all()
    assert list(out["conhecido_por"]) == [SEM_DATA_VERIFICADA, SEM_DATA_VERIFICADA]
    assert _dividendos_conhecidos_em(out, _utc("2030-01-01")) == {}


def test_filtro_do_informe_exige_publicacao_verificada():
    """``first_observed_proxy`` tem knowledge_at = hora da coleta: nao e divulgacao."""
    assert "availability_quality = 'verified_publication'" in _FILTRO_INFORME_MENSAL
    assert "first_observed_proxy" not in _FILTRO_INFORME_MENSAL
    assert "<>" not in _FILTRO_INFORME_MENSAL


def test_data_do_evento_segue_a_regra_do_motor():
    """event_date, depois ex_date, depois payment_date: a mesma de ``_dividendos_do_bundle``."""
    g = pd.DataFrame([{"ticker": "AAAA11", "type": "RENDIMENTO", "ex_date": None,
                       "event_date": None, "payment_date": "2020-03-20", "amount": 1.0,
                       "created_at": _utc("2026-06-22")}])
    out = conhecimento_dos_proventos(g, _informes(("AAAA11", "2020-03-01", "2020-04-15")))
    assert out["conhecido_em"].iloc[0] == _utc("2020-04-15")


def test_nunca_conhecido_antes_do_proprio_evento():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-25", "2020-03-31"))
    inf = _informes(("AAAA11", "2020-03-01", "2020-03-10"))   # dado incoerente
    out = conhecimento_dos_proventos(g, inf)
    assert out["conhecido_em"].iloc[0] == _utc("2020-03-25")


def test_linha_sem_data_nenhuma_nunca_entra():
    g = pd.DataFrame([{"ticker": "AAAA11", "type": "RENDIMENTO", "ex_date": None,
                       "event_date": None, "payment_date": None, "amount": 1.0,
                       "created_at": _utc("2020-01-01")}])
    out = conhecimento_dos_proventos(g, _informes(("AAAA11", "2020-03-01", "2020-04-15")))
    assert pd.isna(out["conhecido_em"].iloc[0])
    assert _dividendos_conhecidos_em(out, _utc("2030-01-01")) == {}


def test_quadro_de_informes_vazio_deixa_tudo_sem_data():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    out = conhecimento_dos_proventos(g, pd.DataFrame())
    assert out["conhecido_por"].iloc[0] == SEM_DATA_VERIFICADA
    assert pd.isna(out["conhecido_em"].iloc[0])


def test_motor_corta_pela_divulgacao_e_nao_pela_carga():
    """Carga em jun/2026, mas o informe saiu em abr/2020: a decisao de 30/04/2020 ja ve o provento."""
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    out = conhecimento_dos_proventos(g, _informes(("AAAA11", "2020-03-01", "2020-04-15")))
    assert _dividendos_conhecidos_em(out, _utc("2020-04-30")).get("AAAA11") is not None
    assert _dividendos_conhecidos_em(out, _utc("2020-04-10")) == {}
    # o mesmo quadro sem a coluna cai no corte antigo (carga) e fica vazio
    assert _dividendos_conhecidos_em(g, _utc("2020-04-30")) == {}


def test_amortizacao_continua_fora_da_renda():
    g = _gravados(("AAAA11", "AMORTIZAÇÃO", "2020-03-10", "2020-03-20"))
    out = conhecimento_dos_proventos(g, _informes(("AAAA11", "2020-03-01", "2020-04-15")))
    assert _dividendos_conhecidos_em(out, _utc("2030-01-01")) == {}


def test_aviso_usa_a_divulgacao_quando_o_quadro_a_traz():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    out = conhecimento_dos_proventos(g, _informes(("AAAA11", "2020-03-01", "2020-04-15")))
    # a carga e de 2026, mas a renda ja era conhecida em 2020: sem aviso
    assert aviso_gravacao_tardia(out, "2021-03-31", ["AAAA11"]) is None
    # decisao antes do primeiro informe: aviso diz que e a divulgacao
    texto = aviso_gravacao_tardia(out, "2019-03-31", ["AAAA11"])
    assert texto and "2020-04-15" in texto and "informe" in texto


def test_dois_chamadores_leem_pela_mesma_funcao():
    """O quadro dos dois chamadores sai de ``_load_dividendos_gravados``, que e quem
    chama ``conhecimento_dos_proventos`` (uma funcao, nao duas copias)."""
    import inspect

    from scripts import medir_safras_fii as safras

    assert safras._load_dividendos_gravados is fii_pit._load_dividendos_gravados
    fonte = inspect.getsource(fii_pit._load_dividendos_gravados)
    assert "conhecimento_dos_proventos(" in fonte
    assert "_load_informes_mensais(" in fonte


@pytest.mark.parametrize("coluna", ["conhecido_em", "created_at"])
def test_motor_recusa_quadro_sem_data_de_conhecimento(coluna):
    g = pd.DataFrame({"ticker": ["AAAA11"], "type": ["RENDIMENTO"],
                      "ex_date": ["2020-03-10"], "amount": [1.0]})
    with pytest.raises(ValueError):
        _dividendos_conhecidos_em(g, _utc("2030-01-01"))


def test_aviso_quando_nenhuma_renda_tem_data_verificada():
    g = _gravados(("AAAA11", "RENDIMENTO", "2020-03-10", "2020-03-20"))
    out = conhecimento_dos_proventos(g, pd.DataFrame())
    msg = aviso_gravacao_tardia(out, _utc("2020-12-31"))
    assert msg is not None and "verificada" in msg
