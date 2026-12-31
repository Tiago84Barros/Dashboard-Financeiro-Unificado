"""Aba 🚀 Criação de Portfólio de Empresas B3 na API web. Sem dado real.

A aba tem uma carteira só, a rota de valor com até 20 empresas. A regra mora
no core; aqui se confere o caminho: a especificação, a validação do que
chega, o payload que a tela recebe e o que vai só para ``detalhes``
(Restrições).
"""
from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_criacao as ebc
import api.empresas_b3_payload as ebp
import api.empresas_b3_safras as saf
import core.b3_lista_estudo as le
import core.b3_oos_carteira as oos
import core.criacao_portfolio_b3 as cr
from api.main import app
from core.fonte_b3 import AVISO_RESERVA_TELA
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
_CARREGAR_REAL = oos.carregar
_SECAO_REAL = saf.secao
URL = "/api/empresas-b3/criacao"


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(ebp, "carimbo_do_modulo", lambda _m: None)
    monkeypatch.setattr(ebp, "data_do_preco", lambda _m: None)
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: None)
    monkeypatch.setattr(ebp, "conferir_volta", lambda: False)

    # Sem provedor de IA; o parecer de LLM nunca é pedido. O avaliador da API
    # engole a falha (vira "não avaliado"), então a guarda conta as chamadas.
    chamadas_ia: list = []

    def _sem_ia(*a, **_k):
        chamadas_ia.append(a)
        raise AssertionError("a API não chama IA")
    monkeypatch.setattr("core.dossie_b3.quali_gate_disponivel", lambda: False)
    monkeypatch.setattr("core.dossie_b3.avaliar_para_selecao", _sem_ia)
    yield
    assert chamadas_ia == [], "a geração comum chamou o parecer de LLM"


def _spec() -> dict:
    r = cliente.get(URL)
    assert r.status_code == 200
    return r.json()


def test_spec_entrega_a_especificacao_do_core():
    out = _spec()
    json.dumps(out)
    assert out["parametros"] == json.loads(json.dumps(list(cr.PARAMETROS)))
    assert out["grupos"] == list(cr.GRUPOS)
    assert out["valores"] == cr.valores_iniciais()
    assert [p["nome"] for p in out["perfis"]] == [p["nome"] for p in cr.perfis()]
    assert out["metadados"][0] == {"rotulo": "Mercado", "valor": ebp.MERCADO}
    assert out["avisos"] == [] and out["vazio"] is None
    assert set(out) == {"titulo", "metadados", "avisos", "detalhes", "vazio", "grupos",
                        "parametros", "perfis", "valores", "perfil", "textos"}


def test_perfis_mandam_evidencias_e_ressalva_so_para_as_restricoes():
    out = _spec()
    assert all(set(p) == {"nome", "resumo", "valores"} for p in out["perfis"])
    for perfil in cr.perfis():
        for texto in (*perfil["evidencias"], perfil["ressalva"]):
            if texto:
                assert any(texto in d for d in out["detalhes"]), texto


def test_spec_comeca_no_perfil_recomendado():
    out = _spec()
    assert out["perfil"] == cr.estado_perfil(cr.valores_iniciais())
    assert out["perfil"]["tom"] == "positivo" and out["perfil"]["personalizado"] is None


def test_textos_sao_os_do_core():
    t = _spec()["textos"]
    assert t["intro"] == cr.INTRO and t["rotulo_botao"] == cr.ROTULO_BOTAO
    assert t["titulo_parametros"] == cr.TITULO_PARAMETROS
    assert t["legenda_parametros"] == cr.LEGENDA_PARAMETROS
    assert t["titulo_perfil"] == cr.TITULO_PERFIL and t["ajuda_perfil"] == cr.AJUDA_PERFIL
    assert t["rotulo_aplicar"] == cr.ROTULO_APLICAR
    assert set(t) == {"intro", "titulo_parametros", "legenda_parametros", "rotulo_botao",
                      "titulo_perfil", "ajuda_perfil", "rotulo_aplicar", "nota_streamlit",
                      "nota_demora", "sem_execucao"}
    assert t["sem_execucao"] == rv.SEM_LISTA
    assert t["nota_streamlit"] == ebc.NOTA_STREAMLIT and "Salvar" in t["nota_streamlit"]


def test_perfil_de_cada_perfil_medido_e_reconhecido():
    for perfil in cr.perfis():
        params = {k: (str(v).lower() if isinstance(v, bool) else str(v))
                  for k, v in perfil["valores"].items()}
        r = cliente.get(f"{URL}/perfil", params=params)
        assert r.status_code == 200, r.text
        assert r.json()["perfil"]["ativo"] == perfil["nome"]


def test_perfil_personalizado_avisa_como_voltar():
    padrao = cr.valores_iniciais()
    spec = cr._POR_CHAVE["pb3_cheapness"]
    outro = spec["min"] if padrao["pb3_cheapness"] != spec["min"] else spec["max"]
    r = cliente.get(f"{URL}/perfil", params={"pb3_cheapness": str(outro)})
    assert r.status_code == 200
    perfil = r.json()["perfil"]
    assert perfil == cr.estado_perfil(cr.normalizar_valores({"pb3_cheapness": str(outro)}))
    assert perfil["selo"] == "Personalizada" and perfil["personalizado"] == cr.TEXTO_PERSONALIZADO


@pytest.mark.parametrize("query, detalhe", [
    ("pb3_inexistente=1", "controle desconhecido"),
    ("pb3_aporte=abc", "número inválido"),
    ("pb3_aporte=nan", "número inválido"),
    ("pb3_criterio_aprov2=qualquer", "opção inválida"),
    ("pb3_audit=talvez", "valor lógico inválido"),
    ("pb3_audit=1&pb3_audit=0", "controle repetido"),
    ("pb3_aporte=" + "1" * 41, "valor longo demais"),
])
def test_perfil_recusa_o_que_a_tela_nao_permite(query, detalhe):
    r = cliente.get(f"{URL}/perfil?{query}")
    assert r.status_code == 422 and detalhe in r.text


def test_numero_fora_da_faixa_e_422():
    spec = cr._POR_CHAVE["pb3_teto_setor"]
    r = cliente.get(f"{URL}/perfil", params={"pb3_teto_setor": str(spec["min"] - 1)})
    assert r.status_code == 422


def test_copia_congelada_sai_da_tela(monkeypatch):
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: "túnel fora do ar")
    out = _spec()
    assert AVISO_RESERVA_TELA not in out["avisos"]
    assert any("túnel fora do ar" in d for d in out["detalhes"])


def test_api_nao_tem_rota_de_escrita():
    for metodo in ("post", "put", "delete", "patch"):
        r = getattr(cliente, metodo)(URL)
        assert r.status_code == 405


# ── Gerar portfólio B3 (etapa 3b) ────────────────────────────────────────────

import pandas as pd  # noqa: E402

import core.b3_geracao_runner as runner  # noqa: E402
import core.b3_rota_valor as rv  # noqa: E402
from core.b3_value_route import OPORTUNIDADE  # noqa: E402

RODAR = f"{URL}/rodar"


@pytest.fixture
def geracao_falsa(monkeypatch):
    """Universo, seleção e rota de valor sintéticos; registra o que a API pediu."""
    ebc._resultado_cache.clear()
    monkeypatch.setattr(saf, "secao", lambda _detalhes: saf.vazia("Sem medição."))
    chamadas: dict = {"preparar": 0, "gerar": 0, "precos": None}
    monkeypatch.setattr(ebc, "geracao", lambda: 7)
    monkeypatch.setattr("core.b3_data.load_demonstracoes_batch", lambda tickers: {})
    monkeypatch.setattr("core.b3_oos_carteira.carregar", lambda *_a, **_k: None)

    def _preparar(**k):
        chamadas["preparar"] += 1
        chamadas["preparar_k"] = k
        k["aviso_lacuna"]("Aviso do universo.", codigo="x")
        k["detalhe_tecnico"]("Detalhe do universo.", codigo="y")
        return runner.UniversoB3(df_mult_todos=pd.DataFrame({"Ticker": ["AAAA3"]}),
                                 taxa_selic_aa=0.1)

    def _gerar(universo, **k):
        chamadas["gerar"] += 1
        chamadas["precos"] = k["carregar_precos"]
        chamadas["gerar_k"] = k
        sem_preco = pd.DataFrame()
        sem_preco.attrs.update(fonte_precos="indisponivel", fonte_precos_erro="vazio",
                               fonte_precos_so_armazem=True)
        k["avisar_fonte_precos"](sem_preco, "a seleção histórica")
        return runner.GeracaoB3(
            resultados=[{"score_proximo": {"AAAA3": 1.0, "BBBB4": 0.5}}],
            df_set_atual=pd.DataFrame(), df_precos_all=pd.DataFrame(), hist_batch={},
            df_mult_todos=universo.df_mult_todos, quality_summary={}, audit_recon=None,
            hist_audit=None, entry_guard=None, df_entry_guard=None,
            classificacao_hist=pd.DataFrame(), anos_hist_rec={})

    tabela = pd.DataFrame({
        "Ticker": ["AAAA3", "BBBB4"], "classificacao": [OPORTUNIDADE, "sem_margem"],
        "valor_score": [71.234, 50.0], "margem_valor": [0.4, 0.05],
        "forca_solvencia": [80.0, float("nan")], "explicacao": ["Barata.", "Cara."]})

    def _formar(resultados, df, *, selic, perfil, hoje=None):
        chamadas["perfil"] = perfil
        chamadas["quadro_rota"] = df
        return {"safra": 2026, "previa": False, "perfil": perfil, "selic": selic,
                "n_universo": 2, "n_com_dado": 2,
                "contagem": {OPORTUNIDADE: 1, "sem_margem": 1}, "pesos": {"AAAA3": 1.0},
                "tabela": tabela, "versao": "t"}

    monkeypatch.setattr(runner, "preparar_universo", _preparar)
    monkeypatch.setattr(runner, "gerar", _gerar)
    monkeypatch.setattr(rv, "formar_hoje", _formar)
    yield chamadas
    ebc._resultado_cache.clear()


def test_progresso_isolado_e_removido_apos_geracao(geracao_falsa, monkeypatch):
    from uuid import uuid4

    chave = str(uuid4())
    caminho = f"{URL}/progresso/{chave}"
    original = ebc.runner.gerar

    def acompanhar(*args, **kwargs):
        kwargs["progresso"](0, "Processando segmentos")
        kwargs["progresso"](0.5, "Segmento 1/2: exemplo")
        atual = cliente.get(caminho).json()
        assert atual["etapa"] == "Segmento 1/2"
        assert atual["fracao"] == 0.5
        assert atual["restante_etapa"] >= 0
        assert cliente.get(f"{URL}/progresso/{uuid4()}").json() == {}
        return original(*args, **kwargs)

    monkeypatch.setattr(ebc.runner, "gerar", acompanhar)
    assert cliente.get(RODAR, params={"acompanhamento": chave}).json()["erro"] is None
    assert cliente.get(caminho).json() == {}


def test_a_carteira_guarda_uma_selecao_para_salvar(geracao_falsa):
    from api import b3_gravacao

    bloco = cliente.get(RODAR).json()["rota_valor"]["salvar"]
    modelo = b3_gravacao.ler(bloco["execucao"])
    assert modelo["params"]["estrategia"] == "rota_valor"
    assert [(i["tk"], i["peso"]) for i in modelo["itens"]] == [("AAAA3", 1.0)]


def test_rota_de_valor_le_o_quadro_enriquecido_como_no_streamlit(geracao_falsa, monkeypatch):
    # Sem o histórico de dividendos nenhum banco entraria na carteira.
    original = runner.gerar

    def _enriquece(universo, **k):
        g = original(universo, **k)
        return replace(g, df_mult_todos=g.df_mult_todos.assign(n_anos_com_dividendo=7))
    monkeypatch.setattr(runner, "gerar", _enriquece)
    assert cliente.get(RODAR).json()["erro"] is None
    assert list(geracao_falsa["quadro_rota"]["n_anos_com_dividendo"]) == [7]


def _linha(ticker, classificacao=OPORTUNIDADE, **extra):
    return {"Ticker": ticker, "classificacao": classificacao, "valor_score": 71.0,
            "margem_valor": 0.4, "forca_solvencia": 80.0, "explicacao": "Barata.",
            "falhas_solvencia": [], "criticos_ausentes": [], "ROE": 0.1,
            "n_anos_com_dividendo": 9, **extra}


def _rota_com(monkeypatch, linhas):
    monkeypatch.setattr(rv, "formar_hoje", lambda *_a, **_k: {
        "safra": 2026, "previa": False, "perfil": "p", "selic": 0.1,
        "n_universo": len(linhas), "n_com_dado": len(linhas), "contagem": {},
        "pesos": {ln["Ticker"]: 1.0 / len(linhas) for ln in linhas},
        "tabela": pd.DataFrame(linhas), "versao": "t"})


# Banco que só não tem dado de solvência: entra pela regra das financeiras.
_BANCO = _linha("ITSA4", "sem_evidencia", valor_score=float("nan"), margem_valor=0.9,
                forca_solvencia=float("nan"), explicacao="Falta dado",
                criticos_ausentes=["P_FCO"], ROE=0.2)


def test_banco_entra_na_carteira(geracao_falsa, monkeypatch):
    _rota_com(monkeypatch, [_linha("AAAA3"), _BANCO])
    rota = cliente.get(RODAR).json()["rota_valor"]
    assert [ln["Ticker"] for ln in rota["tabela"]["linhas"]] == ["ITSA4", "AAAA3"]
    assert [e["ticker"] for e in rota["painel"]["empresas"]] == ["ITSA4", "AAAA3"]


def test_carteira_tem_ate_20_uma_classe_por_empresa_e_pesos_iguais(geracao_falsa, monkeypatch):
    from api import b3_gravacao

    # 22 empresas, a primeira com duas classes; a mais líquida (4) é a que fica.
    empresas = [f"EM{chr(65 + i)}{chr(65 + i)}3" for i in range(22)]
    outra_classe = empresas[0][:4] + "4"
    _rota_com(monkeypatch, [_linha(t) for t in [*empresas, outra_classe]])
    adtvs = {**{t: 10.0 for t in empresas}, outra_classe: 99.0}
    original = runner.preparar_universo
    monkeypatch.setattr(runner, "preparar_universo",
                        lambda **k: replace(original(**k), adtvs=adtvs))

    rota = cliente.get(RODAR).json()["rota_valor"]
    tickers = [ln["Ticker"] for ln in rota["tabela"]["linhas"]]
    assert len(tickers) == 20 and len({t[:4] for t in tickers}) == 20
    assert outra_classe in tickers and empresas[0] not in tickers
    itens = b3_gravacao.ler(rota["salvar"]["execucao"])["itens"]
    assert sorted(i["tk"] for i in itens) == sorted(tickers)
    assert {round(i["peso"], 9) for i in itens} == {0.05}
    assert rota["safra"].startswith("Safra 2026: **20**")


_SAIRAM = {"comparacao", "gate_quali", "filtro_nf", "estrategias", "nota_fatores",
           "lider", "estudo"}


def _chaves(no):
    if isinstance(no, dict):
        for chave, valor in no.items():
            yield chave
            yield from _chaves(valor)
    elif isinstance(no, list):
        for item in no:
            yield from _chaves(item)


def test_spec_e_resultado_nao_trazem_o_que_saiu(geracao_falsa):
    out = cliente.get(RODAR).json()
    assert set(out) == {"avisos", "detalhes", "erro", "vazio", "n_segmentos",
                        "rota_valor", "safras", "execucao", "gerado_em"}
    assert set(out["rota_valor"]) == {
        "titulo", "legenda", "avisos", "cartoes", "renda", "previa", "safra",
        "tabela", "vazio", "cuidados", "painel", "salvar"}
    for payload in (out, _spec()):
        assert not _SAIRAM & set(_chaves(payload))


def test_painel_nao_traz_os_quadros_da_lider(geracao_falsa):
    painel = cliente.get(RODAR).json()["rota_valor"]["painel"]
    assert set(painel) == {"pizza", "conviccao", "setores", "segmentos", "ano",
                           "empresas", "qualidade"}


def test_ressalva_e_intervalo_de_confianca_ficam_so_nas_restricoes(geracao_falsa, monkeypatch):
    # Com a medição gravada de verdade, a de hoje e a das safras.
    monkeypatch.setattr("core.b3_oos_carteira.carregar", _CARREGAR_REAL)
    monkeypatch.setattr(saf, "secao", _SECAO_REAL)
    out = cliente.get(RODAR).json()
    detalhes = json.dumps(out.pop("detalhes"), ensure_ascii=False)
    tela = json.dumps([out, {**_spec(), "detalhes": []}], ensure_ascii=False)
    assert out["rota_valor"]["cartoes"], "a medição gravada não foi lida"
    for proibido in ("IC 95%", "aceitável, não provada"):
        assert proibido in detalhes and proibido not in tela


def test_rodar_traz_as_safras(geracao_falsa):
    assert cliente.get(RODAR).json()["safras"] == saf.vazia("Sem medição.")


def test_rodar_safras_que_quebram_so_somem(geracao_falsa, monkeypatch):
    def _quebra(_detalhes):
        raise KeyError("x")
    monkeypatch.setattr(saf, "secao", _quebra)
    out = cliente.get(RODAR).json()
    assert out["erro"] is None and out["safras"] == saf.vazia(saf.FALHA)
    assert "Safras: KeyError." in out["detalhes"]


def test_rodar_monta_a_rota_de_valor(geracao_falsa):
    r = cliente.get(RODAR)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["erro"] is None and out["vazio"] is None and out["execucao"]
    assert out["n_segmentos"] == 1
    rota = out["rota_valor"]
    assert rota["titulo"] == rv.TITULO and rota["legenda"] == rv.LEGENDA
    assert rota["avisos"] == []
    assert rota["cartoes"] == [] and rota["vazio"] is None
    painel = rota["painel"]
    assert painel["empresas"][0]["motivos"] == ["Barata."]
    assert painel["empresas"][0]["peso"] == 1.0
    assert painel["pizza"] == [{"nome": "Não classificado", "valor": 100.0}]
    assert painel["conviccao"] == [{"nome": "AAAA3", "valor": 71.234}]
    assert "benchmark" not in painel and "dominancia" not in painel
    assert painel["qualidade"][0]["roic"] is None
    linhas = rota["tabela"]["linhas"]
    assert [ln["Ticker"] for ln in linhas] == ["AAAA3"]
    assert linhas[0][rv.COL_MARGEM] == pytest.approx(40.0)
    assert [c["chave"] for c in rota["tabela"]["colunas"]] == [
        "Ticker", "Nota da rota", rv.COL_MARGEM, "Folga de solvência", "Por quê"]
    assert rota["tabela"]["colunas"][1]["ajuda"] == rv.AJUDA["Nota da rota"]
    assert rota["safra"].startswith("Safra 2026: **1**")
    assert rota["cuidados"] == le.CUIDADO_DIVIDENDO
    assert "Aviso do universo." not in out["avisos"]
    assert "Detalhe do universo." in out["detalhes"]
    assert ebc.NOTA_PRECOS in out["detalhes"]
    assert any(d.startswith("Classificação do universo de hoje") for d in out["detalhes"])


def test_rodar_le_precos_so_do_armazem(geracao_falsa):
    from core.b3_precos_mensais import precos_mensais_do_armazem
    out = cliente.get(RODAR).json()
    assert geracao_falsa["precos"] is precos_mensais_do_armazem
    # Sem preço no armazém, o aviso vai para Restrições, não para a tela.
    assert not [a for a in out["avisos"] if a.startswith("Preços de a seleção histórica")]


def test_rodar_passa_os_controles_ao_runner(geracao_falsa):
    valores = cr.valores_iniciais()
    p = cr.params_de_valores(valores)
    cliente.get(RODAR)
    k = geracao_falsa["preparar_k"]
    assert (k["min_mcap"], k["min_adtv"], k["ano_inicio"]) == (
        p["min_mcap"], p["min_adtv"], p["ano_inicio"])
    assert k["liq_label"] == valores["pb3_min_mcap"]
    g = geracao_falsa["gerar_k"]
    assert g["aporte"] == p["aporte_mensal"]
    assert g["walk_forward"] == p["walk_forward"] and g["cap_adaptativo"] == p["cap_adaptativo"]
    assert geracao_falsa["perfil"] == cr.estado_perfil(valores)["ativo"]


def test_rodar_guarda_o_resultado(geracao_falsa):
    a = cliente.get(RODAR).json()
    b = cliente.get(RODAR).json()
    assert a == b and geracao_falsa["gerar"] == 1


def test_rodar_confere_a_volta_do_armazem_antes_do_cache(geracao_falsa, monkeypatch):
    # A volta do armazém avança a geração; o resultado feito sobre a cópia
    # congelada não pode ser devolvido depois disso.
    estado = {"geracao": 7, "voltou": False}

    def _conferir():
        if estado["voltou"]:
            estado["geracao"] += 1
            estado["voltou"] = False
            return True
        return False
    monkeypatch.setattr(ebp, "conferir_volta", _conferir)
    monkeypatch.setattr(ebc, "geracao", lambda: estado["geracao"])
    cliente.get(RODAR)
    cliente.get(RODAR)
    assert geracao_falsa["gerar"] == 1
    estado["voltou"] = True
    cliente.get(RODAR)
    assert geracao_falsa["gerar"] == 2


def test_rodar_falha_e_nomeada_e_nao_guardada(geracao_falsa, monkeypatch):
    def _quebra(**_k):
        raise RuntimeError("segredo interno")
    monkeypatch.setattr(runner, "preparar_universo", _quebra)
    out = cliente.get(RODAR).json()
    assert out["erro"] == ebc.AVISO_FALHA
    assert "Geração do portfólio: RuntimeError." in out["detalhes"]
    assert "segredo" not in json.dumps(out)
    assert ebc._resultado_cache == {}


@pytest.mark.parametrize("tipo, campo", [("erro", "erro"), ("falha", "erro"),
                                         ("aviso", "vazio")])
def test_rodar_interrupcao_do_universo(geracao_falsa, monkeypatch, tipo, campo):
    motivo = runner.Interrupcao(tipo=tipo, mensagem="Mensagem fixa.",
                                exc=ValueError("x") if tipo == "falha" else None)

    def _preparar(**_k):
        return runner.UniversoB3(interrupcao=motivo)
    monkeypatch.setattr(runner, "preparar_universo", _preparar)
    out = cliente.get(RODAR).json()
    assert out[campo] == "Mensagem fixa." and out["rota_valor"] is None
    assert geracao_falsa["gerar"] == 0
    if tipo == "falha":
        assert "Universo B3: ValueError." in out["detalhes"]


def test_rodar_rota_de_valor_que_quebra_so_some(geracao_falsa, monkeypatch):
    def _quebra(*_a, **_k):
        raise KeyError("x")
    monkeypatch.setattr(rv, "formar_hoje", _quebra)
    out = cliente.get(RODAR).json()
    assert out["erro"] is None
    assert out["rota_valor"]["tabela"] is None and out["rota_valor"]["vazio"]
    assert "Rota de valor: KeyError." in out["detalhes"]


def test_rodar_sem_oportunidade(geracao_falsa, monkeypatch):
    def _sem(resultados, df, *, selic, perfil, hoje=None):
        return {"safra": 2026, "previa": False, "n_universo": 1, "n_com_dado": 1,
                "contagem": {}, "tabela": pd.DataFrame({"Ticker": ["AAAA3"],
                                                        "classificacao": ["sem_margem"]})}
    monkeypatch.setattr(rv, "formar_hoje", _sem)
    out = cliente.get(RODAR).json()
    assert out["rota_valor"]["vazio"] == rv.SEM_OPORTUNIDADE
    assert out["rota_valor"]["tabela"] is None and out["rota_valor"].get("salvar") is None


def test_rodar_recusa_controle_invalido(geracao_falsa):
    r = cliente.get(RODAR, params={"pb3_aporte": "abc"})
    assert r.status_code == 422 and geracao_falsa["preparar"] == 0


def test_rodar_nao_grava_a_rodada(geracao_falsa, monkeypatch):
    def _proibido(*_a, **_k):
        raise AssertionError("a web não grava a rodada")
    monkeypatch.setattr("core.b3_validation.persist_validation_run", _proibido,
                        raising=False)
    assert cliente.get(RODAR).json()["erro"] is None


def test_gerar_para_estudo_devolve_universo_e_geracao(geracao_falsa):
    base = ebc.gerar_para_estudo()
    assert base["geracao"].resultados and base["universo"].taxa_selic_aa == 0.1
    assert base["perfil"] == cr.estado_perfil(cr.valores_iniciais())["ativo"]
    assert base["motivo"] is None


@pytest.mark.parametrize("tipo, levanta", [("erro", True), ("falha", True), ("aviso", False)])
def test_gerar_para_estudo_interrompido(geracao_falsa, monkeypatch, tipo, levanta):
    motivo = runner.Interrupcao(tipo=tipo, mensagem="Mensagem fixa.")
    monkeypatch.setattr(runner, "preparar_universo",
                        lambda **_k: runner.UniversoB3(interrupcao=motivo))
    if levanta:
        with pytest.raises(RuntimeError, match="Mensagem fixa"):
            ebc.gerar_para_estudo()
    else:
        base = ebc.gerar_para_estudo()
        assert base["geracao"] is None and base["motivo"] == "Mensagem fixa."
