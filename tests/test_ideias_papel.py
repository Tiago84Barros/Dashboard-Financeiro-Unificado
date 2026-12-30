"""Acompanhamento em papel (D1, C3, C5): regras e registro. Números inventados."""
from __future__ import annotations

import datetime as dt
import json
import zipfile
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from core import ideias_papel as ip
from scripts import acompanhar_ideias_papel as ac

DIAS = pd.bdate_range("2025-01-01", "2026-07-15")
T = pd.Timestamp("2026-04-30")


def _balancos(lucros: dict, anos=(2023, 2024, 2025)) -> pd.DataFrame:
    return pd.DataFrame([
        {"cd_cvm": c, "year": a, "net_income": x, "equity": 100.0, "operating_cash_flow": 10.0,
         "total_liabilities": 50.0, "total_assets": 150.0,
         "disp": pd.Timestamp(a + 1, 3, 20), "ult": pd.Timestamp(a + 1, 3, 20)} for c, x in lucros.items() for a in anos])


def _dados(papeis: dict, **troca) -> ip.Dados:
    """papeis: id -> (código CVM, lucro, dividendo por ação, oscilação diária)."""
    n = len(DIAS)
    sinal = np.where(np.arange(n) % 2 == 0, 1.0, -1.0)
    r = pd.DataFrame({i: sinal * v[3] for i, v in papeis.items()}, index=DIAS)
    renda = pd.DataFrame(0.0, index=DIAS, columns=r.columns)
    for i, v in papeis.items():
        renda.loc["2026-02-02", i] = v[2]
    base = dict(r=r, p=pd.DataFrame(10.0, index=DIAS, columns=r.columns), renda=renda,
                k=pd.DataFrame(1.0, index=DIAS, columns=r.columns),
                vol=pd.DataFrame(5e6, index=DIAS, columns=r.columns),
                cdi=lambda a, z: 0.01, cvm={i: v[0] for i, v in papeis.items()},
                balancos=_balancos({v[0]: v[1] for v in papeis.values()}),
                setores={float(v[0]): f"Setor {v[0]}" for v in papeis.values()})
    return ip.Dados(**{**base, **troca})


BOAS = {"AAAA3": (1, 20.0, 0.9, 0.010), "BBBB3": (2, 15.0, 0.3, 0.002),
        "CCCC4": (3, 30.0, 0.0, 0.005), "DDDD3": (4, 5.0, 2.0, 0.001)}


def test_d1_exige_dividendo_e_as_duas_exigem_lucro_sobre_patrimonio():
    d = _dados(BOAS)
    assert ip.formar_d1(d, T) == ["AAAA3", "BBBB3"]          # CCCC4 não paga; DDDD3 rende 5%
    assert ip.formar_c3(d, T) == ["BBBB3", "CCCC4", "AAAA3"]  # da mais calma à mais agitada


def test_balanco_entregue_depois_da_data_nao_entra():
    d = _dados(BOAS)
    d.balancos.loc[(d.balancos["cd_cvm"] == 1) & (d.balancos["year"] == 2025),
                   "disp"] = pd.Timestamp("2026-05-10")
    d.balancos.loc[(d.balancos["cd_cvm"] == 2) & (d.balancos["year"] == 2025),
                   "disp"] = T  # no próprio dia também não: a regra é "antes de"
    # sem 2025 sobram dois balanços, e a regra pede três
    assert ip.formar_d1(d, T) == []


def test_formacao_ignora_tudo_o_que_vem_depois_da_data():
    a, b = _dados(BOAS), _dados(BOAS)
    depois = DIAS > T
    b.r.loc[depois] = 0.3
    b.p.loc[depois] = 99.0
    b.renda.loc[depois] = 5.0
    b.vol.loc[depois] = 0.0
    b.__post_init__()                                         # refaz liquidez e fatores
    assert ip.formar_d1(a, T) == ip.formar_d1(b, T)
    assert ip.formar_c3(a, T) == ip.formar_c3(b, T)


def test_teto_por_setor():
    papeis = {f"{x * 4}3": (n, 20.0, 1.0, 0.001 * n) for n, x in enumerate("ABCDEFG", 1)}
    d = _dados(papeis, setores={float(n): "Energia" for n in range(1, 8)})
    assert len(ip.formar_c3(d, T)) == ip.MAX_SETOR


def test_banco_dispensa_caixa_e_divida_mas_os_demais_nao():
    d = _dados(BOAS)
    d.balancos["operating_cash_flow"] = -1.0
    d.setores[1.0] = "Emp. Adm. Part. - Bancos"
    assert ip.formar_c3(d, T) == ["AAAA3"]


def test_safra_cobra_custos_e_papel_que_sumiu_rende_cdi():
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.p.loc[d.p.index > "2026-05-04", "BBBB3"] = np.nan
    fins = ip.fins_de_mes(DIAS)
    assert fins[-1] == pd.Timestamp("2026-06-30")            # julho ainda não fechou
    s = ip.retornos_da_safra(d, ["AAAA3", "BBBB3"], T, fins, meses=2)
    assert s["ret"].iloc[0] == pytest.approx(-0.001)          # entrada; 27 dias sem preço
    assert s["ret"].iloc[1] == pytest.approx(1.005 * 0.999 - 1)  # metade em CDI e saída


def test_papel_que_volta_a_negociar_nao_muda_o_mes_ja_medido():
    fins = ip.fins_de_mes(DIAS)
    medidas = []
    for volta in ("2026-07-02", "2026-06-29"):               # ainda parado em junho; já voltou
        d = _dados(BOAS)
        d.r[:] = 0.0
        d.p.loc[(d.p.index > "2026-04-20") & (d.p.index < volta), "BBBB3"] = np.nan
        medidas.append(ip.retornos_da_safra(d, ["AAAA3", "BBBB3"], T, fins, meses=2)["ret"])
    assert medidas[0].iloc[0] == medidas[1].iloc[0] == pytest.approx(1.005 * 0.999 - 1)
    assert medidas[0].iloc[1] == pytest.approx((1.0 + 1.01 ** 2) / 2.01 * 0.999 - 1)
    assert medidas[1].iloc[1] == pytest.approx(0.999 - 1)     # em junho já tinha preço


def test_carteira_vazia_rende_cdi_sem_custo():
    s = ip.retornos_da_safra(_dados(BOAS), [], T, ip.fins_de_mes(DIAS), meses=2)
    assert s["ret"].tolist() == pytest.approx([0.01, 0.01]) and s.attrs["pesos"] == {}


def test_mes_sem_cdi_fica_em_aberto():
    d = _dados(BOAS, cdi=lambda a, z: 0.01 if z < pd.Timestamp("2026-06-01") else None)
    assert len(ip.retornos_da_safra(d, ["AAAA3"], T, ip.fins_de_mes(DIAS))) == 1


def test_balanco_do_ano_por_carregar_segura_a_formacao(tmp_path):
    d = _dados(BOAS)
    assert ip.balanco_do_ano_carregado(d.balancos, T)
    velho = d.balancos[d.balancos["year"] < 2025]
    assert not ip.balanco_do_ano_carregado(velho, T)
    d.balancos = velho
    reg = _registro(tmp_path)
    assert "2025" in ac.rodar_acoes(d, {}, "bruto", reg)[0]
    assert reg.linhas == []


# ── C5 ───────────────────────────────────────────────────────────────────────

T0, VENC = pd.Timestamp("2026-05-15"), pd.Timestamp("2026-06-19")


def _opcoes(extra=()) -> ip.Opcoes:
    base = [(T0, f"{u}F{s}", u, True, 0.40, 9, 1e6, float(s), VENC)
            for u in ("AAAA3", "BBBB3", "EEEE3") for s in (10, 12)]
    maio = [(T0, "AAAA3E10", "AAAA3", True, 0.1, 9, 5e6, 10.0, T0)]
    semanal = [(T0, "AAAA3FW", "AAAA3", True, 0.1, 9, 10.0, 10.0, pd.Timestamp("2026-06-12"))]
    return ip.Opcoes(pd.DataFrame(base + maio + semanal + list(extra), columns=[
        "data", "opcao", "u", "call", "med", "neg", "vol", "strike", "venc"]))


def _dados_c5(**troca) -> ip.Dados:
    papeis = {"AAAA3": (1, 20.0, 0.9, 0.0), "BBBB3": (2, 20.0, 0.5, 0.0),
              "EEEE3": (5, 20.0, 0.6, 0.0)}
    return _dados(papeis, **troca)


def test_c5_escolhe_vencimento_do_mes_seguinte_e_a_opcao_no_dinheiro():
    c = ip.formar_c5(_dados_c5(), _opcoes(), T0)
    assert c["venc"] == VENC                                  # não a semanal
    assert {i["opcao"] for i in c["itens"]} == {"AAAA3F10", "BBBB3F10", "EEEE3F10"}
    assert c["itens"][0]["premio"] == pytest.approx(0.42)     # 5% acima do preço médio


def test_c5_com_menos_de_tres_papeis_fica_no_cdi():
    d = _dados_c5()
    d.renda["EEEE3"] = 0.0
    c = ip.formar_c5(d, _opcoes(), T0)
    assert c["itens"] == []
    assert ip.liquidar_c5(d, _opcoes(), [], T0, VENC, VENC) == (0.0, [])


def test_c5_liquida_com_custo_e_desconta_provento_do_exercicio():
    d = _dados_c5()
    d.p.loc[VENC, "AAAA3"] = 11.0
    d.renda.loc["2026-06-01", "BBBB3"] = 0.5                  # exercício cai para 9,50
    itens = ip.formar_c5(d, _opcoes(), T0)["itens"]
    z, det = ip.liquidar_c5(d, _opcoes(), itens, T0, VENC, VENC)
    g = {x["papel"]: x["ganho"] for x in det}
    assert g["AAAA3"] == pytest.approx((1.0 - 0.42 - 0.022) / 10)
    assert g["BBBB3"] == pytest.approx((0.5 - 0.42 - 0.020) / 10)
    assert g["EEEE3"] == pytest.approx(-0.042)                # virou pó: perde só o prêmio
    assert z == pytest.approx(sum(g.values()) / 3 * 0.5)


def test_c5_desdobramento_nao_inventa_nem_apaga_ganho():
    d = _dados_c5()
    d.k.loc["2026-06-01", "AAAA3"] = 2.0
    d.p.loc["2026-06-01":, "AAAA3"] = 5.5                     # equivale a 11 antes do evento
    itens = [i for i in ip.formar_c5(d, _opcoes(), T0)["itens"] if i["papel"] == "AAAA3"]
    _, det = ip.liquidar_c5(d, _opcoes(), itens, T0, VENC, VENC)
    assert det[0]["strike_fim"] == pytest.approx(5.0)
    # duas ações de 5,50 custam para exercer o mesmo que uma de 11
    assert det[0]["ganho"] == pytest.approx((1.0 - 0.42 - 11.0 * 0.002) / 10)


def test_c5_salto_sem_evento_nao_vira_desdobramento():
    """O motor põe k ≠ 1 com retorno vazio só para a posição parar: não é evento."""
    d = _dados_c5()
    d.k.loc["2026-06-01", "AAAA3"], d.r.loc["2026-06-01", "AAAA3"] = 10.0, np.nan
    d.p.loc["2026-06-01":, "AAAA3"] = 2.0                     # de 10 para 1, volta a 2
    itens = [i for i in ip.formar_c5(d, _opcoes(), T0)["itens"] if i["papel"] == "AAAA3"]
    _, det = ip.liquidar_c5(d, _opcoes(), itens, T0, VENC, VENC)
    assert det[0]["ganho"] == pytest.approx(-0.042)           # sem apuração: conta o prêmio perdido
    assert det[0]["salto_sem_evento"] is True
    assert ip.saltos(d, ["AAAA3"], T0) == [{"papel": "AAAA3", "data": "2026-06-01", "ret": -0.9}]


def test_c5_sem_preco_recente_no_vencimento_conta_o_premio_perdido():
    """O último preço de um papel que parou de negociar não liquida a opção."""
    d = _dados_c5()
    d.p.loc["2026-05-20":, "AAAA3"] = np.nan
    d.p.loc["2026-05-19", "AAAA3"] = 15.0                     # daria ganho se fosse carregado
    d.p.loc["2026-06-15":, "BBBB3"] = np.nan                  # poucos dias sem negócio: ainda vale
    itens = ip.formar_c5(d, _opcoes(), T0)["itens"]
    _, det = ip.liquidar_c5(d, _opcoes(), itens, T0, VENC, VENC)
    g = {x["papel"]: x for x in det}
    assert g["AAAA3"]["ganho"] == pytest.approx(-0.042)
    assert g["AAAA3"]["preco_fim"] is None and g["AAAA3"]["sem_preco_no_vencimento"] is True
    assert g["BBBB3"]["preco_fim"] == 10.0 and "sem_preco_no_vencimento" not in g["BBBB3"]
    json.dumps(det, allow_nan=False)


def test_imposto_compensa_prejuizo_em_dinheiro():
    # perde 10 de 100; ganha 11% de 90 = 9,90, que ainda não cobre os 10
    assert ip.imposto_c5([-0.10, 0.11], [0.0, 0.0]) == pytest.approx([-0.10, 0.11])
    # com CDI de 20% o capital vai a 110: ganha 12,10 e só 2,10 pagam imposto
    assert ip.imposto_c5([-0.10, 0.11], [0.20, 0.0]) == pytest.approx(
        [-0.10, 0.11 - 0.15 * 2.1 / 110])


def test_caixa_ausente_num_dos_tres_anos_nao_aprova():
    d = _dados(BOAS)
    d.balancos.loc[(d.balancos["cd_cvm"] == 1) & (d.balancos["year"] == 2024),
                   "operating_cash_flow"] = np.nan
    assert set(ip.qualidade(d, T).index) == {"BBBB3", "CCCC4"}


def test_reapresentacao_depois_da_formacao_fica_marcada(tmp_path):
    """Só há a última versão dos números: quem reapresentou depois vai ao registro."""
    d = _dados(BOAS)

    def reapresenta(c, ano, quando):
        d.balancos.loc[(d.balancos["cd_cvm"] == c) & (d.balancos["year"] == ano),
                       "ult"] = pd.Timestamp(quando)
    reapresenta(1, 2025, "2026-05-14")                       # depois de formar: marca
    reapresenta(2, 2025, "2026-04-10")                       # antes: o número já era público
    assert ip.reapresentados(d, T) == ["AAAA3"]
    assert ip.formar_d1(d, T) == ["AAAA3", "BBBB3"]          # a regra estudada não muda
    reg = _registro(tmp_path)
    ac.rodar_acoes(d, {}, "bruto", reg)
    assert [x["reapresentados"] for x in reg.linhas if x["tipo"] == "carteira"] == [["AAAA3"]] * 2
    assert "reapresentado depois da formação em AAAA3" in ac.resumo(reg, [])


def test_terceira_sexta():
    assert ip.terceira_sexta(2027, 1) == pd.Timestamp("2027-01-15")
    assert ip.terceira_sexta(2026, 5) == pd.Timestamp("2026-05-15")


def test_encadeia_ciclos_sem_repetir(tmp_path):
    reg = _registro(tmp_path)
    pend = ac.rodar_opcoes(_dados_c5(), _opcoes(), {}, "bruto", reg, T0)
    # a fita de opções inventada para em maio: o ciclo ainda não venceu para ela
    assert "vence em 2026-06-19" in pend
    fecha = _opcoes([(VENC, "AAAA3G10", "AAAA3", True, 0.4, 9, 1e6, 10.0,
                      pd.Timestamp("2026-07-17"))])
    ac.rodar_opcoes(_dados_c5(), fecha, {}, "bruto", reg, T0)
    antes = len(reg.linhas)
    assert [x["tipo"] for x in reg.linhas].count("resultado") == 1
    ac.rodar_opcoes(_dados_c5(), fecha, {}, "bruto", reg, T0)
    assert len(reg.linhas) == antes


# ── Registro e leitura ───────────────────────────────────────────────────────

def _registro(tmp_path, hoje="2026-12-21", gravar=True) -> ac.Registro:
    return ac.Registro(tmp_path / "registro.jsonl", gravar, pd.Timestamp(hoje),
                       {"ultimo_pregao": "2026-12-18"})


def test_carteira_gravada_nao_e_refeita(tmp_path):
    _registro(tmp_path).carteira("D1", "bruto", T, lambda: {"papeis": ["AAAA3"]})
    de_novo = _registro(tmp_path, "2027-02-01")
    c = de_novo.carteira("D1", "bruto", T, lambda: pytest.fail("não pode formar de novo"))
    assert c["papeis"] == ["AAAA3"] and c["atrasada"] is False
    assert de_novo.novas == []


def test_carteira_registrada_tarde_sai_marcada(tmp_path):
    c = _registro(tmp_path, "2027-05-20").carteira(
        "D1", "bruto", pd.Timestamp("2027-04-30"), lambda: {"papeis": []})
    assert c["atrasada"] is True


def test_revisao_preserva_o_primeiro_valor(tmp_path):
    ini, fim = pd.Timestamp("2026-12-30"), pd.Timestamp("2027-01-29")
    for valor in (0.02, 0.02, 0.03, 0.03, 0.02):
        _registro(tmp_path).resultado("D1", "bruto", ini, fim, {"ret": valor, "divo11": None})
    linhas = [json.loads(x) for x in (tmp_path / "registro.jsonl").read_text("utf-8").splitlines()]
    assert [(x["tipo"], x["ret"]) for x in linhas] == [
        ("resultado", 0.02), ("revisao", 0.03), ("revisao", 0.02)]
    texto = ac.resumo(_registro(tmp_path), [])
    assert "| 1 | +2,0% |" in texto and "revistos depois de gravados: 2" in texto


def test_valor_que_deixa_de_existir_vira_revisao(tmp_path):
    ini, fim = pd.Timestamp("2026-12-30"), pd.Timestamp("2027-01-29")
    for divo in (0.05, None, None, 0.05):
        _registro(tmp_path).resultado("D1", "bruto", ini, fim, {"ret": 0.02, "divo11": divo})
    linhas = [json.loads(x) for x in (tmp_path / "registro.jsonl").read_text("utf-8").splitlines()]
    assert [(x["tipo"], x["divo11"], x.get("mudou")) for x in linhas] == [
        ("resultado", 0.05, None), ("revisao", None, ["divo11"]), ("revisao", 0.05, ["divo11"])]


def test_sem_gravar_nao_cria_arquivo(tmp_path):
    reg = _registro(tmp_path / "nova", gravar=False)
    reg.carteira("D1", "bruto", T, lambda: {"papeis": ["AAAA3"]})
    assert len(reg.novas) == 1 and not (tmp_path / "nova").exists()


def test_acoes_so_medem_a_partir_do_inicio(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "INICIO", pd.Timestamp("2026-05-29"))
    reg = _registro(tmp_path)
    ac.rodar_acoes(_dados(BOAS), {}, "bruto", reg)
    assert [(x["ideia"], x["ini"], x["fim"]) for x in reg.linhas if x["tipo"] == "resultado"] == [
        ("D1", "2026-05-29", "2026-06-30"), ("C3", "2026-05-29", "2026-06-30")]


def test_carteira_vazia_entra_no_acumulado_como_cdi(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "INICIO", pd.Timestamp("2026-05-29"))
    monkeypatch.setattr(ip, "formar_d1", lambda d, t: [])
    reg = _registro(tmp_path)
    ac.rodar_acoes(_dados(BOAS), {}, "bruto", reg)
    x = [x for x in reg.linhas if x["tipo"] == "resultado" and x["ideia"] == "D1"]
    assert [(i["fim"], i["ret"], i["cdi"]) for i in x] == [("2026-06-30", pytest.approx(0.01), 0.01)]
    assert "tudo no CDI" in ac.resumo(reg, [])


def test_referencia_usa_a_data_do_periodo_e_nao_inventa():
    s = pd.Series([100.0, 110.0], index=pd.to_datetime(["2027-01-28", "2027-02-26"]))
    assert ac.ret_ref(s, pd.Timestamp("2027-01-29"), pd.Timestamp("2027-02-26")) == pytest.approx(0.1)
    assert ac.ret_ref(s, pd.Timestamp("2027-02-26"), pd.Timestamp("2027-03-31")) is None
    assert ac.ret_ref(None, T, T) is None


def test_le_opcoes_do_arquivo_da_b3(tmp_path):
    def linha(mercado="070", venc="20260619"):
        b = [" "] * 245
        for ini, txt in ((0, "01"), (2, "20260515"), (12, "AAAAF100"), (24, mercado),
                         (95, "0000000000040"), (147, "00009"), (170, "000000000000100000"),
                         (188, "0000000001000"), (202, venc), (230, "BRAAAAACNOR0")):
            b[ini:ini + len(txt)] = txt
        return "".join(b)
    z = tmp_path / "COTAHIST_A2026.ZIP"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("x.TXT", "\r\n".join([linha(), linha("080"), linha(venc="20261218"),
                                         "99FIM"]))
    o = ac.carregar_opcoes(tmp_path, tmp_path / "cache", [2026], {"BRAAAAACNOR0": "AAAA3"})
    x = o.df.iloc[0]
    assert len(o.df) == 1
    assert (x.u, x.med, x.neg, x.vol, x.strike, x.venc) == ("AAAA3", 0.4, 9, 1000.0, 10.0, VENC)
    with pytest.raises(FileNotFoundError):
        ac.carregar_opcoes(tmp_path, tmp_path / "cache", [2025], {})


# ── CDI completo e saltos em todas as carteiras ──────────────────────────────

def test_cdi_com_dia_util_faltando_no_meio_nao_fecha_o_periodo():
    dias = [x for x in pd.bdate_range("2026-04-01", "2026-07-15") if x.date().isoformat() not in (
        "2026-04-03", "2026-04-21", "2026-05-01", "2026-06-04")]
    serie = pd.Series(0.05, index=pd.DatetimeIndex(dias))
    a, z = pd.Timestamp("2026-04-30"), pd.Timestamp("2026-05-29")
    assert ac.cdi_completo(serie)(a, z) == pytest.approx(1.0005 ** 20 - 1)   # feriado não é falta
    assert ac.cdi_completo(serie.drop(pd.Timestamp("2026-05-13")))(a, z) is None
    assert ac.cdi_completo(serie[:"2026-05-28"])(a, z) is None
    # o dia da formação já foi: a taxa dele não entra nem é exigida
    assert ac.cdi_completo(serie.drop(a))(a, z) is not None


def test_mes_sem_cdi_vira_pendencia(tmp_path):
    d = _dados(BOAS, cdi=lambda a, z: 0.01 if z < pd.Timestamp("2026-06-01") else None)
    pend = ac.rodar_acoes(d, {}, "bruto", _registro(tmp_path))
    assert [x for x in pend if "CDI" in x and "06/2026" in x]


def _duas_safras(monkeypatch):
    monkeypatch.setattr(ac, "ABERTURA", pd.Timestamp("2025-04-30"))
    monkeypatch.setattr(ac, "FIM_BASE", pd.Timestamp("2025-01-01"))
    monkeypatch.setattr(ip, "balanco_do_ano_carregado", lambda b, t: True)
    monkeypatch.setattr(ip, "formar_c3", lambda d, t: [])
    monkeypatch.setattr(ip, "formar_d1", lambda d, t: ["AAAA3"] if t.year == 2025 else ["BBBB3"])


def test_salto_e_procurado_em_todas_as_carteiras_so_enquanto_guardadas(tmp_path, monkeypatch):
    _duas_safras(monkeypatch)
    d = _dados(BOAS)
    d.r.loc["2025-09-01", "AAAA3"] = 0.60                     # na carteira de 2025
    d.r.loc["2026-06-01", "AAAA3"] = 0.70                     # já tinha saído
    d.r.loc["2025-09-02", "BBBB3"] = 0.80                     # ainda não tinha entrado
    d.r.loc["2026-06-02", "BBBB3"] = 0.90
    reg = _registro(tmp_path)
    ac.rodar_acoes(d, {}, "bruto", reg)
    assert [(x["papel"], x["data"]) for x in reg.linhas if x["tipo"] == "alerta"] == [
        ("AAAA3", "2025-09-01"), ("BBBB3", "2026-06-02")]


def test_salto_depois_do_vencimento_nao_e_do_ciclo(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "FIM_BASE", pd.Timestamp("2025-01-01"))
    d = _dados_c5()
    d.r.loc["2026-06-01", "AAAA3"], d.r.loc["2026-07-01", "BBBB3"] = 0.60, 0.70
    reg = _registro(tmp_path)
    ac.rodar_opcoes(d, _opcoes(), {}, "bruto", reg, T0)
    assert [x["papel"] for x in reg.linhas if x["tipo"] == "alerta"] == ["AAAA3"]


def test_opcao_sem_preco_no_vencimento_aparece_no_resumo(tmp_path):
    reg = _registro(tmp_path)
    reg.resultado("C5", "bruto", T0, VENC, {"ret": 0.0, "cdi": 0.01, "detalhe": [
        {"papel": "AAAA3", "sem_preco_no_vencimento": True}, {"papel": "BBBB3"}]})
    linha = [x for x in ac.resumo(reg, []).splitlines() if "sem preço no vencimento" in x]
    assert len(linha) == 1 and "AAAA3" in linha[0] and "BBBB3" not in linha[0]


# ── Resultado que deixa de poder ser medido ──────────────────────────────────

def _ultimas(reg, ideia):
    ult = {}
    for x in reg.linhas:
        if x["tipo"] in ("resultado", "revisao") and x["ideia"] == ideia:
            ult[x["fim"]] = x
    return ult


def test_cdi_que_some_invalida_o_mes_gravado_e_os_seguintes(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "INICIO", pd.Timestamp("2026-04-30"))
    ac.rodar_acoes(_dados(BOAS), {}, "bruto", _registro(tmp_path))
    sem = _dados(BOAS, cdi=lambda a, z: None if z == pd.Timestamp("2026-05-29") else 0.01)
    for _ in range(2):                                        # repetir não duplica
        reg = _registro(tmp_path)
        ac.rodar_acoes(sem, {}, "bruto", reg)
    ult = _ultimas(reg, "D1")
    assert [(k, x["tipo"], x["ret"], x["cdi"]) for k, x in ult.items()] == [
        ("2026-05-29", "revisao", None, None), ("2026-06-30", "revisao", None, None)]
    assert "| Dividendo + qualidade | provento baixo | 0 | — | — |" in ac.resumo(reg, [])
    assert sum(x["tipo"] == "revisao" and x["ideia"] == "D1" for x in reg.linhas) == 2
    # o CDI voltou: vale de novo
    reg = _registro(tmp_path)
    ac.rodar_acoes(_dados(BOAS), {}, "bruto", reg)
    assert all(x["cdi"] == 0.01 for x in _ultimas(reg, "D1").values())


def test_cdi_que_some_invalida_o_ciclo_de_opcoes(tmp_path):
    fecha = _opcoes([(VENC, "AAAA3G10", "AAAA3", True, 0.4, 9, 1e6, 10.0,
                      pd.Timestamp("2026-07-17"))])
    reg = _registro(tmp_path)
    ac.rodar_opcoes(_dados_c5(), fecha, {}, "bruto", reg, T0)
    ac.rodar_opcoes(_dados_c5(cdi=lambda a, z: None), fecha, {}, "bruto", reg, T0)
    x, = _ultimas(reg, "C5").values()
    assert (x["tipo"], x["ret"], x["opcoes_bruto"]) == ("revisao", None, None)


def test_periodo_que_mudou_de_data_nao_conta_duas_vezes(tmp_path):
    reg = _registro(tmp_path)
    ini = pd.Timestamp("2026-12-30")
    reg.resultado("D1", "bruto", ini, pd.Timestamp("2027-01-28"), {"ret": 0.02, "cdi": 0.01})
    reg.resultado("D1", "bruto", ini, pd.Timestamp("2027-01-29"), {"ret": 0.03, "cdi": 0.01})
    reg.invalidar("D1", "bruto", {(ini, pd.Timestamp("2027-01-29"))})
    assert "| Dividendo + qualidade | provento baixo | 1 | +3,0% | +1,0% |" in ac.resumo(reg, [])


def test_balanco_que_recua_nao_apaga_carteira_ja_formada(tmp_path, monkeypatch):
    monkeypatch.setattr(ac, "INICIO", pd.Timestamp("2026-05-29"))
    reg = _registro(tmp_path)
    ac.rodar_acoes(_dados(BOAS), {}, "bruto", reg)
    antes = len(reg.linhas)
    monkeypatch.setattr(ip, "balanco_do_ano_carregado", lambda b, t: False)
    assert not [x for x in ac.rodar_acoes(_dados(BOAS), {}, "bruto", reg) if "balanços" in x]
    assert len(reg.linhas) == antes


def test_detalhe_que_muda_vira_revisao_mesmo_com_retorno_igual(tmp_path):
    reg = _registro(tmp_path)
    base = {"papel": "AAAA3", "preco": 9.0, "ganho": -0.04}
    for det in ({**base, "ganho": -0.04 + 1e-12}, base,
                {**base, "preco": None, "sem_preco_no_vencimento": True}):
        reg.resultado("C5", "bruto", T0, VENC, {"ret": 0.0, "cdi": 0.01, "detalhe": [det]})
    assert [(x["tipo"], x.get("mudou")) for x in reg.linhas] == [
        ("resultado", None), ("revisao", ["detalhe"])]
    assert "sem preço no vencimento em AAAA3" in ac.resumo(reg, [])


# ── De quem é o código na data ───────────────────────────────────────────────

def _fca(*linhas) -> pd.DataFrame:
    return pd.DataFrame(linhas, columns=["ticker", "ano_fca", "codigo_cvm", "ini", "fim"])


def test_codigo_reaproveitado_pertence_a_quem_o_usava_na_data():
    d = dt.date
    velha, nova = ("XPTO3", 2020, 11, None, d(2021, 6, 30)), ("XPTO3", 2024, 22, d(2023, 3, 1), None)
    atual = pd.DataFrame({"ticker": ["XPTO3", "AAAA3"], "codigo_cvm": [22, 1]})
    for linhas in ((velha, nova), (nova, velha)):             # a ordem do banco não decide
        cvm, raiz = ac.ligacao({}, atual, _fca(*linhas))
        dados = _dados(BOAS, cvm=cvm, raiz=raiz)
        assert dados.codigo_cvm("XPTO3", pd.Timestamp("2026-04-30")) == 22
        assert dados.codigo_cvm("XPTO3", pd.Timestamp("2021-04-30")) == 11
        assert dados.codigo_cvm("XPTO4", pd.Timestamp("2026-04-30")) == 22   # pela raiz
        assert dados.codigo_cvm("AAAA3", pd.Timestamp("2021-04-30")) == 1


def test_dono_em_duvida_nao_e_chutado():
    cvm, raiz = ac.ligacao({}, pd.DataFrame({"ticker": [], "codigo_cvm": []}),
                           _fca(("XPTO3", 2024, 11, None, None), ("XPTO3", 2024, 22, None, None)))
    assert _dados(BOAS, cvm=cvm, raiz=raiz).codigo_cvm("XPTO3", T) is None


def test_periodo_anulado_no_meio_deixa_o_acumulado_sem_numero(tmp_path):
    reg = _registro(tmp_path)
    datas = [pd.Timestamp(x) for x in ("2026-12-30", "2027-01-29", "2027-02-26", "2027-03-31")]
    pares = list(zip(datas, datas[1:]))
    for a, z in pares:
        reg.resultado("D1", "bruto", a, z, {"ret": 0.02, "cdi": 0.01})
    for fora in (pares[1], pares[0]):
        reg.invalidar("D1", "bruto", set(pares) - {fora})
        assert "| Dividendo + qualidade | provento baixo | 2 | — | — |" in ac.resumo(reg, [])
        reg.resultado("D1", "bruto", *fora, {"ret": 0.02, "cdi": 0.01})
    assert "| 3 | +6,1% |" in ac.resumo(reg, [])


# ── Renda em dinheiro ────────────────────────────────────────────────────────

def test_renda_do_mes_e_o_provento_sobre_o_valor_da_carteira():
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.renda.loc["2026-05-11", "AAAA3"] = 0.5                  # 5% do preço de 10
    d.r.loc["2026-05-11", "AAAA3"] = 0.05
    s = ip.retornos_da_safra(d, ["AAAA3", "BBBB3"], T, ip.fins_de_mes(DIAS), meses=12)
    assert s["renda"].tolist() == pytest.approx([0.999 * 0.05 / 2, 0.0])
    assert s["ret"].iloc[0] == pytest.approx(0.999 * 1.025 - 1)


def test_renda_segue_a_valorizacao_do_papel_dentro_do_mes():
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.r.loc["2026-05-04", "AAAA3"] = 1.0                      # dobra de preço
    d.p.loc[d.p.index >= "2026-05-04", "AAAA3"] = 20.0
    d.renda.loc["2026-05-11", "AAAA3"] = 1.0                  # 5% do preço de 20
    s = ip.retornos_da_safra(d, ["AAAA3"], T, ip.fins_de_mes(DIAS), meses=12)
    assert s["renda"].iloc[0] == pytest.approx(0.999 * 2 * 0.05)


def test_papel_no_cdi_e_dia_parado_pelo_motor_nao_pagam_renda():
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.p.loc[d.p.index > "2026-04-20", "BBBB3"] = np.nan        # sem preço: rende CDI
    d.renda.loc["2026-05-11", ["AAAA3", "BBBB3"]] = 0.5
    d.r.loc["2026-05-11", "AAAA3"] = np.nan                    # retorno vazio: fora da conta
    s = ip.retornos_da_safra(d, ["AAAA3", "BBBB3"], T, ip.fins_de_mes(DIAS), meses=1)
    assert s["renda"].tolist() == [0.0]
    assert ip.retornos_da_safra(d, [], T, ip.fins_de_mes(DIAS), meses=1)["renda"].tolist() == [0.0]


def test_quem_gasta_o_dividendo_nao_ganha_com_ele_reaplicado():
    # preço 10, paga 1, abre a 9 e dobra para 18: quem reaplica tem 20, quem gasta tem 18
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.p.loc[d.p.index >= "2026-05-11", "AAAA3"] = 9.0
    d.p.loc[d.p.index >= "2026-05-18", "AAAA3"] = 18.0
    d.renda.loc["2026-05-11", "AAAA3"] = 1.0
    d.r.loc["2026-05-18", "AAAA3"] = 1.0
    s = ip.retornos_da_safra(d, ["AAAA3"], T, ip.fins_de_mes(DIAS), meses=12)
    assert s["ret"].iloc[0] == pytest.approx(0.999 * 2 - 1)
    assert s["renda"].iloc[0] == pytest.approx(0.999 * 0.1)
    assert s["cap"].iloc[0] == pytest.approx(0.999 * 1.8 - 1)


def test_quem_gasta_o_dividendo_segue_com_a_propria_carteira_no_mes_seguinte():
    # AAAA3 paga metade do preço em maio; em junho cada papel paga 10% do que vale
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.p.loc[d.p.index >= "2026-05-11", "AAAA3"] = 5.0
    d.renda.loc["2026-05-11", "AAAA3"] = 5.0
    d.renda.loc["2026-06-15", "AAAA3"] = 0.5
    d.r.loc["2026-06-16", "BBBB3"] = 1.0
    d.p.loc[d.p.index >= "2026-06-16", "BBBB3"] = 20.0
    d.p.loc[d.p.index >= "2026-06-15", "AAAA3"] = 4.5
    s = ip.retornos_da_safra(d, ["AAAA3", "BBBB3"], T, ip.fins_de_mes(DIAS), meses=12)
    # sobrou 0,25 em AAAA3 e 0,5 em BBBB3; quem reaplica teria 0,5 e 0,5
    assert s["cap"].iloc[0] == pytest.approx(0.999 * 0.75 - 1)
    assert s["renda"].iloc[1] == pytest.approx(0.025 / 0.75)
    assert s["cap"].iloc[1] == pytest.approx((0.225 + 1.0) / 0.75 - 1)


def test_dividendo_estimado_pela_queda_do_preco_nao_fica_no_capital():
    # o provento de 1 falta na tabela: o motor repõe no retorno, mas não o mostra na renda
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.p.loc[d.p.index >= "2026-05-11", "AAAA3"] = 9.0
    s = ip.retornos_da_safra(d, ["AAAA3"], T, ip.fins_de_mes(DIAS), meses=12)
    assert s["ret"].iloc[0] == pytest.approx(0.999 - 1)
    assert s["renda"].iloc[0] == 0.0
    assert s["cap"].iloc[0] == pytest.approx(0.999 * 0.9 - 1)


def test_desdobramento_nao_muda_o_capital_nem_encolhe_a_renda_seguinte():
    d = _dados(BOAS)
    d.r[:] = 0.0
    d.p.loc[d.p.index >= "2026-05-11", "AAAA3"] = 5.0         # uma ação vira duas
    d = _dados(BOAS, r=d.r, p=d.p, renda=d.renda * 0,
               k=d.k.where(~((d.k.index == "2026-05-11")[:, None] & (d.k.columns == "AAAA3")), 2.0))
    d.renda.loc["2026-05-18", "AAAA3"] = 0.5
    d.p.loc[d.p.index >= "2026-05-18", "AAAA3"] = 4.5
    s = ip.retornos_da_safra(d, ["AAAA3"], T, ip.fins_de_mes(DIAS), meses=12)
    assert s["renda"].iloc[0] == pytest.approx(0.999 * 0.1)
    assert s["cap"].iloc[0] == pytest.approx(0.999 * 0.9 - 1)


def _meses(ano, renda, cap=0.0, n=12):
    return [{"fim": f"{ano}-{m:02d}-28", "ret": cap + renda, "renda": renda, "cap": cap}
            for m in range(1, n + 1)]


def test_renda_gasta_em_reais_por_ano_fechado_e_quedas():
    x = ip.renda_gasta(_meses(2027, 0.01) + _meses(2028, 0.005) + _meses(2029, 0.02, -0.01, n=3),
                       100_000.0)
    # em 2027 e 2028 só rendeu o provento gasto: capital parado; em 2029 ele encolhe 1% ao mês
    assert x["por_ano"] == pytest.approx({2027: 12_000.0, 2028: 6_000.0})  # 2029 não fechou
    assert x["quedas"] == 1
    assert x["total"] == pytest.approx(12_000 + 6_000 + 2_000 + 1_980 + 1_960.2)
    assert x["capital"] == pytest.approx(100_000 * 0.99 ** 3)


def test_renda_sem_medida_nao_vira_zero():
    assert ip.renda_gasta([{"fim": "2027-01-29", "ret": 0.01}], 100_000.0) is None
    assert ip.renda_gasta([{"fim": "2027-01-29", "ret": 0.01, "renda": 0.01}], 100_000.0) is None
    assert ip.renda_gasta([], 100_000.0) is None


# ── Modelos do app: lista pronta ─────────────────────────────────────────────

def _lista(*papeis, safra=2026, previa=False):
    return {"papeis": list(papeis), "safra": safra, "previa": previa, "gerada_em": "2026-05-28"}


@pytest.fixture
def _app(monkeypatch):
    monkeypatch.setattr(ac, "INICIO", pd.Timestamp("2026-05-29"))
    return lambda **k: (lambda: {"RV": _lista("AAAA3", "BBBB3"), "NF": _lista("CCCC4"),
                         "LF": _lista("AAAA3", "CCCC4"), "LE": _lista("AAAA3"), **k})


def _de(reg, tipo, ideia):
    return [x for x in reg.linhas if x["tipo"] == tipo and x["ideia"] == ideia]


def test_datas_dos_modelos_do_app():
    assert ac.datas_do_app(pd.Timestamp("2026-12-27")) == [(pd.Timestamp("2026-12-30"), 4)]
    assert ac.datas_do_app(pd.Timestamp("2027-04-19")) == [(pd.Timestamp("2026-12-30"), 4)]
    assert ac.datas_do_app(pd.Timestamp("2028-04-20")) == [
        (pd.Timestamp("2026-12-30"), 4), (pd.Timestamp("2027-04-30"), 12),
        (pd.Timestamp("2028-04-28"), 12)]


def test_modelo_do_app_e_gravado_antes_da_compra_e_medido_depois(tmp_path, _app):
    cedo = _registro(tmp_path, "2026-05-28")
    d = _dados(BOAS)
    so_abril = _dados(BOAS)
    for c in ("r", "p", "renda", "k", "vol", "K", "liq"):      # ainda em maio
        setattr(so_abril, c, getattr(d, c).loc[:"2026-05-27"])
    assert ac.rodar_modelos_app(so_abril, {}, "bruto", cedo, _app()) == []
    assert [x["papeis"] for x in cedo.linhas] == [
        ["AAAA3", "BBBB3"], ["CCCC4"], ["AAAA3", "CCCC4"], ["AAAA3"]]
    assert {x["data"] for x in cedo.linhas} == {"2026-05-29"}

    def nunca():
        raise AssertionError("carteira gravada não pede lista nova")

    depois = _registro(tmp_path, "2026-07-02")
    ac.rodar_modelos_app(d, {}, "bruto", depois, nunca)
    r = _de(depois, "resultado", "RV")
    assert [(x["ini"], x["fim"]) for x in r] == [("2026-05-29", "2026-06-30")]
    assert "renda" in r[0]


def test_nome_sem_preco_fica_de_fora_e_aparece_no_resumo(tmp_path, _app):
    reg = _registro(tmp_path, "2026-05-28")
    d = _dados(BOAS)
    d.p.loc[d.p.index > "2026-03-02", "BBBB3"] = np.nan        # parou de negociar
    ac.rodar_modelos_app(d, {}, "bruto", reg, _app(NF=_lista("CCCC4", "SUMIU3")))
    rv, nf = _de(reg, "carteira", "RV")[0], _de(reg, "carteira", "NF")[0]
    assert (rv["papeis"], rv["fora"]) == (["AAAA3"], ["BBBB3"])
    assert (nf["papeis"], nf["fora"]) == (["CCCC4"], ["SUMIU3"])
    texto = ac.resumo(reg, [])
    assert "BBBB3" in texto and "SUMIU3" in texto


@pytest.mark.parametrize("troca,trecho", [
    ({"safra": 2025}, "safra"), ({"previa": True}, "prévia")])
def test_lista_de_outra_safra_ou_previa_nao_entra(tmp_path, _app, troca, trecho):
    reg = _registro(tmp_path, "2026-05-28")
    pend = ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", reg, _app(RV=_lista("AAAA3", **troca)))
    assert _de(reg, "carteira", "RV") == [] and _de(reg, "carteira", "NF")
    assert len(pend) == 1 and trecho in pend[0]


def test_lista_vazia_ou_motor_que_falha_vira_pendencia(tmp_path, _app):
    reg = _registro(tmp_path, "2026-05-28")
    pend = ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", reg, _app(RV=None))
    assert len(pend) == 1 and "Rota de valor" in pend[0]

    def falha():
        raise RuntimeError("banco fora do ar")

    outro = ac.Registro(tmp_path / "outro.jsonl", False, pd.Timestamp("2026-05-28"), {})
    pend = ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", outro, falha)
    with pytest.raises(RuntimeError, match="fora do ar"):      # guarda também a falha
        ac.uma_vez(falha)()
    vezes = []

    def conta():
        vezes.append(1)
        falha()

    ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", outro, ac.uma_vez(conta))
    assert len(vezes) == 1
    assert outro.linhas == [] and all("banco fora do ar" in p for p in pend)
    assert len(pend) == len(ac.DO_APP)


def test_lista_tarde_demais_nao_e_fabricada(tmp_path, _app):
    def nunca():
        raise AssertionError("não se gera lista com o futuro já conhecido")

    reg = _registro(tmp_path, "2026-06-30")
    pend = ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", reg, nunca)
    assert reg.linhas == [] and all("passou o prazo" in p for p in pend)
    assert len(pend) == len(ac.DO_APP)


def test_lista_feita_depois_da_compra_sai_marcada(tmp_path, _app):
    reg = _registro(tmp_path, "2026-06-03")
    ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", reg, _app())
    assert _de(reg, "carteira", "RV")[0]["atrasada"] is True


def test_resumo_mostra_a_renda_e_nao_mostra_na_c5(tmp_path):
    reg = _registro(tmp_path)
    for i, m in enumerate(_meses(2027, 0.01)):
        fim = pd.Timestamp(m["fim"])
        ini = pd.Timestamp("2026-12-28") if i == 0 else pd.Timestamp(f"2027-{i:02d}-28")
        reg.resultado("RV", "bruto", ini, fim, {"ret": 0.01, "cdi": 0.01, "renda": 0.01, "cap": 0.0})
    renda = ac.resumo(reg, []).split("## Renda em dinheiro")[1].split("##")[0]
    assert "R$ 12.000" in renda and "2027" in renda and "R$ 100.000" in renda
    assert "opção" not in renda
    # a data é a do direito, não a do pagamento: a página tem de dizer isso
    assert "Renda recebida" not in renda and "data de pagamento" in renda
    assert "falta na tabela não entra na renda" in renda


def test_a_lista_do_estudo_entra_com_e_sem_bancos(tmp_path, _app):
    # LF é o que a tela mostra; LE é o par sem banco, seguradora e holding.
    reg = _registro(tmp_path, "2026-05-28")
    assert ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", reg, _app()) == []
    assert _de(reg, "carteira", "LF") and _de(reg, "carteira", "LE")
    assert "Lista do estudo" in ac.resumo(reg, [])


_ROTA = [f"AB{chr(65 + i // 26)}{chr(65 + i % 26)}3" for i in range(25)]


def _base(**k):
    universo = SimpleNamespace(selic_macro={}, taxa_selic_aa=0.1, adtvs={}, parados_hoje=set())
    geracao = SimpleNamespace(resultados=[{}], df_mult_todos=pd.DataFrame(),
                              df_set_atual=pd.DataFrame(), df_precos_all=pd.DataFrame(),
                              hist_batch={})
    return {"universo": universo, "geracao": geracao, "perfil": "Equilibrado (padrão)",
            "motivo": None, **k}


@pytest.fixture
def _motor(monkeypatch):
    """Rota com 25 aprovadas e nota + fatores com duas, sem banco de dados."""
    import core.b3_nota_fatores_tela as nft
    import core.b3_rota_valor as rv
    from core.b3_value_route import OPORTUNIDADE

    tabela = pd.DataFrame({
        "Ticker": _ROTA, "classificacao": OPORTUNIDADE,
        "valor_score": [100.0 - i for i in range(25)], "margem_valor": 0.2,
        "forca_solvencia": 0.5, "explicacao": "motivo"})
    monkeypatch.setattr(rv, "formar_hoje", lambda *a, **k: {
        "safra": 2026, "previa": False, "tabela": tabela, "pesos": {}})
    monkeypatch.setattr(nft, "formar_hoje", lambda *a, **k: {
        "safra": 2026, "previa": True, "tabela": pd.DataFrame()})
    monkeypatch.setattr(nft, "tabela_para_exibicao",
                        lambda _t: pd.DataFrame({"Ticker": ["cccc3", "DDDD3"]}))
    return rv, nft


def test_quatro_listas_saem_do_motor_sem_o_corte_da_tela(_motor):
    listas = ac.listas_do_estudo(_base())
    assert set(listas) == set(ac.DO_APP)
    # A rota vai inteira; a lista do estudo, só com as 20 que a tela mostra.
    assert listas["RV"]["papeis"] == _ROTA
    assert listas["LF"]["papeis"] == listas["LE"]["papeis"] == _ROTA[:20]
    assert listas["NF"]["papeis"] == ["CCCC3", "DDDD3"]
    assert [listas[i]["previa"] for i in ("RV", "NF", "LF", "LE")] == [False, True, False, False]
    assert all(x["safra"] == 2026 and x["gerada_em"] for x in listas.values())


def test_lista_sem_motor_leva_o_motivo_e_nao_derruba_as_outras(_motor, monkeypatch):
    rv, nft = _motor
    monkeypatch.setattr(nft, "formar_hoje", lambda *a, **k: None)
    listas = ac.listas_do_estudo(_base())
    assert listas["NF"] == {"motivo": nft.SEM_LISTA} and listas["RV"]["papeis"]

    monkeypatch.setattr(rv, "formar_hoje", lambda *a, **k: None)
    listas = ac.listas_do_estudo(_base())
    assert all(listas[i] == {"motivo": rv.SEM_LISTA} for i in ("RV", "LF", "LE"))

    sem = ac.listas_do_estudo(_base(geracao=None, motivo="sem universo"))
    assert sem == {i: {"motivo": "sem universo"} for i in ac.DO_APP}


def test_bloco_sem_lista_vira_pendencia_e_nao_derruba_o_outro(tmp_path, _app):
    reg = _registro(tmp_path, "2026-05-28")
    pend = ac.rodar_modelos_app(_dados(BOAS), {}, "bruto", reg,
                                _app(RV={"motivo": "sem universo"}))
    assert _de(reg, "carteira", "NF") and len(pend) == 1 and "sem universo" in pend[0]
