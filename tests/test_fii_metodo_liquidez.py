"""Carteira de FIIs diversificada por liquidez -- só dados sintéticos."""
from __future__ import annotations

from datetime import date

import pytest

from core import fii_metodo_liquidez as fml
from core.fii_metodo_liquidez import RegraDiversificada


def _fundo(i: int, **extra) -> dict:
    base = {
        "ticker": f"FUND{i:02d}11", "name": f"Fundo {i}",
        "tipo": ("tijolo", "papel", "fof", "hibrido")[i % 4],
        "sector": f"Segmento {i % 8}", "manager": f"Admin {i % 6}",
        "history_months": 60, "liquidez_diaria": 2e6 + i,
        "liquidez_media_12m": 1e7 - i * 1e5,
    }
    base.update(extra)
    return base


def _universo(n: int = 40) -> list[dict]:
    return [_fundo(i) for i in range(n)]


def test_caminho_normal_completa_com_pesos_iguais_e_tetos_respeitados():
    linhas = _universo()
    res = fml.montar_carteira(linhas)
    assert res["status"] == "completa"
    assert res["medida"] == fml.MEDIDA_12M
    assert len(res["pesos"]) == 20
    assert all(p == pytest.approx(0.05) for p in res["pesos"].values())
    assert sum(res["pesos"].values()) == pytest.approx(1.0)
    assert fml.verificar_tetos(res["pesos"], linhas, RegraDiversificada()) == []


def test_ordem_por_liquidez_e_desempate_pelo_ticker():
    linhas = [_fundo(i, liquidez_media_12m=5e6, manager=f"A{i}", sector=f"S{i}")
              for i in range(5)]
    linhas.reverse()
    res = fml.montar_carteira(linhas, RegraDiversificada(n_alvo=10, teto_fundo=.25))
    assert [c["ticker"] for c in res["candidatos"]] == sorted(
        c["ticker"] for c in res["candidatos"])
    # Mesma entrada em outra ordem dá a mesma carteira.
    res2 = fml.montar_carteira(list(reversed(linhas)),
                               RegraDiversificada(n_alvo=10, teto_fundo=.25))
    assert res["candidatos"] == res2["candidatos"]


def test_teto_de_administrador_pula_e_chama_o_proximo_da_fila():
    linhas = [_fundo(i, manager="Mesmo Admin" if i < 10 else f"Outro {i}",
                     sector=f"S{i}") for i in range(30)]
    res = fml.montar_carteira(linhas)
    assert res["status"] == "completa"
    do_mesmo = [c for c in res["carteira"] if c["administrador"] == "Mesmo Admin"]
    assert len(do_mesmo) == 5  # 5 × 5% = 25%, o teto
    assert any("administrador" in p["motivo"] for p in res["pulados_por_teto"])
    assert fml.verificar_tetos(res["pesos"], linhas, RegraDiversificada()) == []


def test_verificador_independente_acusa_teto_estourado():
    linhas = [_fundo(i, manager="X") for i in range(4)]
    pesos = {linha["ticker"]: .25 for linha in linhas}
    violacoes = fml.verificar_tetos(pesos, linhas, RegraDiversificada())
    controles = {v["controle"] for v in violacoes}
    assert {"fundo", "administrador"} <= controles


def test_carteira_inviavel_quando_teto_por_fundo_nao_fecha():
    # Só 6 elegíveis com teto de 10% por fundo: 1/6 = 16,7% > 10%.
    linhas = [_fundo(i, manager=f"A{i}", sector=f"S{i}") for i in range(6)]
    res = fml.montar_carteira(linhas)
    assert res["status"] == "inviavel"
    assert res["pesos"] == {} and res["carteira"] == []
    texto = " ".join(res["motivos_inviavel"])
    assert "Só 6 de 20" in texto and "não foi afrouxado" in texto
    # Uma linha por teto, não uma por fundo.
    assert len(res["motivos_inviavel"]) == 2
    assert "estoura em 6 caso(s)" in res["motivos_inviavel"][1]
    assert "e mais 1" in res["motivos_inviavel"][1]


def test_inviavel_quando_alvo_menor_que_o_minimo_do_teto_por_fundo():
    res = fml.montar_carteira(_universo(), RegraDiversificada(n_alvo=5))
    assert res["status"] == "inviavel"
    assert "ao menos 10 fundos" in res["motivos_inviavel"][0]


def test_incompleta_quando_cabe_com_menos_fundos_sem_afrouxar():
    linhas = [_fundo(i, manager=f"A{i}", sector=f"S{i}", tipo=("tijolo", "papel")[i % 2])
              for i in range(12)]
    res = fml.montar_carteira(linhas)
    assert res["status"] == "incompleta"
    assert len(res["pesos"]) == 12
    assert all(p == pytest.approx(1 / 12) for p in res["pesos"].values())
    assert "Só 12 de 20" in res["avisos"][0]
    assert fml.verificar_tetos(res["pesos"], linhas, RegraDiversificada()) == []


def test_universo_vazio_e_inviavel_com_motivo():
    res = fml.montar_carteira([])
    assert res["status"] == "inviavel"
    assert "critérios operacionais" in res["motivos_inviavel"][0]


def test_criterios_operacionais_excluem_com_motivo():
    linhas = _universo(25) + [
        _fundo(90, liquidez_media_12m=5e5),
        _fundo(91, history_months=10, liquidez_media_12m=5e6),
        _fundo(92, history_months=None, liquidez_media_12m=5e6),
        _fundo(93, liquidez_media_12m=None),
    ]
    res = fml.montar_carteira(linhas)
    motivos = {e["ticker"]: e["motivo"] for e in res["excluidos"]}
    assert motivos["FUND9011"] == "liquidez abaixo do mínimo"
    assert motivos["FUND9111"] == "histórico abaixo do mínimo"
    assert motivos["FUND9211"] == "sem histórico medido"
    # Falta a medida de 12 meses: não troca pela de 6 meses em silêncio.
    assert motivos["FUND9311"] == "sem liquidez de 12 meses medida"


def test_sem_medida_de_12_meses_para_ninguem_usa_6_meses_e_avisa():
    linhas = [{k: v for k, v in _fundo(i).items() if k != "liquidez_media_12m"}
              for i in range(30)]
    res = fml.montar_carteira(linhas)
    assert res["medida"] == fml.MEDIDA_6M
    assert res["aviso_medida"] and "próxima publicação" in res["aviso_medida"]
    assert res["avisos"][0] == res["aviso_medida"]


def test_controle_sem_cobertura_aparece_como_sem_dados_e_nao_e_cobrado():
    linhas = [_fundo(i, manager=None if i % 2 else f"A{i}") for i in range(30)]
    res = fml.montar_carteira(linhas)
    admin = next(c for c in res["controles"] if c["chave"] == "administrador")
    assert admin["situacao"] == "sem dados"
    assert "NÃO foi aplicado" in admin["motivo"]
    assert any("administrador sem dados" in a for a in res["avisos"])
    gestora = next(c for c in res["controles"] if c["chave"] == "gestora")
    assert gestora["situacao"] == "sem dados"


def test_inquilino_so_vale_para_tijolo_e_com_cobertura():
    linhas = []
    for i in range(50):
        linha = _fundo(i, tipo="tijolo" if i < 20 else "papel",
                       manager=f"A{i}", sector=f"S{i}")
        if i < 20:
            linha["tenants"] = {"Inquilino Grande": 0.5, f"Outro {i}": 0.5}
        linhas.append(linha)
    res = fml.montar_carteira(linhas)
    inquilino = next(c for c in res["controles"] if c["chave"] == "inquilino")
    assert inquilino["situacao"] == "ativo"
    assert inquilino["fundos_aplicaveis"] == 20
    # 15% / (5% × 0,5) = 6 fundos com o mesmo inquilino, no máximo.
    com_inquilino = [t for t in res["pesos"] if int(t[4:6]) < 20]
    assert len(com_inquilino) == 6
    assert fml.verificar_tetos(res["pesos"], linhas, RegraDiversificada()) == []
    devedor = next(c for c in res["controles"] if c["chave"] == "devedor")
    assert devedor["situacao"] == "sem dados"  # papel sem devedores informados


def test_regra_rejeita_parametro_invalido():
    with pytest.raises(ValueError):
        RegraDiversificada(n_alvo=0)
    with pytest.raises(ValueError):
        RegraDiversificada(teto_fundo=0)


def test_proxima_revisao_anual():
    assert fml.proxima_revisao(date(2026, 11, 30)) == date(2027, 11, 30)
    assert fml.proxima_revisao(date(2028, 2, 29)) == date(2029, 2, 28)


def test_aporte_so_compra_e_prioriza_quem_esta_abaixo_do_peso():
    alvo = {"AAAA11": .5, "BBBB11": .5}
    res = fml.sugerir_aporte(alvo, {"AAAA11": 900.0, "BBBB11": 100.0, "ZZZZ11": 50.0},
                             aporte=200.0)
    assert res["vendas"] == []
    assert res["mantidos_fora_do_alvo"] == ["ZZZZ11"]
    compras = {c["ticker"]: c["valor"] for c in res["compras"]}
    assert compras == {"BBBB11": pytest.approx(200.0)}
    assert sum(compras.values()) == pytest.approx(200.0)


def test_aporte_grande_reparte_e_nao_passa_do_alvo():
    alvo = {"AAAA11": .5, "BBBB11": .5}
    res = fml.sugerir_aporte(alvo, {"AAAA11": 300.0}, aporte=1000.0)
    compras = {c["ticker"]: c for c in res["compras"]}
    assert sum(c["valor"] for c in compras.values()) == pytest.approx(1000.0)
    for item in compras.values():
        assert item["peso_depois"] <= item["peso_alvo"] + 1e-9


def test_aporte_zero_nao_sugere():
    res = fml.sugerir_aporte({"AAAA11": 1.0}, {}, aporte=0)
    assert res["compras"] == [] and res["vendas"] == []
    assert res["avisos"]


def test_liquidez_media_de_12_meses_usa_a_mesma_janela_da_mediana():
    from data_pipeline.market.fii import liquidez_diaria_b3

    # 13 meses fechados + o mês da âncora; um mês sem negócio no meio.
    historico = []
    for mes in range(1, 13):
        if mes == 6:
            continue
        historico.append((f"2025-{mes:02d}-10", 21_000_000.0 * mes))
    historico.append(("2026-01-05", 1.0))
    media = liquidez_diaria_b3(historico, n_months=12, min_observed_months=12,
                               referencia="2026-01-05", estatistica="media")
    soma = sum(mes for mes in range(1, 13) if mes != 6)
    assert media["value"] == pytest.approx(1_000_000.0 * soma / 12)
    assert media["lastro_months"] == 12
    mediana = liquidez_diaria_b3(historico, referencia="2026-01-05")
    assert mediana["value"] == pytest.approx(1_000_000.0 * 9.5)
    with pytest.raises(ValueError):
        liquidez_diaria_b3(historico, estatistica="moda")


def test_liquidez_media_de_12_meses_exige_12_meses_de_lastro():
    from data_pipeline.market.fii import liquidez_diaria_b3

    historico = [(f"2025-{mes:02d}-10", 1e6) for mes in range(6, 13)]
    historico.append(("2026-01-05", 1.0))
    media = liquidez_diaria_b3(historico, n_months=12, min_observed_months=12,
                               referencia="2026-01-05", estatistica="media")
    assert media["value"] is None


def test_teto_ativo_nos_elegiveis_e_sem_dado_na_carteira_vira_sem_dados():
    # 80% dos 100 elegíveis têm administrador (o mínimo), mas os 20 mais
    # líquidos -- justamente os escolhidos -- não têm. O teto não mediu nada.
    linhas = [_fundo(i, manager=None if i < 20 else f"A{i % 6}",
                     liquidez_media_12m=2e7 - i * 1e5) for i in range(100)]
    res = fml.montar_carteira(linhas)
    assert res["status"] == "completa"
    admin = next(c for c in res["controles"] if c["chave"] == "administrador")
    assert admin["cobertura"] == pytest.approx(.8)
    assert admin["cobertura_carteira"] == pytest.approx(0.0)
    assert admin["situacao"] == "sem dados"
    assert "NÃO pode afirmar" in admin["motivo"]
    assert any("sem dados na carteira" in a for a in res["avisos"])


def test_teto_ativo_com_dado_na_carteira_continua_ativo():
    res = fml.montar_carteira(_universo())
    admin = next(c for c in res["controles"] if c["chave"] == "administrador")
    assert admin["situacao"] == "ativo"
    assert admin["cobertura_carteira"] == pytest.approx(1.0)


def test_carteira_leva_dy_e_pvp_da_vitrine_para_a_gravacao():
    linhas = [_fundo(i, dy_12m=.09, pvp=1.02) for i in range(40)]
    res = fml.montar_carteira(linhas)
    assert all(item["dy_12m"] == pytest.approx(.09) for item in res["carteira"])
    assert all(item["pvp"] == pytest.approx(1.02) for item in res["carteira"])
    assert all(item["origem_liquidez"] == "fita da B3" for item in res["carteira"])


def test_medida_de_reserva_diz_que_e_arbitrada_e_conta_as_origens():
    linhas = []
    for i in range(30):
        linha = {k: v for k, v in _fundo(i).items() if k != "liquidez_media_12m"}
        linha["liquidez_origem"] = ("fita_b3", "declarada", None)[i % 3]
        linhas.append(linha)
    res = fml.montar_carteira(linhas)
    assert res["medida"] == fml.MEDIDA_6M
    assert "arbitrada" in res["medida_rotulo"]
    assert "mediana de 6 meses)" not in res["medida_rotulo"]
    aviso = res["aviso_medida"]
    assert "10 da fita da B3" in aviso and "10 do cadastro" in aviso
    assert "10 sem origem informada" in aviso
    origens = {item["origem_liquidez"] for item in res["candidatos"]}
    assert origens == {"fita da B3", "cadastro", "não informada"}
