"""A rota de valor (carteira padrão) mostra os cartões, a pizza e os Patches 1-5.

Até 28/11/2026 só a estratégia de líder do segmento tinha a relação das
empresas em cartões, a pizza por setor e os Patches 1-5; a rota de valor,
padrão da aba desde 26/11, terminava na tabela. Estes testes travam a volta
deles e a função única dos cartões.
"""
from __future__ import annotations

import ast
import contextlib
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]


def _funcoes() -> dict[str, ast.FunctionDef]:
    arvore = ast.parse((RAIZ / "views/portfolio_b3.py").read_text(encoding="utf-8"))
    return {no.name: no for no in ast.walk(arvore) if isinstance(no, ast.FunctionDef)}


def _chama(funcao: ast.FunctionDef, nome: str) -> list[ast.Call]:
    return [no for no in ast.walk(funcao)
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)
            and no.func.id == nome]


def _tabela() -> pd.DataFrame:
    from core.b3_value_route import OPORTUNIDADE
    return pd.DataFrame({
        "Ticker": ["WEGE3", "SBSP3", "BBAS3", "PETR4"],
        "classificacao": [OPORTUNIDADE, OPORTUNIDADE, OPORTUNIDADE, "outra"],
        "valor_score": [70.0, 90.0, 80.0, 99.0],
        "margem_valor": [0.2, 0.5, 0.3, 0.9],
        "forca_solvencia": [0.6, 0.7, 0.8, 0.9],
        "explicacao": ["motivo WEGE3", "motivo SBSP3", "motivo BBAS3", "motivo PETR4"],
    })


def _resultados() -> list[dict]:
    return [
        {"setor": "Bens Industriais", "subsetor": "Máquinas", "segmento": "Motores",
         "score_proximo": {"WEGE3": 1.0}, "val_est_oos": 2.0,
         "val_selic_oos": 1.5, "val_ew_oos": 1.8},
        {"setor": "Utilidade Pública", "subsetor": "Água", "segmento": "Saneamento",
         "score_proximo": {"SBSP3": 0.9, "BBAS3": 0.1}},
        {"setor": "Financeiro", "subsetor": "Bancos", "segmento": "Bancos",
         "score_proximo": {"BBAS3": 0.8}},
    ]


def test_itens_da_rota_seguem_a_tabela_com_peso_igual_e_motivo():
    import views.portfolio_b3 as pb3

    estado = {"pesos": {"WEGE3": 1 / 3, "SBSP3.SA": 1 / 3, "BBAS3": 1 / 3},
              "tabela": _tabela()}
    df_set = pd.DataFrame({"ticker": ["SBSP3"], "nome_empresa": ["Sabesp"]})
    itens = pb3._itens_rota_valor(estado, _resultados(), df_set)

    assert [i["tk"] for i in itens] == ["SBSP3", "BBAS3", "WEGE3"]
    assert all(abs(i["peso"] - 1 / 3) < 1e-12 for i in itens)
    por_tk = {i["tk"]: i for i in itens}
    assert por_tk["SBSP3"]["nome"] == "Sabesp"
    assert por_tk["SBSP3"]["nota_rota"] == 90.0
    assert por_tk["BBAS3"]["motivos"] == ["motivo BBAS3"]
    # O segmento é o de maior score do próximo ano.
    assert por_tk["BBAS3"]["segmento"] == "Bancos"
    assert por_tk["WEGE3"]["setor"] == "Bens Industriais"


def test_itens_da_rota_sem_estado_ou_sem_oportunidade_sao_vazios():
    import views.portfolio_b3 as pb3

    assert pb3._itens_rota_valor(None, _resultados(), pd.DataFrame()) == []
    assert pb3._itens_rota_valor({"pesos": {"WEGE3": 1.0}, "tabela": None},
                                 _resultados(), pd.DataFrame()) == []


def test_rota_de_valor_chama_cartoes_pizza_e_paineis():
    funcoes = _funcoes()
    rota = funcoes["_rota_rota_valor"]
    assert _chama(rota, "_itens_rota_valor")
    assert _chama(rota, "_render_cards_empresas")
    assert _chama(rota, "_render_distribuicao_setorial")
    paineis = _chama(rota, "_render_paineis_analiticos")
    assert paineis
    assert any(k.arg == "rota_valor" and isinstance(k.value, ast.Constant)
               and k.value.value is True for k in paineis[0].keywords)


def test_render_passa_todos_os_segmentos_para_a_rota_de_valor():
    chamada = _chama(_funcoes()["render"], "_rota_rota_valor")
    assert chamada
    nomes = {k.arg for k in chamada[0].keywords}
    assert {"resultados", "df_set"} <= nomes


def test_cartoes_moram_numa_funcao_unica():
    funcoes = _funcoes()
    assert _chama(funcoes["render"], "_render_cards_empresas"), (
        "a líder do segmento tem de usar a mesma função de cartões da rota")
    donas = set()
    for nome, funcao in funcoes.items():
        for no in ast.walk(funcao):
            if isinstance(no, ast.Constant) and isinstance(no.value, str) \
                    and "pb3-lider-card" in no.value:
                donas.add(nome)
    assert donas == {"_render_cards_empresas"}, "cópia do cartão fora da função única"


class _Expander(contextlib.nullcontext):
    pass


class _StFalso:
    def __init__(self):
        self.graficos = []
        self.legendas = []
        self.tabelas = []

    def plotly_chart(self, fig, **kwargs):
        self.graficos.append((kwargs.get("key"), fig))

    def columns(self, n):
        return [self for _ in range(n)]

    def expander(self, *a, **k):
        return _Expander()

    def caption(self, texto, **k):
        self.legendas.append(texto)

    def dataframe(self, df, **k):
        self.tabelas.append(df)

    def markdown(self, *a, **k):
        pass


def test_patch1_da_rota_usa_a_nota_da_rota(monkeypatch):
    import views.portfolio_b3 as pb3

    st = _StFalso()
    monkeypatch.setattr(pb3, "st", st)
    monkeypatch.setattr(pb3, "detalhe_tecnico", lambda *a, **k: None)
    monkeypatch.setattr(pb3, "aviso_lacuna", lambda *a, **k: None)
    monkeypatch.setattr(pb3, "_render_patch5_qualidade", lambda *a, **k: None)
    itens = [
        {"tk": "WEGE3", "setor": "Bens Industriais", "segmento": "Motores",
         "nota_rota": 70.0, "peso": 0.5, "alpha_selic": 0.0, "alpha_ew": 0.0},
        {"tk": "SBSP3", "setor": "Utilidade Pública", "segmento": "Saneamento",
         "nota_rota": 90.0, "peso": 0.5, "alpha_selic": 0.0, "alpha_ew": 0.0},
    ]
    pb3._render_paineis_analiticos([], itens, pd.DataFrame(), rota_valor=True)

    patch1 = [fig for chave, fig in st.graficos if chave == "pb3_patch1"]
    assert len(patch1) == 1
    assert list(patch1[0].data[0].x) == ["SBSP3", "WEGE3"]
    assert list(patch1[0].data[0].y) == [90.0, 70.0]
    assert any("não mede a rota de valor" in t for t in st.legendas)
    assert any("A rota de valor não exige isso" in t for t in st.legendas)
