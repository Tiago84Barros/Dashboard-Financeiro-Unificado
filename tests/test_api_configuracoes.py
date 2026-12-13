"""API da ⚙️ Configurações: abas 🗺️ Mapa do App e 🎯 Grau de Confiança (só leitura)."""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.configuracoes_payload as payload  # noqa: E402
import api.main as main  # noqa: E402
from design import mapa_app  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")

_SINTETICO = {
    "nome": "App Teste",
    "explicacao": "Raiz.",
    "data_mapa": "01/12/2026",
    "campo_estranho": "fora",
    "filhos": [
        {"nome": "Tela A", "resumo": "Resumo A", "cor": 1, "grupo": "Grupo 1", "so_admin": False,
         "filhos": [
             {"nome": "Parte A1", "explicacao": "Folha.", "so_admin": True, "html": "<b>x</b>", "filhos": []},
             {"nome": "Parte A2", "filhos": [{"nome": "Parte A2a", "so_admin": True}]},
         ]},
        {"nome": "Bastidores", "bastidores": True, "cor": 9, "filhos": [{"nome": "Rotina"}]},
    ],
}


def _todos(no):
    yield no
    for f in no["filhos"]:
        yield from _todos(f)


def test_rota_devolve_a_arvore_com_os_numeros_do_cabecalho(monkeypatch):
    monkeypatch.setattr(payload, "dados_mapa", lambda: _SINTETICO)
    r = cliente.get("/api/configuracoes/mapa")
    assert r.status_code == 200
    d = r.json()
    assert d["data_mapa"] == "01/12/2026"
    assert d["numeros"] == {"telas": 1, "partes": 6, "so_admin": 2}
    raiz = d["raiz"]
    assert raiz["nome"] == "App Teste"
    assert [f["nome"] for f in raiz["filhos"]] == ["Tela A", "Bastidores"]
    assert raiz["filhos"][1]["bastidores"] is True
    a1 = raiz["filhos"][0]["filhos"][0]
    assert a1 == {"nome": "Parte A1", "explicacao": "Folha.", "so_admin": True, "bastidores": False, "filhos": []}


def test_so_os_campos_do_desenho_saem_da_api(monkeypatch):
    monkeypatch.setattr(payload, "dados_mapa", lambda: _SINTETICO)
    d = cliente.get("/api/configuracoes/mapa").json()
    permitidos = {"nome", "resumo", "explicacao", "so_admin", "bastidores", "cor", "grupo", "filhos"}
    for no in _todos(d["raiz"]):
        assert set(no) <= permitidos
        assert isinstance(no["so_admin"], bool) and isinstance(no["bastidores"], bool)


def test_le_o_mesmo_mapa_json_do_iframe_do_streamlit():
    """Sem mock: a árvore da API tem os mesmos nomes, na mesma ordem, do mapa.json."""
    d = cliente.get("/api/configuracoes/mapa").json()
    bruto = mapa_app.dados_mapa()

    def nomes(no):
        return [no["nome"], [nomes(f) for f in no.get("filhos") or []]]

    assert nomes(d["raiz"]) == nomes(bruto)
    assert d["data_mapa"] == bruto["data_mapa"]
    nos = list(_todos(d["raiz"]))
    assert d["numeros"]["partes"] == len(nos) - 1
    assert d["numeros"]["so_admin"] == sum(1 for n in nos if n["so_admin"])
    assert d["numeros"]["telas"] == sum(1 for f in bruto["filhos"] if not f.get("bastidores"))


def test_iframe_e_api_usam_o_mesmo_leitor():
    mapa_app._dados_embutidos.cache_clear()
    try:
        assert '"nome":"' + mapa_app.dados_mapa()["nome"] + '"' in mapa_app._dados_embutidos()
    finally:
        mapa_app._dados_embutidos.cache_clear()


def test_mapa_ilegivel_vira_503_com_a_fonte_nomeada(monkeypatch):
    def quebra():
        raise ValueError("json quebrado")
    monkeypatch.setattr(payload, "dados_mapa", quebra)
    r = cliente.get("/api/configuracoes/mapa")
    assert r.status_code == 503
    assert "Mapa do App indisponível (ValueError)" in r.json()["detail"]


def test_mapa_nao_aceita_escrita():
    assert cliente.post("/api/configuracoes/mapa", json={}).status_code == 405


# -- 🎯 Grau de Confiança ------------------------------------------------------

import ast  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

from core import confianca_snapshot  # noqa: E402
from core.confianca_secao import (  # noqa: E402
    FAIXA_ALTA,
    FAIXA_MEDIA,
    Componente,
    ConfiancaSecao,
    confianca_global,
    faixa_do_pct,
)

_AGORA = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def _secoes():
    return [
        ConfiancaSecao("Empresas B3", (
            Componente("Frescor", 90.0, 0.5, "Pregão de teste."),
            Componente("Integridade", None, 0.5, "não medido: tabela de teste ausente"),
        ), notas=("Nota de teste.",)),
        ConfiancaSecao("Seção Teste", (Componente("Cobertura", 40.0, 1.0, "LOJA TESTE"),)),
        ConfiancaSecao("Seção Vazia", (Componente("Algo", None, 1.0, "sem dado"),)),
    ]


def _rigor_json():
    """Como o rigor volta do JSON gravado: tupla vira lista."""
    return {
        "dimensoes": ["Pergunta 1", "Pergunta 2"],
        "motores": {
            "Motor A": {"Pergunta 1": [True, "ok"], "Pergunta 2": [False, "x" * 500]},
            "Motor B": {"Pergunta 1": None, "Pergunta 2": [None, "não apurada"]},
        },
    }


def _servir(monkeypatch, snap):
    monkeypatch.setattr(payload.confianca_snapshot, "carregar_ultimo", lambda: snap)
    monkeypatch.setattr(confianca_snapshot, "_agora", lambda: _AGORA)


def test_confianca_sem_medicao_devolve_estado_vazio(monkeypatch):
    _servir(monkeypatch, None)
    r = cliente.get("/api/configuracoes/confianca")
    assert r.status_code == 200
    d = r.json()
    assert d["medicao"] is None
    assert d["faixas"] == {"alta": FAIXA_ALTA, "media": FAIXA_MEDIA}
    assert d["validade_dias"] == confianca_snapshot.VALIDADE_DIAS
    assert d["sem_afirmacao"] == ["Configurações"]


def test_confianca_le_a_ultima_medicao_com_os_numeros_do_core(monkeypatch):
    secoes = _secoes()
    medido = _AGORA - timedelta(hours=3)
    _servir(monkeypatch, (secoes, _rigor_json(), medido))
    m = cliente.get("/api/configuracoes/confianca").json()["medicao"]
    assert m["medido_em"] == medido.isoformat()
    assert m["medido_em_texto"] == medido.astimezone().strftime("%d/%m/%Y %H:%M")
    assert m["idade"] == "ha 3 horas" and m["vencida"] is False
    assert (m["secoes_medidas"], m["secoes_total"]) == (2, 3)
    geral = confianca_global(secoes)
    assert m["geral"] == {"pct": pytest.approx(geral), "faixa": faixa_do_pct(geral)}
    assert m["contagem_faixas"] == {"Alta": 1, "Baixa": 1, "Nao medido": 1}

    b3, teste, vazia = m["secoes"]
    assert b3["pct"] == 90.0 and b3["faixa"] == "Alta" and b3["cobertura"] == 0.5
    # Não medido continua None: zero puniria uma falha que ninguém observou.
    assert b3["componentes"][1] == {"nome": "Integridade", "pct": None,
                                    "evidencia": "não medido: tabela de teste ausente"}
    assert b3["notas"] == ["Nota de teste."]
    assert b3["fora_da_nota"] == ["Carteira 20"]
    assert teste["faixa"] == "Baixa" and teste["fora_da_nota"] == []
    assert vazia["pct"] is None and vazia["faixa"] == "Nao medido" and vazia["cobertura"] == 0.0


def test_confianca_rigor_como_a_tabela_do_streamlit(monkeypatch):
    _servir(monkeypatch, (_secoes(), _rigor_json(), _AGORA))
    rigor = cliente.get("/api/configuracoes/confianca").json()["medicao"]["rigor"]
    assert rigor["dimensoes"] == ["Pergunta 1", "Pergunta 2"]
    a, b = rigor["motores"]["Motor A"], rigor["motores"]["Motor B"]
    assert a["Pergunta 1"] == {"ok": True, "detalhe": "ok"}
    assert a["Pergunta 2"]["ok"] is False
    assert len(a["Pergunta 2"]["detalhe"]) == 420 and a["Pergunta 2"]["detalhe"].endswith("…")
    assert b["Pergunta 1"] == {"ok": None, "detalhe": "não declarada"}
    assert b["Pergunta 2"] == {"ok": None, "detalhe": "não apurada"}


@pytest.mark.parametrize("rigor", [None, {}, {"dimensoes": [], "motores": {}}])
def test_confianca_sem_rigor_nao_monta_tabela(monkeypatch, rigor):
    _servir(monkeypatch, (_secoes(), rigor, _AGORA))
    assert cliente.get("/api/configuracoes/confianca").json()["medicao"]["rigor"] is None


def test_confianca_medicao_velha_vem_marcada(monkeypatch):
    _servir(monkeypatch, (_secoes(), None, _AGORA - timedelta(days=10)))
    m = cliente.get("/api/configuracoes/confianca").json()["medicao"]
    assert m["vencida"] is True and m["idade"] == "ha 10 dias"


def test_confianca_ida_e_volta_pelo_json_gravado(monkeypatch):
    """O caminho real: payload serializado como a tabela guarda, lido de volta."""
    bruto = confianca_snapshot.serializar(_secoes(), None)
    secoes, rigor = confianca_snapshot.desserializar(bruto)
    _servir(monkeypatch, (secoes, rigor, _AGORA))
    m = cliente.get("/api/configuracoes/confianca").json()["medicao"]
    assert [s["pct"] for s in m["secoes"]] == [90.0, 40.0, None]


def test_faixa_unica_para_secao_e_numero_geral():
    for p in (None, 0.0, FAIXA_MEDIA - 0.1, FAIXA_MEDIA, FAIXA_ALTA - 0.1, FAIXA_ALTA, 100.0):
        sec = ConfiancaSecao("S", (Componente("c", p, 1.0, ""),))
        assert sec.faixa == faixa_do_pct(p)


def test_api_da_confianca_nunca_remede_nem_grava():
    """Ler é o único caminho: medir e gravar seguem atrás do botão do Streamlit."""
    proibidos = {"gravar", "podar", "relatorio", "_medir_e_gravar", "comparacao_de_rigor"}
    raiz = Path(__file__).parents[1]
    for arquivo in ("api/configuracoes_payload.py", "api/telas/configuracoes.py"):
        arvore = ast.parse((raiz / arquivo).read_text(encoding="utf-8"))
        nomes = {n.id for n in ast.walk(arvore) if isinstance(n, ast.Name)}
        nomes |= {n.attr for n in ast.walk(arvore) if isinstance(n, ast.Attribute)}
        nomes |= {a.name for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not (nomes & proibidos), (arquivo, nomes & proibidos)
