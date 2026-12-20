"""Login da web (api/sessao.py): mesma conta e senha do Streamlit, só o dono.

Contas sintéticas; ``authenticate`` e ``session_valid`` simulados, sem banco.
"""
from __future__ import annotations

import re

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from api import main, seguranca_escrita, sessao
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN, exigir_token
from core import user_accounts
from core.config import settings

pytestmark = pytest.mark.sessao_real

DONO = "00000000-0000-4000-8000-00000000d0e0"
OUTRO = "00000000-0000-4000-8000-0000000000aa"
SENHA = "senha-sintetica-123"


def _usuario(uid=DONO, *, validade=12 * 3600):
    return {"id": uid, "name": "TITULAR TESTE", "email": "titular@exemplo.test",
            "banco": "principal", "credential_version": "v1",
            "expires_at": sessao._agora() + validade}


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.setattr(sessao, "_sessoes", {})
    monkeypatch.setattr(sessao, "_falhas", sessao.deque())
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(user_accounts, "session_valid", lambda u: True)


@pytest.fixture
def contas(monkeypatch):
    """authenticate sintético: e-mail do dono ou de outro titular, senha fixa."""
    chamadas = []

    def authenticate(email, senha):
        chamadas.append(email)
        if senha != SENHA:
            return None
        if email == "titular@exemplo.test":
            return _usuario()
        if email == "outro@exemplo.test":
            return _usuario(OUTRO)
        return None

    monkeypatch.setattr(user_accounts, "authenticate", authenticate)
    return chamadas


def _cliente(base="http://127.0.0.1"):
    return TestClient(app, base_url=base)


def _entrar(cliente, email="titular@exemplo.test", senha=SENHA):
    return cliente.post("/api/sessao/entrar", json={"email": email, "senha": senha})


# -- a tranca ------------------------------------------------------------------

def test_sem_login_toda_rota_da_api_leva_401_menos_saude_e_sessao():
    c = _cliente()
    assert c.get("/api/saude").json() == {"ok": True}
    assert c.get("/api/sessao").json() == {"logado": False, "nome": None}
    for rota in ("/api/dashboard", "/api/chat/token", "/api/configuracoes/geral"):
        r = c.get(rota)
        assert r.status_code == 401, rota
        assert r.json() == {"detail": sessao.ENTRE_DE_NOVO}
    r = c.post("/api/chat/carteira/geral/limpar", json={}, headers={CABECALHO: TOKEN})
    assert r.status_code == 401


def test_toda_rota_exige_sessao_e_toda_escrita_o_token():
    """Rota nova nasce trancada: o main põe a sessão em todo roteador da lista."""
    livres = {("GET", "/api/saude"), ("GET", "/api/sessao"), ("POST", "/api/sessao/entrar")}
    vistas = set()
    # O FastAPI 0.165 inclui os roteadores sob demanda: ``app.routes`` só mostra
    # os embrulhos; ``iter_route_contexts`` dá cada rota com as travas herdadas.
    for rota in iter_route_contexts(app.routes):
        caminho = rota.path or ""
        if not caminho.startswith("/api") or not hasattr(rota, "dependant"):
            continue
        chamadas = [d.call for d in rota.dependant.dependencies]
        for metodo in set(rota.methods or ()) - {"HEAD", "OPTIONS"}:
            vistas.add((metodo, caminho))
            if (metodo, caminho) in livres:
                continue
            assert sessao.exigir_sessao in chamadas, caminho
            if metodo == "POST":
                assert exigir_token in chamadas, caminho
    assert livres <= vistas
    assert len(vistas) > 100  # o passeio enxergou as rotas das telas
    assert sessao.router not in main.ROTEADORES


# -- entrar ---------------------------------------------------------------------

def test_dono_entra_e_a_sessao_abre_as_rotas(contas):
    c = _cliente()
    r = _entrar(c)
    assert r.status_code == 200
    assert r.json() == {"logado": True, "nome": "TITULAR TESTE"}
    assert c.get("/api/sessao").json() == {"logado": True, "nome": "TITULAR TESTE"}
    token = c.get("/api/chat/token")
    assert token.status_code == 200
    assert token.json()["token"] == TOKEN


def test_cookie_e_httponly_strict_e_sem_secure_no_computador(contas):
    local = _entrar(_cliente()).headers["set-cookie"].lower()
    assert "httponly" in local and "samesite=strict" in local and "path=/" in local
    assert "secure" not in local
    idade = int(re.search(r"max-age=(\d+)", local).group(1))
    assert 12 * 3600 - 5 <= idade <= 12 * 3600


@pytest.mark.parametrize("email,senha", [
    ("titular@exemplo.test", "errada"),
    ("ninguem@exemplo.test", SENHA),
    ("outro@exemplo.test", SENHA),  # conta que existe, mas não é a do dono
])
def test_credencial_errada_ou_outra_conta_leva_a_mesma_resposta(contas, email, senha):
    c = _cliente()
    r = _entrar(c, email, senha)
    assert r.status_code == 401
    assert r.json() == {"detail": sessao.CREDENCIAIS_INVALIDAS}
    assert "set-cookie" not in r.headers
    assert c.get("/api/dashboard").status_code == 401


def test_sem_dono_configurado_ninguem_entra(contas, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert _entrar(_cliente()).status_code == 401


def test_banco_de_contas_fora_vira_503_sem_detalhe(monkeypatch):
    def quebra(email, senha):
        raise RuntimeError("postgres-detalhe-que-nao-pode-vazar")
    monkeypatch.setattr(user_accounts, "authenticate", quebra)
    r = _entrar(_cliente())
    assert r.status_code == 503
    assert r.json() == {"detail": sessao.CONTAS_FORA}
    assert "postgres" not in r.text


@pytest.mark.parametrize("corpo", [
    {"email": "titular@exemplo.test"},
    {"email": "titular@exemplo.test", "senha": ""},
    {"email": "", "senha": SENHA},
    {"email": "titular@exemplo.test", "senha": SENHA, "admin": True},
])
def test_corpo_torto_leva_422_sem_chamar_as_contas(contas, corpo):
    r = _cliente().post("/api/sessao/entrar", json=corpo)
    assert r.status_code == 422
    assert contas == []


def test_formulario_de_outro_site_nao_entra(contas):
    r = _cliente().post("/api/sessao/entrar", content=f"email=titular@exemplo.test&senha={SENHA}",
                        headers={"Content-Type": "text/plain"})
    assert r.status_code in (415, 422)
    assert contas == []


def test_muitas_falhas_seguidas_travam_por_um_minuto(contas, monkeypatch):
    agora = [1_000_000.0]
    monkeypatch.setattr(sessao, "_agora", lambda: agora[0])
    c = _cliente()
    for _ in range(sessao.MAX_FALHAS_NA_JANELA):
        assert _entrar(c, senha="errada").status_code == 401
    r = _entrar(c)
    assert r.status_code == 429
    assert r.json() == {"detail": sessao.MUITAS_TENTATIVAS}
    agora[0] += sessao.JANELA_FALHAS + 1
    assert _entrar(c).status_code == 200


def test_guarda_no_maximo_vinte_sessoes(contas):
    clientes = [_cliente() for _ in range(sessao.MAX_SESSOES + 3)]
    for c in clientes:
        assert _entrar(c).status_code == 200
    assert len(sessao._sessoes) == sessao.MAX_SESSOES
    assert clientes[0].get("/api/sessao").json()["logado"] is False
    assert clientes[-1].get("/api/sessao").json()["logado"] is True


# -- validade -------------------------------------------------------------------

def test_sessao_vence_em_12_horas(contas, monkeypatch):
    agora = [sessao._agora()]
    monkeypatch.setattr(sessao, "_agora", lambda: agora[0])
    c = _cliente()
    _entrar(c)
    agora[0] += 12 * 3600 + 1
    assert c.get("/api/dashboard").status_code == 401
    assert sessao._sessoes == {}


def test_senha_trocada_derruba_a_sessao_na_conferencia(contas, monkeypatch):
    agora = [sessao._agora()]
    monkeypatch.setattr(sessao, "_agora", lambda: agora[0])
    c = _cliente()
    _entrar(c)
    conferidas = []
    monkeypatch.setattr(user_accounts, "session_valid", lambda u: conferidas.append(u["id"]) or False)
    agora[0] += sessao.REVALIDAR_A_CADA - 1
    assert c.get("/api/sessao").json()["logado"] is True
    assert conferidas == []  # antes de 5 min não vai ao banco
    agora[0] += 2
    assert c.get("/api/sessao").json()["logado"] is False
    assert conferidas == [DONO]


def test_banco_fora_na_conferencia_mantem_a_sessao_ate_vencer(contas, monkeypatch):
    agora = [sessao._agora()]
    monkeypatch.setattr(sessao, "_agora", lambda: agora[0])
    c = _cliente()
    _entrar(c)

    tentativas = []

    def quebra(u):
        tentativas.append(agora[0])
        raise RuntimeError("fora")
    monkeypatch.setattr(user_accounts, "session_valid", quebra)
    agora[0] += sessao.REVALIDAR_A_CADA + 1
    assert c.get("/api/sessao").json()["logado"] is True
    # Banco fora não vira uma consulta por pedido: a próxima espera o intervalo curto.
    assert c.get("/api/sessao").json()["logado"] is True
    assert c.get("/api/dashboard").status_code != 401
    assert len(tentativas) == 1
    agora[0] += sessao.REPETIR_APOS_FALHA
    assert c.get("/api/sessao").json()["logado"] is True
    assert len(tentativas) == 2
    agora[0] += 12 * 3600
    assert c.get("/api/sessao").json()["logado"] is False


def test_banco_de_volta_retoma_o_intervalo_normal(contas, monkeypatch):
    agora = [sessao._agora()]
    monkeypatch.setattr(sessao, "_agora", lambda: agora[0])
    c = _cliente()
    _entrar(c)
    respostas = [None, True]
    conferidas = []

    def responde(u):
        conferidas.append(agora[0])
        r = respostas.pop(0)
        if r is None:
            raise RuntimeError("fora")
        return r
    monkeypatch.setattr(user_accounts, "session_valid", responde)
    agora[0] += sessao.REVALIDAR_A_CADA
    assert c.get("/api/sessao").json()["logado"] is True
    agora[0] += sessao.REPETIR_APOS_FALHA
    assert c.get("/api/sessao").json()["logado"] is True
    agora[0] += sessao.REVALIDAR_A_CADA - 1
    assert c.get("/api/sessao").json()["logado"] is True
    assert len(conferidas) == 2


def test_cookie_inventado_nao_entra():
    c = _cliente()
    c.cookies.set(sessao.COOKIE, "inventado")
    assert c.get("/api/dashboard").status_code == 401


# -- sair -----------------------------------------------------------------------

def test_sair_exige_o_token_e_encerra_a_sessao(contas):
    c = _cliente()
    _entrar(c)
    assert c.post("/api/sessao/sair", json={}).status_code == 403
    r = c.post("/api/sessao/sair", json={}, headers={CABECALHO: TOKEN})
    assert r.status_code == 200
    assert r.json() == {"logado": False, "nome": None}
    assert sessao._sessoes == {}
    assert c.get("/api/dashboard").status_code == 401


# -- host público --------------------------------------------------------------

def test_host_publico_vem_do_env_e_valor_torto_e_ignorado(monkeypatch):
    var = seguranca_escrita.VARIAVEL_HOST_PUBLICO
    monkeypatch.delenv(var, raising=False)
    assert seguranca_escrita.hosts_permitidos() == ["127.0.0.1", "localhost"]
    monkeypatch.setenv(var, " App4.Exemplo.test ")
    assert seguranca_escrita.hosts_permitidos() == ["127.0.0.1", "localhost", "app4.exemplo.test"]
    for torto in ("*", "*.exemplo.test", "exemplo", "app4.exemplo.test:443", "http://app4.exemplo.test"):
        monkeypatch.setenv(var, torto)
        assert seguranca_escrita.hosts_permitidos() == ["127.0.0.1", "localhost"], torto


def test_cookie_seguro_fora_do_computador():
    class _Pedido:
        def __init__(self, host, esquema="http"):
            self.headers = {"host": host}
            self.url = type("U", (), {"scheme": esquema})()
    assert sessao._cookie_seguro(_Pedido("127.0.0.1:8000")) is False
    assert sessao._cookie_seguro(_Pedido("localhost:5173")) is False
    assert sessao._cookie_seguro(_Pedido("app4.exemplo.test")) is True
    assert sessao._cookie_seguro(_Pedido("127.0.0.1", "https")) is True
