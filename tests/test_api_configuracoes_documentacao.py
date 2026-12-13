"""API da ⚙️ Configurações: aba 📚 Documentação (só leitura).

O texto sai de ``core.documentacao_conteudo``, o mesmo que o Streamlit
desenha. Os testes conferem que a API não reescreve nada: mesma ordem de
abas, mesmo detalhe de cada etapa, mesmo HTML da Visão geral.
"""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.configuracoes_payload as payload  # noqa: E402
import api.main as main  # noqa: E402
from core import documentacao_conteudo as doc  # noqa: E402
from design import visao_geral_app  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")
_ROTA = "/api/configuracoes/documentacao"


def _corpo() -> dict:
    resp = cliente.get(_ROTA)
    assert resp.status_code == 200
    return resp.json()


def test_abas_saem_na_ordem_do_streamlit():
    corpo = _corpo()
    assert [a["rotulo"] for a in corpo["abas"]] == [r for r, _ in doc.ABAS]
    tipos = [a["tipo"] for a in corpo["abas"]]
    assert tipos[0] == "visao_geral" and tipos[-1] == "indicadores"
    assert tipos.count("fluxo") == len(doc.FLOWS)
    assert corpo["intro_fluxo"] == doc.INTRO_FLUXO


def test_cada_etapa_traz_o_mesmo_detalhe_do_streamlit():
    corpo = _corpo()
    fluxos = {a["fluxo"]["chave"]: a["fluxo"] for a in corpo["abas"] if a["tipo"] == "fluxo"}
    assert set(fluxos) == {f.key for f in doc.FLOWS}
    for flow in doc.FLOWS:
        fluxo = fluxos[flow.key]
        assert fluxo["titulo"] == flow.title and fluxo["subtitulo"] == flow.subtitle
        assert fluxo["notas"] == list(flow.notes)
        assert fluxo["padrao"] == flow.default
        assert [(e["id"], e["rotulo"]) for e in fluxo["etapas"]] == list(doc._flow_sequence(flow))
        for etapa in fluxo["etapas"]:
            no = flow.nodes[etapa["id"]]
            assert etapa["camada"] == no.layer
            assert etapa["detalhe"] == doc._generic_flow_detail(flow, no)


def test_dicionario_de_indicadores_completo():
    ind = _corpo()["indicadores"]
    assert ind["titulo"] == doc.INDICADORES_TITULO
    assert ind["intro"] == doc.INDICADORES_INTRO
    assert ind["nota_autores"] == doc.NOTA_AUTORES
    assert [i["indicador"] for i in ind["itens"]] == [i["Indicador"] for i in doc.INDICADORES]
    assert ind["grupos"][0] == "Todos"
    assert set(ind["grupos"][1:]) == {i["Grupo"] for i in doc.INDICADORES}
    assert [d["demonstracao"] for d in ind["demonstracoes"]] == [
        d["Demonstração"] for d in doc.DEMONSTRACOES]
    assert [(a["autor"], a["texto"]) for a in ind["autores"]] == list(doc.AUTORES)


def test_cada_grupo_tem_tom_proprio_da_paleta_web():
    """A cor de cada grupo no Streamlit vira um tom da web, sem dois grupos
    caírem no mesmo tom por engano."""
    ind = _corpo()["indicadores"]
    tom_por_grupo = {i["grupo"]: i["tom"] for i in ind["itens"]}
    assert len(set(tom_por_grupo.values())) == len(tom_por_grupo)
    assert set(tom_por_grupo.values()) <= {"positivo", "info", "alerta", "invest", "negativo"}


def test_grupo_sem_cor_cai_no_verde_do_streamlit(monkeypatch):
    monkeypatch.setattr(doc, "_GROUP_ACCENTS", {})
    assert payload._tom_do_grupo("Qualquer") == "positivo"


def test_visao_geral_e_o_mesmo_html_do_iframe_do_streamlit():
    for tema in ("dark", "light"):
        resp = cliente.get(f"{_ROTA}/visao-geral", params={"tema": tema})
        assert resp.status_code == 200
        corpo = resp.json()
        assert corpo["tema"] == tema
        assert corpo["html"] == visao_geral_app.pagina_html(tema)
        assert "<script" not in corpo["html"].lower()


@pytest.mark.parametrize("tema", ["azul", "escuro", "x" * 10])
def test_tema_fora_das_opcoes_vira_422(tema):
    resp = cliente.get(f"{_ROTA}/visao-geral", params={"tema": tema})
    assert resp.status_code == 422


def test_tema_longo_demais_vira_422():
    resp = cliente.get(f"{_ROTA}/visao-geral", params={"tema": "x" * 50})
    assert resp.status_code == 422


def test_visao_geral_ilegivel_vira_503_com_a_fonte_nomeada(monkeypatch):
    def _quebra(_tema):
        raise OSError("disco")
    monkeypatch.setattr(payload, "pagina_html", _quebra)
    resp = cliente.get(f"{_ROTA}/visao-geral", params={"tema": "dark"})
    assert resp.status_code == 503
    assert "como_funciona.html" in resp.json()["detail"]
    assert "disco" not in resp.json()["detail"]


def test_documentacao_nao_aceita_escrita():
    for metodo in ("post", "put", "delete"):
        assert getattr(cliente, metodo)(_ROTA).status_code == 405
        assert getattr(cliente, metodo)(f"{_ROTA}/visao-geral").status_code == 405


def test_api_nao_importa_a_tela_do_streamlit():
    """A API lê o core; ``views.documentacao`` importa Streamlit."""
    import ast
    from pathlib import Path
    fonte = Path(payload.__file__).read_text(encoding="utf-8")
    modulos = {n.module or "" for n in ast.walk(ast.parse(fonte)) if isinstance(n, ast.ImportFrom)}
    assert not any(m.startswith("views") for m in modulos)
