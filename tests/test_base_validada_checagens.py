"""Checagens da base dos estudos, com dado sintético (o CI não tem banco)."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from core.base_validada import checagens as C
from core.base_validada import limites as L


def _serie(ticker, n=300, inicio="2020-01-01", seed=0, preco=10.0):
    rng = np.random.default_rng(seed)
    datas = pd.bdate_range(inicio, periods=n)
    close = preco * np.cumprod(1 + rng.normal(0, 0.01, n))
    return pd.DataFrame({"ticker": ticker, "date": datas, "close": close})


# --- cruzamento -----------------------------------------------------------------

def test_cruzamento_passa_quando_fontes_concordam():
    a = pd.concat([_serie("AAAA3", seed=1), _serie("BBBB3", seed=2)])
    r = C.cruzar_fontes(a, a.copy(), nome="t")
    assert r.status == C.PASSOU


def test_cruzamento_ignora_nivel_retroajustado_mas_pega_dia_errado():
    a = _serie("AAAA3", seed=1)
    b = a.copy()
    b["close"] = b["close"] / 2  # outra escala inteira (retroajuste): concorda
    assert C.cruzar_fontes(a, b, nome="t").status == C.PASSOU
    b.loc[b.index[::10], "close"] *= 1.05  # 10% dos dias errados
    r = C.cruzar_fontes(a, b, nome="t")
    assert r.status == C.REPROVOU
    assert r.excluidos and r.excluidos[0][0] == "AAAA3"


def test_cruzamento_tira_o_dia_do_desdobramento():
    a = _serie("AAAA3", seed=1)
    b = a.copy()
    corte = a["date"].iloc[150]
    b.loc[b["date"] < corte, "close"] /= 2  # b ajustada, a bruta com salto
    a.loc[a["date"] >= corte, "close"] /= 1  # bruta: o salto aparece em a
    a.loc[a["date"] < corte, "close"] *= 1   # nada
    a2 = a.copy()
    a2.loc[a2["date"] >= corte, "close"] /= 2
    ev = pd.DataFrame({"ticker": ["AAAA3"], "date": [corte]})
    assert C.cruzar_fontes(a2, a, nome="t", eventos=ev).status == C.PASSOU


def test_cruzamento_so_compara_retorno_diario():
    """Par cujo anterior em comum está semanas atrás não é retorno diário.

    A fonte b retroajusta um provento de 3% no meio do intervalo longo: a
    diferença é legítima e não pode reprovar a base.
    """
    a = _serie("AAAA3", n=600, seed=1)
    b = a.copy()
    # b esparsa no começo: um ponto a cada 20 pregões, com retroajuste de 3%
    esparso = b.index[:300][::20]
    b = pd.concat([b.loc[esparso], b.iloc[300:]])
    b.loc[esparso[::2], "close"] *= 0.97
    r = C.cruzar_fontes(a, b, nome="t")
    assert r.status == C.PASSOU
    assert r.detalhes["pares_fora_por_intervalo_longo"] >= 14


def test_cruzamento_inconclusivo_com_poucos_pares():
    a = _serie("AAAA3", n=50)
    assert C.cruzar_fontes(a, a.copy(), nome="t").status == C.INCONCLUSIVO


# --- ETF × índice -----------------------------------------------------------------

def _mensal(n=60, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.period_range("2019-01", periods=n, freq="M")
    return pd.Series(rng.normal(0.01, 0.05, n), index=idx)


def test_etf_que_rastreia_passa():
    m = L.MARGEM_POR_ETF["BOVA11"]
    idx = _mensal()
    etf = (1 + idx) * (1 - m.taxa_aa) ** (1 / 12) - 1
    r = C.comparar_etf_indice(etf, idx, m)
    assert r.status == C.PASSOU, r.resumo
    assert abs(r.detalhes["rastreio_aa"]) < 1e-3


def test_etf_com_provento_perdido_reprova():
    m = L.MARGEM_POR_ETF["BOVA11"]
    idx = _mensal()
    etf = idx - 0.004  # ~5% a.a. sumindo
    r = C.comparar_etf_indice(etf, idx, m)
    assert r.status == C.REPROVOU and "rastreio" in r.resumo


def test_etf_com_meses_trocados_reprova_pela_correlacao():
    m = L.MARGEM_POR_ETF["SPY"]
    idx = _mensal()
    etf = pd.Series(idx.values[::-1], index=idx.index)
    assert C.comparar_etf_indice(etf, idx, m).status == C.REPROVOU


def test_retorno_total_soma_provento_no_mes_da_data_ex():
    precos = pd.DataFrame({"date": pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-29"]),
                           "close": [100.0, 100.0, 100.0]})
    pv = pd.DataFrame({"date": ["2024-02-15"], "valor": [1.0]})
    r = C.retorno_total_mensal(precos, pv)
    assert r.loc[pd.Period("2024-02", "M")] == pytest.approx(0.01)
    assert r.loc[pd.Period("2024-03", "M")] == pytest.approx(0.0)


def test_mes_sem_preco_nao_vira_passo_mensal():
    # janeiro a 100, fevereiro vazio, março a 121: 21% é de dois meses
    precos = pd.DataFrame({"date": pd.to_datetime(["2024-01-31", "2024-03-29", "2024-04-30"]),
                           "close": [100.0, 121.0, 133.1]})
    r = C.retorno_total_mensal(precos)
    assert pd.Period("2024-03", "M") not in r.index
    assert pd.Period("2024-02", "M") not in r.index
    assert r.loc[pd.Period("2024-04", "M")] == pytest.approx(0.10)


def test_provento_em_mes_sem_preco_nao_vira_retorno():
    precos = pd.DataFrame({"date": pd.to_datetime(["2024-01-31", "2024-03-29", "2024-04-30"]),
                           "close": [100.0, 100.0, 100.0]})
    pv = pd.DataFrame({"date": ["2024-02-15", "2024-04-10"], "valor": [5.0, 1.0]})
    r = C.retorno_total_mensal(precos, pv)
    assert list(r.index) == [pd.Period("2024-04", "M")]
    assert r.iloc[0] == pytest.approx(0.01)


def test_series_paradas_nao_passam_no_rastreio():
    m = L.MARGEM_POR_ETF["BOVA11"]
    idx = pd.period_range("2019-01", periods=36, freq="M")
    zero = pd.Series(0.0, index=idx)
    r = C.comparar_etf_indice(zero, zero, m)
    assert r.status == C.INCONCLUSIVO, r.resumo


# --- datas -------------------------------------------------------------------------

def test_datas_limpas_passam():
    df = _serie("AAAA3")
    assert C.checar_datas(df, nome="t", data_corte=date(2030, 1, 1)).status == C.PASSOU


def test_data_com_fuso_reprova():
    df = _serie("AAAA3")
    df["date"] = df["date"].dt.tz_localize("UTC")
    assert C.checar_datas(df, nome="t", data_corte=date(2030, 1, 1)).status == C.REPROVOU


def test_data_com_hora_ou_no_futuro_reprova():
    df = _serie("AAAA3")
    df.loc[0, "date"] = pd.Timestamp("2020-01-01 21:00")
    assert C.checar_datas(df, nome="t", data_corte=date(2030, 1, 1)).status == C.REPROVOU
    df = _serie("AAAA3")
    assert C.checar_datas(df, nome="t", data_corte=date(2020, 2, 1)).status == C.REPROVOU


def test_sabado_vira_aviso_ou_reprova_conforme_fracao():
    df = _serie("AAAA3", n=1000)
    df.loc[0, "date"] = pd.Timestamp("2020-01-04")  # sábado: 0,1%
    assert C.checar_datas(df, nome="t", data_corte=date(2030, 1, 1)).status == C.AVISO
    df.loc[:20, "date"] = pd.Timestamp("2020-01-04")
    assert C.checar_datas(df, nome="t", data_corte=date(2030, 1, 1)).status == C.REPROVOU


def test_feriado_conta():
    df = _serie("AAAA3", n=1000)
    fer = {df["date"].iloc[5].date()}
    r = C.checar_datas(df, nome="t", data_corte=date(2030, 1, 1), feriados=fer)
    assert r.detalhes["feriado"] == 1


def test_lacunas():
    cal = pd.Series(pd.bdate_range("2020-01-01", periods=1000))
    assert C.checar_lacunas(cal, cal, nome="t").status == C.PASSOU
    assert C.checar_lacunas(cal.drop(range(100, 120)), cal, nome="t").status == C.REPROVOU


def test_lacunas_contam_ate_o_corte_quando_a_ingestao_para_cedo():
    cal = pd.Series(pd.bdate_range("2020-01-01", periods=1000))
    parou = cal.iloc[:500]
    assert C.checar_lacunas(parou, cal, nome="t").status == C.PASSOU  # sem fim: não vê
    r = C.checar_lacunas(parou, cal, nome="t", fim=cal.iloc[-1].date())
    assert r.status == C.REPROVOU and r.detalhes["faltam"] == 500


# --- saltos ------------------------------------------------------------------------------

def test_salto_sem_evento_vira_quebra_e_com_evento_nao():
    ativos = [_serie(f"T{i:03d}3", seed=i) for i in range(100)]
    df = pd.concat(ativos)
    m = (df["ticker"] == "T000" + "3") & (df["date"] >= df["date"].iloc[100])
    df.loc[m, "close"] *= 3
    r = C.checar_saltos(df, None, nome="t")
    assert r.status == C.AVISO and not r.excluidos  # o ativo fica
    assert [(k, a) for k, _, a, _ in r.dias] == [("T0003", "quebra")]
    assert r.dias[0][1] == df["date"].iloc[100].date()
    ev = pd.DataFrame({"ticker": ["T0003"], "date": [df["date"].iloc[101]]})
    assert C.checar_saltos(df, ev, nome="t").status == C.PASSOU


def test_muitos_saltos_nao_reprovam_viram_dias():
    """Decisão de 19/12/2026: sai o dia com erro, não o ativo nem a base."""
    df = pd.concat([_serie(f"T{i:03d}3", seed=i) for i in range(20)])
    df.loc[df["ticker"].isin(["T0003", "T0013"]) & (df["date"] >= "2020-06-01"), "close"] /= 5
    r = C.checar_saltos(df, None, nome="t")
    assert r.status == C.AVISO
    assert sorted(k for k, _, _, _ in r.dias) == ["T0003", "T0013"]


def test_queda_real_fica_e_cotacao_errada_sai_so_no_dia():
    """Tirar da versão o ativo que caiu de verdade seria viés de sobrevivência."""
    df = pd.concat([_serie(f"T{i:03d}3", seed=i) for i in range(100)])
    crise = (df["ticker"] == "T0003") & (df["date"] >= df["date"].iloc[100])
    df.loc[crise, "close"] *= 0.27  # -73%, e fica: crise, não erro
    dia = df["date"].iloc[150]
    errado = (df["ticker"] == "T0013") & (df["date"] == dia)
    df.loc[errado, "close"] *= 50  # um pregão x50 e volta: cotação errada
    r = C.checar_saltos(df, None, nome="t")
    assert not r.excluidos
    # só o dia errado sai; a volta dele no pregão seguinte não vira quebra
    assert [(k, d, a) for k, d, a, _ in r.dias] == [("T0013", dia.date(), "tirar")]
    assert "vai e volta" in r.dias[0][3]
    assert r.detalhes["ativos_com_movimento_extremo_mantidos"] == 1
    assert "T0003" in r.detalhes["exemplos_mantidos"]
    assert r.como_dict()["dias"][0] == {"chave": "T0013", "data": str(dia.date()),
                                        "acao": "tirar", "motivo": r.dias[0][3]}


# --- desdobramentos e proventos -----------------------------------------------------

def _com_desdobramento(ajustada: bool):
    df = _serie("AAAA3", seed=4, preco=40)
    d = df["date"].iloc[120]
    if not ajustada:
        df.loc[df["date"] >= d, "close"] /= 4
    return df, pd.DataFrame({"ticker": ["AAAA3"], "date": [d], "fator": [4.0]})


def test_desdobramento_coerente_com_a_serie():
    df, ev = _com_desdobramento(ajustada=True)
    assert C.checar_desdobramentos(df, ev, nome="t", serie_ajustada=True).status == C.PASSOU
    df, ev = _com_desdobramento(ajustada=False)
    assert C.checar_desdobramentos(df, ev, nome="t", serie_ajustada=False).status == C.PASSOU


def test_serie_dita_ajustada_mas_bruta_reprova():
    df, ev = _com_desdobramento(ajustada=False)
    r = C.checar_desdobramentos(df, ev, nome="t", serie_ajustada=True)
    assert r.status == C.REPROVOU and r.excluidos


def test_provento_com_buraco_na_serie_nao_passa():
    """Dentro do período do ativo, provento sem véspera recente não foi checado."""
    pr = pd.DataFrame({"ticker": ["SINT3"] * 2, "date": ["2020-01-02", "2024-03-15"],
                       "close": [10.0, 10.0]})
    pv = pd.DataFrame({"ticker": ["SINT3"] * 3, "date": ["2023-02-01", "2023-03-01",
                                                         "2023-04-01"], "valor": [1.0] * 3})
    r = C.checar_proventos(pv, pr, nome="t")
    assert r.status == C.INCONCLUSIVO and r.detalhes["sem_preco_na_vespera"] == 3
    pv = pd.concat([pv] + [pv.assign(date="2024-04-01")] * 20, ignore_index=True)
    r = C.checar_proventos(pv, pr, nome="t")  # 3 de 63 sem véspera: abaixo do teto
    assert r.status == C.AVISO and r.detalhes["checados"] == 60


def test_provento_fora_do_alcance_e_contado_a_parte():
    """Sem preço algum, antes do primeiro ou depois da saída: não entra em
    retorno nenhum; fica contado, não vira aprovado nem sem preço."""
    pr = pd.DataFrame({"ticker": ["SINT3"] * 2, "date": ["2020-01-02", "2021-01-04"],
                       "close": [10.0, 10.0]})
    pv = pd.DataFrame({"ticker": ["SINT3", "SINT3", "SINT3", "OUTR3", "SINT3"],
                       "date": ["2019-06-03", "2020-01-02", "2023-05-02", "2022-01-03",
                                "2021-02-01"],
                       "valor": [1.0, 1.0, 1.0, 1.0, 1.0]})
    r = C.checar_proventos(pv, pr, nome="t")
    fora = r.detalhes["fora_do_alcance"]
    assert fora == {"ativo_sem_preco": 1, "ativos_sem_preco": 1,
                    "antes_do_primeiro_preco": 2, "depois_do_ultimo_preco": 1}
    # o de 2021-02-01 é logo depois do último preço: checado contra ele
    assert r.detalhes["checados"] == 1 and r.detalhes["sem_preco_na_vespera"] == 0
    assert r.status == C.AVISO and "fora do alcance" in r.resumo


def test_alcance_informado_separa_saida_de_buraco():
    """EUA passa só as vésperas; o período do ativo vem à parte."""
    vesp = pd.DataFrame({"ticker": ["SINT"], "date": ["2020-01-02"], "close": [10.0]})
    pv = pd.DataFrame({"ticker": ["SINT"], "date": ["2022-06-01"], "valor": [1.0]})
    viva = pd.DataFrame({"ticker": ["SINT"], "primeiro": ["2019-01-02"],
                         "ultimo": ["2024-12-31"]})
    assert C.checar_proventos(pv, vesp, nome="t", alcance=viva).detalhes[
        "sem_preco_na_vespera"] == 1
    morta = viva.assign(ultimo="2020-01-02")
    r = C.checar_proventos(pv, vesp, nome="t", alcance=morta)
    assert r.detalhes["fora_do_alcance"]["depois_do_ultimo_preco"] == 1


def test_provento_em_centavos_sai_pelo_dia_nao_pelo_ativo():
    precos = _serie("AAAA3", preco=10)
    d = [precos["date"].iloc[k] for k in (50, 100, 150)]
    pv = pd.DataFrame({"ticker": ["AAAA3"] * 3, "date": d, "valor": [0.2, 25.0, 0.2]})
    r = C.checar_proventos(pv, precos, nome="t")
    assert r.status == C.REPROVOU and not r.excluidos
    assert [(c, pd.Timestamp(x), a) for c, x, a, _ in r.dias] == [("AAAA3", d[1], "tirar")]


def test_provento_implausivel_raro_vira_aviso_e_dia_tirado():
    precos = _serie("AAAA3", preco=10)
    pv = pd.DataFrame({"ticker": ["AAAA3"] * 200, "date": precos["date"].iloc[60:260].values,
                       "valor": [0.1] * 200})
    pv.loc[[10, 11], "valor"] = 0.0  # mesmo cálculo para não positivo
    pv.loc[50, "valor"] = 90.0
    r = C.checar_proventos(pv, precos, nome="t")
    assert r.status == C.REPROVOU  # 3 de 200 > 1%
    pv.loc[[10, 11], "valor"] = 0.1
    r = C.checar_proventos(pv, precos, nome="t")
    assert r.status == C.AVISO and len(r.dias) == 1 and r.dias[0][2] == "tirar"


def test_preco_do_codigo_antigo_serve_ao_provento_do_novo():
    """Troca de código: o provento regravado no código novo acha a véspera
    no pregão do código velho, e o velho guarda os pregões dele."""
    pr = pd.DataFrame({"ticker": ["VELH4", "VELH4", "NOVO4"],
                       "date": ["2020-01-02", "2021-01-04", "2021-01-04"],
                       "close": [10.0, 11.0, 11.5]})
    pv = pd.DataFrame({"ticker": ["NOVO4", "VELH4"], "date": ["2020-06-01", "2020-06-01"],
                       "valor": [1.0, 1.0]})
    sem = C.checar_proventos(pv, pr, nome="t")
    assert sem.detalhes["fora_do_alcance"]["antes_do_primeiro_preco"] == 1
    junto = C.precos_com_codigo_antigo(pr, {"VELH4": "NOVO4"})
    r = C.checar_proventos(pv, junto, nome="t")
    assert r.detalhes["checados"] == 2 and r.status == C.PASSOU
    # no dia que os dois têm, vale o código atual; o antigo segue inteiro
    assert junto[junto["ticker"] == "NOVO4"].sort_values("date")["close"].tolist() == [10.0, 11.5]
    assert (junto["ticker"] == "VELH4").sum() == 2


# --- sobrevivência -------------------------------------------------------------------------

def test_sobrevivencia():
    saidas = pd.DataFrame({"ticker": list("ABCDE"),
                           "data_saida": pd.to_datetime(["2020-06-30"] * 5)})
    ult = pd.DataFrame({"ticker": list("ABCDE"),
                        "ultima_data": pd.to_datetime(["2020-06-20"] * 5)})
    assert C.checar_sobrevivencia(saidas, ult, nome="t").status == C.PASSOU
    ult.loc[:1, "ultima_data"] = pd.NaT  # 2 de 5 sem preço: 60%
    assert C.checar_sobrevivencia(saidas, ult, nome="t").status == C.REPROVOU
    assert C.checar_sobrevivencia(saidas.iloc[:0], ult, nome="t").status == C.REPROVOU


def test_base_so_com_sobreviventes_reprova():
    ult = pd.DataFrame({"ticker": ["A", "B"], "ultima_data": ["2026-12-10", "2026-12-11"]})
    assert C.checar_mortos_presentes(ult, date(2026, 12, 11), nome="t").status == C.REPROVOU
    ult.loc[2] = ["C", "2026-08-01"]  # carga atrasada não é morte
    assert C.checar_mortos_presentes(ult, date(2026, 12, 11), nome="t").status == C.REPROVOU
    ult.loc[3] = ["D", "2015-03-02"]
    assert C.checar_mortos_presentes(ult, date(2026, 12, 11), nome="t").status == C.PASSOU


# --- eventos conhecidos ----------------------------------------------------------------------

def test_marco_de_2020():
    ev = next(e for e in L.EVENTOS_CONHECIDOS if e.serie == "IBOV" and e.mes == "2020-03")
    s = pd.Series([-0.299], index=pd.PeriodIndex(["2020-03"], freq="M"))
    assert C.checar_evento(s, ev).status == C.PASSOU
    s.iloc[0] = -0.05  # crash sumido (mês errado ou série suavizada)
    assert C.checar_evento(s, ev).status == C.REPROVOU
    assert C.checar_evento(s.iloc[:0], ev).status == C.INCONCLUSIVO


# --- horizonte EUA -------------------------------------------------------------------------------

def test_horizonte_pega_o_pulo_para_julho():
    """Último pregão de junho/2025 em 30/06 (segunda): 12 meses. Em 2024 o 30/06
    caiu num domingo, o último pregão foi 28/06 e a regra pula para julho."""
    mensal = pd.DataFrame({"symbol": "X", "month_end": pd.to_datetime(
        ["2023-06-30", "2024-06-28", "2024-07-31", "2025-06-30"])})
    vint = pd.DataFrame({"symbol": ["X", "X"], "as_of_date": ["2023-06-30", "2024-06-30"]})
    pontas = C.pontas_do_painel(vint, mensal)
    r = C.checar_horizonte(pontas, nome="t")
    assert r.detalhes["distribuicao"] == {12: 1, 13: 1}
    assert r.status == C.REPROVOU


def test_horizonte_certo_passa():
    pares = pd.DataFrame({"inicio": ["2020-06-30", "2021-06-30"],
                          "fim": ["2021-06-30", "2022-06-30"]})
    assert C.checar_horizonte(pares, nome="t").status == C.PASSOU


def test_resultado_serializa():
    r = C.Resultado("t", C.PASSOU, "ok", {"x": np.float64(0.1), "d": date(2020, 1, 1),
                                          "n": np.int64(3), "nan": float("nan")})
    d = r.como_dict()
    assert d["detalhes"] == {"x": 0.1, "d": "2020-01-01", "n": 3, "nan": None}


def test_dois_vai_e_volta_seguidos_tiram_os_dois_dias_errados():
    """[.., 100, 10, 100, 10, ..]: a volta suprimida não pode esconder o 2º erro."""
    df = _serie("SINT3", seed=1)
    i = df.index[100]
    df["close"] = 10.0
    df.loc[[i, i + 2], "close"] = 100.0
    r = C.checar_saltos(df, None, nome="t")
    d = df["date"]
    assert [(k, x, a) for k, x, a, _ in r.dias] == [
        ("SINT3", d[i].date(), "tirar"), ("SINT3", d[i + 2].date(), "tirar")]


def test_tipo_do_salto():
    r = pd.Series([9.0, 99.0, 2.5, -0.8, -0.7])
    seguinte = pd.Series([-0.9, 0.01, 0.02, 0.0, 0.0])
    assert C.tipo_salto(r, seguinte).tolist() == [
        "vai e volta", "escala 10^n", "movimento extremo", "possível desdobramento",
        "movimento extremo"]
    assert C.tipo_salto(r, None).tolist()[1] == "escala 10^n"


def test_sobrevivencia_com_data_de_ano_usa_janela_assimetrica():
    # Saída dos EUA = 31/12 do ano sem relatório: quem parou em junho do ano
    # anterior tem preço até a saída; quem segue meses depois não é o mesmo.
    saidas = pd.DataFrame({"ticker": ["A", "B", "C"],
                           "data_saida": [date(2020, 12, 31)] * 3})
    ult = pd.DataFrame({"ticker": ["A", "B", "C"],
                        "ultima_data": [date(2019, 6, 28), date(2021, 9, 30), None]})
    exata = C.checar_sobrevivencia(saidas, ult, nome="x")
    assert exata.detalhes["com_preco_ate_a_saida"] == 0
    ano = C.checar_sobrevivencia(saidas, ult, nome="x", antes_dias=730, depois_dias=92)
    assert ano.detalhes["com_preco_ate_a_saida"] == 1


def test_preco_invalido_sai_da_versao_e_nao_some_calado():
    from core.base_validada import checagens as C2
    ok = C2.checar_precos_invalidos(pd.DataFrame(columns=["ticker", "date", "close"]), 3,
                                    nome="x")
    assert ok.status == C2.PASSOU
    ruins = pd.DataFrame({"ticker": ["A", "B"], "date": ["2020-01-02", "2020-01-03"],
                          "close": [0.0, float("nan")]})
    r = C2.checar_precos_invalidos(ruins, 3, nome="x")
    assert r.status == C2.AVISO and [d[2] for d in r.dias] == ["tirar", "tirar"]
    assert r.detalhes["vazios"] == 1


def test_fred_api_oficial_le_observacoes_e_descarta_ponto():
    from scripts import validar_base as vb

    bruto = ('{"observations": [{"date": "2020-03-02", "value": "3090.23"},'
             ' {"date": "2020-03-03", "value": "."}]}')
    f = vb.fred_sp500_de_json(bruto)
    assert list(f.columns) == ["date", "close"] and len(f) == 2
    assert pd.to_numeric(f["close"], errors="coerce").notna().sum() == 1


# --- fundamentos e FII (tabelas incluídas em 20/12) ----------------------------------------

def _contagens(*linhas):
    return pd.DataFrame(linhas, columns=["tabela", "total", "ruins"])


def test_contagens_zero_passa_sem_linha_ruim():
    r = C.checar_contagens_zero(_contagens(("a.x", 10, 0), ("a.y", 5, 0)), nome="t", o_que="dup")
    assert r.status == C.PASSOU and r.detalhes["tabelas"]["a.x"]["total"] == 10


def test_contagens_zero_reprova_uma_linha_ruim_e_nomeia_a_tabela():
    r = C.checar_contagens_zero(_contagens(("a.x", 10, 0), ("a.y", 5, 1)), nome="t", o_que="dup")
    assert r.status == C.REPROVOU and "a.y" in r.resumo and "a.x" not in r.resumo
    assert not r.excluidos and not r.dias  # não exclui nada: bloqueia


def test_contagens_zero_tabela_vazia_nao_aprova():
    assert C.checar_contagens_zero(_contagens(("a.x", 0, 0)), nome="t",
                                   o_que="dup").status == C.INCONCLUSIVO
    assert C.checar_contagens_zero(_contagens(), nome="t", o_que="dup").status == C.INCONCLUSIVO
