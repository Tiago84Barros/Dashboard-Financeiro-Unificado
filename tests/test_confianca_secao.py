# -*- coding: utf-8 -*-
"""Confiança por seção: o que não foi medido não pode virar 100%.

Esta é a propriedade central do módulo, e ela existe porque o erro contrário
já aconteceu: uma faixa de validação que rejeitava valor absurdo gravava NULL
e matava a checagem que o lia (A-124). Aqui o análogo seria assumir perfeição
num componente que ninguém olhou.
"""
import pytest

from core.confianca_secao import (
    FAIXA_ALTA,
    FAIXA_MEDIA,
    Componente,
    ConfiancaSecao,
    _frescor_pct,
    confianca_global,
)


def _sec(*comps, secao="S", notas=()):
    return ConfiancaSecao(secao, tuple(comps), notas=notas)


class _EngineFora:
    def connect(self):
        raise RuntimeError("banco fora")


def test_secoes_com_chat_do_ativo_declaram_o_detalhe_do_armazem():
    """Desde 08/11/2026 o chat do ativo cita o detalhe e a varredura do
    armazem, lidos pelo tunel. A nota nao mede essa fonte (a producao nao
    alcanca o armazem) -- entao declara, nas tres secoes, que ela existe e
    fica fora da nota. Declarar e a regra do modulo para o que nao se mede."""
    from core.confianca_secao import (
        NOTA_DETALHE_DO_CHAT,
        confianca_b3,
        confianca_fii,
        confianca_us,
    )

    for secao in (confianca_b3, confianca_fii, confianca_us):
        assert NOTA_DETALHE_DO_CHAT in secao(engine=_EngineFora()).notas, secao.__name__


def test_secoes_com_macro_na_avaliacao_declaram_a_fonte():
    """A aba Avaliação de Portfólio mostra cards macro que nenhum componente
    mede: as três seções dizem que a fonte existe e fica fora da nota."""
    from core.confianca_secao import (
        NOTA_MACRO_AVALIACAO,
        confianca_b3,
        confianca_fii,
        confianca_us,
    )

    for secao in (confianca_b3, confianca_fii, confianca_us):
        assert NOTA_MACRO_AVALIACAO in secao(engine=_EngineFora()).notas, secao.__name__


def test_secoes_com_quanto_de_bolsa_no_chat_declaram_a_fonte():
    """Desde 23/12/2026 os chats do Portfolio Global e da Visao Geral de
    Investimentos citam a estrategia salva e a carteira de verdade (quanto de
    bolsa combina com a queda tolerada). Nenhum componente mede isso: a secao
    declara que a fonte existe e fica fora da nota."""
    from core.confianca_secao import (
        NOTA_ENCAIXE_DO_CHAT,
        confianca_investimentos,
        confianca_portfolio_global,
    )

    assert "estrategia" in NOTA_ENCAIXE_DO_CHAT and "fora da nota" in NOTA_ENCAIXE_DO_CHAT
    for secao in (confianca_portfolio_global, confianca_investimentos):
        assert NOTA_ENCAIXE_DO_CHAT in secao(engine=_EngineFora()).notas, secao.__name__


def test_secoes_com_globo_na_criacao_declaram_a_fonte():
    """As quatro telas web de criacao de carteira mostram o globo. O lugar de
    cada nome e uma fonte que nenhum componente mede: a secao declara."""
    from core.confianca_secao import (
        NOTA_GLOBO,
        confianca_b3,
        confianca_fii,
        confianca_portfolio_global,
        confianca_us,
    )

    assert "fora da nota" in NOTA_GLOBO
    for secao in (confianca_b3, confianca_fii, confianca_us, confianca_portfolio_global):
        assert NOTA_GLOBO in secao(engine=_EngineFora()).notas, secao.__name__


def test_nao_medido_sai_da_media_em_vez_de_virar_cem():
    """Se o não medido contasse 100, a seção daria 75% em vez de 50%."""
    s = _sec(Componente("a", 50.0, 0.5, ""), Componente("b", None, 0.5, ""))
    assert s.pct == pytest.approx(50.0)
    assert s.cobertura_da_medicao == pytest.approx(0.5)
    assert [c.nome for c in s.nao_medidos] == ["b"]


def test_nao_medido_tambem_nao_vira_zero():
    """Zero acusaria defeito não observado; a resposta é 'não medido'."""
    s = _sec(Componente("a", None, 1.0, ""))
    assert s.pct is None
    assert s.faixa == "Nao medido"


def test_pesos_sao_renormalizados_entre_os_medidos():
    s = _sec(Componente("a", 100.0, 0.30, ""),
             Componente("b", 0.0, 0.10, ""),
             Componente("c", None, 0.60, ""))
    assert s.pct == pytest.approx(75.0)


def test_faixas():
    assert _sec(Componente("a", FAIXA_ALTA, 1.0, "")).faixa == "Alta"
    assert _sec(Componente("a", FAIXA_MEDIA, 1.0, "")).faixa == "Media"
    assert _sec(Componente("a", FAIXA_MEDIA - 0.1, 1.0, "")).faixa == "Baixa"


def test_frescor_decai_e_satura_nas_pontas():
    assert _frescor_pct(0, 3, 30) == 100.0
    assert _frescor_pct(3, 3, 30) == 100.0
    assert _frescor_pct(30, 3, 30) == 0.0
    assert _frescor_pct(999, 3, 30) == 0.0
    assert _frescor_pct(None, 3, 30) is None
    meio = _frescor_pct(16, 3, 30)
    assert 45.0 < meio < 55.0


def test_confianca_global_pondera_pela_medicao_efetiva():
    """Seção apoiada em pouca medição pesa menos na manchete: a de 100%
    mediu só 20% do peso, então não deve arrastar o número para cima."""
    forte = _sec(Componente("a", 50.0, 1.0, ""), secao="forte")
    fraca = _sec(Componente("a", 100.0, 0.2, ""),
                 Componente("b", None, 0.8, ""), secao="fraca")
    g = confianca_global([forte, fraca])
    assert g == pytest.approx((50.0 * 1.0 + 100.0 * 0.2) / 1.2)
    assert g < 62.0


def test_global_sem_nada_medido_e_none_nao_zero():
    assert confianca_global([_sec(Componente("a", None, 1.0, ""))]) is None


class _Conn:
    def __init__(self, linha):
        self._linha = linha

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *_a, **_k):
        linha = self._linha

        class _R:
            def one(self):
                return linha
        return _R()


class _EngineCom:
    def __init__(self, linha):
        self._linha = linha

    def connect(self):
        return _Conn(self._linha)


def test_b3_declara_a_selic_mensal_que_o_benchmark_das_safras_le():
    """Revisao do Codex no #763: desde o D13 a tela de Empresas B3 le
    `info_economica_mensal` para a Selic do benchmark das safras. O Grau de
    Confianca tem de nomear a fonte e ate que mes ela vai -- e, com o banco
    fora, dizer "nao medido", nunca sumir com a nota."""
    from datetime import date

    from core.confianca_secao import confianca_b3, nota_selic_mensal

    medida = nota_selic_mensal(_EngineCom((date(2026, 1, 1), 160)))
    assert "info_economica_mensal" in medida
    assert "160 meses" in medida and "2026-01" in medida

    vazia = nota_selic_mensal(_EngineCom((None, 0)))
    assert "meta" in vazia and "info_economica_mensal" in vazia

    fora = nota_selic_mensal(_EngineFora())
    assert "nao medido: RuntimeError" in fora

    secao = confianca_b3(_EngineFora())
    assert any("info_economica_mensal" in n for n in secao.notas)
