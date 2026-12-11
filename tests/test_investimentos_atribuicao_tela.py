"""Atribuição contra a meta: textos e dados num núcleo sem Streamlit (etapa 4d2).

Os literais abaixo foram capturados da view ANTES de ela delegar ao núcleo (o
que ``render_atribuicao_carteira`` passava a ``aviso_lacuna``,
``detalhe_tecnico``, ``st.caption``, ``st.info``, ``st.markdown``,
``st.expander``, ``st.dataframe`` e ``st.plotly_chart``). O núcleo tem de
devolver exatamente esses textos, e a view, agora delegando, tem de emitir a
mesma sequência (função, codigo, entidade, texto) — é isso que prova que o
Streamlit não mudou.

Dado sintético (repositório público): CCCC11, valores redondos. Os nomes das
classes vêm de ``ROTULO[CLASSES[i]]``, nunca escritos entre aspas aqui
(``tests/test_categorias.py``).
"""
from __future__ import annotations

import ast
import copy
import inspect
import math
from datetime import date

import pytest

import core.investimentos_atribuicao_tela as at
from core.carteira_atribuicao import CLASSES, ROTULO
from views import investimentos_atribuicao as va

C0, C1 = CLASSES[0], CLASSES[1]
R0, R1 = ROTULO[C0], ROTULO[C1]


def _atr_completo() -> dict:
    """Três meses: dois completos e um incompleto no meio (meses não seguidos)."""
    return {
        "disponivel": True, "motivo": None,
        "meta": {CLASSES[0]: 0.4, CLASSES[1]: 0.3, CLASSES[2]: 0.2, CLASSES[3]: 0.1},
        "meta_versao": 2, "meta_desde": date(2026, 6, 1),
        "linking": "Carino (logarítmico)",
        "acumulado": {
            "excesso": 0.01, "R_p": 0.05, "R_b": 0.04,
            "efeitos": {C0: {"alocacao": 0.002, "selecao": 0.004, "interacao": 0.001},
                        C1: {"alocacao": -0.001, "selecao": 0.003, "interacao": 0.001}},
        },
        "meses": [
            {"mes": "2026-07", "completo": True, "motivos": [],
             "excesso": 0.005, "R_p": 0.02, "R_b": 0.015,
             "w_p": {C0: 0.42, C1: 0.28}, "w_b": {C0: 0.4, C1: 0.3},
             "r_p": {C0: 0.01, C1: 0.03}, "r_b": {C0: 0.008, C1: 0.02},
             "cobertura": {C0: 1.0, C1: 0.9},
             "efeitos": {C0: {"alocacao": 0.001, "selecao": 0.002, "interacao": 0.0},
                         C1: {"alocacao": -0.0005, "selecao": 0.002, "interacao": 0.0005}},
             "notas": ["referência pelo proxy & <ok>"]},
            {"mes": "2026-08", "completo": False,
             "motivos": ["falta a referência de uma classe", "retorno medido em poucos dias"],
             "excesso": None, "R_p": None, "R_b": None,
             "w_p": {}, "w_b": {}, "r_p": {}, "r_b": {}, "cobertura": {},
             "efeitos": {}, "notas": []},
            {"mes": "2026-09", "completo": True, "motivos": [],
             "excesso": -0.002, "R_p": 0.01, "R_b": 0.012,
             "w_p": {C0: 0.5}, "w_b": {C0: 0.4},
             "r_p": {C0: 0.01}, "r_b": {C0: 0.012},
             "cobertura": {C0: 1.0},
             "efeitos": {C0: {"alocacao": -0.001, "selecao": -0.002, "interacao": 0.001}},
             "notas": []},
        ],
        "meses_encadeados": ["2026-07", "2026-09"], "contiguo": False,
        "fonte_classe": {C0: "pelo CDI"},
        "pct_fora_politica": 0.05, "fora_politica": ["CCCC11"],
    }


def _atr_sem_mes() -> dict:
    """Nenhum mês completo: resumo None, sem meta_desde, nada fora da política."""
    a = _atr_completo()
    a.update({
        "meta_desde": None,
        "acumulado": {"excesso": None, "R_p": None, "R_b": None, "efeitos": {}},
        "meses": [a["meses"][1]], "meses_encadeados": [], "contiguo": True,
        "fonte_classe": {}, "pct_fora_politica": 0.0, "fora_politica": [],
    })
    return a


# ── literais capturados da view antes da mudança ────────────────────────────

TITULO = "#### Atribuição contra a meta"

METODOLOGIA_A = (
    "Brinson-Fachler por mês fechado, contra a meta de alocação da política (versão 2, "
    "definida em 01/06/2026 e aplicada também aos meses anteriores). Referências: Renda "
    "fixa = CDI, Ações Brasil = BOVA11, Fundos imobiliários = IFIX, Exterior = SPY em "
    "reais. Meses encadeados pelo método de Carino (logarítmico): a soma dos efeitos "
    "fecha o excesso acumulado.")

METODOLOGIA_B = (
    "Brinson-Fachler por mês fechado, contra a meta de alocação da política (versão 2). "
    "Referências: Renda fixa = CDI, Ações Brasil = BOVA11, Fundos imobiliários = IFIX, "
    "Exterior = SPY em reais. Meses encadeados pelo método de Carino (logarítmico): a "
    "soma dos efeitos fecha o excesso acumulado.")

LEGENDA = ("Efeitos por mês fechado contra a meta de alocação da política: Renda fixa "
           "40%, Ações Brasil 30%, Fundos imobiliários 20%, Exterior 10%.")

EFEITOS_MD = (
    "- **Alocação** — ganho ou perda por pesar a classe acima ou abaixo da meta, medido "
    "pela referência dela contra a meta inteira.\n"
    "- **Seleção** — ganho ou perda por os ativos escolhidos renderem mais ou menos que "
    "a referência da classe, no peso da meta.\n"
    "- **Interação** — o cruzamento dos dois: seleção feita com peso diferente do da "
    "meta (boa escolha com peso acima soma; com peso abaixo, desperdiça).")

RESUMO_A = ("Contra a meta, a carteira ficou +1.00 p.p. em 07/2026, 09/2026: alocação "
            "+0.10 p.p., seleção +0.70 p.p. e interação +0.20 p.p. (maior item: seleção "
            "em Renda fixa, +0.40 p.p.). Carteira 5,00% contra 4,00% da meta.")

FAIXA_HTML_A = (
    '<div style="border-left:3px solid var(--app-primary);background:var(--app-surface);'
    'padding:9px 13px;border-radius:0 8px 8px 0;margin:6px 0 10px;'
    'font-size:0.80rem;color:var(--app-text);line-height:1.45;">' + RESUMO_A + '</div>')

NAO_CONTIGUO = "Os meses encadeados não são seguidos: o acumulado pula os meses incompletos."

SEM_MES = ("Nenhum mês completo: falta a referência ou o retorno medido de alguma "
           "classe em todos os meses.")

TEXTO_INFO = "Esta análise não está disponível no momento."

INDISPONIVEL = "Atribuição indisponível: sem meta."
INDISPONIVEL_SEM_MOTIVO = "Atribuição indisponível: sem motivo informado."

ACUMULADO_A = [
    {"Classe": R0, "Alocação": "+0,20 p.p.", "Seleção": "+0,40 p.p.",
     "Interação": "+0,10 p.p.", "Total": "+0,70 p.p."},
    {"Classe": R1, "Alocação": "-0,10 p.p.", "Seleção": "+0,30 p.p.",
     "Interação": "+0,10 p.p.", "Total": "+0,30 p.p."},
]

TITULO_JUL = "07/2026 · excesso +0,50 p.p. (carteira 2,00%, meta 1,50%)"
TITULO_SET = "09/2026 · excesso -0,20 p.p. (carteira 1,00%, meta 1,20%)"

MES_JUL = [
    {"Classe": R0, "Peso real": "42,0%", "Meta": "40%", "Retorno": "1,00%",
     "Referência": "0,80%", "Medido": "100%", "Alocação": "+0,10 p.p.",
     "Seleção": "+0,20 p.p.", "Interação": "+0,00 p.p.", "Total": "+0,30 p.p."},
    {"Classe": R1, "Peso real": "28,0%", "Meta": "30%", "Retorno": "3,00%",
     "Referência": "2,00%", "Medido": "90%", "Alocação": "-0,05 p.p.",
     "Seleção": "+0,20 p.p.", "Interação": "+0,05 p.p.", "Total": "+0,20 p.p."},
]

MES_SET = [
    {"Classe": R0, "Peso real": "50,0%", "Meta": "40%", "Retorno": "1,00%",
     "Referência": "1,20%", "Medido": "100%", "Alocação": "-0,10 p.p.",
     "Seleção": "-0,20 p.p.", "Interação": "+0,10 p.p.", "Total": "-0,20 p.p."},
]

NOTA_JUL = "07/2026: referência pelo proxy & <ok>"

INCOMPLETO_AGO = ("08/2026 incompleto, fora do acumulado: falta a referência de uma "
                  "classe; retorno medido em poucos dias.")
LINHA_AGO = "- **08/2026** — sem dados suficientes, fora do acumulado."

_NOTAS_FIXAS_INICIO = [
    "Peso real = valor inteiro da classe no último pregão do mês anterior: ativos com "
    "cotação a quantidade × preço da série diária; IPCA+, prefixado e CDB pelo valor de "
    "mercado da foto de posição do fim do mês.",
    "Retorno da classe = só a parte com preço diário (coluna **Medido**). O que não tem "
    "preço pesa na alocação, mas não vira retorno zero.",
]
_NOTAS_FIXAS_FIM = [
    "FIIs contra o fechamento mensal oficial do IFIX (B3); sem ele, o IFIX spot da brapi "
    "e depois o XFIX11 (o proxy do Portfólio Global), os dois só em data exata — o mês "
    "diz qual usou. Sem nenhum, o mês fica incompleto em vez de usar uma data vizinha.",
    "Exterior: SPY em reais, sem dividendos — igual aos ETFs americanos da carteira, "
    "cujos dividendos não estão no banco.",
    "Ativo vendido antes de hoje entra no peso pela foto, mas o retorno dele no mês não "
    "é medido (a série diária reconstrói só as posições atuais).",
]

NOTAS_A = [
    *_NOTAS_FIXAS_INICIO,
    "Renda fixa: retorno pelo CDI — o Tesouro Selic sai do CDI, então a seleção da renda "
    "fixa não é medida (dá ~0 por construção).",
    "Fora das quatro classes: 5,0% do patrimônio de hoje (CCCC11); não entra nos pesos.",
    *_NOTAS_FIXAS_FIM,
]

NOTAS_B = [
    *_NOTAS_FIXAS_INICIO,
    "Renda fixa: retorno ausente — o Tesouro Selic sai do CDI, então a seleção da renda "
    "fixa não é medida (dá ~0 por construção).",
    "Fora das quatro classes: 0,0% do patrimônio de hoje (nada); não entra nos pesos.",
    *_NOTAS_FIXAS_FIM,
]

# Traços do Plotly (nome, x, y) da view antiga: y em pontos percentuais.
GRAFICO_A = [
    ("Alocação", ["07/2026", "09/2026"], [0.05, -0.1]),
    ("Seleção", ["07/2026", "09/2026"], [0.4, -0.2]),
    ("Interação", ["07/2026", "09/2026"], [0.05, 0.1]),
    ("Excesso sobre a meta", ["07/2026", "09/2026"], [0.5, -0.2]),
]


def _limitacoes(notas: list[str]) -> list[tuple]:
    return [("detalhe_tecnico", "investimentos.atribuicao.cobertura_limitacoes", None, n)
            for n in notas]


_CABECA = [
    ("st.markdown", None, None, TITULO),
]


def _explicacao(metodologia: str) -> list[tuple]:
    return [
        ("detalhe_tecnico", "investimentos.atribuicao.metodologia", None, metodologia),
        ("st.caption", None, None, LEGENDA),
        ("st.markdown", None, None, EFEITOS_MD),
    ]


_MES_AGO = [
    ("aviso_lacuna", "tela.investimentos.atribuicao_mes_incompleto", None, INCOMPLETO_AGO),
    ("st.markdown", None, None, LINHA_AGO),
]

RENDER_A = [
    *_CABECA,
    *_explicacao(METODOLOGIA_A),
    ("st.markdown", None, None, FAIXA_HTML_A),
    ("aviso_lacuna", "tela.investimentos.atribuicao_meses_nao_contiguos", None, NAO_CONTIGUO),
    ("st.plotly_chart", None, None, GRAFICO_A),
    ("st.markdown", None, None, "**Acumulado por classe**"),
    ("st.dataframe", None, None, ACUMULADO_A),
    ("st.markdown", None, None, "**Mês a mês**"),
    ("st.expander", None, None, TITULO_JUL),
    ("st.dataframe", None, None, MES_JUL),
    ("detalhe_tecnico", "investimentos.atribuicao.nota_mensal", None, NOTA_JUL),
    *_MES_AGO,
    ("st.expander", None, None, TITULO_SET),
    ("st.dataframe", None, None, MES_SET),
    *_limitacoes(NOTAS_A),
]

RENDER_B = [
    *_CABECA,
    *_explicacao(METODOLOGIA_B),
    ("aviso_lacuna", "tela.investimentos.atribuicao_sem_mes_completo", None, SEM_MES),
    ("st.info", None, None, TEXTO_INFO),
    ("st.markdown", None, None, "**Mês a mês**"),
    *_MES_AGO,
    *_limitacoes(NOTAS_B),
]


# ── o núcleo devolve exatamente os textos de hoje ───────────────────────────

def test_nucleo_sem_streamlit_nem_plotly():
    arvore = ast.parse(inspect.getsource(at))
    nomes = {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
    nomes |= {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
    assert not any(m and (m.startswith("streamlit") or m.startswith("plotly"))
                   for m in nomes)


def test_formatadores():
    assert at.pct(None) == "—"
    assert at.pct(0.05) == "5,00%"
    assert at.pct(0.05, 0) == "5%"
    assert at.pct(0.05, 2, sinal=True) == "+5,00%"
    assert at.pp(None) == "—"
    assert at.pp(0.005) == "+0,50 p.p."
    assert at.pp(-0.002) == "-0,20 p.p."


def test_nomes_e_explicacoes_dos_efeitos():
    assert list(at.NOME_EFEITO) == ["alocacao", "selecao", "interacao"]
    assert at.itens_efeito() == [(at.NOME_EFEITO[e], at.EXPLICA_EFEITO[e])
                                 for e in ("alocacao", "selecao", "interacao")]
    assert "\n".join(f"- **{n}** — {x}" for n, x in at.itens_efeito()) == EFEITOS_MD


def _com_ordem(linhas: list[dict]) -> list[list[tuple]]:
    """Compara também a ordem das colunas (a do ``st.dataframe``)."""
    return [list(d.items()) for d in linhas]


def test_linhas_classe():
    a = _atr_completo()
    assert _com_ordem(at.linhas_classe(a["acumulado"]["efeitos"])) == _com_ordem(ACUMULADO_A)
    assert at.linhas_classe({}) == []
    assert _com_ordem(at.linhas_mes(a["meses"][0])) == _com_ordem(MES_JUL)
    assert _com_ordem(at.linhas_mes(a["meses"][2])) == _com_ordem(MES_SET)


def test_textos_do_bloco():
    a, b = _atr_completo(), _atr_sem_mes()
    assert at.TEXTO_INDISPONIVEL == TEXTO_INFO
    assert at.aviso_indisponivel({"disponivel": False, "motivo": "sem meta"}) == INDISPONIVEL
    assert at.aviso_indisponivel({"disponivel": False}) == INDISPONIVEL_SEM_MOTIVO
    assert at.detalhe_metodologia(a) == METODOLOGIA_A
    assert at.detalhe_metodologia(b) == METODOLOGIA_B
    assert at.legenda(a) == LEGENDA
    assert at.faixa_resumo(a) == RESUMO_A
    assert at.faixa_resumo(b) is None
    assert at.AVISO_NAO_CONTIGUO == NAO_CONTIGUO
    assert at.AVISO_SEM_MES == SEM_MES
    assert at.TEXTO_MES_INCOMPLETO == "sem dados suficientes, fora do acumulado."
    assert at.aviso_mes_incompleto(a["meses"][1]) == INCOMPLETO_AGO
    assert at.titulo_mes(a["meses"][0]) == TITULO_JUL
    assert at.titulo_mes(a["meses"][2]) == TITULO_SET
    assert at.notas_mes(a["meses"][0]) == [NOTA_JUL]
    assert at.notas_mes(a["meses"][2]) == []
    assert at.notas_limitacoes(a) == NOTAS_A
    assert at.notas_limitacoes(b) == NOTAS_B
    assert len(NOTAS_A) == 7


def test_grafico_meses_em_fracoes():
    pontos = at.grafico_meses(_atr_completo()["meses"])
    assert [list(p) for p in pontos] == [["mes", "alocacao", "selecao", "interacao",
                                          "excesso"]] * 2
    assert [p["mes"] for p in pontos] == ["07/2026", "09/2026"]
    # Em fração, e a view multiplica por 100: os mesmos y que o Plotly recebia.
    for nome, e in [("Alocação", "alocacao"), ("Seleção", "selecao"),
                    ("Interação", "interacao"), ("Excesso sobre a meta", "excesso")]:
        esperado = next(y for n, _x, y in GRAFICO_A if n == nome)
        assert [p[e] * 100 for p in pontos] == esperado
    assert pontos[0]["excesso"] == 0.005
    assert at.grafico_meses(_atr_sem_mes()["meses"]) == []
    assert at.grafico_meses([]) == []


def test_grafico_meses_sem_zero_negativo():
    m = {"mes": "2026-10", "completo": True, "excesso": -0.0,
         "efeitos": {C0: {"alocacao": -0.0, "selecao": -0.0, "interacao": -0.0}}}
    ponto = at.grafico_meses([m])[0]
    for e in ("alocacao", "selecao", "interacao", "excesso"):
        assert ponto[e] == 0.0
        assert math.copysign(1.0, ponto[e]) == 1.0, e


# ── a view, delegando, desenha o mesmo de antes ─────────────────────────────

class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class _St:
    def __init__(self, reg):
        self.reg = reg

    def markdown(self, texto, **_kw):
        self.reg.append(("st.markdown", None, None, texto))

    def caption(self, texto, **_kw):
        self.reg.append(("st.caption", None, None, texto))

    def info(self, texto, **_kw):
        self.reg.append(("st.info", None, None, texto))

    def expander(self, titulo, **_kw):
        self.reg.append(("st.expander", None, None, titulo))
        return _Ctx()

    def dataframe(self, linhas, **_kw):
        # Itens em ordem: a ordem das colunas também é o que o usuário vê.
        self.reg.append(("st.dataframe", None, None, _com_ordem(linhas)))

    def plotly_chart(self, fig, **_kw):
        self.reg.append(("st.plotly_chart", None, None,
                         [(t.name, list(t.x), list(t.y)) for t in fig.data]))


def _capturar(monkeypatch, atr: dict) -> list[tuple]:
    reg: list[tuple] = []

    def _aviso(mensagem, *, codigo, entidade=None, **_kw):
        reg.append(("aviso_lacuna", codigo, entidade, mensagem))

    def _detalhe(mensagem, *, codigo, entidade=None):
        reg.append(("detalhe_tecnico", codigo, entidade, mensagem))

    monkeypatch.setattr(va, "st", _St(reg))
    monkeypatch.setattr(va, "get_atribuicao_carteira", lambda: copy.deepcopy(atr))
    monkeypatch.setattr(va, "aviso_lacuna", _aviso)
    monkeypatch.setattr(va, "detalhe_tecnico", _detalhe)
    va.render_atribuicao_carteira()
    return reg


def _normalizar(esperado: list[tuple]) -> list[tuple]:
    return [(f, c, e, _com_ordem(t)) if f == "st.dataframe" else (f, c, e, t)
            for f, c, e, t in esperado]


@pytest.mark.parametrize("atr, esperado", [
    (_atr_completo(), RENDER_A),
    (_atr_sem_mes(), RENDER_B),
])
def test_view_render_emite_a_mesma_sequencia(monkeypatch, atr, esperado):
    assert _capturar(monkeypatch, atr) == _normalizar(esperado)


@pytest.mark.parametrize("atr, texto", [
    ({"disponivel": False, "motivo": "sem meta"}, INDISPONIVEL),
    ({"disponivel": False}, INDISPONIVEL_SEM_MOTIVO),
])
def test_view_render_indisponivel(monkeypatch, atr, texto):
    assert _capturar(monkeypatch, atr) == [
        ("st.markdown", None, None, TITULO),
        ("aviso_lacuna", "tela.investimentos.atribuicao_indisponivel", None, texto),
        ("st.info", None, None, TEXTO_INFO),
    ]
