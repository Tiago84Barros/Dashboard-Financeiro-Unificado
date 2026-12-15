"""API da ⚙️ Configurações: abas 🗺️ Mapa do App, 🎯 Grau de Confiança e 🧭 Restrições (só leitura)."""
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


# --- 🧭 Restrições --------------------------------------------------------

from core.lacunas import painel as lacunas_painel  # noqa: E402


def _item_lacuna(imp, natureza, status, tela, msg, codigo, **extra):
    base = {"impressao": imp, "natureza": natureza, "status": status, "tela": tela,
            "ultima_mensagem": msg, "codigo": codigo, "entidade": "",
            "modulo": "views/tela_a.py:render", "ocorrencias": 3, "ocorrencias_14d": 2,
            "primeira_vez": "2026-10-01T10:00:00+00:00",
            "ultima_vez": "2026-10-05T10:00:00+00:00", "contexto": {"n": 4, "a": "x"},
            "reincidente": False, "prioridade": 5, "campo_interno": "fora"}
    return {**base, **extra}


def _painel_sintetico():
    return lacunas_painel.Painel(
        itens=[_item_lacuna("r1", "Restrição", "aberta", "Tela A", "Sem dado para **AAAA3** hoje",
                            "tela.a.sem_dado", reincidente=True, entidade="AAAA3"),
               _item_lacuna("e1", "Erro", "em_pr", "Tela B", "KeyError: <b>chave</b>", "KeyError",
                            pr_url="https://example.test/pr/1"),
               _item_lacuna("d1", "Detalhe técnico", "legitima", "Tela A", "Metodologia 2.1.0",
                            "detalhe.a.versao", nota_triagem="aceita em teste"),
               _item_lacuna("r2", "Restrição", "resolvida", "Tela C", "Fonte X fora", "",
                            reincidente=True)],
        fontes={"local": "ok (3 registros)", "cloud": "indisponivel: OperationalError"},
        gerado_em="2026-10-05T12:00:00+00:00")


@pytest.fixture
def restricoes(monkeypatch):
    payload.limpar_cache_restricoes()
    chamadas = []

    def carregar():
        chamadas.append(1)
        return _painel_sintetico()

    monkeypatch.setattr(payload.lacunas_painel, "carregar", carregar)
    yield chamadas
    payload.limpar_cache_restricoes()


def test_restricoes_devolve_fontes_cards_e_itens(restricoes):
    r = cliente.get("/api/configuracoes/restricoes")
    assert r.status_code == 200
    d = r.json()
    assert d["fontes"] == [
        {"nome": "local", "estado": "ok (3 registros)", "ok": True},
        {"nome": "cloud", "estado": "indisponivel: OperationalError", "ok": False},
    ]
    assert d["lido_em"] == "05/10/2026 09:00"
    assert d["cache_min"] == 5
    assert [(c["rotulo"], c["valor"], c["tom"]) for c in d["cards"]] == [
        ("Restrições pendentes", 1, "warning"), ("Erros pendentes", 1, "danger"),
        ("Detalhes técnicos", 1, "info"), ("Reincidentes", 1, "danger")]
    assert d["total"] == 4
    # Filtro padrão do Streamlit: a fila em aberto de Restrição e Erro.
    assert d["filtro"] == {"natureza": "Restrição e Erro", "situacao": lacunas_painel.STATUS_EM_ABERTO,
                           "tela": "Todas", "busca": ""}
    assert [i["impressao"] for i in d["itens"]] == ["r1", "e1"]


def test_restricoes_filtram_pela_funcao_do_streamlit(restricoes):
    todas = {"natureza": "Todas", "situacao": "Todas"}
    d = cliente.get("/api/configuracoes/restricoes", params=todas).json()
    assert [i["impressao"] for i in d["itens"]] == ["r1", "e1", "d1", "r2"]
    d = cliente.get("/api/configuracoes/restricoes", params={**todas, "tela": "Tela A"}).json()
    assert [i["impressao"] for i in d["itens"]] == ["r1", "d1"]
    d = cliente.get("/api/configuracoes/restricoes", params={**todas, "busca": "  DETALHE.A "}).json()
    assert [i["impressao"] for i in d["itens"]] == ["d1"]
    d = cliente.get("/api/configuracoes/restricoes", params={"natureza": "Detalhe técnico",
                                                             "situacao": "Aceita"}).json()
    assert [i["impressao"] for i in d["itens"]] == ["d1"]
    for natureza, valores in lacunas_painel.FILTRO_NATUREZA.items():
        for situacao, codigos in lacunas_painel.FILTRO_STATUS.items():
            d = cliente.get("/api/configuracoes/restricoes",
                            params={"natureza": natureza, "situacao": situacao}).json()
            esperado = lacunas_painel.filtrar(_painel_sintetico().itens, valores, codigos)
            assert [i["impressao"] for i in d["itens"]] == [i["impressao"] for i in esperado]


def test_restricoes_recusam_filtro_que_a_tela_nao_oferece(restricoes):
    for params in ({"natureza": "Outra"}, {"situacao": "Outra"}, {"tela": "x" * 121},
                   {"busca": "x" * 201}):
        r = cliente.get("/api/configuracoes/restricoes", params=params)
        assert r.status_code == 422, params


def test_restricoes_tela_que_sumiu_do_log_volta_vazia_e_escolhivel(restricoes):
    """A tela escolhida pode sumir na releitura (ex.: a nuvem caiu e só ela
    tinha registros dessa tela). Não é 422: a fila volta vazia, a tela segue
    entre as opções desta resposta para o seletor mostrá-la, e o usuário
    consegue voltar a "Todas" sem perder fontes nem filtros."""
    r = cliente.get("/api/configuracoes/restricoes", params={"tela": "Tela Z"})
    assert r.status_code == 200
    d = r.json()
    assert d["itens"] == [] and d["filtro"]["tela"] == "Tela Z"
    assert d["filtros"]["telas"][-1] == "Tela Z" and d["total"] == 4
    # Só desta resposta: o cache não ganha a tela inventada.
    outro = cliente.get("/api/configuracoes/restricoes").json()
    assert "Tela Z" not in outro["filtros"]["telas"]


def test_restricoes_cards_sao_os_mesmos_do_streamlit(restricoes):
    """A tela do Streamlit e a API contam pela mesma função de ``core``."""
    d = cliente.get("/api/configuracoes/restricoes").json()
    esperado = lacunas_painel.cards_contagem(_painel_sintetico().itens)
    assert [(c["rotulo"], c["valor"], c["texto"], c["tom"]) for c in d["cards"]] == [
        tuple(c) for c in esperado]


def test_restricoes_item_sai_so_com_os_campos_do_desenho(restricoes):
    d = cliente.get("/api/configuracoes/restricoes", params={"natureza": "Todas", "situacao": "Todas"}).json()
    r1, e1, d1, _ = d["itens"]
    assert "campo_interno" not in r1 and "prioridade" not in r1
    assert r1["situacao"] == "🔴 Pendente" and r1["status_rotulo"] == "Pendente"
    assert r1["mensagem_partes"] == [
        {"texto": "Sem dado para ", "negrito": False}, {"texto": "AAAA3", "negrito": True},
        {"texto": " hoje", "negrito": False}]
    assert r1["primeira_vez"] == "01/10/2026 07:00" and r1["ultima_vez"] == "05/10/2026 07:00"
    assert r1["contexto"] == "a=x, n=4"
    assert r1["entidade"] == "AAAA3" and r1["reincidente"] is True and r1["tom"] == "warning"
    # HTML da mensagem sai como texto: quem desenha escapa.
    assert e1["mensagem_partes"] == [{"texto": "KeyError: <b>chave</b>", "negrito": False}]
    assert e1["situacao"] == "🔵 Correção em PR" and e1["pr_url"] == "https://example.test/pr/1"
    assert d1["nota_triagem"] == "aceita em teste" and d1["tom"] == "info"


def test_restricoes_filtros_sao_os_do_streamlit(restricoes):
    from views import configuracoes_restricoes as tela

    d = cliente.get("/api/configuracoes/restricoes").json()
    f = d["filtros"]
    assert [(x["rotulo"], tuple(x["valores"])) for x in f["naturezas"]] == list(tela._NAT_OPCOES.items())
    assert [(x["rotulo"], tuple(x["valores"])) for x in f["situacoes"]] == list(tela._STATUS_OPCOES.items())
    assert f["telas"] == ["Todas", "Tela A", "Tela B", "Tela C"]


def test_restricoes_guarda_por_cinco_minutos(restricoes):
    cliente.get("/api/configuracoes/restricoes")
    cliente.get("/api/configuracoes/restricoes", params={"natureza": "Todas"})
    assert len(restricoes) == 1
    cliente.get("/api/configuracoes/restricoes", params={"recarregar": "true"})
    assert len(restricoes) == 2


def test_restricoes_falha_vira_503_com_a_fonte_nomeada(monkeypatch):
    payload.limpar_cache_restricoes()

    def quebra():
        raise RuntimeError("segredo-nao-sai")

    monkeypatch.setattr(payload.lacunas_painel, "carregar", quebra)
    r = cliente.get("/api/configuracoes/restricoes")
    assert r.status_code == 503
    assert "Restrições" in r.text and "RuntimeError" in r.text and "segredo" not in r.text
    payload.limpar_cache_restricoes()


def test_restricoes_le_o_log_de_verdade_sem_gravar(monkeypatch, tmp_path):
    """Sem o log local e sem nuvem, a fila sai vazia e a fonte é nomeada; a
    pasta não é criada (ler nunca grava)."""
    import functools

    payload.limpar_cache_restricoes()
    pasta = tmp_path / "lacunas"
    real = lacunas_painel.carregar
    monkeypatch.setattr(payload.lacunas_painel, "carregar",
                        functools.partial(real, pasta=pasta, ler_nuvem=False))
    d = cliente.get("/api/configuracoes/restricoes").json()
    assert d["itens"] == [] and d["total"] == 0 and d["fontes"] == [{"nome": "local", "estado": "sem log local", "ok": False}]
    assert not pasta.exists()
    payload.limpar_cache_restricoes()


def test_restricoes_nao_aceitam_escrita(restricoes):
    for metodo in ("post", "put", "patch", "delete"):
        assert getattr(cliente, metodo)("/api/configuracoes/restricoes").status_code == 405


def test_api_das_restricoes_nunca_decide_nem_grava():
    """A leitura da fila não decide nem grava: a decisão só passa pela rota
    com token (``api.restricoes_acoes``), e a gravação do log fica no
    sincronizador."""
    proibidos = {"decidir", "nota_admin", "gravar_json", "gravar_cloud", "marcar",
                 "STATUS_DECIDIVEIS", "prompt_claude_code"}
    raiz = Path(__file__).parents[1]
    for arquivo in ("api/configuracoes_payload.py", "api/telas/configuracoes.py"):
        arvore = ast.parse((raiz / arquivo).read_text(encoding="utf-8"))
        nomes = {n.id for n in ast.walk(arvore) if isinstance(n, ast.Name)}
        nomes |= {n.attr for n in ast.walk(arvore) if isinstance(n, ast.Attribute)}
        nomes |= {a.name for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not (nomes & proibidos), (arquivo, nomes & proibidos)
    # Quem chama ``decidir`` na API é só o módulo da ação.
    chamam = []
    for arquivo in sorted((raiz / "api").rglob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr == "decidir" and isinstance(n.func.value, ast.Name)
               and n.func.value.id in ("painel", "lacunas_painel")
               for n in ast.walk(arvore)):
            chamam.append(arquivo.relative_to(raiz).as_posix())
    assert chamam == ["api/restricoes_acoes.py"], chamam
