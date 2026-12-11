"""Análise › Visão Geral: textos e dados num núcleo sem Streamlit (etapa 4e1).

Os literais abaixo foram capturados da view ANTES de ela delegar ao núcleo:
dois trechos de ``with ta:`` foram extraídos, sem mudar uma letra, para
``views.investimentos._vg_resumo`` e ``_vg_destaques_e_graficos`` e rodados
com ``st``, ``aviso_lacuna`` e ``detalhe_tecnico`` falsos. O núcleo tem de
devolver exatamente esses textos e números, e a view, agora delegando, tem de
emitir a mesma sequência (função, codigo, ícone, conteúdo) — é isso que prova
que o Streamlit não mudou.

Dado sintético (repositório público): AAAA3, BBBB4, CCCC11, ZZZZ34, TIPCA2029
e nomes inventados; valores redondos; classes "Classe 1".."Classe 7".
"""
from __future__ import annotations

import copy

import views.investimentos as inv

# ── carteiras sintéticas ────────────────────────────────────────────────────

_NOME_30 = "Companhia Sintética de Teste A"   # 30 caracteres: corte em 24


def _posicoes() -> list[dict]:
    return [
        {"ticker": "AAAA3", "nome": "Empresa Alfa", "classe": "Classe 1",
         "cor": "#00C896", "total_investido": 20000.0, "valor_mercado": 26000.0,
         "pct_carteira": 18.0, "rentab_pct": 30.0},
        {"ticker": "BBBB4", "nome": "Empresa Beta", "classe": "Classe 1",
         "cor": "#00C896", "total_investido": 15000.0, "valor_mercado": 12000.0,
         "pct_carteira": 12.0, "rentab_pct": -20.0},
        {"ticker": "CCCC11", "nome": "Fundo Gama", "classe": "Classe 2",
         "cor": "#4A9EFF", "total_investido": 10000.0, "valor_mercado": 10500.0,
         "pct_carteira": 8.0, "rentab_pct": 5.0},
        {"ticker": "ZZZZ34", "nome": _NOME_30, "classe": "Classe 4",
         "cor": "#9B59B6", "total_investido": 8000.0, "valor_mercado": 8800.0,
         "pct_carteira": 7.0, "rentab_pct": 10.0},
        {"ticker": "TIPCA2029", "nome": "Tesouro IPCA+ 2029", "classe": "Classe 3",
         "cor": "#F6C90E", "total_investido": 25000.0, "valor_mercado": 25500.0,
         "pct_carteira": 9.0, "rentab_pct": None},
        {"ticker": "DDDD3", "nome": "Empresa Delta", "classe": "Classe 1",
         "cor": "#00C896", "total_investido": 800.0, "valor_mercado": 600.0,
         "pct_carteira": 0.5, "rentab_pct": -25.0},
        {"ticker": "EEEE3", "nome": "Empresa Épsilon & Cia", "classe": "Classe 1",
         "cor": "#00C896", "total_investido": 5000.0, "valor_mercado": 5500.0,
         "pct_carteira": 4.0, "rentab_pct": 10.0},
    ]


_PCT_CLASSES = (52.0, 36.0, 5.0, 3.0, 2.0, 1.5, 0.5)
_CORES_CLASSES = ("#00C896", "#4A9EFF", "#F6C90E", "#9B59B6", "#FC5C7D",
                  "#718096", "#E2E8F0")


def _por_classe() -> list[dict]:
    return [
        {"nome": f"Classe {i + 1}", "cor": _CORES_CLASSES[i], "pct_carteira": pct,
         "num_ativos": 1 if i % 2 else 3, "valor_mercado": pct * 1000.0}
        for i, pct in enumerate(_PCT_CLASSES)
    ]


_VM_SETORES = (45000.0, 25000.0, 10000.0, 8000.0, 5000.0, 3000.0, 2000.0,
               1000.0, 1000.0)


def _por_setor() -> list[dict]:
    return [{"nome": f"Setor {i + 1}", "valor_mercado": vm}
            for i, vm in enumerate(_VM_SETORES)]


def carteira_completa() -> dict:
    return {
        "cotacoes_disponiveis": True,
        "n_cotacoes_live": 4, "n_cotacoes_curva": 1, "n_cotacoes_curva_antiga": 1,
        "num_ativos": 7,
        "total_investido": 83800.0, "total_mercado": 88900.0,
        "rentabilidade_total_pct": 6.1, "rentabilidade_total_disponivel": True,
        "diferenca_reais": 5100.0,
        "posicoes": _posicoes(), "por_classe": _por_classe(), "por_setor": _por_setor(),
    }


def carteira_sem_cotacao() -> dict:
    c = carteira_completa()
    c.update({
        "cotacoes_disponiveis": False,
        "n_cotacoes_live": 0, "n_cotacoes_curva": 0, "n_cotacoes_curva_antiga": 0,
        "total_mercado": 80000.0, "rentabilidade_total_pct": -4.5,
        "rentabilidade_total_disponivel": False,
        "posicoes_sem_cambio_historico": ["ZZZZ34"],
        "diferenca_reais": -3800.0,
        "por_classe": _por_classe()[:3],
    })
    return c


def carteira_vazia() -> dict:
    return {
        "num_ativos": 0, "total_investido": 0.0, "total_mercado": 0.0,
        "rentabilidade_total_pct": 0.0,
        "posicoes": [], "por_classe": [], "por_setor": [],
    }


PROVENTOS_COMPLETOS = {"total_12m": 1500.0, "total_ano": 900.0}
PROVENTOS_SO_ANO = {"total_ano": 700.0}


# ── captura da view ─────────────────────────────────────────────────────────

class _Col:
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

    def info(self, texto, **kw):
        self.reg.append(("st.info", None, kw.get("icon"), texto))

    def columns(self, spec, **_kw):
        n = spec if isinstance(spec, int) else len(spec)
        self.reg.append(("st.columns", None, None, n))
        return [_Col() for _ in range(n)]

    def plotly_chart(self, fig, **kw):
        tr = fig.data[0]
        if tr.type == "pie":
            dados = {"labels": list(tr.labels), "values": list(tr.values),
                     "cor": list(tr.marker.colors), "hovertemplate": tr.hovertemplate}
        else:
            dados = {"y": list(tr.y), "x": list(tr.x), "text": list(tr.text),
                     "cor": list(tr.marker.color), "hovertemplate": tr.hovertemplate}
        self.reg.append(("st.plotly_chart", kw.get("key"), None, dados))


def _capturar(monkeypatch, carteira: dict, proventos: dict) -> list[tuple]:
    reg: list[tuple] = []

    def _aviso(mensagem, *, codigo, entidade=None, **_kw):
        reg.append(("aviso_lacuna", codigo, entidade, mensagem))

    def _detalhe(mensagem, *, codigo, entidade=None):
        reg.append(("detalhe_tecnico", codigo, entidade, mensagem))

    monkeypatch.setattr(inv, "st", _St(reg))
    monkeypatch.setattr(inv, "aviso_lacuna", _aviso)
    monkeypatch.setattr(inv, "detalhe_tecnico", _detalhe)
    c = copy.deepcopy(carteira)
    inv._vg_resumo(c, dict(proventos))
    reg.append(("--", None, None, "destaques"))
    inv._vg_destaques_e_graficos(c.get("posicoes", []), c.get("por_classe", []),
                                 c.get("por_setor", []))
    return reg


# ── literais capturados da view antes da mudança ────────────────────────────
# (``_vg_resumo`` e ``_vg_destaques_e_graficos`` com os trechos de ``with ta:``
# copiados sem mudar uma letra; o marcador "--" separa as duas funções)

RENDER_COMPLETA = [('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">📋</span><div><span style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Resumo '
  'do Portfólio</span></div></div>'),
 ('st.columns', None, None, 4),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
  'Total Investido</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '83.800,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">7 ativos · N efetivo: '
  '14.7</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
  'de Mercado</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '88.900,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">4/7 cotações ao vivo · 1/7 '
  'pela curva do Tesouro · 1/7 pela curva do Tesouro desatualizada</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Retorno '
  'Mercado/Custo</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-primary);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">▲ '
  '6.1%</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Mercado − Custo: +R$ 5.100,00 · '
  'sem proventos nem ajuste de aportes</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Renda '
  'Total Recebida (12M)</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '1.500,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Dividendos + JCP + '
  'Rendimentos</div></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.columns', None, None, 6),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 1</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-primary);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">52.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">3 ativos · R$ 52k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 2</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">36.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">1 ativo · R$ 36k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 3</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">5.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">3 ativos · R$ 5k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 4</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-accent);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">3.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">1 ativo · R$ 3k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 5</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-danger);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">2.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">3 ativos · R$ 2k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 6</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-subtle);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">1.5%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">1 ativo · R$ 2k</div></div>'),
 ('--', None, None, 'destaques'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🏆</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Destaques da Carteira</span></div></div>'),
 ('st.columns', None, None, 3),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">🏆 Maior valorização '
  'mercado/custo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Alfa</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '30.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '26.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Companhia '
  'Sintética de T</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '10.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '8.800,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Épsilon &amp; Cia</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ 10.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 5.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Fundo '
  'Gama</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '5.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '10.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Beta</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">▼ '
  '20.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '12.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">📉 Maior queda '
  'mercado/custo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Delta</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">▼ '
  '25.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 600,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Beta</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">▼ '
  '20.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '12.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Fundo '
  'Gama</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '5.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '10.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Companhia '
  'Sintética de T</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '10.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '8.800,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Épsilon &amp; Cia</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ 10.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 5.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">⚖️ Maior Peso</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Alfa</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">18.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 26.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Beta</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-warning);white-space:nowrap;">12.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 12.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Tesouro '
  'IPCA+ 2029</span><span style="font-size:0.80rem;font-weight:700;color:color-mix(in srgb, #CBD5E0, #000 '
  'var(--app-escurece-tinta, 0%));white-space:nowrap;">9.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 25.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Fundo '
  'Gama</span><span style="font-size:0.80rem;font-weight:700;color:color-mix(in srgb, #CBD5E0, #000 '
  'var(--app-escurece-tinta, 0%));white-space:nowrap;">8.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 10.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Companhia '
  'Sintética de T</span><span style="font-size:0.80rem;font-weight:700;color:color-mix(in srgb, #CBD5E0, #000 '
  'var(--app-escurece-tinta, 0%));white-space:nowrap;">7.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 8.800,00</span></span></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">⚠️</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Alertas de Concentração</span></div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="border-left:4px solid var(--app-warning);padding:10px 14px;margin-bottom:8px;background:color-mix(in '
  'srgb, var(--app-warning) 5%, transparent);border-radius:0 8px 8px 0;"><div '
  'style="font-size:0.67rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--app-warning);margin-bottom:3px;">CONCENTRAÇÃO '
  'ELEVADA</div><div style="font-size:0.82rem;color:var(--app-muted);">AAAA3 (Classe 1) representa 18.0% da carteira. '
  'Posições acima de 10% ampliam o risco específico.</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="border-left:4px solid var(--app-warning);padding:10px 14px;margin-bottom:8px;background:color-mix(in '
  'srgb, var(--app-warning) 5%, transparent);border-radius:0 8px 8px 0;"><div '
  'style="font-size:0.67rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--app-warning);margin-bottom:3px;">CONCENTRAÇÃO '
  'ELEVADA</div><div style="font-size:0.82rem;color:var(--app-muted);">BBBB4 (Classe 1) representa 12.0% da carteira. '
  'Posições acima de 10% ampliam o risco específico.</div></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.columns', None, None, 2),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🥧</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Distribuição por Classe de '
  'Ativo</span></div></div>'),
 ('st.plotly_chart',
  'analise_donut',
  None,
  {'cor': ['#00C896', '#4A9EFF', '#F6C90E', '#9B59B6', '#FC5C7D', '#718096', '#E2E8F0'],
   'hovertemplate': '<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>',
   'labels': ['Classe 1', 'Classe 2', 'Classe 3', 'Classe 4', 'Classe 5', 'Classe 6', 'Classe 7'],
   'values': [52000.0, 36000.0, 5000.0, 3000.0, 2000.0, 1500.0, 500.0]}),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🏆</span><div><span style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Top 15 '
  'Posições por Custo</span></div></div>'),
 ('st.plotly_chart',
  'analise_top15',
  None,
  {'cor': ['#00C896', '#00C896', '#9B59B6', '#4A9EFF', '#00C896', '#00C896', '#F6C90E'],
   'hovertemplate': '<b>%{y}</b><br>Custo: R$ %{x:,.0f}<extra></extra>',
   'text': ['R$ 800,00', 'R$ 5.0k', 'R$ 8.0k', 'R$ 10.0k', 'R$ 15.0k', 'R$ 20.0k', 'R$ 25.0k'],
   'x': [800.0, 5000.0, 8000.0, 10000.0, 15000.0, 20000.0, 25000.0],
   'y': ['Empresa Delta',
         'Empresa Épsilon & Cia',
         'Companhia Sintética de T',
         'Fundo Gama',
         'Empresa Beta',
         'Empresa Alfa',
         'Tesouro IPCA+ 2029']}),
 ('st.markdown', None, None, '<br>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">📊</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Concentração</span></div></div>'),
 ('st.columns', None, None, 2),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">Por Classe de Ativo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#00C896;display:inline-block"></span>Classe 1</span><span '
  'style="font-weight:700;color:var(--app-danger)">52.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#00C896;width:52%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 52.000,00 · 3 '
  'ativos</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#4A9EFF;display:inline-block"></span>Classe 2</span><span '
  'style="font-weight:700;color:var(--app-warning)">36.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:36%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 36.000,00 · 1 '
  'ativo</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#F6C90E;display:inline-block"></span>Classe 3</span><span '
  'style="font-weight:700;color:var(--app-primary)">5.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#F6C90E;width:5%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 5.000,00 · 3 '
  'ativos</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#9B59B6;display:inline-block"></span>Classe 4</span><span '
  'style="font-weight:700;color:var(--app-primary)">3.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#9B59B6;width:3%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 3.000,00 · 1 '
  'ativo</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#FC5C7D;display:inline-block"></span>Classe 5</span><span '
  'style="font-weight:700;color:var(--app-primary)">2.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#FC5C7D;width:2%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 2.000,00 · 3 '
  'ativos</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#718096;display:inline-block"></span>Classe 6</span><span '
  'style="font-weight:700;color:var(--app-primary)">1.5%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#718096;width:2%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 1.500,00 · 1 '
  'ativo</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#E2E8F0;display:inline-block"></span>Classe 7</span><span '
  'style="font-weight:700;color:var(--app-primary)">0.5%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#E2E8F0;width:0%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 500,00 · 3 '
  'ativos</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">Por Setor</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '1</span><span style="font-weight:700;color:var(--app-danger)">45.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#FC5C7D;width:45%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 45.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '2</span><span style="font-weight:700;color:var(--app-warning)">25.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#F6C90E;width:25%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 25.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '3</span><span style="font-weight:700;color:var(--app-info)">10.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:10%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 10.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '4</span><span style="font-weight:700;color:var(--app-info)">8.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:8%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 8.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '5</span><span style="font-weight:700;color:var(--app-info)">5.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:5%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 5.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '6</span><span style="font-weight:700;color:var(--app-info)">3.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:3%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 3.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '7</span><span style="font-weight:700;color:var(--app-info)">2.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:2%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 2.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '8</span><span style="font-weight:700;color:var(--app-info)">1.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:1%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 1.000,00</div></div>')]

RENDER_SEM_COTACAO = [('aviso_lacuna',
  'tela.investimentos.sem_cotacoes',
  None,
  'Cotações não disponíveis: é preciso baixar cotações em Configurações > Atualização de Dados (yfinance).'),
 ('st.info', None, '📊', '**Cotações não disponíveis no momento.**'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">📋</span><div><span style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Resumo '
  'do Portfólio</span></div></div>'),
 ('detalhe_tecnico',
  'investimentos.carteira.cotacoes_snapshot',
  None,
  'Sem cotações ao vivo: valores pelas cotações do snapshot XP.'),
 ('st.columns', None, None, 4),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
  'Total Investido</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '83.800,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">7 ativos · N efetivo: '
  '14.7</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
  'de Mercado</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '80.000,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Cotações da última '
  'foto</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Retorno '
  'Mercado/Custo</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-muted);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">Indisponível '
  'em BRL</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Falta câmbio histórico de '
  'aquisição: ZZZZ34</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Renda '
  'Total Recebida (12M)</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '700,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Dividendos + JCP + '
  'Rendimentos</div></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.columns', None, None, 3),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 1</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-primary);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">52.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">3 ativos · R$ 52k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 2</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">36.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">1 ativo · R$ 36k</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:14px 12px '
  '10px;height:100%;"><div '
  'style="font-size:0.55rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:6px;">% '
  'Classe 3</div><div '
  'style="font-size:1.50rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:4px;">5.0%</div><div '
  'style="font-size:0.68rem;color:var(--app-subtle);">3 ativos · R$ 5k</div></div>'),
 ('--', None, None, 'destaques'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🏆</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Destaques da Carteira</span></div></div>'),
 ('st.columns', None, None, 3),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">🏆 Maior valorização '
  'mercado/custo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Alfa</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '30.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '26.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Companhia '
  'Sintética de T</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '10.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '8.800,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Épsilon &amp; Cia</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ 10.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 5.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Fundo '
  'Gama</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '5.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '10.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Beta</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">▼ '
  '20.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '12.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">📉 Maior queda '
  'mercado/custo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Delta</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">▼ '
  '25.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 600,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Beta</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">▼ '
  '20.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '12.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Fundo '
  'Gama</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '5.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '10.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Companhia '
  'Sintética de T</span><span style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ '
  '10.0%&nbsp;<span style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ '
  '8.800,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Épsilon &amp; Cia</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-primary);white-space:nowrap;">▲ 10.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 5.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">⚖️ Maior Peso</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Alfa</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-danger);white-space:nowrap;">18.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 26.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Empresa '
  'Beta</span><span '
  'style="font-size:0.80rem;font-weight:700;color:var(--app-warning);white-space:nowrap;">12.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 12.000,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Tesouro '
  'IPCA+ 2029</span><span style="font-size:0.80rem;font-weight:700;color:color-mix(in srgb, #CBD5E0, #000 '
  'var(--app-escurece-tinta, 0%));white-space:nowrap;">9.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 25.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Fundo '
  'Gama</span><span style="font-size:0.80rem;font-weight:700;color:color-mix(in srgb, #CBD5E0, #000 '
  'var(--app-escurece-tinta, 0%));white-space:nowrap;">8.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 10.500,00</span></span></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid '
  'var(--app-border);"><span '
  'style="font-size:0.82rem;font-weight:700;color:var(--app-text);max-width:54%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Companhia '
  'Sintética de T</span><span style="font-size:0.80rem;font-weight:700;color:color-mix(in srgb, #CBD5E0, #000 '
  'var(--app-escurece-tinta, 0%));white-space:nowrap;">7.0%&nbsp;<span '
  'style="font-size:0.72rem;color:var(--app-subtle);font-weight:400;">R$ 8.800,00</span></span></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">⚠️</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Alertas de Concentração</span></div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="border-left:4px solid var(--app-warning);padding:10px 14px;margin-bottom:8px;background:color-mix(in '
  'srgb, var(--app-warning) 5%, transparent);border-radius:0 8px 8px 0;"><div '
  'style="font-size:0.67rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--app-warning);margin-bottom:3px;">CONCENTRAÇÃO '
  'ELEVADA</div><div style="font-size:0.82rem;color:var(--app-muted);">AAAA3 (Classe 1) representa 18.0% da carteira. '
  'Posições acima de 10% ampliam o risco específico.</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="border-left:4px solid var(--app-warning);padding:10px 14px;margin-bottom:8px;background:color-mix(in '
  'srgb, var(--app-warning) 5%, transparent);border-radius:0 8px 8px 0;"><div '
  'style="font-size:0.67rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--app-warning);margin-bottom:3px;">CONCENTRAÇÃO '
  'ELEVADA</div><div style="font-size:0.82rem;color:var(--app-muted);">BBBB4 (Classe 1) representa 12.0% da carteira. '
  'Posições acima de 10% ampliam o risco específico.</div></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.columns', None, None, 2),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🥧</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Distribuição por Classe de '
  'Ativo</span></div></div>'),
 ('st.plotly_chart',
  'analise_donut',
  None,
  {'cor': ['#00C896', '#4A9EFF', '#F6C90E'],
   'hovertemplate': '<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>',
   'labels': ['Classe 1', 'Classe 2', 'Classe 3'],
   'values': [52000.0, 36000.0, 5000.0]}),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🏆</span><div><span style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Top 15 '
  'Posições por Custo</span></div></div>'),
 ('st.plotly_chart',
  'analise_top15',
  None,
  {'cor': ['#00C896', '#00C896', '#9B59B6', '#4A9EFF', '#00C896', '#00C896', '#F6C90E'],
   'hovertemplate': '<b>%{y}</b><br>Custo: R$ %{x:,.0f}<extra></extra>',
   'text': ['R$ 800,00', 'R$ 5.0k', 'R$ 8.0k', 'R$ 10.0k', 'R$ 15.0k', 'R$ 20.0k', 'R$ 25.0k'],
   'x': [800.0, 5000.0, 8000.0, 10000.0, 15000.0, 20000.0, 25000.0],
   'y': ['Empresa Delta',
         'Empresa Épsilon & Cia',
         'Companhia Sintética de T',
         'Fundo Gama',
         'Empresa Beta',
         'Empresa Alfa',
         'Tesouro IPCA+ 2029']}),
 ('st.markdown', None, None, '<br>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">📊</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Concentração</span></div></div>'),
 ('st.columns', None, None, 2),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">Por Classe de Ativo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#00C896;display:inline-block"></span>Classe 1</span><span '
  'style="font-weight:700;color:var(--app-danger)">52.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#00C896;width:52%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 52.000,00 · 3 '
  'ativos</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#4A9EFF;display:inline-block"></span>Classe 2</span><span '
  'style="font-weight:700;color:var(--app-warning)">36.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:36%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 36.000,00 · 1 '
  'ativo</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span '
  'style="display:flex;align-items:center;gap:6px;"><span '
  'style="width:8px;height:8px;border-radius:50%;background:#F6C90E;display:inline-block"></span>Classe 3</span><span '
  'style="font-weight:700;color:var(--app-primary)">5.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#F6C90E;width:5%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 5.000,00 · 3 '
  'ativos</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">Por Setor</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '1</span><span style="font-weight:700;color:var(--app-danger)">45.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#FC5C7D;width:45%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 45.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '2</span><span style="font-weight:700;color:var(--app-warning)">25.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#F6C90E;width:25%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 25.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '3</span><span style="font-weight:700;color:var(--app-info)">10.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:10%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 10.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '4</span><span style="font-weight:700;color:var(--app-info)">8.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:8%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 8.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '5</span><span style="font-weight:700;color:var(--app-info)">5.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:5%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 5.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '6</span><span style="font-weight:700;color:var(--app-info)">3.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:3%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 3.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '7</span><span style="font-weight:700;color:var(--app-info)">2.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:2%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 2.000,00</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="margin-bottom:10px;"><div '
  'style="display:flex;justify-content:space-between;font-size:0.80rem;color:var(--app-muted);margin-bottom:4px;"><span>Setor '
  '8</span><span style="font-weight:700;color:var(--app-info)">1.0%</span></div><div '
  'style="background:var(--app-border);border-radius:3px;height:5px;"><div '
  'style="background:#4A9EFF;width:1%;height:100%;border-radius:3px;"></div></div><div '
  'style="font-size:0.70rem;color:var(--app-subtle);text-align:right;margin-top:2px;">R$ 1.000,00</div></div>')]

RENDER_VAZIA = [('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">📋</span><div><span style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Resumo '
  'do Portfólio</span></div></div>'),
 ('detalhe_tecnico',
  'investimentos.carteira.cotacoes_snapshot',
  None,
  'Sem cotações ao vivo: valores pelas cotações do snapshot XP.'),
 ('st.columns', None, None, 4),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
  'Total Investido</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '0,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">0 ativos · N efetivo: '
  '0.0</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Valor '
  'de Mercado</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-info);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '0,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Cotações da última '
  'foto</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Retorno '
  'Mercado/Custo</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-primary);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">▲ '
  '0.0%</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Mercado − Custo: +R$ 0,00 · sem '
  'proventos nem ajuste de aportes</div></div>'),
 ('st.markdown',
  None,
  None,
  '<div style="background:var(--app-surface);border:1px solid var(--app-border);border-radius:10px;padding:18px 16px '
  '14px;height:100%;"><div '
  'style="font-size:0.60rem;font-weight:800;text-transform:uppercase;letter-spacing:0.13em;color:var(--app-subtle);margin-bottom:8px;">Renda '
  'Total Recebida (12M)</div><div '
  'style="font-size:1.60rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:6px;">R$ '
  '0,00</div><div style="font-size:0.72rem;color:var(--app-subtle);line-height:1.3;">Dividendos + JCP + '
  'Rendimentos</div></div>'),
 ('--', None, None, 'destaques'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🏆</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Destaques da Carteira</span></div></div>'),
 ('st.markdown', None, None, '<br>'),
 ('st.columns', None, None, 2),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🥧</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Distribuição por Classe de '
  'Ativo</span></div></div>'),
 ('st.caption', None, None, 'Sem dados de alocação.'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">🏆</span><div><span style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Top 15 '
  'Posições por Custo</span></div></div>'),
 ('st.caption', None, None, 'Sem posições.'),
 ('st.markdown', None, None, '<br>'),
 ('st.markdown',
  None,
  None,
  '<div style="display:flex;align-items:center;gap:10px;margin-top:24px;margin-bottom:12px;"><span '
  'style="font-size:1.5rem">📊</span><div><span '
  'style="font-size:1.30rem;font-weight:800;color:var(--app-text);">Concentração</span></div></div>'),
 ('st.columns', None, None, 2),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">Por Classe de Ativo</div>'),
 ('st.markdown',
  None,
  None,
  '<div style="font-size:0.83rem;font-weight:700;color:var(--app-text);margin-bottom:10px;">Por Setor</div>'),
 ('st.caption', None, None, 'Sem dados de setor.')]



def _apos(render: list[tuple], item: tuple, n: int, *, ocorrencia: int = 0) -> list:
    """Os conteúdos dos ``n`` registros que vêm depois de ``item`` na captura."""
    i = [k for k, r in enumerate(render) if r == item][ocorrencia]
    return [r[3] for r in render[i + 1:i + 1 + n]]


def _graficos(render: list[tuple]) -> dict:
    return {r[1]: r[3] for r in render if r[0] == "st.plotly_chart"}


_COLUNAS_4 = ("st.columns", None, None, 4)
_COLUNAS_3 = ("st.columns", None, None, 3)


# ── o núcleo devolve exatamente os textos e números de hoje ─────────────────

import core.investimentos_visao_geral_tela as _vg  # noqa: E402


def test_nucleo_sem_streamlit_plotly_nem_pandas():
    import ast
    import inspect
    arvore = ast.parse(inspect.getsource(_vg))
    nomes = {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
    nomes |= {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
    assert not any(m and m.split(".")[0] in {"streamlit", "plotly", "pandas"}
                   for m in nomes)


def test_constantes_iguais_as_da_view():
    aviso = [r for r in RENDER_SEM_COTACAO if r[0] == "aviso_lacuna"]
    assert aviso == [("aviso_lacuna", "tela.investimentos.sem_cotacoes", None,
                      _vg.AVISO_SEM_COTACOES)]
    assert ("st.info", None, "📊", _vg.INFO_SEM_COTACOES) in RENDER_SEM_COTACAO
    assert ("detalhe_tecnico", "investimentos.carteira.cotacoes_snapshot", None,
            _vg.DETALHE_COTACOES_SNAPSHOT) in RENDER_SEM_COTACAO
    assert _vg.DETALHE_SEM_POSICOES == "Nenhuma posição encontrada: executar o ETL de posições."
    assert _vg.INFO_SEM_POSICOES == "Nenhuma posição encontrada."
    assert _vg.TITULOS_DESTAQUES == {
        "valorizacao": "🏆 Maior valorização mercado/custo",
        "queda": "📉 Maior queda mercado/custo",
        "peso": "⚖️ Maior Peso",
    }
    titulos = _apos(RENDER_COMPLETA, _COLUNAS_3, 1, ocorrencia=0)
    assert titulos[0].endswith(f">{_vg.TITULOS_DESTAQUES['valorizacao']}</div>")
    htmls = [r[3] for r in RENDER_COMPLETA if r[0] == "st.markdown"]
    for chave in ("queda", "peso"):
        assert any(h.endswith(f">{_vg.TITULOS_DESTAQUES[chave]}</div>") for h in htmls)
    assert any(f">{_vg.ROTULO_CONCENTRACAO}</div>" in h for h in htmls)
    legendas = [r[3] for r in RENDER_VAZIA if r[0] == "st.caption"]
    assert legendas == [_vg.CAPTION_SEM_ALOCACAO, _vg.CAPTION_SEM_POSICOES,
                        _vg.CAPTION_SEM_SETOR]


def test_copias_presas_dos_detalhes():
    """O literal do ``detalhe_tecnico`` fica na view (guarda) e se repete no núcleo."""
    import inspect
    fonte = inspect.getsource(inv)
    for literal, constante in (
        ("Sem cotações ao vivo: valores pelas cotações do snapshot XP.",
         _vg.DETALHE_COTACOES_SNAPSHOT),
        ("Nenhuma posição encontrada: executar o ETL de posições.",
         _vg.DETALHE_SEM_POSICOES),
    ):
        assert f'detalhe_tecnico("{literal}",' in fonte, literal
        assert literal == constante


def test_sem_cotacao_viva_e_cotacao_sub():
    assert not _vg.sem_cotacao_viva(carteira_completa())
    assert _vg.sem_cotacao_viva(carteira_sem_cotacao())
    assert _vg.sem_cotacao_viva(carteira_vazia())
    assert not _vg.sem_cotacao_viva({"n_cotacoes_curva_antiga": 1})
    assert _vg.cotacao_sub(carteira_completa()) == (
        "4/7 cotações ao vivo · 1/7 pela curva do Tesouro · "
        "1/7 pela curva do Tesouro desatualizada")
    assert _vg.cotacao_sub(carteira_sem_cotacao()) == "Cotações da última foto"
    assert _vg.cotacao_sub({"n_cotacoes_curva": 2, "num_ativos": 5}) == \
        "2/5 pela curva do Tesouro"


def test_renda_12m():
    assert _vg.renda_12m(PROVENTOS_COMPLETOS) == 1500.0
    assert _vg.renda_12m(PROVENTOS_SO_ANO) == 700.0
    assert _vg.renda_12m({}) == 0.0
    # Falha de proventos é renda desconhecida, não zero.
    assert _vg.renda_12m(None) is None
    assert _vg.renda_12m({"data_source": "error", "total_12m": 999.0}) is None


def test_kpi_renda_desconhecida_mostra_traco():
    renda = _vg.kpis_resumo(carteira_completa(), None)[3]
    assert renda == {"id": "renda", "titulo": "Renda Total Recebida (12M)", "valor": "—",
                     "detalhe": "Dividendos + JCP + Rendimentos", "tom": "alerta"}


def test_kpis_resumo():
    ks = _vg.kpis_resumo(carteira_completa(), 1500.0)
    assert ks == [
        {"id": "investido", "titulo": "Valor Total Investido", "valor": "R$ 83.800,00",
         "detalhe": "7 ativos · N efetivo: 14.7", "tom": "texto"},
        {"id": "mercado", "titulo": "Valor de Mercado", "valor": "R$ 88.900,00",
         "detalhe": "4/7 cotações ao vivo · 1/7 pela curva do Tesouro · "
                    "1/7 pela curva do Tesouro desatualizada", "tom": "info"},
        {"id": "retorno", "titulo": "Retorno Mercado/Custo", "valor": "▲ 6.1%",
         "detalhe": "Mercado − Custo: +R$ 5.100,00 · sem proventos nem ajuste de aportes",
         "tom": "positivo"},
        {"id": "renda", "titulo": "Renda Total Recebida (12M)", "valor": "R$ 1.500,00",
         "detalhe": "Dividendos + JCP + Rendimentos", "tom": "alerta"},
    ]
    sem = _vg.kpis_resumo(carteira_sem_cotacao(), 700.0)[2]
    assert sem == {"id": "retorno", "titulo": "Retorno Mercado/Custo",
                   "valor": "Indisponível em BRL",
                   "detalhe": "Falta câmbio histórico de aquisição: ZZZZ34",
                   "tom": "neutro"}
    sem_lista = {**carteira_sem_cotacao(), "posicoes_sem_cambio_historico": None}
    assert _vg.kpis_resumo(sem_lista, 0.0)[2]["detalhe"] == \
        "Falta câmbio histórico de aquisição: posição USD"
    negativa = {**carteira_sem_cotacao(), "rentabilidade_total_disponivel": True}
    neg = _vg.kpis_resumo(negativa, 0.0)[2]
    assert (neg["valor"], neg["detalhe"], neg["tom"]) == (
        "▼ 4.5%", "Mercado − Custo: -R$ 3.800,00 · sem proventos nem ajuste de aportes",
        "negativo")
    # Sem ``diferenca_reais``: mercado − custo, como a view fazia.
    vazia = _vg.kpis_resumo(carteira_vazia(), 0.0)
    assert vazia[2]["detalhe"] == \
        "Mercado − Custo: +R$ 0,00 · sem proventos nem ajuste de aportes"
    assert vazia[0]["detalhe"] == "0 ativos · N efetivo: 0.0"


def test_kpis_montados_pela_view_iguais_aos_capturados():
    for carteira, proventos, render in (
        (carteira_completa(), PROVENTOS_COMPLETOS, RENDER_COMPLETA),
        (carteira_sem_cotacao(), PROVENTOS_SO_ANO, RENDER_SEM_COTACAO),
        (carteira_vazia(), {}, RENDER_VAZIA),
    ):
        ks = _vg.kpis_resumo(carteira, _vg.renda_12m(proventos))
        htmls = [inv._kpi(k["titulo"], k["valor"], k["detalhe"], inv._COR_TOM[k["tom"]])
                 for k in ks]
        assert htmls == _apos(render, _COLUNAS_4, 4)


def test_cartoes_classe():
    cs = _vg.cartoes_classe(_por_classe())
    assert len(cs) == 6
    assert cs[0] == {"id": "classe-0", "titulo": "% Classe 1", "valor": "52.0%",
                     "detalhe": "3 ativos · R$ 52k", "cor": "#00C896"}
    assert cs[1] == {"id": "classe-1", "titulo": "% Classe 2", "valor": "36.0%",
                     "detalhe": "1 ativo · R$ 36k", "cor": "#4A9EFF"}
    assert [c["id"] for c in cs] == [f"classe-{i}" for i in range(6)]
    assert _vg.cartao_classe(_por_classe()[5])["detalhe"] == "1 ativo · R$ 2k"
    assert len(_vg.cartoes_classe(_por_classe()[:3])) == 3
    assert _vg.cartoes_classe([]) == []
    # O HTML do cartão, montado pela view a partir do núcleo, é o capturado.
    capturado = _apos(RENDER_COMPLETA, ("st.columns", None, None, 6), 6)
    assert [inv._kpi_classe(c) for c in _por_classe()[:6]] == capturado


def test_destaques():
    d = _vg.destaques(_posicoes())
    assert list(d) == ["valorizacao", "queda", "peso"]
    assert d["valorizacao"] == [
        {"nome": "Empresa Alfa", "valor": "R$ 26.000,00", "selo": "▲ 30.0%", "tom": "positivo"},
        {"nome": "Companhia Sintética de T", "valor": "R$ 8.800,00", "selo": "▲ 10.0%",
         "tom": "positivo"},
        {"nome": "Empresa Épsilon & Cia", "valor": "R$ 5.500,00", "selo": "▲ 10.0%",
         "tom": "positivo"},
        {"nome": "Fundo Gama", "valor": "R$ 10.500,00", "selo": "▲ 5.0%", "tom": "positivo"},
        {"nome": "Empresa Beta", "valor": "R$ 12.000,00", "selo": "▼ 20.0%", "tom": "negativo"},
    ]
    assert [(x["nome"], x["selo"], x["tom"]) for x in d["queda"]] == [
        ("Empresa Delta", "▼ 25.0%", "negativo"),
        ("Empresa Beta", "▼ 20.0%", "negativo"),
        ("Fundo Gama", "▲ 5.0%", "positivo"),
        ("Companhia Sintética de T", "▲ 10.0%", "positivo"),
        ("Empresa Épsilon & Cia", "▲ 10.0%", "positivo"),
    ]
    assert [(x["nome"], x["valor"], x["selo"], x["tom"]) for x in d["peso"]] == [
        ("Empresa Alfa", "R$ 26.000,00", "18.0%", "negativo"),
        ("Empresa Beta", "R$ 12.000,00", "12.0%", "alerta"),
        ("Tesouro IPCA+ 2029", "R$ 25.500,00", "9.0%", "texto"),
        ("Fundo Gama", "R$ 10.500,00", "8.0%", "texto"),
        ("Companhia Sintética de T", "R$ 8.800,00", "7.0%", "texto"),
    ]
    # Sem nome, a linha usa o ticker; sem posições, as três listas vêm vazias.
    sem_nome = [{**_posicoes()[0], "nome": ""}]
    assert _vg.destaques(sem_nome)["peso"][0]["nome"] == "AAAA3"
    assert _vg.destaques([]) == {"valorizacao": [], "queda": [], "peso": []}


def test_alertas_concentracao():
    assert _vg.alertas_concentracao(_posicoes()) == [
        {"rotulo": "CONCENTRAÇÃO ELEVADA",
         "texto": "AAAA3 (Classe 1) representa 18.0% da carteira. "
                  "Posições acima de 10% ampliam o risco específico."},
        {"rotulo": "CONCENTRAÇÃO ELEVADA",
         "texto": "BBBB4 (Classe 1) representa 12.0% da carteira. "
                  "Posições acima de 10% ampliam o risco específico."},
    ]
    assert _vg.alertas_concentracao([{**_posicoes()[0], "pct_carteira": 10.0}]) == []
    assert _vg.alertas_concentracao([]) == []


def test_top15_e_o_grafico_invertido():
    top = _vg.top15(_posicoes())
    assert len(top) == 7
    assert [t["valor"] for t in top] == sorted((t["valor"] for t in top), reverse=True)
    assert top[0] == {"nome": "Tesouro IPCA+ 2029", "valor": 25000.0, "texto": "R$ 25.0k",
                      "cor": "#F6C90E"}
    assert top[-1] == {"nome": "Empresa Delta", "valor": 800.0, "texto": "R$ 800,00",
                       "cor": "#00C896"}
    assert top[4]["nome"] == "Companhia Sintética de T"
    grafico = _graficos(RENDER_COMPLETA)["analise_top15"]
    inv_top = list(reversed(top))
    assert [t["nome"] for t in inv_top] == grafico["y"]
    assert [t["valor"] for t in inv_top] == grafico["x"]
    assert [t["texto"] for t in inv_top] == grafico["text"]
    assert [t["cor"] for t in inv_top] == grafico["cor"]
    muitas = [{**_posicoes()[0], "total_investido": float(i)} for i in range(20)]
    assert len(_vg.top15(muitas)) == 15
    assert _vg.top15([]) == []


def test_concentracao_classe():
    cc = _vg.concentracao_classe(_por_classe())
    assert len(cc) == 7
    assert cc[0] == {"nome": "Classe 1", "cor": "#00C896", "pct_texto": "52.0%",
                     "tom": "negativo", "largura": 52.0, "rodape": "R$ 52.000,00 · 3 ativos"}
    assert cc[1]["tom"] == "alerta" and cc[1]["rodape"] == "R$ 36.000,00 · 1 ativo"
    assert [c["tom"] for c in cc[2:]] == ["positivo"] * 5
    assert _vg.concentracao_classe([{**_por_classe()[0], "pct_carteira": 120.0}])[0][
        "largura"] == 100
    assert _vg.concentracao_classe([]) == []


def test_concentracao_setor():
    cs = _vg.concentracao_setor(_por_setor())
    assert len(cs) == 8
    assert cs[0] == {"nome": "Setor 1", "pct_texto": "45.0%", "tom": "negativo",
                     "largura": 45.0, "rodape": "R$ 45.000,00"}
    assert cs[1]["tom"] == "alerta"
    assert [c["tom"] for c in cs[2:]] == ["info"] * 6
    assert cs[-1]["pct_texto"] == "1.0%"
    # Soma zero não divide por zero: o total vira 1, como na view.
    assert _vg.concentracao_setor([{"nome": "S", "valor_mercado": 0.0}])[0]["pct_texto"] == "0.0%"
    assert _vg.concentracao_setor([]) == []


# ── a view, delegando, desenha o mesmo de antes ─────────────────────────────

def test_view_render_carteira_completa(monkeypatch):
    assert _capturar(monkeypatch, carteira_completa(), PROVENTOS_COMPLETOS) == RENDER_COMPLETA


def test_view_render_sem_cotacao(monkeypatch):
    assert _capturar(monkeypatch, carteira_sem_cotacao(), PROVENTOS_SO_ANO) == RENDER_SEM_COTACAO


def test_view_render_carteira_vazia(monkeypatch):
    assert _capturar(monkeypatch, carteira_vazia(), {}) == RENDER_VAZIA
