"""A previsão de uma modalidade não inclui outras carteiras nem respostas em cache."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api import progresso_portfolio as andamento
from api.main import app


@pytest.mark.parametrize("modo,rota", [
    ("us", "empresas-americanas/criacao"),
    ("liquidez", "fiis/carteira"),
    ("integrada", "fiis/carteira"),
    ("global", "portfolio-global"),
])
def test_acompanhamento_por_modalidade(monkeypatch, modo, rota):
    monkeypatch.setattr(andamento, "_duracoes", {})
    agora = 100
    monkeypatch.setattr(andamento, "monotonic", lambda: agora)
    chave = str(uuid4())
    cliente = TestClient(app, base_url="http://127.0.0.1")
    caminho = f"/api/{rota}/progresso/{chave}"
    with andamento.acompanhar(chave, modo, "Início") as p:
        assert cliente.get(caminho).json()["duracao_estimada"] is None
        agora += 30
        andamento.etapa("Montando")
        assert cliente.get(caminho).json()["etapa"] == "Montando"
        p.concluir()
    assert cliente.get(caminho).json() == {}
    with andamento.acompanhar(chave, modo, "Início") as p:
        andamento.etapa("Cache", cache=True)
        p.concluir()
    with andamento.acompanhar(chave, "b3", "Início") as p:
        assert p.previsao is None
    with pytest.raises(RuntimeError), andamento.acompanhar(chave, modo, "Início") as p:
        assert p.previsao == 30
        raise RuntimeError("falha de teste")
    assert cliente.get(caminho).json() == {}
