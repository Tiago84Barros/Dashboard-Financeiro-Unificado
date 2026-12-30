"""Testes das Tasks 5 e da rodada de correção 2 (views/portfolio_b3_safras.py).

Todos os testes chamam as funções puras extraídas do módulo
(`_resumo_safras`, `_legenda_resumo`, `_tabela_para_exibicao`,
`_column_config_retorno`, `_grafico_barras`) — nunca `render_safras` via
AppTest, que nesta base vaza atribuição de módulo e só falha dentro da
suíte completa no CI (nota de memória `apptest-vaza-atribuicao-de-modulo`).
As tabelas de entrada são montadas à mão com o schema de
`core.b3_safras.COLUNAS_TABELA`, sem passar por Streamlit nem pelo motor.
"""
import ast
import contextlib
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as _st_real

import views.portfolio_b3_safras as mod_safras
from core.b3_safras import COLUNAS_TABELA, tabela_de_safras
from views.portfolio_b3_safras import (
    _COLUNAS_VIES,
    _causa_sem_teste,
    _column_config_vies,
    _fmt_p,
    _fmt_pp,
    _vies_universo,
)

RAIZ = Path(__file__).parents[1]


def _linha(safra, *, completa, mensuravel, estrategia=10.0, ew=8.0,
          selic=6.0, excesso=4.0, peso_ausente=0.0, arrasto=0.0,
          liquido=True):
    """Linha no formato de `core.b3_safras.COLUNAS_TABELA`.

    `arrasto` (pp) é custo de giro + IR: as colunas líquidas saem do bruto
    menos ele. Default 0 para que os testes anteriores ao item 19 meçam o
    mesmo número nas duas leituras. `liquido=False` monta um quadro antigo,
    sem as colunas líquidas."""
    if not mensuravel:
        estrategia = ew = selic = excesso = np.nan
        peso_ausente = 100.0  # core/b3_safras.py: nada observado = 100%
    linha = {
        "Safra": safra, "Exercício-base": safra - 1,
        "Janela": f"abr/{safra} a mar/{safra + 1}",
        "Completa": completa, "Mensurável": mensuravel,
        "Segmentos": 1, "Ativos": 3, "Maiores posições": "AAA, BBB, CCC",
        "Estratégia (%)": estrategia, "Equal-weight (%)": ew,
        "Selic (%)": selic, "Excesso s/ Selic (pp)": excesso,
        "Excesso s/ EW (pp)": excesso - 1.0,
        "Peso sem preço (%)": peso_ausente, "Universo com preço": 3,
    }
    if liquido:
        linha.update({
            "Estratégia líquida (%)": estrategia - arrasto,
            "Excesso líquido s/ Selic (pp)": excesso - arrasto,
            "Excesso líquido s/ EW (pp)": excesso - 1.0 - arrasto,
            "Giro (%)": 0.0 if mensuravel else np.nan,
            "Custo de giro (pp)": 0.3 * arrasto if mensuravel else np.nan,
            "IR (pp)": 0.7 * arrasto if mensuravel else np.nan,
        })
    return linha


def _tabela(linhas, safras_completas):
    df = pd.DataFrame(linhas)
    df.attrs["safras_completas"] = safras_completas
    return df


# ── Task 7 (Bloco 2) — o tamanho do viés de universo ──────────────────────


def _par(linhas_com, completas_com, linhas_sem, completas_sem):
    return (_tabela(linhas_com, completas_com),
            _tabela(linhas_sem, completas_sem))


def _safras_medidas(primeira, retornos):
    """Linhas mensuráveis consecutivas a partir de `primeira`."""
    return [_linha(primeira + i, completa=True, mensuravel=True,
                   estrategia=r)
            for i, r in enumerate(retornos)]


def test_vies_le_attrs_safras_completas_e_nao_a_coluna_completa():
    """Mutação-alvo: trocar `attrs["safras_completas"]` por
    `df["Completa"]` em `_vies_universo`.

    `attrs` é `completa AND mensurável`; a coluna é só `completa`. Uma
    safra pode ter a janela civil fechada e zero pregão observado — ela
    aparece com `Completa=True` e não entra em `attrs`. Aqui a safra 2020
    está nesse estado do lado COM gate: se a população vier da coluna,
    2020 passa a ser declarada "Comparável" e a ressalva que explica a
    célula vazia desaparece da tela.
    """
    com_gate, sem_gate = _par(
        [_linha(2020, completa=True, mensuravel=False),
         _linha(2021, completa=True, mensuravel=True, estrategia=30.0)],
        [2021],
        [_linha(2020, completa=True, mensuravel=True, estrategia=10.0),
         _linha(2021, completa=True, mensuravel=True, estrategia=10.0)],
        [2020, 2021],
    )
    out = _vies_universo(com_gate, sem_gate)

    assert out["n_safras"] == 1
    assert out["medio"] == pytest.approx(20.0)
    linha_2020 = out["comparacao"].set_index("Safra").loc[2020]
    assert bool(linha_2020["Comparável"]) is False
    assert pd.isna(linha_2020["Viés (pp)"])
    assert any("2020" in n and "sem viés" in n for n in out["notas"]), (
        f"a célula vazia da safra 2020 ficou sem explicação: {out['notas']}"
    )


def test_vies_ignora_safra_fora_de_attrs_mesmo_com_retorno_publicado():
    """A mesma regra, sem depender de o valor excluído ser `NaN`.

    O teste acima ainda passaria por acidente se a exclusão viesse do
    `NaN` em vez de `attrs` — aqui a safra 2020 tem retorno publicado dos
    dois lados e `Completa=True`, e mesmo assim está fora de
    `safras_completas` do lado com gate. Só quem lê `attrs` a exclui; quem
    ler a coluna publica um viés de +40 pp que a população não autoriza.
    """
    com_gate, sem_gate = _par(
        [_linha(2020, completa=True, mensuravel=True, estrategia=50.0),
         _linha(2021, completa=True, mensuravel=True, estrategia=30.0)],
        [2021],
        [_linha(2020, completa=True, mensuravel=True, estrategia=10.0),
         _linha(2021, completa=True, mensuravel=True, estrategia=10.0)],
        [2020, 2021],
    )
    out = _vies_universo(com_gate, sem_gate)

    assert out["n_safras"] == 1
    assert out["vies"] == pytest.approx([20.0])
    assert out["medio"] == pytest.approx(20.0)
    # E a linha nao comparavel nao publica numero NENHUM: os dois lados
    # tem retorno, entao a subtracao existe -- e publicar +40 pp ali seria
    # publicar um vies para uma safra que a propria tabela declara fora da
    # populacao, na coluna ao lado.
    assert pd.isna(out["comparacao"].set_index("Safra").loc[2020, "Viés (pp)"])


def test_vies_nunca_publica_selo_verde():
    """Verde no card afirmaria "não há viés de universo".

    Nesta tela verde é conclusão, e "não rejeitei a hipótese nula" não é
    conclusão nenhuma — é ausência de evidência. O critério descartado era
    `positivo=abs(medio) < 1.0`: constante escrita à mão, sem medição
    atrás, que dava selo de aprovação a um viés de 0,9 pp. Os dois
    extremos entram aqui: viés exatamente zero e viés grande.
    """
    zero_com, zero_sem = _par(_safras_medidas(2020, [10.0, 12.0, 8.0]),
                              [2020, 2021, 2022],
                              _safras_medidas(2020, [10.0, 12.0, 8.0]),
                              [2020, 2021, 2022])
    assert _vies_universo(zero_com, zero_sem)["medio"] == pytest.approx(0.0)
    assert _vies_universo(zero_com, zero_sem)["positivo"] is not True

    pequeno_com, pequeno_sem = _par(
        _safras_medidas(2020, [10.9, 12.8, 8.7, 11.6]),
        [2020, 2021, 2022, 2023],
        _safras_medidas(2020, [10.0, 12.0, 8.0, 11.0]),
        [2020, 2021, 2022, 2023])
    out = _vies_universo(pequeno_com, pequeno_sem)
    assert 0 < out["medio"] < 1.0
    assert out["positivo"] is not True, (
        "um viés de menos de 1 pp voltou a ganhar selo verde -- o limiar "
        "escrito à mão é exatamente o defeito que esta regra fechou"
    )


def test_vies_demonstrado_sai_vermelho_e_o_texto_diz_por_quanto():
    """Viés consistente e com dispersão: o teste t tem que concluir, o
    card tem que sair VERMELHO (viés medido é má notícia, não boa) e a
    ressalva tem que trazer p-valor e faixa observada — contagem sozinha
    não diz por quanto."""
    com, sem = _par(_safras_medidas(2020, [20.0, 22.0, 19.0, 21.0, 20.5]),
                    [2020, 2021, 2022, 2023, 2024],
                    _safras_medidas(2020, [10.0, 10.0, 10.0, 10.0, 10.0]),
                    [2020, 2021, 2022, 2023, 2024])
    out = _vies_universo(com, sem)

    assert out["n_safras"] == 5
    assert out["significante"] is True
    assert out["positivo"] is False
    assert out["texto_medio"] == "+10.5 pp"
    assert out["faixa"] == pytest.approx((9.0, 12.0))
    juntas = " ".join(out["notas"])
    assert "+9.0 a +12.0 pp" in juntas, f"a faixa observada sumiu: {juntas}"
    assert "se distingue de zero" in juntas
    assert "p = " in juntas


def test_vies_sem_significancia_nao_afirma_ausencia_de_vies():
    """Ausência de evidência não é evidência de ausência, e a frase tem que
    dizer isso explicitamente: sem essa ressalva, "não se distingue de
    zero" é lido como "não há viés" — e o viés observado continua de pé."""
    com, sem = _par(_safras_medidas(2020, [20.0, -2.0, 15.0, 2.0]),
                    [2020, 2021, 2022, 2023],
                    _safras_medidas(2020, [10.0, 10.0, 10.0, 10.0]),
                    [2020, 2021, 2022, 2023])
    out = _vies_universo(com, sem)

    assert out["significante"] is False
    assert out["positivo"] is None
    juntas = " ".join(out["notas"])
    assert "não é o mesmo que não haver viés" in juntas, (
        f"a tela afirmou ausência de viés a partir de um p-valor alto: {juntas}"
    )


def test_causa_de_nao_haver_teste_separa_as_duas_ausencias():
    """`_causa_sem_teste` cobre duas ausências OPOSTAS: faltam safras, ou
    há safras e as diferenças são todas iguais. Uma frase única culparia
    sempre a primeira e, com 5 safras de viés idêntico, diria que faltaram
    safras — texto de limitação que contradiz o próprio número ao lado."""
    poucas = _causa_sem_teste([3.0])
    assert "1 safra" in poucas and "dispersão" in poucas

    identicas = _causa_sem_teste([3.0, 3.0, 3.0, 3.0, 3.0])
    assert "5 diferenças" in identicas
    assert "+3.0 pp" in identicas
    assert "não há erro-padrão a estimar" in identicas


def test_sem_dispersao_entre_safras_nao_publica_p_valor():
    """Guarda de dispersão herdada de `core.b3_evidence` (relativa, não
    `desvio <= 0.0`): diferenças idênticas não produzem p-valor, e a tela
    tem que dizer por quê em vez de publicar significância fabricada."""
    com, sem = _par(_safras_medidas(2020, [13.0, 15.0, 11.0]),
                    [2020, 2021, 2022],
                    _safras_medidas(2020, [10.0, 12.0, 8.0]),
                    [2020, 2021, 2022])
    out = _vies_universo(com, sem)

    assert out["vies"] == pytest.approx([3.0, 3.0, 3.0])
    assert out["p_bilateral"] is None
    assert out["significante"] is False
    assert any("não há erro-padrão a estimar" in n for n in out["notas"])


def test_safra_que_so_existe_sem_o_gate_e_relatada():
    """O gate não reduz o retorno dessas safras — ele apaga a safra
    inteira. A subtração nunca mostraria isso, porque a linha simplesmente
    não aparece no `merge`: só uma ressalva derivada da diferença entre os
    dois conjuntos de safras conta essa parte do viés."""
    com, sem = _par(_safras_medidas(2021, [30.0]), [2021],
                    _safras_medidas(2020, [10.0, 10.0]), [2020, 2021])
    out = _vies_universo(com, sem)

    assert list(out["comparacao"]["Safra"]) == [2021]
    assert any("2020" in n and "apaga a safra inteira" in n
               for n in out["notas"]), (
        f"a safra que o gate apagou não foi relatada: {out['notas']}"
    )


def test_limitacao_do_vies_deriva_a_causa_observada():
    """"Sem safras suficientes para medir" cobre causas opostas e não
    informa nenhuma. Aqui as duas reconstruções têm safras mensuráveis,
    mas elas não se cruzam — e a frase tem que nomear os dois lados."""
    com, sem = _par(
        [_linha(2020, completa=True, mensuravel=True, estrategia=30.0),
         _linha(2021, completa=True, mensuravel=False)],
        [2020],
        [_linha(2020, completa=True, mensuravel=False),
         _linha(2021, completa=True, mensuravel=True, estrategia=10.0)],
        [2021],
    )
    out = _vies_universo(com, sem)

    assert out["n_safras"] == 0
    assert out["texto_medio"] == "—"
    assert "não se cruzam" in out["limitacao"]
    assert "2020" in out["limitacao"] and "2021" in out["limitacao"]
    assert out["limitacao"] in out["notas"]


def test_vies_com_tabelas_vazias_nao_estoura_e_explica():
    """Antes de rodar a análise as duas tabelas chegam vazias (mas com as
    colunas de `COLUNAS_TABELA`). O bloco não pode estourar nem publicar
    número — e tem que dizer o que faltou."""
    vazia = _tabela(pd.DataFrame(columns=COLUNAS_TABELA), [])
    out = _vies_universo(vazia, vazia)

    assert out["n_safras"] == 0
    assert out["medio"] is None
    assert out["comparacao"].empty
    assert "nenhuma safra em comum" in out["limitacao"]


def test_column_config_do_vies_cobre_as_colunas_numericas():
    """Mesma regra de `_column_config_retorno`: formatação por
    `column_config`, nunca convertendo a coluna para texto — texto faz o
    `st.dataframe` ordenar em ordem alfabética ("-3,0 → 10,0 → 100,0")."""
    config = _column_config_vies()
    assert set(config) == set(_COLUNAS_VIES)


# ── Cabeamento do Bloco 2 (AST, nunca AppTest) ──────────────────────────────


def _funcao_da_view(nome, arquivo="portfolio_b3_safras.py"):
    caminho = RAIZ / "views" / arquivo
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    return next(no for no in ast.walk(arvore)
                if isinstance(no, ast.FunctionDef) and no.name == nome)


def test_render_safras_nao_desenha_o_bloco_2():
    """O Bloco 2 ("Tamanho do viés de universo") saiu da tela por pedido do
    dono do projeto (30/10/2026). `render_vies_universo` segue definida e
    testada abaixo — voltar com ele é uma linha —, mas `render_safras` não a
    chama nem recebe mais a lista sem gate. Inspeção por AST
    (`apptest-vaza-atribuicao-de-modulo`); o alcance é provado por execução
    em `test_render_safras_nao_executa_o_bloco_2`."""
    render = _funcao_da_view("render_safras")
    chamadas = {no.func.id for no in ast.walk(render)
                if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)}
    assert "render_vies_universo" not in chamadas, (
        "render_safras voltou a chamar render_vies_universo -- o Bloco 2 "
        "saiu da tela por decisao do dono do projeto"
    )
    parametros = {a.arg for a in render.args.args + render.args.kwonlyargs}
    assert "resultados_todos" not in parametros


def test_bloco_2_nao_mede_nada_em_rerun_sem_clique(monkeypatch):
    """R2-3: prova por EXECUÇÃO de que o custo fica DEPOIS do portão.

    "Sob demanda, com botão" é decisão do dono do projeto. A versão
    anterior prendia isso pela forma (nenhuma chamada a `tabela_de_safras`
    acima da guarda) e deixava passar o que de fato acontecia:
    `_assinatura_vies` — 0,34 s e ~8 MB por rerun — era calculada ANTES do
    botão e antes do early-return. Computar sempre e só esconder o
    resultado cumpre a aparência da decisão, não a decisão.

    Aqui a medição é CONTADA num rerun sem clique e sem medição guardada:
    tem que ser zero, das duas partes caras.
    """
    mod, falso = _tela_de_safras_falsa(monkeypatch, botao=False)
    contas = {"tabela": 0, "assinatura": 0}
    original_tabela = mod.tabela_de_safras
    original_assinatura = mod._assinatura_vies

    def conta_tabela(*a, **k):
        contas["tabela"] += 1
        return original_tabela(*a, **k)

    def conta_assinatura(*a, **k):
        contas["assinatura"] += 1
        return original_assinatura(*a, **k)

    monkeypatch.setattr(mod, "tabela_de_safras", conta_tabela)
    monkeypatch.setattr(mod, "_assinatura_vies", conta_assinatura)

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    todos = aprovados + [_resultado_b3("B", 2025, ["CCCC3"])]
    precos = _precos_b3(["AAAA3", "BBBB3", "CCCC3"])

    mod.render_vies_universo(aprovados, todos, precos, selic_por_ano={},
                             taxa_selic_aa=0.0)

    assert contas == {"tabela": 0, "assinatura": 0}, (
        f"rerun sem clique pagou a medição: {contas} -- o bloco computa "
        "sempre e só esconde o resultado atrás do botão"
    )
    assert "card" not in falso.nomes() and "dataframe" not in falso.nomes()


def test_bloco_2_mede_quando_alguem_clica(monkeypatch):
    """O outro lado do R2-3: zerar o contador é trivial se o bloco nunca
    medir. Com o clique, as duas partes caras TÊM que rodar."""
    mod, falso = _tela_de_safras_falsa(monkeypatch, botao=True)
    contas = {"tabela": 0, "assinatura": 0}
    original_tabela = mod.tabela_de_safras
    original_assinatura = mod._assinatura_vies
    monkeypatch.setattr(mod, "tabela_de_safras",
                        lambda *a, **k: (contas.__setitem__(
                            "tabela", contas["tabela"] + 1)
                            or original_tabela(*a, **k)))
    monkeypatch.setattr(mod, "_assinatura_vies",
                        lambda *a, **k: (contas.__setitem__(
                            "assinatura", contas["assinatura"] + 1)
                            or original_assinatura(*a, **k)))

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    todos = aprovados + [_resultado_b3("B", 2025, ["CCCC3"])]
    precos = _precos_b3(["AAAA3", "BBBB3", "CCCC3"])

    mod.render_vies_universo(aprovados, todos, precos, selic_por_ano={},
                             taxa_selic_aa=0.0)

    assert contas["tabela"] >= 1 and contas["assinatura"] == 1, (
        f"clicou e a medição não rodou: {contas}"
    )
    assert "card" in falso.nomes()


def test_medicao_guardada_e_redesenhada_com_as_mesmas_ressalvas(monkeypatch):
    """A medição fica em `session_state` e volta nos reruns seguintes.
    Se o caminho do cache republicar só a tabela, os números voltam sem o
    texto que diz o que eles NÃO são — e é o texto que impede o viés de
    ser lido como resultado da estratégia. Os dois caminhos têm que
    desenhar pela mesma função, e isso é contado por execução: a versão
    por AST casava com a FORMA da guarda e quebrou quando o portão virou
    `if not clicou and medido is None`, sem que o comportamento mudasse.
    """
    import views.portfolio_b3_safras as _mod_real
    # O original de verdade, capturado ANTES de qualquer patch: `monkeypatch`
    # só desfaz no teardown, então a segunda rodada leria o espião da
    # primeira como "original" e contaria os desenhos duas vezes.
    original = _mod_real._desenha_vies
    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    precos = _precos_b3(["AAAA3", "BBBB3"])

    def roda(*, botao, com_cache):
        mod, falso = _tela_de_safras_falsa(monkeypatch, botao=botao)
        desenhos = []

        def espia(medicao, **k):
            desenhos.append(medicao)
            return original(medicao, **k)

        monkeypatch.setattr(mod, "_desenha_vies", espia)
        if com_cache:
            falso.session_state["pb3_vies_universo"] = {
                "quando": "01/01/2020 00:00",
                "assinatura": mod._assinatura_vies(None, aprovados, aprovados,
                                                   precos, {}, 0.0),
                "medicao": _vies_universo(
                    *_tabela_vies([13.0, 14.0], [10.0, 10.0])),
            }
        mod.render_vies_universo(aprovados, aprovados, precos,
                                 selic_por_ano={}, taxa_selic_aa=0.0)
        return falso, desenhos

    falso_novo, novos = roda(botao=True, com_cache=False)
    falso_cache, do_cache = roda(botao=False, com_cache=True)

    assert len(novos) == 1 and len(do_cache) == 1, (
        "um dos dois caminhos não desenha por _desenha_vies -- a medição "
        "guardada volta sem as ressalvas"
    )
    assert do_cache[0]["notas"], "a medição do cache voltou sem notas"
    assert falso_cache.legendas(), "o cache republicou número sem ressalva"
    assert "card" in falso_novo.nomes() and "card" in falso_cache.nomes()


def test_ressalvas_do_vies_chegam_como_caption_e_nao_como_tooltip():
    """`ajuda=` vira `title=` do `<div>` do card (`design/componentes.py`),
    isto é, tooltip de hover — invisível no toque. As notas derivadas da
    medição têm que sair por `st.caption`."""
    desenha = _funcao_da_view("_desenha_vies")

    def chaves(no):
        return {n.slice.value for n in ast.walk(no)
                if isinstance(n, ast.Subscript)
                and isinstance(n.slice, ast.Constant)
                and isinstance(n.slice.value, str)}

    em_ajuda = set()
    for no in ast.walk(desenha):
        if isinstance(no, ast.Call):
            for kw in no.keywords:
                if kw.arg == "ajuda":
                    em_ajuda |= chaves(kw.value)
    assert "notas" not in em_ajuda, (
        "as ressalvas do vies viraram tooltip -- `ajuda` e `title=`"
    )

    visiveis = set()
    for no in ast.walk(desenha):
        if isinstance(no, ast.For) and any(
                isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                and c.func.id == "detalhe_tecnico" for c in ast.walk(no)):
            visiveis |= chaves(no)
    assert "notas" in visiveis, (
        f"as notas nao chegam por st.caption -- visiveis: {sorted(visiveis)}"
    )


# ── Rodada de correção 1 ─────────────────────────────────────────────────────


class _Falso:
    """Dublê de `streamlit` para provar ALCANCE, não forma.

    Não é AppTest: nada de runtime, script runner ou atribuição de módulo
    (`apptest-vaza-atribuicao-de-modulo`). É só um objeto que registra o
    que a função chamou, injetado no lugar do `st` do módulo — a única
    forma de um teste falhar quando a função para de DESENHAR, e não
    apenas quando o texto dela muda de forma.
    """

    def __init__(self, botao=False):
        self.chamadas: list[tuple] = []
        self.session_state: dict = {}
        self._botao = botao

    def _reg(self, nome):
        def _f(*a, **k):
            self.chamadas.append((nome, a, k))
            return None
        return _f

    # `column_config` nao e desenho, e construcao de objeto que a funcao
    # devolve -- o dublê deixa passar o modulo real.
    column_config = _st_real.column_config

    def __getattr__(self, nome):
        return self._reg(nome)

    def button(self, *a, **k):
        self.chamadas.append(("button", a, k))
        return self._botao

    def columns(self, n, *a, **k):
        self.chamadas.append(("columns", (n,), k))
        quantas = n if isinstance(n, int) else len(n)
        return [contextlib.nullcontext() for _ in range(quantas)]

    def spinner(self, *a, **k):
        self.chamadas.append(("spinner", a, k))
        return contextlib.nullcontext()

    def caption(self, texto="", *a, **k):
        self.chamadas.append(("caption", (texto,), k))

    def dataframe(self, *a, **k):
        self.chamadas.append(("dataframe", a, k))

    def nomes(self):
        return [c[0] for c in self.chamadas]

    def legendas(self):
        return [c[1][0] for c in self.chamadas if c[0] == "caption"]

    def detalhes(self):
        """Ressalvas que SAIRAM da tela e foram para o log de lacunas."""
        return [c[1][0] for c in self.chamadas if c[0] == "detalhe"]


def _tabela_vies(com, sem, safras=None):
    """Duas tabelas de safras com os retornos dados, prontas para
    `_vies_universo`."""
    safras = safras or list(range(2020, 2020 + len(com)))
    t_com = _tabela([_linha(s, completa=True, mensuravel=True, estrategia=v)
                     for s, v in zip(safras, com)], list(safras))
    t_sem = _tabela([_linha(s, completa=True, mensuravel=True, estrategia=v)
                     for s, v in zip(safras, sem)], list(safras))
    return t_com, t_sem


def test_vies_testa_o_valor_cheio_e_nao_o_arredondado_para_exibicao():
    """A-T7-02: arredondar antes do teste apaga viés demonstrado.

    `[3.04, 3.02, 2.97]` dá p = 2,4e-05; a mesma amostra arredondada para
    exibição vira `[3.0, 3.0, 3.0]`, perde toda a dispersão, e o teste t
    devolve `(None, None)` — a tela publicaria "não têm dispersão entre
    si", que é FALSO sobre o dado, e um viés significante sairia como
    "não testável" com o card neutro.
    """
    com, sem = _tabela_vies([13.04, 13.02, 12.97], [10.0, 10.0, 10.0])
    m = _vies_universo(com, sem)

    assert m["vies"] == pytest.approx([3.04, 3.02, 2.97], abs=1e-9), (
        "a amostra do teste saiu da coluna arredondada de exibição"
    )
    assert m["p_bilateral"] is not None, (
        "dispersão real abaixo da primeira casa decimal foi apagada antes "
        "do teste"
    )
    assert m["p_bilateral"] < 0.001
    assert m["significante"] is True
    assert m["positivo"] is False
    texto = " ".join(m["notas"])
    assert "dispersão entre si" not in texto, (
        "a tela afirma ausência de dispersão sobre um dado que tem "
        "dispersão medida"
    )
    assert list(m["comparacao"]["Viés (pp)"]) == pytest.approx([3.0, 3.0, 3.0])


def test_alfa_do_vies_e_bilateral_e_cada_cauda_le_metade():
    """A-T7-04: sem isto, `meia_cauda = _ALPHA_VIES` transforma o teste em
    20% bilateral e a tela segue imprimindo "α = 0.10, 0.05 por cauda" —
    número publicado que não corresponde à conta feita.

    A amostra abaixo tem p bilateral = 0,115: acima de 0,10, logo NÃO
    significante. Com a meia-cauda errada (0,10 em vez de 0,05) a cauda
    direita (p = 0,057) passaria e o card viraria vermelho.
    """
    valores = [2.0, 0.0, 3.0, -0.5, 2.5]
    com, sem = _tabela_vies([10.0 + v for v in valores], [10.0] * len(valores))
    m = _vies_universo(com, sem)

    assert m["p_bilateral"] == pytest.approx(0.11476192, abs=1e-6)
    assert 0.10 < m["p_bilateral"] < 0.20
    assert m["significante"] is False, (
        "p bilateral acima de α = 0,10 saiu como significante — a "
        "meia-cauda não está lendo α/2"
    )
    assert m["positivo"] is None
    texto = " ".join(m["notas"])
    assert "α = 0.10" in texto and "0.05 por cauda" in texto, (
        "o α impresso tem que ser o α usado na decisão"
    )


def test_p_bilateral_e_o_dobro_da_cauda_menor():
    """A-T7-05: sem dobrar, o p publicado é de um teste unilateral com
    rótulo de bilateral — metade do valor certo, a favor de declarar viés."""
    from core.b3_evidence import teste_t_unilateral

    valores = [2.0, 0.0, 3.0, -0.5, 2.5]
    com, sem = _tabela_vies([10.0 + v for v in valores], [10.0] * len(valores))
    m = _vies_universo(com, sem)

    p_mais = teste_t_unilateral(valores)[1]
    p_menos = teste_t_unilateral([-v for v in valores])[1]
    menor = min(p_mais, p_menos)
    assert m["p_bilateral"] == pytest.approx(min(1.0, 2.0 * menor))
    assert m["p_bilateral"] > menor * 1.5, (
        "o p bilateral saiu sem dobrar a cauda"
    )
    assert _fmt_p(m["p_bilateral"]) in " ".join(m["notas"])


def _tela_de_safras_falsa(monkeypatch, *, botao=False):
    """Injeta o dublê de streamlit no módulo da view."""
    import views.portfolio_b3_safras as mod
    falso = _Falso(botao=botao)
    monkeypatch.setattr(mod, "st", falso)
    monkeypatch.setattr(mod, "card_metrica",
                        lambda *a, **k: falso.chamadas.append(("card", a, k)))
    # Ressalva técnica não é desenhada: vai para o log (pedido de 05/10/2026).
    monkeypatch.setattr(mod, "detalhe_tecnico",
                        lambda msg, **k: falso.chamadas.append(("detalhe", (msg,), k)))
    return mod, falso


def _resultado_b3(segmento, safra, tickers):
    return {
        "segmento": segmento,
        "lids_por_ano": {safra - 1: list(tickers)},
        "pesos_por_ano": {safra - 1: {t: 1.0 / len(tickers) for t in tickers}},
        "tickers": list(tickers),
    }


def _precos_b3(tickers):
    """Mesmo formato que o motor de safras consome: datas no índice,
    tickers nas colunas."""
    datas = pd.DatetimeIndex(["2024-04-30", "2025-03-31"])
    return pd.DataFrame({t: [10.0, 12.0 + i] for i, t in enumerate(tickers)},
                        index=datas)


def test_render_safras_nao_executa_o_bloco_2(monkeypatch):
    """Prova por EXECUÇÃO de que o Bloco 2 saiu da tela (pedido do dono do
    projeto, 30/10/2026): `render_safras` roda inteira com um dublê de
    streamlit e `render_vies_universo` não é chamada."""
    mod, falso = _tela_de_safras_falsa(monkeypatch)
    chamou = []
    monkeypatch.setattr(mod, "render_vies_universo",
                        lambda *a, **k: chamou.append(a))

    mod.render_safras()
    assert not chamou


def test_render_vies_universo_desenha_depois_do_clique(monkeypatch):
    """A-T7-01 (A5): um `return` na primeira linha de
    `render_vies_universo` não muda forma nenhuma e apaga o bloco. Aqui o
    botão é clicado e a função TEM que desenhar: card, ressalvas e tabela.
    """
    mod, falso = _tela_de_safras_falsa(monkeypatch, botao=True)

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    todos = aprovados + [_resultado_b3("B", 2025, ["CCCC3"])]
    precos = _precos_b3(["AAAA3", "BBBB3", "CCCC3"])

    mod.render_vies_universo(aprovados, todos, precos, selic_por_ano={},
                             taxa_selic_aa=0.0)

    nomes = falso.nomes()
    assert "button" in nomes, "o botão do Bloco 2 nem chegou a ser desenhado"
    assert "card" in nomes, "clicou e o card do viés não foi desenhado"
    assert "dataframe" in nomes, "clicou e a tabela do viés não foi desenhada"
    assert falso.detalhes(), "clicou e nenhuma ressalva foi registrada"
    assert not [c for c in falso.legendas() if "viés" in str(c).lower()
                and "point-in-time" in str(c)], "a ressalva voltou para a tela"
    assert "pb3_vies_universo" in falso.session_state


def test_medicao_de_outra_analise_nao_volta_para_a_tela(monkeypatch):
    """A-T7-03: a chave `pb3_vies_universo` sobrevive a um novo "Rodar".

    Sem invalidação, o Bloco 1 mostra a população nova e o Bloco 2
    redesenha a antiga com carimbo de hora velho — duas populações lado a
    lado, sem aviso.
    """
    mod, falso = _tela_de_safras_falsa(monkeypatch, botao=False)
    falso.session_state["pb3_vies_universo"] = {
        "quando": "01/01/2020 00:00",
        "assinatura": "de-outra-analise",
        "medicao": _vies_universo(*_tabela_vies([13.0], [10.0])),
    }

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    mod.render_vies_universo(aprovados, aprovados,
                             _precos_b3(["AAAA3", "BBBB3"]),
                             selic_por_ano={}, taxa_selic_aa=0.0)

    nomes = falso.nomes()
    assert "card" not in nomes and "dataframe" not in nomes, (
        "medição de outra análise foi republicada ao lado de uma população "
        "que não é a dela"
    )
    assert any("não vale para a população atual" in c
               for c in falso.legendas())


def test_medicao_da_mesma_analise_volta_com_as_ressalvas(monkeypatch):
    """O outro lado de A-T7-03: invalidar sempre seria fácil e errado — a
    medição cara tem que voltar quando a população é a mesma."""
    mod, falso = _tela_de_safras_falsa(monkeypatch, botao=False)

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    precos = _precos_b3(["AAAA3", "BBBB3"])
    assinatura = mod._assinatura_vies(None, aprovados, aprovados, precos,
                                      {}, 0.0)
    falso.session_state["pb3_vies_universo"] = {
        "quando": "01/01/2020 00:00",
        "assinatura": assinatura,
        "medicao": _vies_universo(*_tabela_vies([13.0, 14.0], [10.0, 10.0])),
    }

    mod.render_vies_universo(aprovados, aprovados, precos,
                             selic_por_ano={}, taxa_selic_aa=0.0)

    assert "card" in falso.nomes()
    assert falso.legendas(), "voltou o número sem as ressalvas"


def test_assinatura_do_vies_muda_quando_a_populacao_muda():
    """A assinatura tem que enxergar o que move a medição: a tabela do
    Bloco 1, as safras mensuráveis dela e o tamanho das duas listas."""
    import views.portfolio_b3_safras as mod

    t1, _ = _tabela_vies([13.0, 14.0], [10.0, 10.0])
    t2, _ = _tabela_vies([13.0, 99.0], [10.0, 10.0])
    precos = _precos_b3(["AAAA3"])

    def assina(tabela, aprovados, todos):
        return mod._assinatura_vies(tabela, aprovados, todos, precos, {}, 0.0)

    base = assina(t1, [1], [1, 2])

    assert base == assina(t1, [1], [1, 2])
    assert base != assina(t2, [1], [1, 2])
    assert base != assina(t1, [1], [1, 2, 3])
    assert base != assina(t1, [1, 2], [1, 2])
    t3 = t1.copy()
    t3.attrs["safras_completas"] = []
    assert base != assina(t3, [1], [1, 2])


def test_medicao_recem_feita_volta_no_rerun_seguinte(monkeypatch):
    """A assinatura GRAVADA tem que ser a mesma que a leitura confere.

    Sem este teste, gravar uma assinatura que nunca casa passa despercebido:
    a medição cara seria refeita a cada clique e o rerun seguinte publicaria
    "não vale para a população atual" logo depois de medir. Escritor e
    verificador tem que ler a mesma coisa.
    """
    mod, falso = _tela_de_safras_falsa(monkeypatch, botao=True)
    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    todos = aprovados + [_resultado_b3("B", 2025, ["CCCC3"])]
    precos = _precos_b3(["AAAA3", "BBBB3", "CCCC3"])

    mod.render_vies_universo(aprovados, todos, precos, selic_por_ano={},
                             taxa_selic_aa=0.0)
    assert "pb3_vies_universo" in falso.session_state

    # Rerun seguinte, mesma analise, sem clicar.
    falso.chamadas.clear()
    falso._botao = False
    mod.render_vies_universo(aprovados, todos, precos, selic_por_ano={},
                             taxa_selic_aa=0.0)

    assert "card" in falso.nomes(), (
        "a medicao recem-feita nao voltou no rerun -- a assinatura gravada "
        "nao e a que a leitura confere"
    )
    assert not any("não vale para a população atual" in c
                   for c in falso.legendas())


# ── Rodada de correção 2 ─────────────────────────────────────────────────────


def _cenario_de_motor(retornos_com_gate, sem_gate_alvo=10.0):
    """Entradas REAIS do motor: um segmento aprovado e um reprovado, com
    preços de verdade, para `tabela_de_safras` reconstruir as safras.

    Existe porque montar a tabela à mão pula justamente o trecho onde o
    A-T7-02 morava: `core.b3_safras._pct`. Um teste que fabrica a coluna
    `Estratégia (%)` nunca vê o arredondamento do motor.

    Em cada safra o lado com gate rende `r` (um líder, peso 1,0) e o lado
    sem gate rende a média de `r` com o líder reprovado — este calibrado
    para que o lado sem gate dê exatamente `sem_gate_alvo`.
    """
    safras = sorted(retornos_com_gate)
    datas: list[pd.Timestamp] = []
    for ano in safras:
        datas += [pd.Timestamp(f"{ano}-04-30"), pd.Timestamp(f"{ano + 1}-03-31")]
    idx = pd.DatetimeIndex(sorted(set(datas)))

    colunas: dict[str, pd.Series] = {}
    lids_a: dict[int, list[str]] = {}
    lids_b: dict[int, list[str]] = {}
    pesos_a: dict[int, dict[str, float]] = {}
    pesos_b: dict[int, dict[str, float]] = {}
    for ano in safras:
        tk_a, tk_b = f"A{ano % 100}A3", f"B{ano % 100}B3"
        r_a = float(retornos_com_gate[ano])
        r_b = 2.0 * sem_gate_alvo - r_a          # (r_a + r_b) / 2 == alvo
        lids_a[ano] = [tk_a]
        lids_b[ano] = [tk_b]
        pesos_a[ano] = {tk_a: 1.0}
        pesos_b[ano] = {tk_b: 1.0}
        for tk, retorno in ((tk_a, r_a), (tk_b, r_b)):
            serie = pd.Series(index=idx, dtype=float)
            serie[pd.Timestamp(f"{ano}-04-30")] = 100.0
            serie[pd.Timestamp(f"{ano + 1}-03-31")] = 100.0 * (1 + retorno / 100)
            colunas[tk] = serie

    aprovados = [{"setor": "S", "subsetor": "SS", "segmento": "A",
                  "tickers": [f"A{a % 100}A3" for a in safras],
                  "lids_por_ano": lids_a, "pesos_por_ano": pesos_a}]
    todos = aprovados + [{"setor": "S", "subsetor": "SS", "segmento": "B",
                          "tickers": [f"B{a % 100}B3" for a in safras],
                          "lids_por_ano": lids_b, "pesos_por_ano": pesos_b}]
    return aprovados, todos, pd.DataFrame(colunas, index=idx)


def _tabelas_do_motor(retornos_com_gate, sem_gate_alvo=10.0):
    aprovados, todos, precos = _cenario_de_motor(retornos_com_gate,
                                                 sem_gate_alvo)
    hoje = pd.Timestamp("2026-09-21")
    com = tabela_de_safras(aprovados, precos, selic_por_ano={},
                           taxa_selic_aa=0.0, hoje=hoje)
    sem = tabela_de_safras(todos, precos, selic_por_ano={},
                           taxa_selic_aa=0.0, hoje=hoje)
    return com, sem


def test_motor_entrega_o_retorno_cheio_e_nao_quantizado():
    """A-T7-02 na FONTE: `core.b3_safras._pct` arredondava em 1 casa, e a
    coluna `Estratégia (%)` não é só exibida — ela é a ENTRADA de quem
    mede (Bloco 2 subtrai os dois lados; Bloco 3 reamostra o excesso).

    Com `round(v * 100, 1)` de volta no motor, 13,04 / 13,02 / 12,97 saem
    todos como 13,0 e este teste falha na primeira asserção.
    """
    com, _ = _tabelas_do_motor({2022: 13.04, 2023: 13.02, 2024: 12.97})
    assert list(com["Estratégia (%)"]) == pytest.approx([13.04, 13.02, 12.97],
                                                        abs=1e-9), (
        "o motor quantizou o retorno antes de entregá-lo a quem mede"
    )


def test_vies_atravessa_o_motor_real_e_enxerga_a_dispersao():
    """A-T7-02 de ponta a ponta: motor -> tabela -> `_vies_universo`.

    O teste da rodada 1 montava as duas tabelas à mão e por isso passava
    com o arredondamento ainda de pé um andar acima. Aqui os números vêm
    de `tabela_de_safras` sobre preços de verdade: com `_pct` arredondando,
    a amostra vira `[3.0, 3.0, 3.0]`, `p_bilateral` volta `None`, o card
    fica neutro e a tela imprime "não têm dispersão entre si" — falso
    sobre o dado.
    """
    com, sem = _tabelas_do_motor({2022: 13.04, 2023: 13.02, 2024: 12.97})
    m = _vies_universo(com, sem)

    assert m["n_safras"] == 3
    assert m["vies"] == pytest.approx([3.04, 3.02, 2.97], abs=1e-6)
    assert m["p_bilateral"] is not None, (
        "a dispersão real entre as safras foi apagada antes do teste — o "
        "arredondamento voltou ao caminho da medição"
    )
    assert m["p_bilateral"] < 0.001
    assert m["significante"] is True
    texto = " ".join(m["notas"])
    assert "dispersão entre si" not in texto


def test_manchete_do_vies_nunca_publica_zero_em_vermelho():
    """A-N4: corrigir o A-T7-02 na fonte torna alcançável um viés
    significante e minúsculo. Com `{:+.1f}` fixo, `[0.04, 0.02, 0.03,
    0.05, 0.04]` publicava **"+0,0 pp" em vermelho** (p = 0,002):
    significância sem tamanho, que é o oposto do que este bloco existe
    para dizer.
    """
    valores = [0.04, 0.02, 0.03, 0.05, 0.04]
    com, sem = _tabela_vies([10.0 + v for v in valores], [10.0] * len(valores))
    m = _vies_universo(com, sem)

    assert m["significante"] is True and m["positivo"] is False
    assert m["p_bilateral"] < 0.01
    # Arredondado para o vizinho mais proximo (NOVO-3): a media e 0,036 e
    # a manchete publica "+0.04". Truncar em direcao a zero (rodada 3)
    # publicava "+0.03" -- erro de 0,006 contra 0,004, e sistematico numa
    # direcao so, num bloco cujo produto E o tamanho do vies.
    assert m["texto_medio"] == "+0.04 pp", (
        f"a manchete do card vermelho saiu como {m['texto_medio']!r}"
    )
    assert float(m["texto_medio"].split()[0]) != 0.0, (
        "card vermelho com manchete de tamanho zero"
    )
    assert "+0.0 pp" not in " ".join(m["notas"])


def test_vies_significante_abaixo_da_resolucao_publicada_avisa():
    """O outro lado do A-N4: a manchete publica +0,04 pp e a tabela ao
    lado mostra uma coluna de zeros (1 casa). Sem uma frase derivada da
    medição, a contradição aparente fica sem explicação na tela."""
    valores = [0.04, 0.02, 0.03, 0.05, 0.04]
    com, sem = _tabela_vies([10.0 + v for v in valores], [10.0] * len(valores))
    notas = " ".join(_vies_universo(com, sem)["notas"])

    assert "resolução" in notas and "desprezível em tamanho" in notas, (
        f"significância sem tamanho publicada sem ressalva: {notas}"
    )
    assert "+0.04 pp" in notas

    # E o aviso NÃO aparece quando o tamanho é publicável na tabela.
    com2, sem2 = _tabela_vies([13.04, 13.02, 12.97], [10.0, 10.0, 10.0])
    assert "desprezível em tamanho" not in " ".join(
        _vies_universo(com2, sem2)["notas"])


def test_fmt_pp_publica_casas_suficientes_e_nao_inventa_zero():
    assert _fmt_pp(0.0) == "+0.0"
    assert _fmt_pp(3.04) == "+3.0"
    assert _fmt_pp(0.036) == "+0.04"
    assert _fmt_pp(-0.0004) == "-0.0004"
    assert _fmt_pp(None) == "—"
    assert _fmt_pp(float("nan")) == "—"


def test_fmt_pp_nao_se_afasta_do_medido_mais_que_meia_casa():
    """NOVO-2/NOVO-3: a rodada 3 truncava em direção a zero, e o teste
    anterior ("nunca publica número maior que o medido") ABENÇOAVA o
    defeito — `0.29` com 2 casas saía `0.28` e a asserção passava porque
    0,28 < 0,29. A propriedade certa é a distância: publicar a casa
    escolhida não pode afastar o texto do medido mais que meia casa, nas
    DUAS direções. Truncar erra até uma casa inteira, e sempre para o
    mesmo lado — viés sistemático na medida do próprio viés.
    """
    # O caso que motivou o truncamento (R2-2) continua fechado: numa frase
    # cuja casa vem de `_casas_para`, 0,05 sai "+0.05", nunca "+0.1".
    casas_frase = mod_safras._casas_para([0.05, 0.02, 0.10])
    assert _fmt_pp(0.05, casas_frase) == "+0.05", "R2-2 reaberto"
    assert _fmt_pp(0.05) == "+0.05", "R2-2 reaberto no valor sozinho"

    medidos = [i / 100 for i in range(-400, 401)] + [
        0.036, 0.149, -0.149, 0.999, -0.06, 3.999, 0.0499, 2.01, 0.29]
    for valor in medidos:
        for casas in range(1, mod_safras._CASAS_MAX + 1):
            texto = _fmt_pp(valor, casas)
            if texto == "—":
                continue
            distancia = abs(float(texto) - valor)
            assert distancia <= 0.5 * 10.0 ** -casas + 1e-12, (
                f"{valor} com {casas} casa(s) saiu {texto}: distância "
                f"{distancia}, acima de meia casa"
            )
        # E na casa que a frase escolheria, o dígito publicado é o do
        # decimal, não o do produto binário (NOVO-2: 0.29 -> 0.28).
        casas = mod_safras._casas_para([valor])
        assert float(_fmt_pp(valor, casas)) == pytest.approx(
            float(f"{valor:.{casas}f}"), abs=1e-12), (
            f"{valor} publicado como {_fmt_pp(valor, casas)}"
        )


def _numeros_pp(texto):
    return re.findall(r"[+-]\d+\.\d+", texto)


def test_a_mesma_frase_nao_mistura_precisoes():
    """R2-2, segunda metade: "de +0.02 a +0.1 pp" mistura duas precisões
    dentro de uma frase só. Todas as casas de uma frase vêm de
    `_casas_para`, que decide uma vez para todos os números dela."""
    valores = [0.02, 0.10, 0.05, 0.04, 0.03]
    com, sem = _tabela_vies([10.0 + v for v in valores], [10.0] * len(valores))
    for nota in _vies_universo(com, sem)["notas"]:
        casas = {len(n.split(".")[1].split(" ")[0]) for n in _numeros_pp(nota)}
        assert len(casas) <= 1, (
            f"a frase mistura precisões ({sorted(casas)}): {nota}"
        )


def test_faixa_min_max_nao_colapsa_no_cenario_do_a_t7_02():
    """R2-1: o VALOR desquantizou na rodada anterior, a PROSA não. Com
    2,97 a 3,04 a tela publicava "de +3.0 a +3.0 pp entre as safras" — a
    faixa colapsa e volta a afirmar a uniformidade que o teste t acabou de
    negar (p = 2,4e-05). É o A-T7-02 um andar acima, agora no texto."""
    com, sem = _tabela_vies([13.04, 13.02, 12.97], [10.0, 10.0, 10.0])
    m = _vies_universo(com, sem)
    frase = next(n for n in m["notas"] if "entre as safras" in n)

    assert "de +3.0 a +3.0 pp" not in frase, (
        f"a faixa min-max colapsou e afirma uniformidade: {frase}"
    )
    numeros = _numeros_pp(frase)
    assert len(set(numeros)) == len(numeros) >= 3, (
        f"dois extremos distintos saíram com o mesmo texto: {frase}"
    )
    assert "+2.97" in frase and "+3.04" in frase, (
        f"os extremos medidos não são os publicados: {frase}"
    )


def test_manchete_do_cenario_canonico_e_a_media_das_tres_safras():
    """NOVO-4: a manchete do card do cenário canônico (A-T7-02) mudou de
    "+3.0 pp" para "+3.01 pp" quando a precisão passou a vir da dispersão
    entre safras, e nenhum teste a prendia — número publicado mudando sem
    deixar rastro. A manchete é a média (3,01) na casa da frase."""
    com, sem = _tabela_vies([13.04, 13.02, 12.97], [10.0, 10.0, 10.0])
    m = _vies_universo(com, sem)

    assert m["texto_medio"] == "+3.01 pp", (
        f"a manchete do cenário canônico saiu como {m['texto_medio']!r}"
    )
    assert m["medio"] == pytest.approx(3.01, abs=1e-9)


def test_ruido_binario_nao_infla_a_precisao_publicada():
    """NOVO-1: `_casas_para` contava distintos sobre o float CRU, e
    `[3.0, 3.0000000000000995]` — que é o mesmo fato, com o bit que a
    subtração de floats deixa — era lido como dois valores distintos.
    Nenhuma casa até o teto os separava, a função caía no teto e a tela
    publicava "+3.000000 pp": seis casas de precisão falsa.
    """
    assert mod_safras._casas_para([3.0, 3.0000000000000995, 3.0]) == 1

    com, sem = _tabela_vies([13.0, 13.0000000000000995, 13.0],
                            [10.0, 10.0, 10.0])
    frase = _vies_universo(com, sem)["notas"][0]
    assert "+3.000000" not in frase, f"precisão inflada por ruído: {frase}"
    for numero in _numeros_pp(frase):
        assert len(numero.split(".")[1]) <= 2, (
            f"a frase publica {numero} para um viés de 3,0 pp: {frase}"
        )


def test_frase_decimal_nunca_publica_notacao_exponencial():
    """NOVO-1, segunda metade: um viés que é ruído puro ao lado de um viés
    real (`[3.04, 1.95e-14]`) publicava "+2.0e-14" DENTRO de uma frase de
    números decimais. Exponencial não é uma casa a mais — é outro
    formato, e a regra 1 cedendo em silêncio."""
    com, sem = _tabela_vies([13.04, 10.0000000000000195], [10.0, 10.0])
    frase = _vies_universo(com, sem)["notas"][0]

    assert "e-" not in frase and "E-" not in frase, (
        f"notação exponencial dentro da frase decimal: {frase}"
    )
    assert "+3.0" in frase, f"o viés real sumiu da frase: {frase}"


def test_prioridade_das_regras_de_casas_e_explicita_no_teto():
    """NOVO-6: `_casas_para([1.0, 1.0000000001])` devolvia 6 e os dois
    saíam "+1.000000" — a regra 2 (distintos não colidem) desistindo em
    silêncio no teto. A prioridade agora é explícita: distinção é medida
    sobre o valor COMO SERÁ PUBLICADO, então esses dois não são distintos
    e a frase não afirma faixa que o texto não mostra."""
    assert mod_safras._casas_para([1.0, 1.0000000001]) == 1

    com, sem = _tabela_vies([13.0, 13.0000000001], [10.0, 10.0])
    frase = _vies_universo(com, sem)["notas"][0]
    assert "de +3.0 a +3.0 pp" not in frase, (
        f"a frase afirma uma faixa que o texto não mostra: {frase}"
    )
    assert "na casa publicada" in frase, (
        f"extremos iguais publicados como faixa: {frase}"
    )
    # A regra 1 é a única que pode ceder, e só além do teto de casas.
    assert mod_safras._fmt_pp(1.95e-14, 1) == "+0.0"
    assert mod_safras._casas_para([0.05]) == 2


def test_uma_so_regra_de_casas_para_tabela_e_prosa():
    """R2-5: o literal `%.1f` estava em dois `column_config` e a meia casa
    da resolução num terceiro lugar. Mudar o formato da coluna sem mexer
    em `_RESOLUCAO_PP` deixaria a ressalva falando de uma resolução que a
    tabela não tem mais."""
    esperado = f"%.{mod_safras._CASAS_TABELA}f"
    assert mod_safras._FORMATO_TABELA == esperado
    for config in (_column_config_vies(),):
        for col, cfg in config.items():
            assert cfg["type_config"]["format"] == esperado, col
    assert mod_safras._RESOLUCAO_PP == pytest.approx(
        0.5 * 10.0 ** -mod_safras._CASAS_TABELA)


# ── A-N3: a assinatura tem que enxergar o que a medição lê ───────────────────


def _assinatura(mod, *, aprovados=None, todos=None, precos=None,
                selic=None, taxa=0.0, tabela=None):
    return mod._assinatura_vies(tabela, aprovados, todos, precos,
                                selic if selic is not None else {}, taxa)


def test_assinatura_enxerga_o_conteudo_e_nao_so_o_tamanho():
    """A-N3: dois `resultados_todos` de mesmo tamanho e composição
    diferente produziam a MESMA assinatura, com a medição indo de −7,5 pp
    para −87,5 pp. Contar itens não é ler conteúdo."""
    import views.portfolio_b3_safras as mod

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    todos_1 = aprovados + [_resultado_b3("B", 2025, ["CCCC3"])]
    todos_2 = aprovados + [_resultado_b3("B", 2025, ["DDDD3"])]
    precos = _precos_b3(["AAAA3", "BBBB3", "CCCC3", "DDDD3"])

    base = _assinatura(mod, aprovados=aprovados, todos=todos_1, precos=precos)
    assert base == _assinatura(mod, aprovados=aprovados, todos=todos_1,
                               precos=precos)
    assert base != _assinatura(mod, aprovados=aprovados, todos=todos_2,
                               precos=precos), (
        "duas listas sem gate de mesmo tamanho e conteúdo diferente "
        "receberam a mesma assinatura"
    )
    outros_aprovados = [_resultado_b3("A", 2025, ["AAAA3"])]
    assert base != _assinatura(mod, aprovados=outros_aprovados, todos=todos_1,
                               precos=precos)


def test_assinatura_enxerga_os_precos_e_a_selic():
    """Mesma forma, números diferentes: o `shape` não distingue, e os
    preços são metade da medição. A Selic e a taxa de fallback entram na
    mesma conta (`retorno_da_safra`) e não entravam na assinatura."""
    import views.portfolio_b3_safras as mod

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    p1 = _precos_b3(["AAAA3", "BBBB3"])
    p2 = p1 * 2.0
    p2.iloc[0, 0] = p1.iloc[0, 0]        # mesma forma, valores diferentes
    assert p1.shape == p2.shape

    base = _assinatura(mod, aprovados=aprovados, todos=aprovados, precos=p1)
    assert base != _assinatura(mod, aprovados=aprovados, todos=aprovados,
                               precos=p2), "preços diferentes, mesma assinatura"
    assert base != _assinatura(mod, aprovados=aprovados, todos=aprovados,
                               precos=p1, selic={2024: 0.10}), (
        "a Selic observada não entra na assinatura"
    )
    assert base != _assinatura(mod, aprovados=aprovados, todos=aprovados,
                               precos=p1, taxa=0.12), (
        "a taxa de fallback não entra na assinatura"
    )


def test_assinatura_muda_quando_a_medicao_muda_de_verdade():
    """Fecha o laço do A-N3 pelo resultado, não pelas entradas: se duas
    entradas produzem medições diferentes, elas não podem compartilhar
    assinatura — foi assim que −7,5 pp e −87,5 pp colidiram."""
    import views.portfolio_b3_safras as mod

    aprovados = [_resultado_b3("A", 2025, ["AAAA3"])]
    todos_1 = aprovados + [_resultado_b3("B", 2025, ["BBBB3"])]
    todos_2 = aprovados + [_resultado_b3("B", 2025, ["CCCC3"])]
    precos = _precos_b3(["AAAA3", "BBBB3", "CCCC3"])
    hoje = pd.Timestamp("2026-09-21")

    def mede(todos):
        com = tabela_de_safras(aprovados, precos, selic_por_ano={},
                               taxa_selic_aa=0.0, hoje=hoje)
        sem = tabela_de_safras(todos, precos, selic_por_ano={},
                               taxa_selic_aa=0.0, hoje=hoje)
        return _vies_universo(com, sem)["medio"], com

    medio_1, com_1 = mede(todos_1)
    medio_2, com_2 = mede(todos_2)
    assert medio_1 != medio_2, "cenário mal montado: as medições coincidem"

    a1 = _assinatura(mod, aprovados=aprovados, todos=todos_1, precos=precos,
                     tabela=com_1)
    a2 = _assinatura(mod, aprovados=aprovados, todos=todos_2, precos=precos,
                     tabela=com_2)
    assert a1 != a2, (
        f"medições diferentes ({medio_1} e {medio_2}) com a mesma assinatura"
    )


# ── A-N1 / A-N2: alcance dos outros dois blocos ──────────────────────────────


def _valor_constante(no, ambiente):
    """O valor deste nó, quando ele é constante EM TEMPO DE LEITURA.

    Cobre literal (`False`, `0`, `""`), nome ligado a literal no escopo
    lido (`_LIGADO = False` … `if _LIGADO:`) e `and`/`or` entre os dois.
    Qualquer outra coisa devolve `_DESCONHECIDO`: só se conclui morte
    quando o valor é sabido, nunca por não entender a expressão.
    """
    if isinstance(no, ast.Constant):
        return no.value
    if isinstance(no, ast.Name) and no.id in ambiente:
        return ambiente[no.id]
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, ast.Not):
        dentro = _valor_constante(no.operand, ambiente)
        return _DESCONHECIDO if dentro is _DESCONHECIDO else (not dentro)
    if isinstance(no, ast.BoolOp):
        valores = [_valor_constante(v, ambiente) for v in no.values]
        if any(v is _DESCONHECIDO for v in valores):
            # `False and <qualquer coisa>` ainda é falso.
            if isinstance(no.op, ast.And) and any(
                    v is not _DESCONHECIDO and not v for v in valores):
                return False
            if isinstance(no.op, ast.Or) and any(
                    v is not _DESCONHECIDO and v for v in valores):
                return True
            return _DESCONHECIDO
        if isinstance(no.op, ast.And):
            return all(valores)
        return any(valores)
    return _DESCONHECIDO


class _Desconhecido:
    def __repr__(self):
        return "<desconhecido>"


_DESCONHECIDO = _Desconhecido()


def _alcancavel(corpo, alvo, ambiente=None) -> bool:
    """A sentença que satisfaz `alvo` é alcançável neste corpo?

    Percorre os comandos em ordem e para no primeiro terminador
    incondicional (`return`/`raise`/`break`/`continue`): o que vem depois
    dele é código morto. Quando o alvo está dentro de um bloco composto,
    a pergunta é refeita dentro de cada corpo desse bloco.

    Isto NÃO é um teste de presença: um `return` inserido antes da chamada
    deixa a chamada no lugar, e é exatamente o que derruba esta função.
    """
    ambiente = dict(ambiente or {})
    for no in corpo:
        if any(alvo(x) for x in ast.walk(no)):
            if isinstance(no, ast.If):
                condicao = _valor_constante(no.test, ambiente)
                vivos = []
                if condicao is _DESCONHECIDO or condicao:
                    vivos.append(no.body)
                if condicao is _DESCONHECIDO or not condicao:
                    vivos.append(no.orelse or [])
                return any(_alcancavel(b, alvo, ambiente) for b in vivos)
            if isinstance(no, (ast.With, ast.For, ast.While, ast.Try)):
                blocos = [getattr(no, campo, []) or []
                          for campo in ("body", "orelse", "finalbody")]
                blocos += [h.body for h in getattr(no, "handlers", [])]
                return any(_alcancavel(b, alvo, ambiente) for b in blocos)
            return True
        if isinstance(no, ast.Assign) and len(no.targets) == 1 and isinstance(
                no.targets[0], ast.Name):
            valor = _valor_constante(no.value, ambiente)
            if valor is _DESCONHECIDO:
                ambiente.pop(no.targets[0].id, None)
            else:
                ambiente[no.targets[0].id] = valor
        if isinstance(no, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            return False
    return False


def test_chamada_de_render_safras_e_alcancavel_na_tela_b3():
    """A-N1: um `return` antes de `render_safras(` em `views/portfolio_b3.py`
    apaga a tela de safras de uma vez, e a suíte segue verde — o teste de
    AST existente continua ACHANDO a chamada, porque presença não é alcance.

    `render()` tem 2.000 linhas e toca banco, cache e rede: não é
    executável sob o dublê como `render_safras` é.
    A prova aqui é de alcançabilidade no fluxo de comandos — mais fraca que
    executar, e mais forte que achar o nó.
    """
    arvore = ast.parse((RAIZ / "views" / "portfolio_b3.py")
                       .read_text(encoding="utf-8"))
    funcoes = {no.name: no for no in ast.walk(arvore)
               if isinstance(no, ast.FunctionDef)}
    modulo = {no.targets[0].id: no.value.value
              for no in arvore.body
              if isinstance(no, ast.Assign) and len(no.targets) == 1
              and isinstance(no.targets[0], ast.Name)
              and isinstance(no.value, ast.Constant)}

    def chama(nome):
        def alvo(no):
            return (isinstance(no, ast.Call) and isinstance(no.func, ast.Name)
                    and no.func.id == nome)
        return alvo

    # render -> _rota_rota_valor -> render_safras: cada elo tem de estar vivo.
    for origem, destino in (("render", "_rota_rota_valor"),
                            ("_rota_rota_valor", "render_safras")):
        assert any(chama(destino)(x) for x in ast.walk(funcoes[origem])), (
            f"views/portfolio_b3.py::{origem} nao chama {destino}"
        )
        assert _alcancavel(funcoes[origem].body, chama(destino), modulo), (
            f"a chamada de {destino} em {origem} esta em codigo morto -- a "
            "tela de safras nao chega a ser desenhada"
        )


def test_alcancavel_reprova_codigo_depois_de_return():
    """O detector do teste acima tem que reprovar o que ele promete
    reprovar — senão ele é um assert que nunca falha."""
    vivo = ast.parse("def f():\n    if x:\n        return 1\n    alvo()\n")
    morto = ast.parse("def f():\n    return 1\n    alvo()\n")
    dentro_de_if = ast.parse("def f():\n    if x:\n        return 1\n"
                             "        alvo()\n")

    def alvo(no):
        return (isinstance(no, ast.Call) and isinstance(no.func, ast.Name)
                and no.func.id == "alvo")

    assert _alcancavel(vivo.body[0].body, alvo)
    assert not _alcancavel(morto.body[0].body, alvo)
    assert not _alcancavel(dentro_de_if.body[0].body, alvo)

    # A-N1, segunda metade: `return` antes da chamada (M9) morria, mas a
    # MESMA chamada sob condição sempre falsa (M10) sobrevivia — a forma
    # continua lá e a tela some. Guarda constante conhecida é código
    # morto; guarda desconhecida continua sendo alcance.
    falsa = ast.parse("def f():\n    if False:\n        alvo()\n")
    por_nome = ast.parse("def f():\n    liga = False\n    if liga:\n"
                         "        alvo()\n")
    composta = ast.parse("def f():\n    if False and x:\n        alvo()\n")
    de_modulo = ast.parse("def f():\n    if LIGADO:\n        alvo()\n")
    incerta = ast.parse("def f():\n    if x > 3:\n        alvo()\n")

    assert not _alcancavel(falsa.body[0].body, alvo)
    assert not _alcancavel(por_nome.body[0].body, alvo)
    assert not _alcancavel(composta.body[0].body, alvo)
    assert not _alcancavel(de_modulo.body[0].body, alvo, {"LIGADO": False})
    assert _alcancavel(de_modulo.body[0].body, alvo, {"LIGADO": True})
    assert _alcancavel(incerta.body[0].body, alvo), (
        "condição que o detector não sabe avaliar não pode ser tratada "
        "como código morto"
    )


# ── B3-08 (auditoria app4, item 19): líquido como padrão, bruto ao lado ──────


def test_motor_desconta_custo_de_giro_e_ir_da_safra_encadeada():
    """Conta à mão, sobre as entradas REAIS do motor. Cada safra tem um
    líder diferente com peso 1,0 (papel fora da lista de large caps):

    - 2020: só a compra -- uma ponta de 3 + 15 bps = 0,18 pp, IR zero;
    - 2021: vende o líder de 2020 (que rendeu 10%) e compra o novo -- duas
      pontas (0,36 pp) e IR de 15% sobre o ganho realizado, 1 − 1/1,1 da
      carteira (1,3636 pp).
    """
    com, _ = _tabelas_do_motor({2020: 10.0, 2021: 20.0})
    por_safra = com.set_index("Safra")
    assert por_safra.loc[2020, "Custo de giro (pp)"] == pytest.approx(0.18)
    assert por_safra.loc[2020, "IR (pp)"] == pytest.approx(0.0)
    assert por_safra.loc[2020, "Giro (%)"] == pytest.approx(0.0)
    assert por_safra.loc[2021, "Giro (%)"] == pytest.approx(100.0)
    assert por_safra.loc[2021, "Custo de giro (pp)"] == pytest.approx(0.36)
    ir_2021 = 15.0 * (1 - 1 / 1.1)
    assert por_safra.loc[2021, "IR (pp)"] == pytest.approx(ir_2021)
    for safra in (2020, 2021):
        linha = por_safra.loc[safra]
        liquido = (linha["Estratégia (%)"] - linha["Custo de giro (pp)"]
                   - linha["IR (pp)"])
        assert linha["Estratégia líquida (%)"] == pytest.approx(liquido)
        assert linha["Excesso líquido s/ Selic (pp)"] == pytest.approx(
            liquido - linha["Selic (%)"])
        assert linha["Excesso líquido s/ EW (pp)"] == pytest.approx(
            liquido - linha["Equal-weight (%)"])


# ── D13 (17/11/2026): a tela diz qual Selic e qual janela mediu ─────────────


def test_d13_assinatura_vies_muda_so_com_selic_mensal():
    """Sem série mensal, a assinatura é a de antes (medições guardadas não
    caducam à toa); com ela, a assinatura muda, e muda de novo se a série
    mudar."""
    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    precos = _precos_b3(["AAAA3", "BBBB3"])
    base = mod_safras._assinatura_vies(None, aprovados, aprovados, precos, {}, 0.0)
    assert mod_safras._assinatura_vies(None, aprovados, aprovados, precos, {},
                                       0.0, selic_mensal={}) == base
    com = mod_safras._assinatura_vies(None, aprovados, aprovados, precos, {},
                                      0.0, selic_mensal={(2025, 4): 0.14})
    assert com != base
    outra = mod_safras._assinatura_vies(None, aprovados, aprovados, precos, {},
                                        0.0, selic_mensal={(2025, 4): 0.15})
    assert outra != com


# ── Acumulado (R$ 1) pelas carteiras escolhidas ano a ano ──
#
# O acumulado lê as medições gravadas (cada safra com a carteira daquele
# abril), não a tabela acima, que usa os segmentos aprovados hoje.


def test_curva_acumulada_vazia_sem_safras():
    from core.b3_safras import acumulado_das_safras
    from views.portfolio_b3_safras import dados_da_curva_acumulada

    pontos = dados_da_curva_acumulada(acumulado_das_safras({}))
    assert pontos.empty and list(pontos.columns) == ["Data", "Série", "Valor de R$ 1"]


# ── Barras do ano a ano pelas carteiras escolhidas ano a ano ──


def test_barras_medidas_vazias_sem_medicao():
    from views.portfolio_b3_safras import dados_das_barras_medidas
    assert dados_das_barras_medidas({"series": {}}).empty
    assert dados_das_barras_medidas({}).empty
