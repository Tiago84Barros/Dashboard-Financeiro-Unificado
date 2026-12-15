"""Confronto com o Portfólio Global na web (etapa 4g2). Dado sintético.

O teste de ouro roda o ``_render_confronto`` do Streamlit com um ``st``
falso, junta todo o texto que ele escreveria e confere que cada texto do
payload da web (``core.inteligencia_ativos_tela.confronto``) está ali, e que
as funções de lacuna recebem o mesmo que o ``Coletor``.
"""
from __future__ import annotations

from contextlib import contextmanager
from html import escape

import pytest

import api.inteligencia_payload as ip
from core import inteligencia_ativos_tela as web
from core.inteligencia_ativos import confronto_modelo as conf_
from core.inteligencia_ativos import referencia_modelo as refm
from tests.test_inteligencia_ativos_tela_web import _textos
from views import inteligencia_ativos as tela


def _lado(nota, cobertura=80.0, alerta=0.0):
    return conf_.QualidadeLado(nota=nota, cobertura=cobertura,
                               peso_com_alerta=alerta, peso_fragil=0.0,
                               n_ativos=3, n_avaliados=2)


def _confronto(**kw) -> conf_.Confronto:
    base = dict(
        disponivel=True,
        carteira=_lado(1.8, 75.0, 12.0),
        modelo=_lado(2.6, 90.0, 0.0),
        por_classe=(
            conf_.QualidadeClasse("acoes", "Ações", _lado(2.0), _lado(2.7)),
            conf_.QualidadeClasse("fii", "FIIs", _lado(None, 0.0), _lado(2.2)),
        ),
        classes=(
            conf_.DivergenciaClasse("acoes", "Ações", 30.0, 45.0, 35.0,
                                    conf_.MUDAR, "Ações acima do modelo."),
            conf_.DivergenciaClasse("fii", "FIIs", 20.0, 22.0, 20.0,
                                    conf_.PERMANECER, "FIIs perto do modelo."),
        ),
        divergencias=(
            conf_.Divergencia("AAAA3", "EMPRESA TESTE", "acoes",
                              refm.SO_NA_CARTEIRA, None, 15.0, conf_.MUDAR,
                              "Fora do modelo e com alerta.",
                              motivos=("Margem caiu",)),
        ),
        candidatos=(
            conf_.Divergencia("DDDD3", "EMPRESA TESTE D", "acoes",
                              refm.SO_NO_MODELO, 4.0, None, conf_.INCLUIR,
                              "Qualidade forte e preço razoável.",
                              qualidade="Forte", nota=2.8),
            conf_.Divergencia("EEEE3", "EMPRESA TESTE E", "acoes",
                              refm.SO_NO_MODELO, 2.0, None, conf_.NAO_INCLUIR,
                              "Alerta eliminatório."),
        ),
        substituicoes=(
            conf_.Substituicao("AAAA3", "EMPRESA TESTE", "CCCC3",
                               "EMPRESA TESTE C", "acoes", conf_.TROCA, True,
                               "Melhor na qualidade, não pior no preço.",
                               motivos=("ROE maior",), peso_real_sai=15.0,
                               peso_modelo_entra=5.0),
        ),
        sem_substituto=(
            conf_.SemSubstituto("BBBB4", "EMPRESA TESTE B",
                                "Nenhum par claramente superior.",
                                alternativas=("DDDD3: pior no preço",)),
        ),
        nao_avaliados=3,
        aderencia=55.0,
        avisos=("Modelo salvo há mais de 30 dias.",),
    )
    base.update(kw)
    return conf_.Confronto(**base)


class _StFalso:
    """Junta o que o Streamlit escreveria: markdown e rótulos de expander."""

    def __init__(self):
        self.textos: list[str] = []

    def markdown(self, corpo, unsafe_allow_html=False):
        self.textos.append(corpo if unsafe_allow_html else escape(corpo))

    @contextmanager
    def expander(self, rotulo, expanded=False):
        self.textos.append(escape(rotulo))
        yield


@pytest.fixture
def legado(monkeypatch):
    reg = {"avisos": [], "detalhes": []}
    st = _StFalso()
    monkeypatch.setattr(tela, "st", st)
    monkeypatch.setattr(tela, "aviso_lacuna",
                        lambda msg, **kw: reg["avisos"].append(msg))
    monkeypatch.setattr(tela, "detalhe_tecnico",
                        lambda msg, **kw: reg["detalhes"].append(msg))

    def render(c):
        tela._render_confronto(c)
        return "\n".join(st.textos), reg
    return render


def _confere(dado, html):
    faltam = [t for t in _textos(dado) if escape(t) not in html]
    assert not faltam, f"textos da web fora do HTML do Streamlit: {faltam}"


def _mesmas_lacunas(col, reg):
    assert set(col.avisos_crus) == set(reg["avisos"])
    assert set(col.detalhes_crus) == set(reg["detalhes"])


@pytest.mark.parametrize("kw", [
    {},
    {"divergencias": (), "substituicoes": (), "sem_substituto": (),
     "candidatos": (), "nao_avaliados": 0, "avisos": ()},
    {"carteira": _lado(None, 0.0), "aderencia": None, "substituicoes": ()},
], ids=["completo", "secoes_vazias", "sem_leitura"])
def test_confronto_tem_os_textos_da_tela(legado, kw):
    c = _confronto(**kw)
    html, reg = legado(c)
    col = web.Coletor()
    dado = web.confronto(c, col)
    _confere(dado, html)
    _mesmas_lacunas(col, reg)
    assert dado["disponivel"] is True and len(dado["secoes"]) == 3


def test_confronto_completo_monta_kpis_classes_e_secoes():
    dado = web.confronto(_confronto(), web.Coletor())
    assert [k["rotulo"] for k in dado["kpis"]] == [
        "Qualidade média · sua carteira", "Qualidade média · modelo",
        "Peso com alerta eliminatório", "Aderência ao modelo"]
    assert dado["kpis"][2]["tom"] == "atencao"
    assert dado["qualidade_por_classe"][1]["carteira"] == {
        "rotulo": "sem leitura", "nota": None, "tom": "mudo"}
    acentuadas = [k["rotulo"] for k in dado["distribuicao"] if k["acentuada"]]
    assert acentuadas == ["Ações"]
    assert [x["texto"] for x in dado["leituras"]] == ["Ações acima do modelo."]
    div, subs, cand = dado["secoes"]
    assert (div["aberta"], subs["aberta"], cand["aberta"]) == (False, True, False)
    assert subs["itens"][0]["ticker"] == "AAAA3"
    assert subs["itens"][0]["entra"] == "CCCC3"
    assert subs["itens_extra"][0]["motivos"] == ["DDDD3: pior no preço"]
    assert cand["titulo"].endswith("(1 candidato)")
    assert cand["notas"] and "3" in cand["notas"][0]


def test_secoes_vazias_dizem_por_que():
    c = _confronto(divergencias=(), substituicoes=(), sem_substituto=(),
                   candidatos=(), nao_avaliados=0)
    div, subs, cand = web.confronto(c, web.Coletor())["secoes"]
    assert div["vazio"] and subs["vazio"] and cand["vazio"]
    assert subs["notas"] == [] and subs["aberta"] is False
    assert cand["titulo"].endswith("(0 candidatos)")


def test_confronto_indisponivel_igual_ao_da_tela(legado):
    c = conf_.indisponivel("sem carteira recomendada salva")
    html, reg = legado(c)
    col = web.Coletor()
    dado = web.confronto(c, col)
    _confere(dado, html)
    _mesmas_lacunas(col, reg)
    assert dado == {"titulo_secao": web.CONFRONTO_TITULO_SECAO,
                    "titulo": web.CONFRONTO_TITULO, "disponivel": False,
                    "texto": "Não disponível."}
    assert col.avisos == [
        "Confronto com o modelo: sem carteira recomendada salva"]


# -- caminho na API -----------------------------------------------------------

_RESULTADO = {"analysis_available": True, "contexto": None, "analises": []}
_CARTEIRA = {"posicoes": [{"ticker": "AAAA3", "quantidade": 1}]}


@pytest.fixture(autouse=True)
def _cache_limpo():
    ip._limpar_cache_inteligencia()
    yield
    ip._limpar_cache_inteligencia()


def test_api_referencia_indisponivel_vira_confronto_indisponivel(monkeypatch):
    monkeypatch.setattr(ip.refm, "carregar",
                        lambda pos: refm.indisponivel("sem modelo salvo"))
    c = ip._confronto(_RESULTADO, _CARTEIRA)
    assert c.disponivel is False and c.motivo == "sem modelo salvo"


def test_api_falha_vira_indisponivel_nomeado(monkeypatch):
    def quebra(pos):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(ip.refm, "carregar", quebra)
    c = ip._confronto(_RESULTADO, _CARTEIRA)
    assert c.disponivel is False
    assert c.motivo == "leitura falhou (RuntimeError)"


def test_api_referencia_lembrada_e_falha_de_leitura_nao(monkeypatch):
    chamadas = []

    def carregar(pos):
        chamadas.append(pos)
        return refm.indisponivel("x", falha_de_leitura=len(chamadas) == 1)
    monkeypatch.setattr(ip.refm, "carregar", carregar)
    ip._referencia(_CARTEIRA)
    ip._referencia(_CARTEIRA)   # a 1ª foi falha de leitura: lê de novo
    ip._referencia(_CARTEIRA)   # a 2ª ficou lembrada
    assert len(chamadas) == 2


def test_api_avaliacao_que_falha_vira_sem_avaliacao_e_nao_fica(monkeypatch):
    linha = refm.LinhaAtivo.__new__(refm.LinhaAtivo)
    object.__setattr__(linha, "ticker", "DDDD3")
    monkeypatch.setattr(ip.conf_, "a_avaliar", lambda ref: [linha])
    tentativas = []

    def ler(lin):
        tentativas.append(lin.ticker)
        if len(tentativas) == 1:
            raise ValueError("provedor fora")
        return ("aval", {"p_l": 9.0})
    monkeypatch.setattr(ip, "_ler_ativo_do_modelo", ler)
    assert ip._avaliacoes_do_modelo(None) == ({"DDDD3": None}, {})
    assert ip._avaliacoes_do_modelo(None) == (
        {"DDDD3": "aval"}, {"DDDD3": {"p_l": 9.0}})
    assert ip._avaliacoes_do_modelo(None)[0] == {"DDDD3": "aval"}
    assert tentativas == ["DDDD3", "DDDD3"]


def test_api_monta_o_confronto_com_o_contexto(monkeypatch):
    ref = refm.ReferenciaModelo(disponivel=True)
    monkeypatch.setattr(ip, "_referencia", lambda carteira: ref)
    monkeypatch.setattr(ip, "_avaliacoes_do_modelo", lambda r: ({}, {}))
    monkeypatch.setattr(ip.vd, "vereditos_da_carteira", lambda res: {})
    visto = {}

    def montar(r, vereditos, avals, **kw):
        visto.update(kw, ref=r)
        return _confronto()
    monkeypatch.setattr(ip.conf_, "montar", montar)
    ctx = type("Ctx", (), {"alocacao_alvo": {"acoes": 30.0},
                           "limite_por_ativo": 10.0})()
    c = ip._confronto({**_RESULTADO, "contexto": ctx}, _CARTEIRA)
    assert c.disponivel is True and visto["ref"] is ref
    assert visto["alocacao_estrategia"] == {"acoes": 30.0}
    assert visto["limite_por_ativo"] == 10.0
