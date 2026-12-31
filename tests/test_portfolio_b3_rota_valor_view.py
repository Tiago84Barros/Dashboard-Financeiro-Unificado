"""Carteira "rota de valor" da aba B3: padrão da tela desde 26/11/2026."""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

import pandas as pd
import pytest

import core.b3_comparacao_estrategias as ce
import core.b3_estrategias_fundamentalistas as fe
import core.b3_lista_estudo as le
import views.portfolio_b3_rota_valor as rv

ROOT = Path(__file__).resolve().parents[1]


def _empresa(ticker: str, **campos) -> dict:
    """Saudável e cara por padrão (o mesmo molde dos testes da regra)."""
    base = {
        "Ticker": ticker,
        "P/L": 15.0, "P/VP": 2.0, "DY": 0.03, "ROE": 0.15,
        "ROIC": 0.15, "Margem_Operacional": 0.18, "Margem_Liquida": 0.12,
        "Endividamento_Total": 0.8, "Liquidez_Corrente": 1.8, "P_FCO": 10.0,
        "EV_EBIT": 8.0,
    }
    base.update(campos)
    return base


def _quadro() -> pd.DataFrame:
    return pd.DataFrame([
        _empresa("boa3", **{"P/L": 5.0, "P/VP": 0.8, "DY": 0.09}),
        _empresa("BOB4", **{"P/L": 6.0, "P/VP": 0.9, "DY": 0.08}),
        _empresa("CARA3"),
        _empresa("TRAP3", **{"P/L": 4.0, "P/VP": 0.5, "P_FCO": -3.0}),
        _empresa("FORA3", **{"P/L": 5.0, "P/VP": 0.8, "DY": 0.09}),
    ])


_RESULTADOS = [
    {"score_proximo": {"BOA3": 1.0, "CARA3": 0.5}},
    {"score_proximo": {"TRAP3": 0.2, "BOB4": 0.1, "SEMDADO3": 0.3}},
]


# ── Selic da safra: gêmea da medição ────────────────────────────────────────

def test_selic_da_safra_le_o_ano_anterior_como_a_medicao():
    selic = {2023: 0.1175, 2024: 0.1225, 2025: 0.15, 2026: 0.14}
    assert rv.selic_da_safra(selic, 2026, 0.10) == pytest.approx(0.15)
    # Ano anterior sem observação: a última antes dele.
    assert rv.selic_da_safra({2023: 0.1175}, 2026, 0.10) == pytest.approx(0.1175)
    # Nada até N-1: a taxa de reserva da aba.
    assert rv.selic_da_safra({2026: 0.14}, 2026, 0.10) == pytest.approx(0.10)
    assert rv.selic_da_safra(None, 2026, 0.10) == pytest.approx(0.10)


def test_selic_da_safra_igual_a_do_script_de_medicao():
    """Equivalência com `selic_ate` do script que gerou a evidência."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "medir_fe", ROOT / "scripts" / "medir_estrategias_fundamentalistas_b3.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    selic = {2016: 0.1375, 2019: 0.045, 2021: 0.0925, 2025: 0.15}
    for safra in range(2017, 2028):
        esperado = mod.selic_ate(selic, safra - 1)
        assert rv.selic_da_safra(selic, safra, 0.0) == pytest.approx(
            esperado if esperado is not None else 0.0), safra


# ── Carteira de hoje ────────────────────────────────────────────────────────

def test_formar_hoje_usa_a_regra_da_medicao_sobre_o_universo_da_aba():
    estado = rv.formar_hoje(_RESULTADOS, _quadro(), selic=0.15, perfil="Equilibrado (padrão)",
                            hoje="2026-11-26")
    universo = {"BOA3", "CARA3", "TRAP3", "BOB4", "SEMDADO3"}
    esperado = fe.carteira_rota_valor(_quadro(), universo, selic=0.15)
    assert sorted(estado["pesos"]) == esperado == ["BOA3", "BOB4"]
    assert estado["pesos"] == {"BOA3": 0.5, "BOB4": 0.5}
    assert estado["safra"] == 2026 and estado["previa"] is False
    assert estado["n_universo"] == 5 and estado["n_com_dado"] == 4
    assert estado["contagem"]["oportunidade"] == 2
    assert estado["contagem"]["armadilha_potencial"] == 1
    assert estado["versao"] == fe.VERSAO
    assert "FORA3" not in set(estado["tabela"]["Ticker"])


def test_formar_hoje_antes_de_abril_e_previa_e_sem_universo_e_none():
    estado = rv.formar_hoje(_RESULTADOS, _quadro(), selic=0.15, perfil="x", hoje="2027-02-10")
    assert estado["safra"] == 2027 and estado["previa"] is True
    assert rv.formar_hoje([], _quadro(), selic=0.15, perfil="x") is None
    assert rv.formar_hoje([{"score_proximo": {}}], _quadro(), selic=0.15, perfil="x") is None


def test_formar_hoje_sem_quadro_da_lista_vazia_sem_erro():
    estado = rv.formar_hoje(_RESULTADOS, None, selic=0.15, perfil="x", hoje="2026-11-26")
    assert estado["pesos"] == {} and estado["n_com_dado"] == 0
    assert rv.tabela_para_exibicao(estado["tabela"]).empty


def test_tabela_para_exibicao_so_oportunidades_na_ordem_da_rota():
    estado = rv.formar_hoje(_RESULTADOS, _quadro(), selic=0.15, perfil="x", hoje="2026-11-26")
    t = rv.tabela_para_exibicao(estado["tabela"])
    assert list(t.columns) == ["Ticker", "Nota da rota", "Valor justo acima do preço (%)",
                               "Folga de solvência", "Por quê"]
    assert set(t["Ticker"]) == set(estado["pesos"])
    assert list(t["Nota da rota"]) == sorted(t["Nota da rota"], reverse=True)
    assert (t["Valor justo acima do preço (%)"] >= 20).all()
    assert rv.tabela_para_exibicao(None).empty


# ── Evidência gravada ───────────────────────────────────────────────────────

def _medicao() -> dict:
    return json.loads((ROOT / "data" / "oos_rota_valor_20_b3.json")
                      .read_text(encoding="utf-8"))


def test_medicao_gravada_tem_o_braco_da_tela():
    dados = _medicao()
    assert rv.BRACO in dados["estrategias"]
    rota = dados["estrategias"][rv.BRACO]
    assert rota["vs_equal_weight"]["ic95"][0] > 0
    assert dados["decisao_do_usuario"]["padrao"] == rv.BRACO
    # É a carteira da tela: nunca mais de 20 empresas.
    assert max(rota["nomes_por_safra"].values()) == 20


def test_ressalva_da_regra_diz_os_testes_em_que_a_carteira_falha():
    dados = _medicao()
    rota = dados["estrategias"][rv.BRACO]
    passou = dict(rota, decisao={"falhou": []})
    falha = dict(rota, decisao={"falhou": ["r2_dividendo_crescente"]})
    texto = rv.ressalva_da_regra(dict(dados, estrategias={rv.BRACO: falha}))
    assert "escolha do usuário" in texto
    assert str(rota["renda"]["quedas_de_renda"]) in texto
    assert rv.ressalva_da_regra(None) is None
    assert rv.ressalva_da_regra(dict(dados, estrategias={rv.BRACO: passou})) is None


def test_renda_ano_a_ano_alinha_rota_e_pesos_iguais_por_safra():
    dados = _medicao()
    t = rv.renda_ano_a_ano(dados)
    anos = dados["estrategias"][rv.BRACO]["renda"]["anos"]
    assert list(t["Safra"]) == [a["safra"] for a in anos]
    assert t["Renda da rota (R$)"].sum() == pytest.approx(
        dados["estrategias"][rv.BRACO]["renda"]["renda_total"])
    assert t["Renda de pesos iguais (R$)"].notna().all()
    assert rv.renda_ano_a_ano(None).empty


def test_avisos_da_medicao():
    dados = _medicao()
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
    assert rv.avisos_da_medicao(None, None, "x", "y") == [
        "Ainda não há medição gravada desta carteira."]
    em_dia = rv.avisos_da_medicao(dados, dados["perfil"], dados["versao_metodologia"],
                                  dados["versao_presets"])
    assert em_dia == []
    velha = rv.avisos_da_medicao(dados, None, "0.0.0", dados["versao_presets"])
    assert len(velha) == 1 and "metodologia" in velha[0]
    outro = rv.avisos_da_medicao(dados, "Agressivo", dados["versao_metodologia"],
                                 dados["versao_presets"])
    assert len(outro) == 1 and "perfil" in outro[0]
    assert dados["versao_regua"] == ce.VERSAO
    # A medição gravada está em dia com a metodologia e os perfis atuais.
    assert dados["versao_metodologia"] == SCORE_VERSION
    assert dados["versao_presets"] == PRESETS_VERSION


def test_grau_de_confianca_mede_a_mesma_medicao_e_a_mesma_regra_de_vencida():
    """A nota do Grau de Confiança e a tela leem o mesmo arquivo e a mesma regra."""
    import core.confianca_secao as cs
    dados = _medicao()
    nota = cs.nota_medicao_rota_valor()
    assert "rota de valor" in nota and "oos_rota_valor_20_b3.json" in nota
    assert f"{len(dados['safras'])} safras" in nota
    assert "VENCIDA" not in nota
    velha = dict(dados, versao_metodologia="0.0.0")
    assert ce.motivos_vencida(velha, "9.9.9", dados["versao_presets"])
    assert rv.avisos_da_medicao(velha, None, "9.9.9", dados["versao_presets"])


# ── Parte sem tela em core/ (a web lê daqui) ───────────────────────────────

def test_view_reexporta_o_core_sem_copia():
    import core.b3_rota_valor as core_rv
    for nome in ("selic_da_safra", "formar_hoje", "tabela_para_exibicao",
                 "renda_ano_a_ano", "avisos_da_medicao", "ressalva_da_regra",
                 "CAMINHO_MEDICAO", "CHAVE_ESTADO", "BRACO", "COL_MARGEM"):
        assert getattr(rv, nome) is getattr(core_rv, nome), nome


def test_core_nao_importa_streamlit_nem_views():
    import ast
    arvore = ast.parse((ROOT / "core" / "b3_rota_valor.py").read_text(encoding="utf-8"))
    modulos = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            modulos |= {a.name for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module:
            modulos.add(no.module)
    assert not {m for m in modulos if m.split(".")[0] in {"streamlit", "views", "design"}}


def test_texto_sem_oportunidade_da_tela_e_o_do_core():
    import core.b3_rota_valor as core_rv
    fonte = (ROOT / "views" / "portfolio_b3_rota_valor.py").read_text(encoding="utf-8")
    assert f'aviso_lacuna("{core_rv.SEM_OPORTUNIDADE}"' in fonte


def test_cartoes_e_textos_da_evidencia_gravada():
    import core.b3_rota_valor as core_rv
    dados = _medicao()
    cartoes = core_rv.cartoes_evidencia(dados)
    assert [c["titulo"] for c in cartoes] == [
        "Retorno a mais que pesos iguais", "O mesmo, depois do IR",
        "Renda crescendo por ano", "Anos com renda menor",
        "R$ 100 mil viraram (só preço)", "Dividendos recebidos no período"]
    assert all(c["valor"] and c["ajuda"] for c in cartoes)
    # Pedido de 30/12/2026: intervalo e ressalva técnica saem dos cartões e do
    # texto da aba; ficam registrados em Configurações → Restrições.
    na_tela = " ".join(f"{c['valor']} {c['delta'] or ''} {c['ajuda']}" for c in cartoes)
    assert "IC 95%" not in na_tela and "intervalo" not in na_tela
    detalhe = core_rv.detalhe_medicao(dados)
    # Os dois intervalos (antes e depois do IR); a régua citada também diz "IC 95%".
    assert detalhe.count("IC 95% [") == 2
    assert core_rv.rodape_evidencia(dados) in detalhe
    assert core_rv.leitura_evidencia(dados) in detalhe
    assert f"{len(dados['safras'])} safras" in core_rv.rodape_evidencia(dados)
    assert core_rv.leitura_evidencia(dados)
    assert "Régua da §29" in core_rv.detalhe_medicao(dados)
    # Medição vazia não quebra.
    assert len(core_rv.cartoes_evidencia({})) == 6


def test_textos_da_lista_de_hoje():
    import core.b3_rota_valor as core_rv
    estado = rv.formar_hoje(_RESULTADOS, _quadro(), selic=0.15, perfil="x", hoje="2026-11-26")
    assert core_rv.texto_previa(estado) is None
    assert core_rv.texto_safra(estado, 2) == (
        "Safra 2026: **2** empresas, cada uma com 50,0% da carteira.")
    cob = core_rv.texto_cobertura(estado)
    assert "2 oportunidade(s), 1 armadilha(s)" in cob and "1 nome(s)" in cob
    previa = rv.formar_hoje(_RESULTADOS, _quadro(), selic=0.15, perfil="x", hoje="2027-02-10")
    assert "safra 2027 só começa em abril" in core_rv.texto_previa(previa)


def test_legenda_descreve_uma_carteira_so():
    import core.b3_rota_valor as core_rv
    texto = core_rv.LEGENDA
    assert "20 empresas" in texto and "uma vez por ano, em abril" in texto
    assert "seletor" not in texto and "estratégias" not in texto and "estudo" not in texto


# ── A tela: só a carteira ───────────────────────────────────────────────────

def _desenhar_rota(monkeypatch, estado) -> tuple[list[str], dict[str, str], list[str]]:
    """Desenha ``render_rota_valor``: texto de tela, detalhe técnico e lacunas."""
    tela: list[str] = []
    detalhes: dict[str, str] = {}
    lacunas: list[str] = []

    def _dizer(*args, **kwargs):
        tela.extend(str(a) for a in args)

    for nome in ("markdown", "caption", "info", "warning"):
        monkeypatch.setattr(rv.st, nome, _dizer)
    monkeypatch.setattr(rv.st, "dataframe", lambda t, *a, **k: tela.append(t.to_string()))
    monkeypatch.setattr(rv.st, "columns",
                        lambda n, *a, **k: [contextlib.nullcontext() for _ in range(n)])
    monkeypatch.setattr(rv.st, "expander",
                        lambda t, *a, **k: tela.append(t) or contextlib.nullcontext())
    monkeypatch.setattr(rv.st, "session_state", {rv.CHAVE_ESTADO: estado})
    monkeypatch.setattr(rv, "card_metrica",
                        lambda *a, **k: tela.extend(str(x) for x in (*a, *k.values())))
    monkeypatch.setattr(rv, "detalhe_tecnico",
                        lambda t, *a, codigo, **k: detalhes.__setitem__(codigo, t))
    monkeypatch.setattr(rv, "aviso_lacuna", lambda t, *a, **k: lacunas.append(t))
    rv.render_rota_valor("Equilibrado (padrão)")
    return tela, detalhes, lacunas


def _carteira(setores=None, *extras) -> dict:
    base = rv.formar_hoje(_RESULTADOS, _quadro(), selic=0.15, perfil="x", hoje="2026-11-26")
    if extras:
        base = {**base, "tabela": pd.concat([base["tabela"], pd.DataFrame(list(extras))],
                                            ignore_index=True)}
    return le.carteira_da_tela(base, None, None, setores)


def test_tela_diz_quais_bancos_entraram_so_no_detalhe_tecnico(monkeypatch):
    banco = {**_empresa("ITSA4"), "classificacao": "sem_evidencia", "margem_valor": 0.9,
             "forca_solvencia": float("nan"), "falhas_solvencia": [],
             "criticos_ausentes": ["P_FCO"], "ROE": 0.2, "n_anos_com_dividendo": 9}
    estudo = _carteira(None, banco)
    assert estudo["financeiras"] == ["ITSA4"]
    tela, detalhes, lacunas = _desenhar_rota(monkeypatch, estudo)
    assert le.texto_financeiras(estudo) in detalhes["portfolio_b3.rota_valor_escolha"]
    assert le.texto_cuidados(estudo) in tela and "ITSA4" in " ".join(tela)
    assert not lacunas


def test_tela_sem_oportunidade_diz_a_lacuna_e_nao_mostra_tabela(monkeypatch):
    estado = rv.formar_hoje(_RESULTADOS, None, selic=0.15, perfil="x", hoje="2026-11-26")
    carteira = le.carteira_da_tela(estado, None, None, None)
    assert carteira["ordem"] == [] and carteira["pesos"] == {}
    tela, detalhes, lacunas = _desenhar_rota(monkeypatch, carteira)
    assert lacunas == [rv.SEM_OPORTUNIDADE]
    assert not any("cada uma com" in t for t in tela)
    assert "portfolio_b3.rota_valor_escolha" not in detalhes


def test_tela_nao_mostra_intervalo_nem_veredito_tecnico(monkeypatch):
    tela, detalhes, _ = _desenhar_rota(monkeypatch, _carteira())
    texto = " ".join(tela)
    assert "Retorno a mais que pesos iguais" in texto
    assert "IC 95%" not in texto and "não provada" not in texto
    assert "IC 95%" in detalhes["portfolio_b3.rota_valor_medicao"]


def test_view_passa_os_setores_para_a_carteira_da_tela():
    # Sem os setores, só as holdings nomeadas entrariam na tela do Streamlit.
    fonte = (ROOT / "views" / "portfolio_b3.py").read_text(encoding="utf-8")
    chamada = fonte.split("_lista_estudo.carteira_da_tela(")[1].split("except")[0]
    assert "_geracao.df_set_atual" in chamada


def test_paineis_sao_tres_sem_dominancia_nem_benchmark(monkeypatch):
    import views.portfolio_b3 as pb3

    titulos: list[str] = []

    class _Falso:
        def __getattr__(self, _nome):
            return lambda *a, **k: None

        def expander(self, titulo, **_k):
            titulos.append(titulo)
            return contextlib.nullcontext()

        def columns(self, n, **_k):
            return [_Falso() for _ in range(n)]

    monkeypatch.setattr(pb3, "st", _Falso())
    monkeypatch.setattr(pb3, "detalhe_tecnico", lambda *a, **k: None)
    monkeypatch.setattr(pb3, "_render_patch5_qualidade", lambda *a, **k: None)
    itens = [{"tk": "BOA3", "nota_rota": 70.0, "setor": "S", "segmento": "G"}]
    pb3._render_paineis_analiticos(itens, pd.DataFrame())
    assert titulos == ["🧩 Régua de Convicção", "🧩 Diversificação e Concentração",
                       "🧩 Qualidade das Empresas"]
