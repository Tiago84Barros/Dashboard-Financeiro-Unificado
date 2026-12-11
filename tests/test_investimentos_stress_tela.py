"""Análise › Stress: textos e dados num núcleo sem Streamlit (etapa 4e1).

Os literais abaixo foram capturados da view ANTES de ela delegar ao núcleo:
o corpo de ``with ts:`` foi extraído, sem mudar uma letra, para
``views.investimentos._analise_stress`` e rodado com ``st``, ``aviso_lacuna``,
``detalhe_tecnico`` e ``core.stress_tests`` falsos. O núcleo tem de devolver
exatamente esses textos e números, e a view, agora delegando, tem de emitir a
mesma sequência (função, codigo, entidade, conteúdo) — é isso que prova que o
Streamlit não mudou.

Dado sintético (repositório público): nomes inventados, TIPCA2029, valores
redondos.
"""
from __future__ import annotations

import copy
import math
import sys

import core.investimentos_stress_tela as _stress
import core.stress_tests as _core_stress
import views.investimentos as inv


def _resultados() -> list[dict]:
    a = {
        "cenario": "Cenário A", "data_ref": "2020-03",
        "descricao": "Choque sintético A.",
        "total_pre": 100000.0, "total_pos": 70000.0,
        "perda_pct": -0.3, "perda_absoluta": 30000.0,
        "tempo_recuperacao_meses": 18, "em_curso": False,
        "choque_nao_medido": {},
        "por_indexador": {
            "Indexador P": {"pre": 20000.0, "pos": 18000.0, "perda_pct": -0.1,
                            "duration_anos": 4.5},
            "Indexador Q": {"pre": 10000.0, "pos": 10000.0, "perda_pct": 0.0,
                            "duration_anos": None},
        },
        "renda_fixa_sem_duration": ["TIPCA2029"],
        "por_classe": {
            "Classe Y": {"pre": 60000.0, "pos": 46000.0, "perda_pct": -0.25},
            "Classe X": {"pre": 40000.0, "pos": 24000.0, "perda_pct": -0.4},
        },
    }
    b = {
        "cenario": "Cenário B", "data_ref": "out/2026 & seguintes",
        "descricao": "Choque sintético B.",
        "total_pre": 100000.0, "total_pos": 85000.0,
        "perda_pct": -0.15, "perda_absoluta": 15000.0,
        "tempo_recuperacao_meses": None, "em_curso": True,
        "choque_nao_medido": {"Classe X": 500.0},
        "por_indexador": {}, "renda_fixa_sem_duration": [], "por_classe": {},
    }
    c = {
        "cenario": "Cenário C", "data_ref": "2018-05",
        "total_pre": 100000.0, "total_pos": 95000.0,
        "perda_pct": -0.05, "perda_absoluta": 5000.0,
        "tempo_recuperacao_meses": 2, "em_curso": False,
        "choque_nao_medido": {},
        "por_indexador": {}, "renda_fixa_sem_duration": [], "por_classe": {},
    }
    # Fora de ordem de propósito: a tela ordena do pior para o menor.
    return [c, a, b]


def _pior_a() -> dict:
    """O mais severo, com indexador, ativo sem vencimento e classes."""
    return copy.deepcopy(_resultados()[1])


def _pior_b() -> dict:
    """Em curso (sem recuperação), sem indexador e sem classes."""
    b = copy.deepcopy(_resultados()[2])
    for k in ("por_indexador", "renda_fixa_sem_duration", "por_classe"):
        b.pop(k)
    return b


# ── captura da view ─────────────────────────────────────────────────────────

def _sem_nan(v):
    """NaN do DataFrame vira None, para a comparação de igualdade valer."""
    return None if isinstance(v, float) and math.isnan(v) else v


class _ColumnConfig:
    @staticmethod
    def NumberColumn(**kw):  # noqa: N802 — imita a API do Streamlit
        return ("NumberColumn", kw)

    @staticmethod
    def ProgressColumn(**kw):  # noqa: N802
        return ("ProgressColumn", kw)


class _Col:
    def __init__(self, reg):
        self.reg = reg

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class _St:
    column_config = _ColumnConfig()

    def __init__(self, reg):
        self.reg = reg

    def markdown(self, texto, **_kw):
        self.reg.append(("st.markdown", None, None, texto))

    def caption(self, texto, **_kw):
        self.reg.append(("st.caption", None, None, texto))

    def info(self, texto, **kw):
        self.reg.append(("st.info", None, kw.get("icon"), texto))

    def columns(self, n, **_kw):
        return [_Col(self.reg) for _ in range(n)]

    def expander(self, titulo, **_kw):
        self.reg.append(("st.expander", None, None, titulo))
        return _Ctx()

    def dataframe(self, df, **kw):
        self.reg.append(("st.dataframe", None, None, {
            "linhas": [{k: _sem_nan(v) for k, v in linha.items()}
                       for linha in df.to_dict("records")],
            "colunas": list(df.columns),
            "column_config": kw.get("column_config"),
        }))

    def plotly_chart(self, fig, **kw):
        barra = fig.data[0]
        self.reg.append(("st.plotly_chart", kw.get("key"), None, {
            "x": list(barra.x),
            "y": list(barra.y),
            "text": list(barra.text),
            "cor": list(barra.marker.color),
            "customdata": [list(c) for c in barra.customdata],
            "hovertemplate": barra.hovertemplate,
            "altura": fig.layout.height,
            "eixo": fig.layout.xaxis.title.text,
        }))


def _capturar(monkeypatch, pior: dict | None, *, posicoes=("AAAA3",),
              modulo_quebrado: bool = False) -> list[tuple]:
    reg: list[tuple] = []

    def _aviso(mensagem, *, codigo, entidade=None, **_kw):
        reg.append(("aviso_lacuna", codigo, entidade, mensagem))

    def _detalhe(mensagem, *, codigo, entidade=None):
        reg.append(("detalhe_tecnico", codigo, entidade, mensagem))

    monkeypatch.setattr(inv, "st", _St(reg))
    monkeypatch.setattr(inv, "aviso_lacuna", _aviso)
    monkeypatch.setattr(inv, "detalhe_tecnico", _detalhe)
    monkeypatch.setattr(_core_stress, "aplicar_todos_cenarios",
                        lambda _p: _resultados())
    monkeypatch.setattr(_core_stress, "cenario_pior_caso",
                        lambda _p: copy.deepcopy(pior))
    if modulo_quebrado:
        monkeypatch.setitem(sys.modules, "core.stress_tests", None)
    inv._analise_stress(list(posicoes))
    return reg


# ── literais capturados da view antes da mudança ────────────────────────────
# (``_analise_stress`` com o corpo de ``with ts:`` copiado sem mudar uma letra)

TITULO_HTML = ('<div '
 'style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
 'style="font-size:1.5rem">🌪️</span><div><span '
 'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Stress Tests '
 'Históricos</span><div '
 'style="font-size:0.80rem;color:var(--app-subtle);margin-top:2px;">Quanto a carteira '
 'de hoje perderia se cada crise passada se repetisse agora — choques calibrados em '
 'dados B3/BCB. Evento ainda em curso entra com o choque observado até '
 'agora.</div></div></div>')

BANNER_A = ('<div style="background:color-mix(in srgb, var(--app-danger) 7%, '
 'transparent);border-left:3px solid #FC5C7D;border-radius:6px;padding:14px '
 '18px;margin-bottom:10px;"><div '
 'style="font-size:.70rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--app-danger);margin-bottom:6px;">Cenário '
 'mais severo para esta carteira</div><div '
 'style="font-size:0.95rem;color:var(--app-text);line-height:1.65;">Se <b>Cenário '
 'A</b> (2020-03) acontecesse hoje, a carteira cairia <b '
 'style="color:var(--app-danger)">30.0%</b> — de R$ 100.000,00 para <b>R$ '
 '70.000,00</b>, uma perda de <b style="color:var(--app-danger)">R$ 30.000,00</b>. '
 'Historicamente, um evento desse porte levou cerca de <b '
 'style="color:var(--app-warning)">18 meses</b> para ser recuperado.</div></div>')

BANNER_B = ('<div style="background:color-mix(in srgb, var(--app-danger) 7%, '
 'transparent);border-left:3px solid #FC5C7D;border-radius:6px;padding:14px '
 '18px;margin-bottom:10px;"><div '
 'style="font-size:.70rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:var(--app-danger);margin-bottom:6px;">Cenário '
 'mais severo para esta carteira</div><div '
 'style="font-size:0.95rem;color:var(--app-text);line-height:1.65;">Se <b>Cenário '
 'B</b> (out/2026 &amp; seguintes) acontecesse hoje, a carteira cairia <b '
 'style="color:var(--app-danger)">15.0%</b> — de R$ 100.000,00 para <b>R$ '
 '85.000,00</b>, uma perda de <b style="color:var(--app-danger)">R$ 15.000,00</b>. O '
 'evento <b>ainda está em curso</b>: o choque é o observado até agora e o tempo de '
 'recuperação não foi medido.</div></div>')

KPIS_A = ['<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:18px 16px 14px;height:100%;"><div '
 'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Queda '
 'no pior cenário</div><div '
 'style="font-size:1.60rem;font-weight:800;color:var(--app-danger);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">-30.0%</div><div '
 'style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">R$ 30.000,00 a '
 'menos</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:18px 16px 14px;height:100%;"><div '
 'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
 'restante</div><div '
 'style="font-size:1.60rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
 '70.000,00</div><div '
 'style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Quanto sobraria '
 'da carteira</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:18px 16px 14px;height:100%;"><div '
 'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Tempo '
 'de recuperação</div><div '
 'style="font-size:1.60rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">18 '
 'meses</div><div '
 'style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Mediana histórica '
 'do evento</div></div>']

KPIS_B = ['<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:18px 16px 14px;height:100%;"><div '
 'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Queda '
 'no pior cenário</div><div '
 'style="font-size:1.60rem;font-weight:800;color:var(--app-danger);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">-15.0%</div><div '
 'style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">R$ 15.000,00 a '
 'menos</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:18px 16px 14px;height:100%;"><div '
 'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
 'restante</div><div '
 'style="font-size:1.60rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
 '85.000,00</div><div '
 'style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Quanto sobraria '
 'da carteira</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:18px 16px 14px;height:100%;"><div '
 'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Tempo '
 'de recuperação</div><div '
 'style="font-size:1.60rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">Em '
 'curso</div><div '
 'style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Ainda não medido: '
 'o evento não terminou</div></div>']

ROTULO_GRAFICO_HTML = ('<div '
 'style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">📉 '
 'Queda estimada por crise</div>')

GRAFICO = {'x': [30.0, 15.0, 5.0],
 'y': ['Cenário A', 'Cenário B', 'Cenário C'],
 'text': ['-30.0%', '-15.0%', '-5.0%'],
 'cor': ['#FC5C7D', '#F6C90E', '#4A9EFF'],
 'customdata': [['2020-03', 30000.0, '18 meses', 'Choque sintético A.'],
                ['out/2026 & seguintes',
                 15000.0,
                 'evento em curso, não medida',
                 'Choque sintético B.'],
                ['2018-05', 5000.0, '2 meses', '']],
 'hovertemplate': '<b>%{y}</b><br>%{customdata[3]}<br>Período: '
                  '%{customdata[0]}<br>Queda: %{x:.1f}%<br>Perda: R$ '
                  '%{customdata[1]:,.0f}<br>Recuperação: '
                  '%{customdata[2]}<extra></extra>',
 'altura': 240,
 'eixo': 'Queda do valor de mercado da carteira atual'}

NOTA_B = ('⏳ **Cenário B** está em curso: choques observados até agora, sujeitos a revisão, e '
 'sem tempo de recuperação. Choque **não medido** (proxy de um evento análogo) em: '
 'Classe X (R$ 500,00).')

INDEXADOR_TITULO_HTML = ('<div '
 'style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:4px;">🏦 '
 'Renda fixa por indexador — Cenário A</div>')

INDEXADOR_TABELA = {'linhas': [{'Indexador': 'Indexador P',
             'Valor hoje': 20000.0,
             'Valor pós-choque': 18000.0,
             'Queda': 10.0,
             'Duration (anos)': 4.5},
            {'Indexador': 'Indexador Q',
             'Valor hoje': 10000.0,
             'Valor pós-choque': 10000.0,
             'Queda': 0.0,
             'Duration (anos)': None}],
 'colunas': ['Indexador', 'Valor hoje', 'Valor pós-choque', 'Queda', 'Duration (anos)'],
 'column_config': {'Valor hoje': ('NumberColumn', {'format': 'R$ %.2f'}),
                   'Valor pós-choque': ('NumberColumn', {'format': 'R$ %.2f'}),
                   'Queda': ('NumberColumn', {'format': '%.1f%%'}),
                   'Duration (anos)': ('NumberColumn', {'format': '%.1f'})}}

PREMISSAS_RF = ('Tesouro Selic recebe o choque de pós-fixado; IPCA+ e prefixado, o choque de juros '
 'longos escalado pela duration (prazo residual; referência de 5 anos). CDB, LCI e LCA '
 'se carregam na curva, sem marcação a mercado: choque zero (o risco deles é de '
 'crédito, fora deste modelo). Fundos de renda fixa e FIPs seguem o choque da própria '
 'classe.')

AVISO_TIPCA = 'TIPCA2029: sem vencimento legível, choque sem escala.'

CLASSES_TITULO_HTML = ('<div '
 'style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:4px;">🎯 '
 'Onde a perda se concentra — Cenário A</div>')

LEGENDA = ('**Queda** é o tombo da própria classe. **Contribuição** é quanto dessa classe '
 'representa da perda total da carteira — é ela que responde “o que reduzir para '
 'amortecer o próximo choque”.')

CLASSES_TABELA = {'linhas': [{'Classe': 'Classe X',
             'Valor hoje': 40000.0,
             'Valor pós-choque': 24000.0,
             'Queda': 40.0,
             'Perda': 16000.0,
             'Contribuição': 53.333333333333336},
            {'Classe': 'Classe Y',
             'Valor hoje': 60000.0,
             'Valor pós-choque': 46000.0,
             'Queda': 25.0,
             'Perda': 14000.0,
             'Contribuição': 46.666666666666664}],
 'colunas': ['Classe',
             'Valor hoje',
             'Valor pós-choque',
             'Queda',
             'Perda',
             'Contribuição'],
 'column_config': {'Valor hoje': ('NumberColumn', {'format': 'R$ %.0f'}),
                   'Valor pós-choque': ('NumberColumn', {'format': 'R$ %.0f'}),
                   'Queda': ('NumberColumn',
                             {'format': '-%.1f%%',
                              'help': 'Queda percentual da própria classe.'}),
                   'Perda': ('NumberColumn', {'format': 'R$ %.0f'}),
                   'Contribuição': ('ProgressColumn',
                                    {'format': '%.0f%%',
                                     'min_value': 0,
                                     'max_value': 100,
                                     'help': 'Participação da classe na perda total da '
                                             'carteira.'})}}

CENARIOS_TABELA = {'linhas': [{'Cenário': 'Cenário A',
             'Período': '2020-03',
             'Valor hoje': 100000.0,
             'Valor pós-choque': 70000.0,
             'Queda': 30.0,
             'Perda': 30000.0,
             'Recuperação': 18.0},
            {'Cenário': 'Cenário B',
             'Período': 'out/2026 & seguintes',
             'Valor hoje': 100000.0,
             'Valor pós-choque': 85000.0,
             'Queda': 15.0,
             'Perda': 15000.0,
             'Recuperação': None},
            {'Cenário': 'Cenário C',
             'Período': '2018-05',
             'Valor hoje': 100000.0,
             'Valor pós-choque': 95000.0,
             'Queda': 5.0,
             'Perda': 5000.0,
             'Recuperação': 2.0}],
 'colunas': ['Cenário',
             'Período',
             'Valor hoje',
             'Valor pós-choque',
             'Queda',
             'Perda',
             'Recuperação'],
 'column_config': {'Valor hoje': ('NumberColumn', {'format': 'R$ %.0f'}),
                   'Valor pós-choque': ('NumberColumn', {'format': 'R$ %.0f'}),
                   'Queda': ('NumberColumn', {'format': '-%.1f%%'}),
                   'Perda': ('NumberColumn', {'format': 'R$ %.0f'}),
                   'Recuperação': ('NumberColumn',
                                   {'format': '%d meses',
                                    'help': 'Vazio = evento em curso, recuperação não '
                                            'medida.'})}}

COMO_MD = ('- Cada crise vira um **choque por classe de ativo** medido no evento real (Ações BR, '
 'FII, ETF, Tesouro, Renda Fixa). O choque é aplicado à carteira de **hoje**.<br/>- '
 'Posições em dólar recebem também o efeito do câmbio do período, que costuma '
 'amortecer parte da queda.<br/>- **Recuperação** é a mediana histórica de tempo até o '
 'portfólio voltar ao valor pré-choque (Ibovespa como proxy).<br/>- Um evento **em '
 'curso** entra com o choque observado até agora e sem recuperação: ela ainda não '
 'aconteceu. A classe cujo choque ninguém mediu recebe o de um evento análogo, e a '
 'tela diz qual.<br/>- É exercício de ordem de grandeza, não previsão: o modelo aplica '
 'choque uniforme por classe e não modela correlações de cauda entre ativos.')

MODULO_INDISPONIVEL = "Módulo de stress tests indisponível (ModuleNotFoundError)."
TEXTO_INFO_INDISPONIVEL = "Esta análise não está disponível no momento."
TEXTO_INFO_SEM_POSICOES = "Sem posições na carteira para simular cenários."

_BR = ("st.markdown", None, None, "<br>")
_TITULO = [_BR, ("st.markdown", None, None, TITULO_HTML)]


def _cabeca(banner: str, kpis_html: list[str]) -> list[tuple]:
    return [
        *_TITULO,
        ("st.markdown", None, None, banner),
        *[("st.markdown", None, None, h) for h in kpis_html],
        _BR,
        ("st.markdown", None, None, ROTULO_GRAFICO_HTML),
        ("st.plotly_chart", "analise_stress_bar", None, GRAFICO),
        ("st.caption", None, None, NOTA_B),
    ]


_RODAPE = [
    ("st.expander", None, None, "📋 Todos os cenários em números"),
    ("st.dataframe", None, None, CENARIOS_TABELA),
    ("st.expander", None, None, "ℹ️ Como estes números são calculados"),
    ("st.markdown", None, None, COMO_MD),
]

RENDER_A = [
    *_cabeca(BANNER_A, KPIS_A),
    _BR,
    ("st.markdown", None, None, INDEXADOR_TITULO_HTML),
    ("st.dataframe", None, None, INDEXADOR_TABELA),
    ("detalhe_tecnico", "investimentos.stress.premissas_renda_fixa", None, PREMISSAS_RF),
    ("aviso_lacuna", "tela.investimentos.stress_sem_vencimento", "TIPCA2029", AVISO_TIPCA),
    _BR,
    ("st.markdown", None, None, CLASSES_TITULO_HTML),
    ("st.caption", None, None, LEGENDA),
    ("st.dataframe", None, None, CLASSES_TABELA),
    *_RODAPE,
]

RENDER_B = [*_cabeca(BANNER_B, KPIS_B), *_RODAPE]

RENDER_SEM_POSICOES = [*_TITULO, ("st.info", None, "ℹ️", TEXTO_INFO_SEM_POSICOES)]

RENDER_MODULO_QUEBRADO = [
    *_TITULO,
    ("aviso_lacuna", "tela.investimentos.stress_modulo_indisponivel", None,
     MODULO_INDISPONIVEL),
    ("st.info", None, None, TEXTO_INFO_INDISPONIVEL),
]


def _miolo_banner(banner: str) -> str:
    """O trecho da frase dentro da moldura do banner."""
    abre = '<div style="font-size:0.95rem;color:var(--app-text);line-height:1.65;">'
    return banner[banner.index(abre) + len(abre):-len("</div></div>")]


# ── o núcleo devolve exatamente os textos e números de hoje ─────────────────

def test_nucleo_sem_streamlit_plotly_nem_pandas():
    import ast
    import inspect
    arvore = ast.parse(inspect.getsource(_stress))
    nomes = {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
    nomes |= {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
    assert not any(m and m.split(".")[0] in {"streamlit", "plotly", "pandas"}
                   for m in nomes)
    assert "core.stress_tests" not in nomes


def test_constantes_iguais_as_da_view():
    assert _stress.TITULO in TITULO_HTML
    assert _stress.SUBTITULO in TITULO_HTML
    assert _stress.TEXTO_INDISPONIVEL == TEXTO_INFO_INDISPONIVEL
    assert _stress.TEXTO_SEM_POSICOES == TEXTO_INFO_SEM_POSICOES
    assert f">{_stress.ROTULO_BANNER}</div>" in BANNER_A
    assert ROTULO_GRAFICO_HTML.endswith(f">{_stress.TITULO_GRAFICO}</div>")
    assert _stress.TITULO_EIXO == GRAFICO["eixo"]
    assert _stress.LEGENDA_CLASSES == LEGENDA
    cfg = CLASSES_TABELA["column_config"]
    assert _stress.AJUDA_QUEDA_CLASSE == cfg["Queda"][1]["help"]
    assert _stress.AJUDA_CONTRIBUICAO == cfg["Contribuição"][1]["help"]
    assert _stress.AJUDA_RECUPERACAO == \
        CENARIOS_TABELA["column_config"]["Recuperação"][1]["help"]
    assert _stress.TITULO_CENARIOS == "📋 Todos os cenários em números"
    assert _stress.TITULO_COMO == "ℹ️ Como estes números são calculados"
    assert len(_stress.COMO_CALCULA) == 5
    assert "- " + "<br/>- ".join(_stress.COMO_CALCULA) == COMO_MD
    assert _stress.DETALHE_PREMISSAS_RF == PREMISSAS_RF


def test_copias_presas_dos_avisos():
    """O literal do ``aviso_lacuna`` fica na view (guarda) e se repete no núcleo."""
    import inspect
    assert _stress.aviso_modulo_indisponivel(ModuleNotFoundError()) == MODULO_INDISPONIVEL
    assert _stress.aviso_modulo_indisponivel(ValueError()) == \
        "Módulo de stress tests indisponível (ValueError)."
    assert _stress.aviso_sem_vencimento("TIPCA2029") == AVISO_TIPCA
    view = inspect.getsource(inv._analise_stress)
    nucleo = inspect.getsource(_stress)
    for literal in ('"Módulo de stress tests indisponível (',
                    ': sem vencimento legível, choque sem escala."'):
        assert literal in view, literal
        assert literal in nucleo, literal


def test_numeros_pior():
    assert _stress.numeros_pior(_pior_a()) == {
        "perda_pct": 30.0, "perda_abs": 30000.0, "valor_pre": 100000.0,
        "valor_pos": 70000.0, "rec_m": 18}
    assert _stress.numeros_pior(_pior_b())["rec_m"] is None
    assert _stress.numeros_pior({}) == {
        "perda_pct": 0.0, "perda_abs": 0.0, "valor_pre": 0.0, "valor_pos": 0.0,
        "rec_m": None}


def test_partes_banner():
    assert _stress.partes_banner(_pior_a()) == [
        {"texto": "Se ", "forte": False, "tom": None},
        {"texto": "Cenário A", "forte": True, "tom": None},
        {"texto": " (2020-03) acontecesse hoje, a carteira cairia ", "forte": False,
         "tom": None},
        {"texto": "30.0%", "forte": True, "tom": "negativo"},
        {"texto": " — de R$ 100.000,00 para ", "forte": False, "tom": None},
        {"texto": "R$ 70.000,00", "forte": True, "tom": None},
        {"texto": ", uma perda de ", "forte": False, "tom": None},
        {"texto": "R$ 30.000,00", "forte": True, "tom": "negativo"},
        {"texto": ". ", "forte": False, "tom": None},
        {"texto": "Historicamente, um evento desse porte levou cerca de ",
         "forte": False, "tom": None},
        {"texto": "18 meses", "forte": True, "tom": "alerta"},
        {"texto": " para ser recuperado.", "forte": False, "tom": None},
    ]
    fim_b = _stress.partes_banner(_pior_b())[-3:]
    assert fim_b == [
        {"texto": "O evento ", "forte": False, "tom": None},
        {"texto": "ainda está em curso", "forte": True, "tom": None},
        {"texto": ": o choque é o observado até agora e o tempo de recuperação não "
                  "foi medido.", "forte": False, "tom": None},
    ]
    vazio = _stress.partes_banner({})
    assert vazio[1]["texto"] == "—"
    assert vazio[2]["texto"] == " () acontecesse hoje, a carteira cairia "


def test_banner_montado_pela_regra_da_view_igual_ao_capturado():
    assert inv._partes_html(_stress.partes_banner(_pior_a())) == _miolo_banner(BANNER_A)
    # B traz "&" no período: a regra escapa cada parte, como a view fazia.
    assert inv._partes_html(_stress.partes_banner(_pior_b())) == _miolo_banner(BANNER_B)
    assert "&amp;" in _miolo_banner(BANNER_B)


def test_kpis():
    assert _stress.kpis(_pior_a()) == [
        {"id": "queda", "titulo": "Queda no pior cenário", "valor": "-30.0%",
         "detalhe": "R$ 30.000,00 a menos", "tom": "negativo"},
        {"id": "restante", "titulo": "Valor restante", "valor": "R$ 70.000,00",
         "detalhe": "Quanto sobraria da carteira", "tom": "info"},
        {"id": "recuperacao", "titulo": "Tempo de recuperação", "valor": "18 meses",
         "detalhe": "Mediana histórica do evento", "tom": "alerta"},
    ]
    rec_b = _stress.kpis(_pior_b())[2]
    assert (rec_b["valor"], rec_b["detalhe"]) == (
        "Em curso", "Ainda não medido: o evento não terminou")
    for k, html in zip(_stress.kpis(_pior_a()), KPIS_A):
        assert inv._kpi(k["titulo"], k["valor"], k["detalhe"],
                        inv._COR_TOM[k["tom"]]) == html


def test_ordenar_e_tom_queda():
    assert [r["cenario"] for r in _stress.ordenar(_resultados())] == [
        "Cenário A", "Cenário B", "Cenário C"]
    assert _stress.tom_queda(25) == "negativo"
    assert _stress.tom_queda(24.9) == "alerta"
    assert _stress.tom_queda(12) == "alerta"
    assert _stress.tom_queda(11.9) == "info"


def test_barras_iguais_ao_grafico():
    bs = _stress.barras(_stress.ordenar(_resultados()))
    assert [b["valor"] for b in bs] == GRAFICO["x"]
    assert [b["nome"] for b in bs] == GRAFICO["y"]
    assert [b["texto"] for b in bs] == GRAFICO["text"]
    assert [inv._COR_TOM[b["tom"]] for b in bs] == GRAFICO["cor"]
    assert [[b["periodo"], b["perda"], b["recuperacao"], b["descricao"]]
            for b in bs] == GRAFICO["customdata"]
    assert [b["tom"] for b in bs] == ["negativo", "alerta", "info"]


def test_detalhes_barra():
    a, b, c = _stress.barras(_stress.ordenar(_resultados()))
    assert _stress.detalhes_barra(a) == [
        "Choque sintético A.", "Período: 2020-03", "Queda: 30.0%",
        "Perda: R$ 30.000", "Recuperação: 18 meses"]
    assert _stress.detalhes_barra(b)[-1] == "Recuperação: evento em curso, não medida"
    assert _stress.detalhes_barra(c) == [
        "Período: 2018-05", "Queda: 5.0%", "Perda: R$ 5.000", "Recuperação: 2 meses"]


def test_notas_em_curso():
    assert _stress.notas_em_curso(_stress.ordenar(_resultados())) == [NOTA_B]
    sem_proxy = [{**_resultados()[2], "choque_nao_medido": {}}]
    assert _stress.notas_em_curso(sem_proxy) == [
        "⏳ **Cenário B** está em curso: choques observados até agora, sujeitos a "
        "revisão, e sem tempo de recuperação."]


def test_indexador():
    assert _stress.titulo_indexador(_pior_a()) == "🏦 Renda fixa por indexador — Cenário A"
    assert f">{_stress.titulo_indexador(_pior_a())}</div>" in INDEXADOR_TITULO_HTML
    linhas = _stress.linhas_indexador(_pior_a())
    assert list(linhas[0]) == INDEXADOR_TABELA["colunas"]
    assert linhas == INDEXADOR_TABELA["linhas"]
    assert _stress.linhas_indexador(_pior_b()) == []
    assert _stress.sem_vencimento(_pior_a()) == ["TIPCA2029"]
    assert _stress.sem_vencimento(_pior_b()) == []


def test_classes():
    assert _stress.titulo_classes(_pior_a()) == "🎯 Onde a perda se concentra — Cenário A"
    assert f">{_stress.titulo_classes(_pior_a())}</div>" in CLASSES_TITULO_HTML
    linhas = _stress.linhas_classes(_pior_a(), 30000.0)
    assert list(linhas[0]) == CLASSES_TABELA["colunas"]
    assert linhas == CLASSES_TABELA["linhas"]
    assert _stress.linhas_classes(_pior_b(), 15000.0) == []
    sem_perda = _stress.linhas_classes(_pior_a(), 0.0)
    assert [r["Contribuição"] for r in sem_perda] == [0.0, 0.0]


def test_linhas_cenarios():
    linhas = _stress.linhas_cenarios(_stress.ordenar(_resultados()))
    assert list(linhas[0]) == CENARIOS_TABELA["colunas"]
    # O DataFrame da view converte o int em float por causa do None (NaN).
    assert [r["Recuperação"] for r in linhas] == [18, None, 2]
    assert [{**r, "Recuperação": None if r["Recuperação"] is None
             else float(r["Recuperação"])} for r in linhas] == CENARIOS_TABELA["linhas"]


# ── a view, delegando, desenha o mesmo de antes ─────────────────────────────

def test_view_render_pior_completo(monkeypatch):
    assert _capturar(monkeypatch, _pior_a()) == RENDER_A


def test_view_render_pior_em_curso_sem_tabelas(monkeypatch):
    assert _capturar(monkeypatch, _pior_b()) == RENDER_B


def test_view_render_sem_posicoes(monkeypatch):
    assert _capturar(monkeypatch, None, posicoes=()) == RENDER_SEM_POSICOES


def test_view_render_modulo_quebrado(monkeypatch):
    assert _capturar(monkeypatch, None, modulo_quebrado=True) == RENDER_MODULO_QUEBRADO
