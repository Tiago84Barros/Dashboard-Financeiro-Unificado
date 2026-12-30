"""Aba 🚀 Criação de Portfólio de Empresas B3 na API web (etapa 6c1). Sem dado real.

A regra é a de ``core.criacao_portfolio_b3``, conferida contra a view em
``tests/test_criacao_portfolio_b3.py``. Aqui se confere o caminho: a API
entrega a mesma especificação, valida o que chega como a tela validaria,
nunca chama IA pela geração comum e nunca grava lacuna. A geração com o
parecer qualitativo (POST com token) mora em
``tests/test_api_empresas_b3_portao.py``.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_criacao as ebc
import api.empresas_b3_payload as ebp
import core.criacao_portfolio_b3 as cr
from api.main import app
from core.fonte_b3 import AVISO_RESERVA_TELA
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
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
    assert t["titulo_aprovacao"] == cr.TITULO_APROVACAO
    assert t["nota_streamlit"] == ebc.NOTA_STREAMLIT and "Salvar" in t["nota_streamlit"]


def test_gate_quali_sem_provedor_vai_indisponivel():
    g = _spec()["gate_quali"]
    assert g["chave"] == "pb3_gate_quali" and g["disponivel"] is False
    assert g["aviso"] == ebc.AJUDA_GATE_WEB
    assert "pb3_gate_quali" not in _spec()["valores"]


def test_gate_quali_com_provedor_vai_disponivel(monkeypatch):
    monkeypatch.setattr("core.dossie_b3.quali_gate_disponivel", lambda: True)
    assert _spec()["gate_quali"]["disponivel"] is True


def test_gate_quali_que_quebra_vai_indisponivel(monkeypatch):
    def _quebra():
        raise RuntimeError("x")
    monkeypatch.setattr("core.dossie_b3.quali_gate_disponivel", _quebra)
    assert _spec()["gate_quali"]["disponivel"] is False


def test_aprovacao_segue_o_criterio():
    valores = cr.valores_iniciais()
    p = cr.params_de_valores(valores)
    esperado = cr.textos_aprovacao(p["criterio_modo"], p["usar_ew_como_criterio"])
    assert _spec()["aprovacao"] == esperado
    opcoes = [o["valor"] for o in cr._POR_CHAVE["pb3_criterio_aprov2"]["opcoes"]]
    for rotulo in opcoes:
        r = cliente.get(f"{URL}/perfil", params={"pb3_criterio_aprov2": rotulo})
        assert r.status_code == 200
        modo = cr.modo_criterio(rotulo)
        assert r.json()["aprovacao"] == cr.textos_aprovacao(modo, p["usar_ew_como_criterio"])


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
import core.b3_nota_fatores_tela as nft  # noqa: E402
import core.b3_rota_valor as rv  # noqa: E402
from core.b3_value_route import OPORTUNIDADE  # noqa: E402

RODAR = f"{URL}/rodar"


@pytest.fixture
def geracao_falsa(monkeypatch):
    """Universo, seleção e rota de valor sintéticos; registra o que a API pediu."""
    ebc._resultado_cache.clear()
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
        return {"safra": 2026, "previa": False, "perfil": perfil, "selic": selic,
                "n_universo": 2, "n_com_dado": 2,
                "contagem": {OPORTUNIDADE: 1, "sem_margem": 1}, "pesos": {"AAAA3": 1.0},
                "tabela": tabela, "versao": "t"}

    monkeypatch.setattr(runner, "preparar_universo", _preparar)
    monkeypatch.setattr(runner, "gerar", _gerar)
    monkeypatch.setattr(rv, "formar_hoje", _formar)

    tabela_nf = pd.DataFrame({
        "sinal": [0.8, 0.2], "nota_pct": [0.9, 0.3], "fatores": [0.7, 0.1],
        "mom": [0.123, -0.05], "lowvol": [-0.06, -0.12], "roe": [0.18, float("nan")],
        "fica": [True, False]}, index=["AAAA3", "BBBB4"])

    def _formar_nf(resultados, precos, hist_batch, *, perfil, hoje=None):
        chamadas["perfil_nf"] = perfil
        return {"safra": 2026, "previa": False, "perfil": perfil, "tabela": tabela_nf,
                "pesos": {"AAAA3": 1.0},
                "inicio": "2026-04-30", "mes_fatores": "2026-03",
                "cobertura": {"n": 2, "nota": 2, "mom": 2, "lowvol": 2, "roe": 1}}

    monkeypatch.setattr(nft, "formar_hoje", _formar_nf)
    yield chamadas
    ebc._resultado_cache.clear()


def test_adiantar_gate_le_em_segundo_plano_e_nao_derruba_a_api(monkeypatch):
    import threading
    chamou = threading.Event()

    def _quebra():
        chamou.set()
        raise RuntimeError("falha sintética")
    monkeypatch.setattr(ebc, "_gate_disponivel", _quebra)
    ebc.adiantar_gate()
    assert chamou.wait(10)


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


def test_carteiras_de_pesos_iguais_guardam_selecoes_independentes(geracao_falsa):
    from api import b3_gravacao

    out = cliente.get(RODAR).json()
    ids = set()
    for estrategia in ("rota_valor", "nota_fatores"):
        chave = out[estrategia]["salvar"]["execucao"]
        ids.add(chave)
        modelo = b3_gravacao.ler(chave)
        assert modelo["params"]["estrategia"] == estrategia
        assert [(i["tk"], i["peso"]) for i in modelo["itens"]] == [("AAAA3", 1.0)]
    assert len(ids) == 2


def test_rodar_traz_a_lista_do_estudo_com_gravacao_propria(geracao_falsa):
    from api import b3_gravacao
    from core import b3_lista_estudo as le

    estudo = cliente.get(RODAR).json()["rota_valor"]["estudo"]
    assert estudo["titulo"] == le.TITULO and estudo["limites"] == list(le.LIMITES)
    assert [ln["Ticker"] for ln in estudo["tabela"]["linhas"]] == ["AAAA3"]
    assert estudo["lista"].startswith("Safra 2026: **1**")
    assert estudo["salvar"]["rotulo"] == "Salvar a lista do estudo como padrão"
    modelo = b3_gravacao.ler(estudo["salvar"]["execucao"])
    assert modelo["params"]["estrategia"] == le.ESTRATEGIA
    assert [(i["tk"], i["peso"]) for i in modelo["itens"]] == [("AAAA3", 1.0)]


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
    assert painel["benchmark"][0]["selic"] is None
    assert painel["qualidade"][0]["roic"] is None
    linhas = rota["tabela"]["linhas"]
    assert [ln["Ticker"] for ln in linhas] == ["AAAA3"]
    assert linhas[0][rv.COL_MARGEM] == pytest.approx(40.0)
    assert [c["chave"] for c in rota["tabela"]["colunas"]] == [
        "Ticker", "Nota da rota", rv.COL_MARGEM, "Folga de solvência", "Por quê"]
    assert rota["tabela"]["colunas"][1]["ajuda"] == rv.AJUDA["Nota da rota"]
    assert rota["safra"].startswith("Safra 2026: **1** de 2")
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


def test_rodar_recusa_controle_invalido(geracao_falsa):
    r = cliente.get(RODAR, params={"pb3_aporte": "abc"})
    assert r.status_code == 422 and geracao_falsa["preparar"] == 0


def test_rodar_nao_grava_a_rodada(geracao_falsa, monkeypatch):
    def _proibido(*_a, **_k):
        raise AssertionError("a web não grava a rodada")
    monkeypatch.setattr("core.b3_validation.persist_validation_run", _proibido,
                        raising=False)
    assert cliente.get(RODAR).json()["erro"] is None


# ── Carteira nota + fatores (a segunda estratégia do seletor) ──


def test_rodar_monta_a_nota_fatores(geracao_falsa):
    out = cliente.get(RODAR).json()
    s = out["nota_fatores"]
    assert s["titulo"] == nft.TITULO and s["legenda"] == nft.LEGENDA
    assert s["avisos"] == []
    assert s["cartoes"] == [] and s["acumulado"] is None and s["vazio"] is None
    assert [c["chave"] for c in s["tabela"]["colunas"]] == ["Ticker", *nft.AJUDA]
    assert s["tabela"]["colunas"][1]["ajuda"] == nft.AJUDA["Sinal"]
    linhas = s["tabela"]["linhas"]
    assert [ln["Ticker"] for ln in linhas] == ["AAAA3"]
    assert linhas[0]["Sinal"] == pytest.approx(80.0)
    assert linhas[0]["Volatilidade mensal (%)"] == pytest.approx(6.0)
    assert s["safra"].startswith("Safra 2026, formada em 30/04/2026")
    assert s["previa"] is None
    assert any(d.startswith("Cobertura dos dados: nota em 2") for d in out["detalhes"])
    # O mesmo perfil da rota de valor: o que o painel reconhece nos controles.
    assert geracao_falsa["perfil_nf"] == geracao_falsa["perfil"]


def test_rodar_nota_fatores_com_medicao(geracao_falsa, monkeypatch):
    dados = {"perfil": "outro", "safras": [2023, 2024], "janela": "2023–2024",
             "nota_fatores": {"vs_equal_weight": {"media": 0.012, "ic95": [0.001, 0.02]}},
             "comparacoes": {}, "fora_da_regra": ["x"], "custos": {"cobrado": "0,1%"},
             "versao_medicao": "t", "medido_em": "2026-05-01T00:00:00"}
    monkeypatch.setattr("core.b3_oos_carteira.carregar", lambda *_a, **_k: dados)
    monkeypatch.setattr("core.b3_oos_carteira.vencida", lambda *_a, **_k: [])
    s = cliente.get(RODAR).json()["nota_fatores"]
    assert [c["titulo"] for c in s["cartoes"]] == [
        "Nota + fatores vs. pesos iguais", "Só a nota, tirando 30%", "Líder de cada segmento"]
    assert s["cartoes"][0]["valor"] == "+1,2 pp" and s["cartoes"][0]["positivo"] is True
    assert "rodape" not in s and "leitura" not in s
    assert not any("perfil “outro”" in a for a in s["avisos"])


def test_rodar_nota_fatores_que_quebra_so_some(geracao_falsa, monkeypatch):
    def _quebra(*_a, **_k):
        raise KeyError("x")
    monkeypatch.setattr(nft, "formar_hoje", _quebra)
    out = cliente.get(RODAR).json()
    assert out["erro"] is None and out["rota_valor"]["tabela"] is not None
    assert out["nota_fatores"]["tabela"] is None and out["nota_fatores"]["vazio"]
    assert "Nota + fatores: KeyError." in out["detalhes"]


@pytest.mark.parametrize("estado, esperado", [
    (None, nft.SEM_LISTA),
    ({"tabela": pd.DataFrame()}, nft.SEM_UNIVERSO),
])
def test_rodar_nota_fatores_vazia(geracao_falsa, monkeypatch, estado, esperado):
    monkeypatch.setattr(nft, "formar_hoje", lambda *_a, **_k: estado)
    assert cliente.get(RODAR).json()["nota_fatores"]["vazio"] == esperado


def test_textos_trazem_as_estrategias():
    t = cliente.get(URL).json()["textos"]
    assert [e["chave"] for e in t["estrategias"]] == list(nft.ESTRATEGIAS)
    assert "estrategia_legado" not in t  # a Líder também roda na web
    assert "legado" not in t["nota_streamlit"] and "Streamlit" not in t["nota_streamlit"]
    assert t["ajuda_estrategia"] == nft.AJUDA_ESTRATEGIA


def test_spec_traz_a_comparacao_das_tres_estrategias(monkeypatch):
    import core.b3_veredito_estrategias as ve

    esperado = ve.carregar_quadro()
    assert cliente.get(URL).json()["comparacao"] == esperado
    monkeypatch.setattr(ve, "carregar_quadro", lambda: None)
    assert cliente.get(URL).json()["comparacao"] is None


def test_textos_nao_dizem_que_so_a_lider_pode_ser_salva():
    # As três estratégias têm o botão de salvar.
    assert "é a que pode ser salva" not in nft.AJUDA_ESTRATEGIA
