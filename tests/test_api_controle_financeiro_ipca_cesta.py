"""Criação da cesta do IPCA Pessoal v2 na API web.

Dado sintético; repositório simulado. Confere que a API usa as MESMAS funções de
``core/ipca_pessoal_v2/criacao.py`` que a tela Streamlit, grava como o dono de
settings, nunca repassa o texto de um erro e que a rota exige o token e recusa
campo a mais.
"""
from __future__ import annotations

import inspect
import re
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import api.controle_financeiro_ipca as ipca
import api.identidade as identidade
import api.telas.controle_financeiro_ipca as rotas
import views.controle_ipca_pessoal_v2 as view
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.config import settings
from core.ipca_pessoal_v2 import criacao
from core.ipca_pessoal_v2.repositorio import ResultadoPersistencia
from core.user_context import require_user
from tests.test_ipca_pessoal_v2_painel import _catalogo

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "44444444-4444-4444-4444-444444444444"
BASE = "/api/configuracoes/controle-financeiro/ipca-v2"
OUT = date(2026, 10, 1)


def _cat():
    return _catalogo((OUT, "0,35", "0,10", "0,20"))


# -- regras comuns (core) --------------------------------------------------------

def test_base_e_a_ultima_competencia_e_folhas_vao_ao_grupo():
    cat = _catalogo((date(2026, 9, 1), "0,1", "0,1", "0,1"), (OUT, "0,35", "0,10", "0,20"))
    assert criacao.competencia_base(cat) == OUT
    grupos = criacao.folhas_por_grupo(cat, OUT)
    assert [(nome, [f.codigo for f in folhas]) for nome, folhas in grupos] == [
        ("Grupo", ["104", "105"])]


def test_inicio_vigencia_respeita_base_e_dia_da_criacao():
    assert criacao.inicio_vigencia(OUT, datetime(2026, 10, 20, tzinfo=timezone.utc)) == date(2026, 11, 1)
    assert criacao.inicio_vigencia(OUT, datetime(2026, 12, 14, tzinfo=timezone.utc)) == date(2027, 1, 1)
    assert criacao.somar_meses(date(2026, 12, 1), 1) == date(2027, 1, 1)


def test_montar_cesta_normaliza_e_descarta_zero():
    snap = criacao.montar_cesta(_cat(), {"104": 0.3, "105": 0.1, "999": 0},
                                datetime(2026, 12, 14, tzinfo=timezone.utc))
    assert set(snap.pesos) == {"104", "105"}
    assert sum(snap.pesos.values()) == 1
    assert float(snap.pesos["104"]) == pytest.approx(0.75)
    assert snap.base == OUT and snap.valid_from == date(2027, 1, 1)


@pytest.mark.parametrize("pesos,msg", [
    ({}, criacao.MSG_SEM_PESO),
    ({"104": 0}, criacao.MSG_SEM_PESO),
    ({"103": 1.0}, criacao.MSG_FORA_DO_CATALOGO),
])
def test_montar_cesta_recusa(pesos, msg):
    with pytest.raises(criacao.CestaInvalida, match=re.escape(msg)):
        criacao.montar_cesta(_cat(), pesos, datetime(2026, 12, 14, tzinfo=timezone.utc))


def test_streamlit_usa_as_mesmas_funcoes():
    fonte = inspect.getsource(view)
    for nome in ("competencia_base", "folhas_por_grupo", "montar_cesta", "repositorio_de_gravacao"):
        assert f"criacao.{nome}" in fonte


# -- lógica da API ---------------------------------------------------------------

class RepoFalso:
    def __init__(self, resultado=None, erro=None):
        self.resultado = resultado or ResultadoPersistencia("remoto", True, "a" * 64)
        self.erro = erro
        self.chamadas: list = []

    def salvar(self, user_id, snap):
        self.chamadas.append((require_user(), user_id, snap))
        if self.erro:
            raise self.erro
        return self.resultado


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "MOCK_MODE", False)
    monkeypatch.setattr(identidade, "ESTADO", {})
    monkeypatch.setattr(ipca, "catalogo_publicado_estrito", _cat)


@pytest.fixture
def repo(monkeypatch):
    r = RepoFalso()
    monkeypatch.setattr(criacao, "repositorio_de_gravacao", lambda: r)
    return r


def test_opcoes_agrupam_como_o_streamlit():
    r = ipca.montar_opcoes()
    assert r == {
        "grupos": [{"nome": "Grupo", "subitens": [
            {"codigo": "104", "nome": r["grupos"][0]["subitens"][0]["nome"]},
            {"codigo": "105", "nome": r["grupos"][0]["subitens"][1]["nome"]},
        ]}],
        "n_subitens": 2,
        "mensagem_vazia": None,
        "tolerancia_soma": criacao.TOLERANCIA_SOMA,
        "gravacao_desligada": None,
    }


def test_opcoes_em_modo_mock_avisam(monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    assert ipca.montar_opcoes()["gravacao_desligada"] == ipca.MSG_MOCK


def test_criar_grava_como_o_dono(repo):
    r = ipca.criar_cesta({"104": 0.6, "105": 0.4})
    assert r == {"ok": True, "mensagem": ipca.MSG_CRIADA.format(destino="remoto", inicio_hash="a" * 16)}
    (uid_ctx, uid, snap), = repo.chamadas
    assert uid_ctx == DONO and str(uid) == DONO
    assert set(snap.pesos) == {"104", "105"}


def test_cesta_que_ja_existia(repo):
    repo.resultado = ResultadoPersistencia("local", False, "b" * 64)
    assert ipca.criar_cesta({"104": 1}) == {"ok": True, "mensagem": "Cesta já existia (local)."}


def test_destino_desconhecido_nao_vai_a_tela(repo):
    repo.resultado = ResultadoPersistencia("<script>", True, "c" * 64)
    assert ipca.criar_cesta({"104": 1})["mensagem"].startswith("Cesta criada (?).")


def test_modo_mock_nao_grava(repo, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    assert ipca.criar_cesta({"104": 1}) == {"ok": False, "mensagem": ipca.MSG_MOCK}
    assert repo.chamadas == []


def test_sem_banco(monkeypatch):
    monkeypatch.setattr(criacao, "repositorio_de_gravacao", lambda: None)
    assert ipca.criar_cesta({"104": 1}) == {"ok": False, "mensagem": ipca.MSG_SEM_BANCO}


def test_falha_ao_gravar_nao_vaza_o_detalhe(repo):
    repo.erro = RuntimeError("segredo-do-banco")
    r = ipca.criar_cesta({"104": 1})
    assert r == {"ok": False, "mensagem": ipca.MSG_FALHA}
    assert "segredo" not in str(r)


def test_recusa_de_negocio_vira_pedido_invalido(repo):
    with pytest.raises(ipca.PedidoInvalido, match="pelo menos um subitem"):
        ipca.criar_cesta({"104": 0})
    assert repo.chamadas == []


def test_api_nao_repassa_texto_de_excecao():
    fonte = inspect.getsource(ipca.criar_cesta)
    assert "str(exc)" in fonte  # só a CestaInvalida, de mensagem fixa
    assert fonte.count("str(exc)") == 1
    assert "except criacao.CestaInvalida as exc:\n        raise PedidoInvalido(str(exc))" in fonte


# -- HTTP ------------------------------------------------------------------------

def test_get_opcoes():
    r = cliente.get(f"{BASE}/opcoes")
    assert r.status_code == 200
    assert r.json()["n_subitens"] == 2


def test_catalogo_indisponivel_responde_503(monkeypatch):
    def quebra():
        raise OSError("caminho-secreto")
    monkeypatch.setattr(ipca, "catalogo_publicado_estrito", quebra)
    r = cliente.get(f"{BASE}/opcoes")
    assert r.status_code == 503
    assert "caminho-secreto" not in r.text


def test_post_cria(repo):
    r = cliente.post(f"{BASE}/cesta", json={"pesos": {"104": 0.6, "105": 0.4}}, headers=COM_TOKEN)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert len(repo.chamadas) == 1


def test_post_recusa_de_negocio_e_422(repo):
    r = cliente.post(f"{BASE}/cesta", json={"pesos": {"103": 1}}, headers=COM_TOKEN)
    assert r.status_code == 422
    assert r.json()["detail"] == criacao.MSG_FORA_DO_CATALOGO


def test_post_exige_token(repo):
    r = cliente.post(f"{BASE}/cesta", json={"pesos": {"104": 1}})
    assert r.status_code == 403
    assert repo.chamadas == []


@pytest.mark.parametrize("corpo", [
    {"pesos": {"104": 1}, "user_id": "55555555-5555-5555-5555-555555555555"},
    {"pesos": {"10a": 1}},
    {"pesos": {"104": 1.5}},
    {"pesos": {"104": -0.1}},
    {"pesos": {"1" * 17: 0.5}},
    {"pesos": {str(i): 0.001 for i in range(601)}},
])
def test_post_corpo_invalido_e_422(repo, corpo):
    r = cliente.post(f"{BASE}/cesta", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert repo.chamadas == []


@pytest.mark.parametrize("valor", [float("nan"), float("inf")])
def test_peso_nao_finito_e_recusado(valor):
    with pytest.raises(ValidationError):
        rotas.NovaCesta.model_validate({"pesos": {"104": valor}})


def test_sem_dono_responde_503(repo, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.post(f"{BASE}/cesta", json={"pesos": {"104": 1}}, headers=COM_TOKEN)
    assert r.status_code == 503
    assert repo.chamadas == []


# -- cesta por grupos do IPCA (peso real dos gastos) -------------------------------

from core.ipca_pessoal_v2 import cesta_por_grupos as cg  # noqa: E402

HOJE_G = date(2026, 12, 21)


def _lanc(cat, valor, mes=(2026, 6), tipo="expense"):
    return {"categoria": cat, "valor": valor, "tipo": tipo, "account_type": "checking",
            "source": "manual", "conta_id": "cc", "vencimento": date(*mes, 10)}


@pytest.fixture
def gastos(monkeypatch):
    linhas = [_lanc("Mercado", -300), _lanc("Pagamento de Cartão", -50, tipo="transfer")]
    chamadas = []

    def ler(user_id, inicio, fim):
        chamadas.append((require_user(), inicio, fim))
        return linhas

    monkeypatch.setattr(cg, "ler_lancamentos", ler)
    monkeypatch.setattr(ipca, "_hoje", lambda: HOJE_G)
    return chamadas


def test_grupos_do_catalogo_sem_gasto_ficam_zerados(gastos):
    r = ipca.montar_grupos(HOJE_G)
    assert [g["nome"] for g in r["grupos"]] == cg.grupos_do_catalogo(_cat())
    assert r["janela"] == {"inicio": "2025-12-01", "fim": "2026-12-01"}
    assert gastos[0][0] == DONO  # leu como o dono
    assert {f["categoria"] for f in r["fora"]} == {"Pagamento de Cartão"}


def test_grupos_falha_na_leitura_nao_vaza(monkeypatch):
    def quebra(*a, **k):
        raise OSError("senha-do-banco")
    monkeypatch.setattr(cg, "ler_lancamentos", quebra)
    r = cliente.get(f"{BASE}/grupos")
    assert r.status_code == 503 and "senha" not in r.text


def test_post_cesta_grupos_recusa_sem_token_e_campo_a_mais(gastos):
    assert cliente.post(f"{BASE}/cesta-grupos", json={"grupos": ["Grupo"]}).status_code in (401, 403)
    r = cliente.post(f"{BASE}/cesta-grupos", json={"grupos": ["Grupo"], "x": 1}, headers=COM_TOKEN)
    assert r.status_code == 422
    r = cliente.post(f"{BASE}/cesta-grupos", json={"grupos": []}, headers=COM_TOKEN)
    assert r.status_code == 422


def test_post_cesta_grupo_inexistente_vira_422(gastos, repo):
    r = cliente.post(f"{BASE}/cesta-grupos", json={"grupos": ["Inventado"]}, headers=COM_TOKEN)
    assert r.status_code == 422 and repo.chamadas == []


# -- retrospectiva: sua inflação nos últimos 12 meses ---------------------------------

def _cat_retro():
    from decimal import Decimal

    from core.ipca_pessoal_v2.catalogo import CatalogoIpca, ItemCatalogo
    itens = {}
    for k in range(12):  # 11/2025 a 10/2026
        mes = date(2025 + (10 + k) // 12, (10 + k) % 12 + 1, 1)
        itens[(mes, "7169")] = ItemCatalogo("7169", "Índice geral", None, "indice_geral", Decimal(100), Decimal("1"), mes)
        itens[(mes, "1")] = ItemCatalogo("1", "Educação", "7169", "grupo", Decimal(50), Decimal("2"), mes)
    return CatalogoIpca(itens=itens)


@pytest.fixture
def gastos_retro(monkeypatch):
    chamadas = []

    def ler(user_id, inicio, fim):
        chamadas.append(require_user())
        return [_lanc("Educação", -300)]

    monkeypatch.setattr(cg, "ler_lancamentos", ler)
    monkeypatch.setattr(ipca, "_catalogo", _cat_retro)
    monkeypatch.setattr(ipca, "_hoje", lambda: HOJE_G)
    return chamadas


def test_retrospectiva_com_gasto(gastos_retro):
    r = ipca.montar_retrospectiva(HOJE_G)
    assert r["estado"] == "ok" and r["aviso"]
    assert r["janela"] == {"inicio": "2025-11-01", "fim": "2026-10-01"}
    assert r["pessoal"] == pytest.approx(1.02 ** 12 - 1) and r["oficial"] == pytest.approx(1.01 ** 12 - 1)
    assert r["diferenca"] == pytest.approx(r["pessoal"] - r["oficial"])
    assert r["grupos"] == [{"nome": "Educação", "peso": 1.0, "variacao": pytest.approx(1.02 ** 12 - 1)}]
    assert r["serie"][-1]["pessoal"] == r["pessoal"]
    assert gastos_retro[0] == DONO  # leu como o dono


def test_retrospectiva_sem_gasto_avisa_e_nao_inventa(monkeypatch):
    monkeypatch.setattr(cg, "ler_lancamentos", lambda *a, **k: [])
    monkeypatch.setattr(ipca, "_catalogo", _cat_retro)
    r = ipca.montar_retrospectiva(HOJE_G)
    assert r["estado"] == "sem_gasto" and r["mensagem"] and "pessoal" not in r


def test_get_retrospectiva(gastos_retro):
    r = cliente.get(f"{BASE}/retrospectiva")
    assert r.status_code == 200 and r.json()["estado"] == "ok"


def test_retrospectiva_falha_na_leitura_nao_vaza(monkeypatch):
    def quebra(*a, **k):
        raise OSError("senha-do-banco")
    monkeypatch.setattr(cg, "ler_lancamentos", quebra)
    r = cliente.get(f"{BASE}/retrospectiva")
    assert r.status_code == 503 and "senha" not in r.text
