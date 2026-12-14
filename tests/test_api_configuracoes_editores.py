"""✏️ Editores de preço médio e de posição anterior ao extrato, na web.

A carteira, o resultado realizado e as duas tabelas de declaração são
simulados em memória, com dono e tickers sintéticos. Confere que as rotas
usam os MESMOS módulos do Streamlit (``core.precos_medios_manuais`` e
``core.posicao_anterior``), como o dono configurado; que a tela só grava ativo
que o Streamlit também ofereceria; que a recusa do core sai como 422; que
apagar pede confirmação; que toda rota POST exige o token e recusa campo a
mais; e que falha do banco sai em frase neutra.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import api.editores_investimentos as ed
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import posicao_anterior as core_pos
from core import precos_medios_manuais as core_pm
from core.config import settings

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "88888888-8888-8888-8888-888888888888"
BASE = "/api/configuracoes/investimentos"


class TabelaFalsa:
    """listar/salvar/remover em memória, com a mesma recusa do core."""

    def __init__(self, campos: tuple[str, ...]):
        self.campos = campos
        self.linhas: dict[str, dict[str, dict]] = {}
        self.chamadas: list[tuple] = []

    def listar(self, user_id, conn=None):
        return {tk: dict(d) for tk, d in self.linhas.get(user_id, {}).items()}

    def salvar(self, user_id, ticker, *valores):
        self.chamadas.append(("salvar", user_id, ticker, *valores))
        *numeros, nota = valores
        if not user_id or not ticker:
            raise ValueError("usuário e ticker são obrigatórios")
        for campo, v in zip(self.campos, numeros):
            if not v or float(v) <= 0:
                raise ValueError(f"o campo {campo} precisa ser maior que zero")
        linha = dict(zip(self.campos, (float(v) for v in numeros)))
        linha["nota"] = nota or ""
        self.linhas.setdefault(user_id, {})[ticker] = linha

    def remover(self, user_id, ticker):
        self.chamadas.append(("remover", user_id, ticker))
        return self.linhas.get(user_id, {}).pop(ticker, None) is not None


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def fontes(monkeypatch):
    pm = TabelaFalsa(("preco_medio",))
    pm.CUSTO_FONTE = core_pm.CUSTO_FONTE
    pm.ROTULO_CUSTO_FONTE = core_pm.ROTULO_CUSTO_FONTE
    pos = TabelaFalsa(("quantidade", "custo_total"))
    limpezas: list[int] = []
    carteira = {"data_source": "teste", "posicoes": [
        {"ticker": "AAAA3", "preco_medio": 10.0, "custo_fonte": "b3_negociacao"},
        {"ticker": "BBBB4", "preco_medio": 20.0, "custo_fonte": core_pm.CUSTO_FONTE},
    ]}
    realizado = {"sem_custo_por_ticker": {
        "CCCC11": {"qtd": 100.0, "valor": 1000.0, "primeira_venda": "2020-01-02"},
    }}
    monkeypatch.setattr(ed, "pm", pm)
    monkeypatch.setattr(ed, "pos_ant", pos)
    monkeypatch.setattr(ed, "get_carteira", lambda: carteira)
    monkeypatch.setattr(ed, "get_resultado_realizado", lambda: realizado)
    monkeypatch.setattr(ed, "_limpar_caches", lambda: limpezas.append(1))
    return {"pm": pm, "pos": pos, "carteira": carteira, "realizado": realizado,
            "limpezas": limpezas}


def test_usa_os_modulos_do_streamlit():
    assert ed.pm is core_pm
    assert ed.pos_ant is core_pos


# -- preço médio ---------------------------------------------------------------------

def test_preco_medio_lista_a_carteira_e_os_declarados(fontes):
    fontes["pm"].linhas[DONO] = {"BBBB4": {"preco_medio": 21.5, "nota": "notas de 2018"}}
    r = cliente.get(f"{BASE}/preco-medio")
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["titulo"] == ed.TITULO_PRECO_MEDIO + " · 1 ativo(s)"
    assert corpo["explicacao"] == ed.EXPLICACAO_PRECO_MEDIO
    assert [a["ticker"] for a in corpo["ativos"]] == ["AAAA3", "BBBB4"]
    aaaa, bbbb = corpo["ativos"]
    assert aaaa["fonte"] == core_pm.ROTULO_CUSTO_FONTE["b3_negociacao"]
    assert aaaa["declarado"] is None
    # Já declarado: nada de "Este ativo usa X como fonte".
    assert bbbb["fonte"] is None
    assert bbbb["declarado"] == {"preco_medio": 21.5, "nota": "notas de 2018"}
    assert corpo["declarados"] == [{"ticker": "BBBB4", "preco_medio": 21.5,
                                    "nota": "notas de 2018"}]


def test_preco_medio_sem_declaracao_tem_titulo_simples(fontes):
    assert cliente.get(f"{BASE}/preco-medio").json()["titulo"] == ed.TITULO_PRECO_MEDIO


def test_salvar_preco_medio_grava_como_o_dono_e_limpa_caches(fontes):
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": "AAAA3", "preco_medio": 12.34, "nota": "planilha"})
    assert r.status_code == 200, r.text
    assert r.json() == {"mensagem": "AAAA3: preço médio informado por você gravado."}
    assert fontes["pm"].chamadas == [("salvar", DONO, "AAAA3", 12.34, "planilha")]
    assert fontes["limpezas"] == [1]


def test_salvar_preco_medio_fora_da_carteira_e_recusado(fontes):
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": "ZZZZ9", "preco_medio": 5})
    assert r.status_code == 422
    assert r.json()["detail"] == ed.ATIVO_FORA
    assert fontes["pm"].chamadas == []


def test_salvar_preco_medio_zero_sai_com_a_frase_do_core(fontes):
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": "AAAA3", "preco_medio": 0})
    assert r.status_code == 422
    assert "maior que zero" in r.json()["detail"]
    assert fontes["limpezas"] == []


def test_apagar_preco_medio_pede_confirmacao_e_declaracao(fontes):
    fontes["pm"].linhas[DONO] = {"BBBB4": {"preco_medio": 21.5, "nota": ""}}
    sem = cliente.post(f"{BASE}/preco-medio/apagar", headers=COM_TOKEN, json={"ticker": "BBBB4"})
    assert sem.status_code == 422
    nada = cliente.post(f"{BASE}/preco-medio/apagar", headers=COM_TOKEN,
                        json={"ticker": "AAAA3", "confirmar": True})
    assert nada.status_code == 422
    assert nada.json()["detail"] == ed.SEM_DECLARACAO
    ok = cliente.post(f"{BASE}/preco-medio/apagar", headers=COM_TOKEN,
                      json={"ticker": "BBBB4", "confirmar": True})
    assert ok.status_code == 200, ok.text
    assert ok.json() == {"mensagem": "BBBB4: declaração apagada."}
    assert fontes["pm"].linhas[DONO] == {}


def test_carteira_com_erro_sai_em_frase_neutra(fontes, monkeypatch):
    monkeypatch.setattr(ed, "get_carteira", lambda: {"data_source": "error", "posicoes": []})
    r = cliente.get(f"{BASE}/preco-medio")
    assert r.status_code == 503
    assert r.json()["detail"] == ed.CARTEIRA_INDISPONIVEL


def test_falha_do_banco_ao_gravar_nao_vaza_detalhe(fontes, monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("senha=segredo host interno")
    monkeypatch.setattr(fontes["pm"], "salvar", quebra)
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": "AAAA3", "preco_medio": 1})
    assert r.status_code == 503
    assert r.json()["detail"] == ed.FALHA_SALVAR


# -- posição anterior ----------------------------------------------------------------

def test_posicao_anterior_sem_pendencia_nem_declaracao_vem_vazia(fontes):
    fontes["realizado"]["sem_custo_por_ticker"] = {}
    r = cliente.get(f"{BASE}/posicao-anterior")
    assert r.status_code == 200
    assert r.json() == {"bloco": None, "ativos": []}


def test_posicao_anterior_lista_pendentes_e_declarados(fontes):
    fontes["pos"].linhas[DONO] = {"DDDD3": {"quantidade": 10.0, "custo_total": 150.0,
                                            "nota": "IR 2019"}}
    corpo = cliente.get(f"{BASE}/posicao-anterior").json()
    assert corpo["bloco"]["titulo"].endswith("1 ativo sem custo")
    assert "aviso" not in corpo
    assert corpo["ativos"] == [
        {"ticker": "CCCC11", "quantidade_sugerida": 100.0, "declarado": None},
        {"ticker": "DDDD3", "quantidade_sugerida": None,
         "declarado": {"quantidade": 10.0, "custo_total": 150.0, "nota": "IR 2019"}},
    ]


@pytest.mark.parametrize("rota,corpo", [
    ("GET", None),
    ("POST", {"ticker": "CCCC11", "quantidade": 1, "custo_total": 10}),
])
def test_extrato_ilegivel_sai_como_indisponivel_e_nao_como_vazio(fontes, monkeypatch, rota, corpo):
    """O core devolve {"ganho": None, "motivo": ...} em vez de levantar."""
    monkeypatch.setattr(ed, "get_resultado_realizado", lambda: {
        "ganho": None, "motivo": "não foi possível ler o extrato de negociação da B3"})
    if rota == "GET":
        r = cliente.get(f"{BASE}/posicao-anterior")
    else:
        r = cliente.post(f"{BASE}/posicao-anterior/salvar", headers=COM_TOKEN, json=corpo)
    assert r.status_code == 503
    assert r.json()["detail"] == ed.REALIZADO_INDISPONIVEL
    assert "extrato" not in r.text
    assert fontes["pos"].chamadas == []


def test_salvar_posicao_anterior(fontes):
    r = cliente.post(f"{BASE}/posicao-anterior/salvar", headers=COM_TOKEN,
                     json={"ticker": "CCCC11", "quantidade": 100, "custo_total": 900,
                           "nota": "IR 2019"})
    assert r.status_code == 200, r.text
    assert r.json() == {"mensagem": "CCCC11: posição anterior ao extrato gravada."}
    assert fontes["pos"].chamadas == [("salvar", DONO, "CCCC11", 100.0, 900.0, "IR 2019")]
    assert fontes["limpezas"] == [1]


def test_salvar_posicao_de_ativo_fora_das_opcoes(fontes):
    r = cliente.post(f"{BASE}/posicao-anterior/salvar", headers=COM_TOKEN,
                     json={"ticker": "AAAA3", "quantidade": 1, "custo_total": 1})
    assert r.status_code == 422
    assert r.json()["detail"] == ed.ATIVO_FORA


def test_salvar_posicao_com_custo_zero_sai_com_a_frase_do_core(fontes):
    r = cliente.post(f"{BASE}/posicao-anterior/salvar", headers=COM_TOKEN,
                     json={"ticker": "CCCC11", "quantidade": 1, "custo_total": 0})
    assert r.status_code == 422
    assert "maior que zero" in r.json()["detail"]


def test_apagar_posicao_anterior(fontes):
    fontes["pos"].linhas[DONO] = {"DDDD3": {"quantidade": 10.0, "custo_total": 150.0,
                                            "nota": ""}}
    r = cliente.post(f"{BASE}/posicao-anterior/apagar", headers=COM_TOKEN,
                     json={"ticker": "DDDD3", "confirmar": True})
    assert r.status_code == 200, r.text
    assert fontes["pos"].chamadas == [("remover", DONO, "DDDD3")]


# -- guardas comuns ------------------------------------------------------------------

ROTAS_POST = [
    ("preco-medio/salvar", {"ticker": "AAAA3", "preco_medio": 1}),
    ("preco-medio/apagar", {"ticker": "AAAA3", "confirmar": True}),
    ("posicao-anterior/salvar", {"ticker": "CCCC11", "quantidade": 1, "custo_total": 1}),
    ("posicao-anterior/apagar", {"ticker": "CCCC11", "confirmar": True}),
]


@pytest.mark.parametrize(("rota", "corpo"), ROTAS_POST)
def test_post_exige_token(fontes, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo)
    assert r.status_code in (401, 403)
    assert fontes["pm"].chamadas == [] and fontes["pos"].chamadas == []


@pytest.mark.parametrize(("rota", "corpo"), ROTAS_POST)
def test_post_recusa_campo_a_mais(fontes, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", headers=COM_TOKEN,
                     json={**corpo, "user_id": "99999999-9999-9999-9999-999999999999"})
    assert r.status_code == 422
    assert fontes["pm"].chamadas == [] and fontes["pos"].chamadas == []


@pytest.mark.parametrize(("rota", "corpo"), ROTAS_POST)
def test_sem_dono_responde_503(fontes, monkeypatch, rota, corpo):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.post(f"{BASE}/{rota}", headers=COM_TOKEN, json=corpo)
    assert r.status_code == 503
    assert fontes["pm"].chamadas == [] and fontes["pos"].chamadas == []


@pytest.mark.parametrize("valor", ["NaN", "Infinity", 1e13])
def test_numero_absurdo_e_recusado(fontes, valor):
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": "AAAA3", "preco_medio": valor})
    assert r.status_code == 422
    assert fontes["pm"].chamadas == []


@pytest.mark.parametrize("ticker", ["AAAA3\nX", "", "A" * 61])
def test_ticker_com_controle_ou_tamanho_absurdo_e_recusado(fontes, ticker):
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": ticker, "preco_medio": 1})
    assert r.status_code == 422
    assert fontes["pm"].chamadas == []


def test_ticker_fora_das_opcoes_e_recusado_mesmo_com_forma_valida(fontes):
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": "AAAA3; DROP", "preco_medio": 1})
    assert r.status_code == 422
    assert r.json()["detail"] == ed.ATIVO_FORA
    assert fontes["pm"].chamadas == []


@pytest.mark.parametrize("ticker", ["USAA-B", "TESOURO IPCA+ 2029"])
def test_ticker_com_hifen_espaco_ou_mais_oferecido_pela_tela_grava(fontes, ticker):
    """A carteira aceita esses códigos; o editor que os oferece também grava e apaga."""
    fontes["carteira"]["posicoes"].append({"ticker": ticker, "preco_medio": 5.0})
    fontes["realizado"]["sem_custo_por_ticker"][ticker] = {"qtd": 1.0}
    assert ticker in [a["ticker"] for a in cliente.get(f"{BASE}/preco-medio").json()["ativos"]]
    r = cliente.post(f"{BASE}/preco-medio/salvar", headers=COM_TOKEN,
                     json={"ticker": ticker, "preco_medio": 6})
    assert r.status_code == 200, r.text
    r = cliente.post(f"{BASE}/preco-medio/apagar", headers=COM_TOKEN,
                     json={"ticker": ticker, "confirmar": True})
    assert r.status_code == 200, r.text
    r = cliente.post(f"{BASE}/posicao-anterior/salvar", headers=COM_TOKEN,
                     json={"ticker": ticker, "quantidade": 1, "custo_total": 10})
    assert r.status_code == 200, r.text
