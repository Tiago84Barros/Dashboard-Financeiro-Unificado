"""Rota HTTP da aba Inflação pessoal: o roteador entrega o que o montador monta.

O montador é trocado por um espião; aqui só se confere o que é do roteador
(caminho, 503, só leitura) e a ponta a ponta com dados sintéticos.
"""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.comum import TelaIndisponivel  # noqa: E402
from api.telas import controle_financeiro as tela  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")
ROTA = "/api/controle-financeiro/ipca-pessoal-v2"


def test_entrega_o_que_o_montador_monta_sem_argumentos(monkeypatch):
    vistas = []

    def espiao(*a, **k):
        vistas.append((a, k))
        return {"rota": "montar_ipca_pessoal_v2", "avisos": []}

    monkeypatch.setattr(tela, "montar_ipca_pessoal_v2", espiao)
    r = cliente.get(ROTA)
    assert r.status_code == 200 and r.json()["rota"] == "montar_ipca_pessoal_v2"
    assert vistas == [((), {})]


def test_fonte_fora_do_ar_vira_503_com_mensagem_fixa(monkeypatch):
    def quebra():
        raise TelaIndisponivel("Não foi possível carregar o Inflação pessoal.")

    monkeypatch.setattr(tela, "montar_ipca_pessoal_v2", quebra)
    r = cliente.get(ROTA)
    assert r.status_code == 503
    assert r.json() == {"detail": "Não foi possível carregar o Inflação pessoal."}


def test_so_leitura_post_put_delete_patch_dao_405(monkeypatch):
    monkeypatch.setattr(tela, "montar_ipca_pessoal_v2", lambda: {"avisos": []})
    for metodo in (cliente.post, cliente.put, cliente.delete, cliente.patch):
        assert metodo(ROTA).status_code == 405


def test_erro_inesperado_vira_500_sem_vazar_detalhe(monkeypatch):
    def quebra():
        raise RuntimeError("senha=segredo")

    monkeypatch.setattr(tela, "montar_ipca_pessoal_v2", quebra)
    r = cliente.get(ROTA)
    assert r.status_code == 500 and "segredo" not in r.text


def test_base_marca_ipca_pessoal_v2_como_disponivel(monkeypatch):
    import api.controle_financeiro_payload as cf

    monkeypatch.setattr(cf, "get_cashflow_mensal_estrito", lambda: [])
    secoes = {s["id"]: s["disponivel"] for s in cliente.get("/api/controle-financeiro/base").json()["secoes"]}
    assert secoes["ipca_pessoal_v2"] is True
    assert all(secoes.values())


def test_de_ponta_a_ponta_serializa_em_json(monkeypatch):
    from datetime import date

    import api.controle_financeiro_payload as cf
    from tests.test_ipca_pessoal_v2_painel import _catalogo, _snapshot

    base, jan = date(2021, 12, 1), date(2022, 1, 1)
    cat = _catalogo((base, "0,35", "0,10", "0,20"), (jan, "1,00", "2,00", "2,00"))
    monkeypatch.setattr(cf, "catalogo_publicado_estrito", lambda: cat)
    monkeypatch.setattr(cf, "cestas_do_dono_estrito", lambda _uid: [_snapshot(cat, base, jan)])
    monkeypatch.setattr(cf.settings, "MOCK_MODE", False)
    r = cliente.get(ROTA)
    assert r.status_code == 200
    j = r.json()
    assert j["estado"] == "ok" and j["janela"]["fim"] == "2022-01-01"
    assert j["kpis"]["oficial"]["valor"] == pytest.approx(0.01)


def test_catalogo_ausente_de_ponta_a_ponta_da_503(monkeypatch):
    import api.controle_financeiro_payload as cf

    def quebra():
        raise FileNotFoundError("senha=segredo")

    monkeypatch.setattr(cf, "catalogo_publicado_estrito", quebra)
    r = cliente.get(ROTA)
    assert r.status_code == 503 and "segredo" not in r.text
    assert r.json() == {"detail": cf.IPCA_V2_INDISPONIVEL}
