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
    _COLUNAS_1CASA,
    _COLUNAS_RETORNO,
    _COLUNAS_VIES,
    _CORES_SERIE,
    _causa_sem_teste,
    _column_config_retorno,
    _column_config_vies,
    _expectativa,
    _fmt_p,
    _fmt_pp,
    _grafico_barras,
    _legenda_resumo,
    _resumo_safras,
    _tabela_para_exibicao,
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


# ── C-1: população das médias (attrs["safras_completas"], não "Completa") ──


def test_resumo_usa_attrs_safras_completas_nao_completa_da_tabela():
    """Mutação-alvo: trocar `tabela["Safra"].isin(safras_medidas)` por
    `tabela["Completa"]` sozinha reintroduz o bug que a Task 4 fechou —
    uma safra com janela fechada e zero pregão observado (Completa=True,
    Mensurável=False) entraria na média. Aqui a safra 2020 está nessa
    situação e NÃO está em `safras_completas`; só a 2021 está.
    """
    tabela = _tabela(
        [
            _linha(2020, completa=True, mensuravel=False),
            _linha(2021, completa=True, mensuravel=True),
        ],
        safras_completas=[2021],
    )
    resumo = _resumo_safras(tabela)
    assert resumo["n_medidas"] == 1
    assert resumo["safra_min"] == 2021
    assert resumo["safra_max"] == 2021
    assert list(resumo["completas"]["Safra"]) == [2021]


# ── I-2: a frase sobre a safra vigente é derivada do dado, não do calendário ──


def test_legenda_relata_safra_parcial_quando_ha_linha_incompleta():
    """Reproduz jan-mar (I-2): `safra_vigente_em` devolve o ano anterior,
    que entra no range que `views/portfolio_b3.py` itera, e a safra
    vigente aparece como linha `Completa=False`. A legenda tem que dizer
    isso, não negar que ela exista."""
    tabela = _tabela(
        [
            _linha(2020, completa=True, mensuravel=True),
            _linha(2021, completa=False, mensuravel=False),
        ],
        safras_completas=[2020],
    )
    resumo = _resumo_safras(tabela)
    legenda = _legenda_resumo(resumo)
    assert "2021" in legenda
    assert "está nesta tabela com a janela em curso" in legenda
    assert "não aparece nesta tabela" not in legenda


def test_legenda_nega_safra_vigente_quando_nao_ha_linha_incompleta():
    """Contraparte: de abril a dezembro (sem linha `Completa=False`), a
    afirmação de que a safra vigente não aparece nesta tabela é
    verdadeira e a legenda deve mantê-la."""
    tabela = _tabela(
        [
            _linha(2020, completa=True, mensuravel=True),
            _linha(2021, completa=True, mensuravel=True),
        ],
        safras_completas=[2020, 2021],
    )
    resumo = _resumo_safras(tabela)
    legenda = _legenda_resumo(resumo)
    assert "não aparece nesta tabela" in legenda


# ── I-1: "peso sem preço" agrega só sobre as safras medidas ──


def test_peso_ausente_max_ignora_safra_nao_medida():
    """Mutação-alvo: `tabela["Peso sem preço (%)"].max()` sobre a tabela
    inteira pegaria os 100,0% da safra 2020 (não mensurável, nada
    observado) em vez dos 5,0% da única safra de fato medida."""
    tabela = _tabela(
        [
            _linha(2020, completa=True, mensuravel=False),
            _linha(2021, completa=True, mensuravel=True, peso_ausente=5.0),
        ],
        safras_completas=[2021],
    )
    resumo = _resumo_safras(tabela)
    assert resumo["peso_ausente_max"] == 5.0


# ── m-1: o intervalo da legenda usa as safras medidas, não a tabela inteira ──


def test_legenda_intervalo_usa_safras_medidas_nao_tabela_inteira():
    """Mutação-alvo: `tabela['Safra'].min()/.max()` sobre a tabela inteira
    incluiria 2010 (não mensurável, no PISO) e 2030 (não mensurável, no
    TETO) no intervalo, contradizendo a contagem de safras medidas na
    mesma frase. A re-revisão (m-1) provou que o fixture anterior só
    cobria o piso: mutar `safra_max` de volta para `tabela['Safra'].max()`
    deixava a suíte inteira verde porque não havia safra não mensurável
    acima do intervalo medido. Este fixture tem as duas pontas."""
    tabela = _tabela(
        [
            _linha(2010, completa=True, mensuravel=False),
            _linha(2020, completa=True, mensuravel=True),
            _linha(2021, completa=True, mensuravel=True),
            _linha(2030, completa=True, mensuravel=False),
        ],
        safras_completas=[2020, 2021],
    )
    resumo = _resumo_safras(tabela)
    legenda = _legenda_resumo(resumo)
    # 2010 e 2030 são órfãs (Completa=True, Mensurável=False) e por isso
    # aparecem noutra frase da legenda (achado N-3) — o que este teste
    # prende é a frase de INTERVALO em si, não a ausência total dos anos
    # em qualquer lugar do texto.
    assert "2 safra(s) já encerrada(s) e mensurável(is), de 2020 a 2021." in legenda


def test_legenda_sem_safra_medida_nao_publica_intervalo_vazio():
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=False)],
        safras_completas=[],
    )
    resumo = _resumo_safras(tabela)
    assert resumo["n_medidas"] == 0
    legenda = _legenda_resumo(resumo)
    assert "Nenhuma safra encerrada e mensurável ainda" in legenda


# ── N-3: a safra órfã (Completa=True, Mensurável=False) ganha frase própria ──


def test_legenda_explica_safra_orfa_completa_mas_nao_mensuravel():
    """Reproduz o achado N-3: a safra `Completa=True, Mensurável=False`
    (o mesmo caso do I-1) não cai em `completas` (não foi medida) nem em
    `parciais` (a janela FECHOU) — fica muda nas duas frases anteriores da
    legenda, e a linha aparece em branco na tabela sem explicação.
    Mutação-alvo: remover o bloco de `orfas` de `_legenda_resumo` faz
    este teste falhar."""
    tabela = _tabela(
        [
            _linha(2020, completa=True, mensuravel=False),
            _linha(2021, completa=True, mensuravel=True),
        ],
        safras_completas=[2021],
    )
    resumo = _resumo_safras(tabela)
    assert list(resumo["orfas"]["Safra"]) == [2020]
    legenda = _legenda_resumo(resumo)
    assert "A safra 2020 tem a janela fechada" in legenda
    assert "nenhum pregão foi observado" in legenda


def test_legenda_nao_menciona_orfa_quando_nao_ha_nenhuma():
    """Contraparte: sem safra órfã, a frase de N-3 não deve aparecer."""
    tabela = _tabela(
        [_linha(2021, completa=True, mensuravel=True)],
        safras_completas=[2021],
    )
    resumo = _resumo_safras(tabela)
    assert resumo["orfas"].empty
    legenda = _legenda_resumo(resumo)
    assert "janela fechada, mas nenhum pregão" not in legenda


# ── N-1/m-2: NaN não vira texto (quebrava a ordenação); formatação fica ──
# ── no column_config, sem tocar no dtype numérico das colunas de retorno ──


def test_tabela_exibicao_preserva_dtype_numerico_para_ordenar_corretamente():
    """Mutação-alvo: voltar a
    `.map(lambda v: "—" if pd.isna(v) else f"{v:.1f}")` (o bug do N-1)
    torna a coluna `object`/string, e ordenar por ela passa a comparar
    TEXTO em vez de número. Reproduzido pela revisão: ordenar "-3,0,
    100,0, 9,0, 10,0" em texto devolve "-3.0 → 10.0 → 100.0 → 9.0" — a
    safra de +9 pp aparece ACIMA da de +100 pp. Aqui provamos que o dtype
    segue numérico (`is_numeric_dtype`) e que `sort_values` ordena pelo
    valor, não pelo texto: se a coluna virasse string, `sort_values`
    devolveria a ordem lexicográfica acima em vez da numérica."""
    tabela = _tabela(
        [
            _linha(2020, completa=True, mensuravel=True, estrategia=-3.0),
            _linha(2021, completa=True, mensuravel=True, estrategia=100.0),
            _linha(2022, completa=True, mensuravel=True, estrategia=9.0),
            _linha(2023, completa=True, mensuravel=True, estrategia=10.0),
        ],
        safras_completas=[2020, 2021, 2022, 2023],
    )
    exibicao = _tabela_para_exibicao(tabela)
    assert pd.api.types.is_numeric_dtype(exibicao["Estratégia (%)"])
    ordenada = list(exibicao.sort_values("Estratégia (%)")["Estratégia (%)"])
    assert ordenada == [-3.0, 9.0, 10.0, 100.0]


def test_tabela_exibicao_mantem_nan_numerico_sem_texto_na_celula():
    """A ausência de retorno (safra não mensurável) não vira texto "—"
    dentro da célula — isso é o que quebrava a ordenação (N-1). O motivo
    já está do lado, na coluna "Mensurável"; a célula segue `NaN`
    numérico, e é o `st.column_config.NumberColumn` (testado abaixo) que
    cuida da formatação visual sem alterar o dtype."""
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=False)],
        safras_completas=[],
    )
    exibicao = _tabela_para_exibicao(tabela)
    assert pd.isna(exibicao.loc[0, "Estratégia (%)"])
    assert not bool(exibicao.loc[0, "Mensurável"])


def test_column_config_retorno_formata_como_numero_sem_mudar_dtype():
    """`_column_config_retorno` tem que cobrir exatamente as 4 colunas de
    retorno com `NumberColumn` (tipo "number" no config do Streamlit,
    não "text") — é essa configuração, aplicada em cima de uma coluna que
    continua numérica, que resolve a formatação (1 casa) sem reintroduzir
    o bug de ordenação do N-1."""
    config = _column_config_retorno()
    # Desde a rodada de correção 2 o motor não arredonda mais (A-T7-02) e
    # o formatador passou a cobrir também "Peso sem preço (%)".
    assert set(config) == set(_COLUNAS_1CASA)
    assert set(_COLUNAS_RETORNO) <= set(config)
    for coluna, cfg in config.items():
        assert cfg["type_config"]["type"] == "number", coluna
        assert cfg["type_config"]["format"] == "%.1f", coluna


# ── I-3: o gráfico usa o tema/cores compartilhados da aba, não os default do plotly ──


def test_grafico_barras_usa_plot_layout_transparente():
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=True),
         _linha(2021, completa=True, mensuravel=True)],
        safras_completas=[2020, 2021],
    )
    fig = _grafico_barras(_resumo_safras(tabela)["completas"])
    assert fig.layout.height == 360
    assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)"
    assert fig.layout.plot_bgcolor == "rgba(0,0,0,0)"


def test_grafico_barras_usa_cores_da_aba_para_cada_serie():
    """Mutação-alvo: remover `color_discrete_map` deixa o plotly escolher
    cores default, e a série "Selic" passaria a divergir da cor usada
    para "Selic" no gráfico vizinho (Desempenho da safra vigente)."""
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=True),
         _linha(2021, completa=True, mensuravel=True)],
        safras_completas=[2020, 2021],
    )
    fig = _grafico_barras(_resumo_safras(tabela)["completas"])
    cores_por_serie = {trace.name: trace.marker.color for trace in fig.data}
    assert cores_por_serie == _CORES_SERIE


def test_render_safras_passa_column_config_ao_st_dataframe():
    """Achado NOVO-1 (rodada de correção 3): `_column_config_retorno` é
    testada isolada (`test_column_config_retorno_formata_como_numero_sem_mudar_dtype`),
    mas nada prendia o fato de ela ser *usada* dentro de `render_safras`.
    Remover `column_config=_column_config_retorno()` da chamada
    `st.dataframe` deixava a suíte inteira verde — a tabela volta a
    imprimir `9.130000000000001` sem erro nenhum, porque a formatação é
    só visual e nenhum teste chama `render_safras`.

    Inspeção por AST do código-fonte, não `AppTest` — nesta base o
    AppTest vaza atribuição de módulo e só falha dentro da suíte
    completa no CI, nunca isolado (nota de memória
    `apptest-vaza-atribuicao-de-modulo`)."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    # Desde o PR 784 a tabela sai de um de dois topos chamados por
    # `render_safras`: o medido (escolhas de cada abril) e o reconstruído.
    for nome, config in (("_render_topo_medido", "_column_config_medida"),
                         ("_render_topo_reconstruido", "_column_config_retorno")):
        render = next(
            no for no in ast.walk(arvore)
            if isinstance(no, ast.FunctionDef) and no.name == nome
        )
        chamadas_dataframe = [
            no for no in ast.walk(render)
            if isinstance(no, ast.Call)
            and isinstance(no.func, ast.Attribute)
            and no.func.attr == "dataframe"
        ]
        assert chamadas_dataframe, f"{nome} nao chama st.dataframe"
        configs = {
            kw.value.func.id for chamada in chamadas_dataframe
            for kw in chamada.keywords
            if kw.arg == "column_config" and isinstance(kw.value, ast.Call)
            and isinstance(kw.value.func, ast.Name)
        }
        assert config in configs, (
            f"st.dataframe em {nome} nao recebe column_config={config}() -- "
            "a formatacao de 1 casa nao esta cabeada"
        )


def test_colunas_retorno_esta_contida_em_colunas_tabela():
    """Achado NOVO-1, segundo modo de falha: `st.dataframe` ignora em
    silêncio qualquer chave de `column_config` que não corresponda a
    nenhuma coluna da tabela exibida. Um rename em `_COLUNAS_RETORNO` (ou
    em `core.b3_safras.COLUNAS_TABELA`) sem atualizar o outro lado apaga a
    formatação de `_column_config_retorno` sem nenhum erro, nenhuma
    exceção e nenhum teste vermelho -- exceto este, que prende a
    inclusão diretamente."""
    assert set(_COLUNAS_RETORNO) <= set(COLUNAS_TABELA), (
        "_COLUNAS_RETORNO tem coluna fora de core.b3_safras.COLUNAS_TABELA -- "
        "a formatacao dessa coluna em _column_config_retorno() seria "
        "ignorada em silencio pelo st.dataframe"
    )


# ── Task 6: Bloco 3 — banda (bootstrap) e fragilidade (leave-one-out) ──


_M_ATIVOS = 40


def _pares_do_ano(ano, ic_alvo, *, m=_M_ATIVOS):
    """Pares `(ano, score, retorno)` cujo Rank-IC do ano bate `ic_alvo`.

    A população do Bloco 3 passou a ser `ic_pairs` (rodada 2, A-1), então o
    helper dos testes tem que falar a mesma língua da tela: entrega PARES e
    deixa `pooled_yearly_ics` reduzir, em vez de entregar o IC já reduzido
    por um caminho que a tela não usa. Busca binária sobre uma mistura
    monótona de score ordenado com ruído permutado; erro medido < 0,005.
    """
    from core.b3_pooled_evidence import pooled_yearly_ics

    rng = np.random.default_rng(1000 + ano)
    scores = np.arange(m, dtype=float)
    ruido = rng.permutation(m).astype(float)
    baixo, alto, a = -1.5, 1.5, 0.0
    for _ in range(60):
        a = (baixo + alto) / 2
        retornos = a * scores + (1 - abs(a)) * ruido
        ic = pooled_yearly_ics(
            [(ano, s, r) for s, r in zip(scores, retornos)])[ano]
        if ic < ic_alvo:
            baixo = a
        else:
            alto = a
    retornos = a * scores + (1 - abs(a)) * ruido
    return [(ano, float(sc), float(rt)) for sc, rt in zip(scores, retornos)]


def _res_ic(ic_values, *, ano0=2000, segmento="S", com_pares=True):
    """Resultado de um segmento com os Rank-ICs anuais pedidos.

    Mantém `rank_ic_values` preenchido DE PROPÓSITO: é a lista por
    segmento que a tela lia antes e não pode voltar a ler (A-1). Um teste
    que só entregasse `ic_pairs` deixaria o fallback passar despercebido.
    """
    pares = []
    for i, ic in enumerate(ic_values):
        if ic is None or (isinstance(ic, float) and np.isnan(ic)):
            continue
        pares.extend(_pares_do_ano(ano0 + i, float(ic)))
    res = {"segmento": segmento, "rank_ic_values": list(ic_values)}
    if com_pares:
        res["ic_pairs"] = pares
    return res


def test_expectativa_usa_attrs_safras_completas_nao_completa_da_tabela():
    """Mutação-alvo: trocar a leitura de `attrs["safras_completas"]` por
    `tabela[tabela["Completa"]]` (o que o rascunho da task propunha) faz a
    safra 2020 — janela civil fechada, mas fora da população mensurável —
    entrar na banda com +99 pp e jogar o intervalo todo para cima.

    A banda é uma afirmação sobre excesso MEDIDO; a população dela tem que
    ser a mesma das médias do Bloco 1, e essa população é `attrs`."""
    linhas = [_linha(2021, completa=True, mensuravel=True, excesso=4.0),
              _linha(2022, completa=True, mensuravel=True, excesso=5.0),
              _linha(2023, completa=True, mensuravel=True, excesso=3.0),
              _linha(2020, completa=True, mensuravel=True, excesso=99.0)]
    tabela = _tabela(linhas, [2021, 2022, 2023])

    out = _expectativa([_res_ic([0.1, 0.2, 0.15])], tabela)

    assert out["n_safras_banda"] == 3
    baixo, alto = out["banda"]
    assert alto < 0.06, (
        "a banda subiu acima de 6% -- a safra fora de safras_completas "
        "entrou na reamostragem"
    )
    assert baixo > 0


def test_expectativa_sem_safra_medida_nao_publica_banda():
    """Nenhum número sem evidência medida por trás: sem safra mensurável a
    banda sai `(None, None)` e o texto sai "—", nunca um ponto central
    fabricado para preencher o card."""
    tabela = _tabela([_linha(2026, completa=False, mensuravel=True)], [])

    out = _expectativa([_res_ic([0.1, 0.2])], tabela)

    assert out["banda"] == (None, None)
    assert out["texto_banda"] == "—"
    assert out["n_safras_banda"] == 0


def test_limitacao_da_banda_e_derivada_da_contagem_medida():
    """Texto de limitação derivado da MEDIÇÃO, nunca escrito à mão: com uma
    única safra mensurável a frase tem que dizer "1 safra", e com nenhuma
    tem que dizer "nenhuma". Uma frase fixa ("ainda não há safras
    encerradas") envelheceria invertida e continuaria soando como rigor."""
    uma = _expectativa(
        [_res_ic([0.1, 0.2])],
        _tabela([_linha(2023, completa=True, mensuravel=True)], [2023]),
    )
    assert uma["banda"] == (None, None)
    assert "1 safra" in uma["limitacao_banda"]

    nenhuma = _expectativa(
        [_res_ic([0.1, 0.2])],
        _tabela([_linha(2026, completa=False, mensuravel=True)], []),
    )
    assert "nenhuma safra" in nenhuma["limitacao_banda"].lower()


def test_aviso_de_banda_atravessando_zero_cita_os_limites_medidos():
    linhas = [_linha(2020 + i, completa=True, mensuravel=True, excesso=e)
              for i, e in enumerate([20.0, -18.0, 15.0, -22.0, 5.0])]
    tabela = _tabela(linhas, [2020, 2021, 2022, 2023, 2024])

    out = _expectativa([_res_ic([0.1, 0.2, 0.15, 0.05, 0.12])], tabela)

    baixo, alto = out["banda"]
    assert baixo < 0 < alto
    aviso = " ".join(out["avisos"])
    assert "atravessa o zero" in aviso
    assert f"{baixo:+.1%}" in aviso and f"{alto:+.1%}" in aviso


def test_sem_aviso_de_banda_quando_ela_nao_atravessa_zero():
    linhas = [_linha(2020 + i, completa=True, mensuravel=True, excesso=e)
              for i, e in enumerate([10.0, 12.0, 11.0, 9.0, 13.0])]
    tabela = _tabela(linhas, [2020, 2021, 2022, 2023, 2024])

    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])], tabela)

    assert all("atravessa o zero" not in a for a in out["avisos"])


def test_aviso_de_fragilidade_conta_as_safras_que_viram():
    """O veredito da B3 já virou para APROVADO por 0,004 e reprovava de
    novo ao tirar uma safra. Quando o leave-one-out acha essa dependência,
    ela tem que chegar à tela com o número de safras que a produzem."""
    tabela = _tabela(
        [_linha(2020 + i, completa=True, mensuravel=True, excesso=4.0)
         for i in range(3)],
        [2020, 2021, 2022],
    )

    out = _expectativa([_res_ic([0.02, 0.01, 0.0, 0.01, 0.60])], tabela)

    assert out["loo"]["safras_que_viram"] >= 1
    aviso = " ".join(out["avisos"])
    assert f"{out['loo']['safras_que_viram']} dos 5 anos" in aviso


def test_sem_aviso_de_fragilidade_quando_nenhuma_safra_vira():
    tabela = _tabela(
        [_linha(2020 + i, completa=True, mensuravel=True, excesso=4.0)
         for i in range(3)],
        [2020, 2021, 2022],
    )

    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])], tabela)

    assert out["loo"]["safras_que_viram"] == 0
    assert all("veredito muda" not in a for a in out["avisos"])


def test_expectativa_junta_os_pares_de_todos_os_segmentos_por_ano():
    """Os pares vêm de vários segmentos e a redução é por ANO: dois
    segmentos cobrindo anos diferentes somam anos; ano sem IC calculável
    (`None`/`NaN` no lado do motor) não vira observação."""
    tabela = _tabela([_linha(2023, completa=True, mensuravel=True)], [2023])

    out = _expectativa(
        [_res_ic([0.1, None, 0.2]), _res_ic([0.3], ano0=2010)], tabela)

    assert out["anos"] == [2000, 2002, 2010]
    assert out["ic_values"] == pytest.approx([0.1, 0.2, 0.3], abs=5e-3)
    assert out["veredito"].anos_medidos == 3


def test_render_expectativa_e_chamada_por_render_safras():
    """`_expectativa` testada isolada não prende o cabeamento: deletar a
    chamada de `render_expectativa` em `render_safras` apaga o Bloco 3
    inteiro da tela e deixa a suíte verde. Inspeção por AST, não AppTest
    (nota de memória `apptest-vaza-atribuicao-de-modulo`)."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    render = next(
        no for no in ast.walk(arvore)
        if isinstance(no, ast.FunctionDef) and no.name == "render_safras"
    )
    chamadas = {no.func.id for no in ast.walk(render)
                if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)}
    assert "render_expectativa" in chamadas, (
        "render_safras nao chama render_expectativa -- o Bloco 3 nao "
        "aparece na tela e nenhum outro teste percebe"
    )


# ── Rodada de correção 1 da Task 6 — F-1 e F-2 no que a tela publica ──


def _tabela_medida(n=3):
    return _tabela(
        [_linha(2020 + i, completa=True, mensuravel=True, excesso=4.0)
         for i in range(n)],
        [2020 + i for i in range(n)],
    )


def test_card_ordena_usa_o_mesmo_criterio_do_leave_one_out():
    """F-1 na tela: o veredito impresso no card "Ordena?" e o veredito que o
    card de fragilidade testa tem que ser o MESMO. Com Rank-IC ~0,30 em 6
    safras, o card imprimia "Inconclusivo" enquanto o LOO concluía
    `evidencia_a_favor` — dois critérios homônimos com vereditos opostos
    lado a lado na mesma tela, e nenhum teste comparava os caminhos."""
    for ic in ([0.30, 0.32, 0.28, 0.31, 0.29, 0.33],
               [0.02, 0.01, 0.0, 0.01, 0.60],
               [-0.20, -0.18, -0.25, -0.22]):
        out = _expectativa([_res_ic(ic)], _tabela_medida())
        assert out["veredito"].estado == out["loo"]["estado_completo"], (
            f"card e LOO divergem em {ic}"
        )

    forte = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                         _tabela_medida())
    assert forte["veredito"].estado == "evidencia_a_favor", (
        "unificar os dois caminhos no critério SEM p-valor deixaria "
        "'evidência a favor' inalcançável no card"
    )


def test_card_de_fragilidade_nao_sai_verde_abaixo_do_piso():
    """F-2 na tela: "0 safra(s)" em verde tem duas causas opostas —
    evidência robusta, ou amostra pequena demais para haver o que remover.
    Abaixo do piso o card sai "—" e SEM cor positiva; o verde é reservado a
    zero medido."""
    for ic in ([0.30], [0.30, 0.32], [0.30, 0.32, 0.28]):
        out = _expectativa([_res_ic(ic)], _tabela_medida())
        assert out["texto_fragilidade"] == "—", f"publicou número com {ic}"
        assert out["positivo_fragilidade"] is None, (
            f"card de fragilidade saiu colorido com n={len(ic)}"
        )


def test_card_de_fragilidade_sai_verde_quando_zero_foi_medido():
    """Caso oposto do piso: acima dele, zero safras que viram volta a ser um
    resultado medido e o card volta a sair verde. Sem esta metade, tornar o
    piso inalcançável apagaria o card inteiro sem teste vermelho."""
    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                       _tabela_medida())
    assert out["loo"]["safras_que_viram"] == 0
    assert out["texto_fragilidade"] == "0 de 6 anos", (
        "o card tem que publicar a POPULACAO junto do zero -- "
        "'0 safra(s)' nao distingue robustez de amostra pequena"
    )
    assert out["positivo_fragilidade"] is True


def test_render_expectativa_le_o_card_de_fragilidade_da_funcao_pura():
    """`texto_fragilidade`/`positivo_fragilidade` testados isolados não
    prendem o cabeamento: `render_expectativa` poderia voltar a montar o
    texto na mão e o piso do F-2 sumiria da tela com a suíte verde.
    Inspeção por AST (nota de memória `apptest-vaza-atribuicao-de-modulo`)."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    render = next(
        no for no in ast.walk(arvore)
        if isinstance(no, ast.FunctionDef) and no.name == "render_expectativa"
    )
    lidas = {no.slice.value for no in ast.walk(render)
             if isinstance(no, ast.Subscript)
             and isinstance(no.slice, ast.Constant)
             and isinstance(no.slice.value, str)}
    assert {"texto_fragilidade", "positivo_fragilidade"} <= lidas, (
        "render_expectativa nao le o card de fragilidade de _expectativa -- "
        f"leu apenas {sorted(lidas)}"
    )


# ── Rodada de correção 2 da Task 6 — a POPULAÇÃO do veredito (A-1, A-2) ──


def test_veredito_nao_escala_com_o_numero_de_segmentos():
    """A-1, o defeito maior da rodada: `ic_values` concatenava
    `rank_ic_values` de todos os segmentos, então `n` era *segmento × ano*.

    Replicar os MESMOS ICs anuais por k segmentos não acrescenta
    informação nenhuma — é a mesma ordenação de mercado recontada — mas
    multiplicava a amostra do teste t por k e inflava a significância por
    √k. Medido antes da correção: 8 ICs em 20 segmentos moviam a tela de
    "Inconclusivo / fragilidade 2 sem cor" para "Evidência a favor /
    fragilidade 0 em VERDE", com a ajuda dizendo "160 ano(s)".

    Este teste falha se a população voltar a escalar com k."""
    ic = [0.02, -0.05, 0.10, -0.03, 0.06, 0.01, 0.04, -0.02]
    tabela = _tabela_medida()
    base = _res_ic(ic)

    referencia = None
    for k in (1, 3, 10, 20):
        segmentos = [dict(base, segmento=f"S{j}") for j in range(k)]
        out = _expectativa(segmentos, tabela)
        atual = (out["veredito"].estado,
                 out["veredito"].anos_medidos,
                 out["texto_fragilidade"],
                 out["positivo_fragilidade"])
        if referencia is None:
            referencia = atual
        assert atual == referencia, (
            f"com {k} segmentos a tela publica {atual}, e com 1 publicava "
            f"{referencia} -- a populacao voltou a ser segmento-ano"
        )
        assert out["veredito"].anos_medidos == len(ic)


def test_sem_pares_o_bloco_diz_que_nao_mediu_em_vez_de_cair_no_fallback():
    """A-1, o caso oposto: sem `ic_pairs` não há como reduzir a um IC por
    ano. Cair no `rank_ic_values` concatenado seria trocar "não medi" por
    um número inflado — exatamente o defeito que a correção fecha. O bloco
    tem que dizer que não pôde medir, e a limitação sai da medição."""
    tabela = _tabela_medida()
    sem_pares = _res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33],
                        com_pares=False)

    out = _expectativa([sem_pares, dict(sem_pares, segmento="S2")], tabela)

    assert out["ic_values"] == []
    assert out["veredito"].anos_medidos == 0
    assert out["veredito"].estado != "evidencia_a_favor"
    assert "rank_ic_values" in out["limitacao_evidencia"], (
        "a limitacao tem que nomear a lista que NAO foi usada e por que"
    )
    assert out["texto_fragilidade"] == "—"
    assert out["positivo_fragilidade"] is None


def test_fragilidade_zero_sobre_inconclusivo_nao_sai_verde():
    """A-2: "0 safra(s)" em VERDE ao lado de "Inconclusivo" afirma robustez
    da *ignorância* — e isso acontecia em 50,8% dos casos inconclusivos
    medidos (n=8, mu=0,02). Zero remoções sobre uma não-conclusão é
    insensibilidade do teste, não robustez, e o texto tem que dizer isso."""
    ic = [0.02, -0.05, 0.10, -0.03, 0.06, 0.01]
    out = _expectativa([_res_ic(ic)], _tabela_medida())

    assert out["veredito"].estado == "inconclusivo"
    assert out["loo"]["safras_que_viram"] == 0
    assert out["positivo_fragilidade"] is None, (
        "card verde sobre veredito inconclusivo -- o verde afirma robustez "
        "da ignorancia"
    )
    assert out["texto_fragilidade"] == "0 de 6 anos"
    ajuda = out["ajuda_fragilidade"].lower()
    assert "insensibilidade" in ajuda and "inconclusivo" in ajuda, (
        f"o estado neutro nao carrega a causa: {out['ajuda_fragilidade']!r}"
    )


def test_card_de_fragilidade_publica_a_banda_de_p_valores():
    """F-2 reaberto: contagem diz QUANTOS anos viram, e só a banda
    `[min p(sem_i), max p(sem_i)]` diz por QUANTO a conclusão passou de
    alpha. O veredito da B3 já virou para APROVADO por 0,004; uma contagem
    de zero não distingue "passou raspando" de "passou com folga"."""
    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                       _tabela_medida())

    baixo, alto = out["loo"]["p_banda"]
    assert baixo is not None and alto <= baixo + 1
    # A-6: a banda sai UMA vez, no texto visivel. Ate a rodada 3 ela era
    # montada duas vezes -- no `st.caption` e no `ajuda=`, que `card_metrica`
    # vira `title=` -- e duas copias do mesmo texto divergem em silencio
    # (nota de memoria `guarda-duplicada-diverge`).
    nota = out["nota_fragilidade"]
    assert _fmt_p(baixo) in nota and _fmt_p(alto) in nota, (
        f"a banda medida nao chegou ao card: {nota!r}"
    )
    assert "α = 0.10" in nota
    assert "α = 0.10" not in out["ajuda_fragilidade"], (
        "a banda voltou a ser duplicada no tooltip: "
        f"{out['ajuda_fragilidade']!r}"
    )


def test_premissa_de_independencia_sai_em_texto_visivel_nao_em_tooltip():
    """Premissa de independência: nenhum texto da tela mencionava que o
    teste t trata os anos como observações independentes, sendo que anos
    vizinhos compartilham universo e regime — o p-valor é otimista.

    A ressalva tem que sair da MEDIÇÃO (quantos anos, quais, quantos
    consecutivos), nunca de um rodapé fixo: este projeto já publicou texto
    de limitação que envelheceu invertido e continuou soando como rigor.

    N-4: e tem que ser VISÍVEL. Na rodada 2 ela foi parar no `ajuda`, que
    `card_metrica` renderiza como atributo `title=` — tooltip de hover,
    inexistente no toque. Ressalva que qualifica o selo mais forte da tela
    não pode depender de o usuário passar o mouse."""
    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                       _tabela_medida())

    nota = out["nota_independencia"]
    assert "independentes" in nota
    assert "6 anos (2000–2005" in nota, f"não citou a medição: {nota!r}"
    assert "6 consecutivos" in nota
    assert "independentes" not in out["ajuda_ordena"], (
        "a ressalva voltou para o tooltip -- `ajuda` vira title= do card"
    )

    # e a frase acompanha a medição: outra amostra, outros números
    esparso = _expectativa(
        [_res_ic([0.30, 0.32], ano0=2000),
         _res_ic([0.28, 0.31], ano0=2010)], _tabela_medida())
    assert "4 anos (2000–2011" in esparso["nota_independencia"]
    assert "2 consecutivos" in esparso["nota_independencia"]


def test_render_expectativa_le_a_ajuda_e_a_limitacao_da_funcao_pura():
    """Cabeamento dos textos novos: `render_expectativa` montava
    `ajuda_ordena` na mão, e a ressalva de independência (que é derivada da
    medição) sumiria da tela com a suíte verde. Inspeção por AST, não
    AppTest (nota de memória `apptest-vaza-atribuicao-de-modulo`)."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    render = next(
        no for no in ast.walk(arvore)
        if isinstance(no, ast.FunctionDef) and no.name == "render_expectativa"
    )
    lidas = {no.slice.value for no in ast.walk(render)
             if isinstance(no, ast.Subscript)
             and isinstance(no.slice, ast.Constant)
             and isinstance(no.slice.value, str)}
    assert {"ajuda_ordena", "ajuda_fragilidade",
            "limitacao_evidencia"} <= lidas, (
        "render_expectativa nao le os textos derivados da medicao -- "
        f"leu apenas {sorted(lidas)}"
    )


def test_ressalva_e_margem_chegam_a_tela_como_texto_e_nao_como_tooltip():
    """N-4 e a banda: `ajuda=` vira `title=` do `<div>` do card
    (`design/componentes.py`), isto e, tooltip de hover — invisivel no
    toque. A premissa de independencia e a banda de p-valores tem que
    chegar por `st.caption`, e NAO por `ajuda=`.

    Inspecao por AST, nao AppTest (`apptest-vaza-atribuicao-de-modulo`):
    procura as chaves lidas dentro do laco cujo corpo chama `st.caption`,
    e confere que nenhuma delas e passada como `ajuda=` a um card."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    render = next(
        no for no in ast.walk(arvore)
        if isinstance(no, ast.FunctionDef) and no.name == "render_expectativa"
    )

    def chaves(no):
        return {n.slice.value for n in ast.walk(no)
                if isinstance(n, ast.Subscript)
                and isinstance(n.slice, ast.Constant)
                and isinstance(n.slice.value, str)}

    def chama_caption(no):
        # Desde 05/10/2026 a ressalva sai da tela e vai para o log de lacunas
        # (`detalhe_tecnico`): o que importa e que ela continue CABEADA, lida
        # da medicao, e que nao volte para o tooltip.
        return any(isinstance(c, ast.Call)
                   and isinstance(c.func, ast.Name)
                   and c.func.id == "detalhe_tecnico"
                   for c in ast.walk(no))

    visiveis = set()
    for no in ast.walk(render):
        if isinstance(no, ast.For) and chama_caption(no):
            visiveis |= chaves(no.iter)
        elif isinstance(no, ast.If) and chama_caption(no):
            visiveis |= chaves(no.test)
        elif isinstance(no, ast.Expr) and chama_caption(no):
            visiveis |= chaves(no.value)

    assert {"nota_independencia", "nota_fragilidade"} <= visiveis, (
        "a ressalva de independencia e a banda de p-valores nao sao "
        f"publicadas em texto visivel -- st.caption recebe {sorted(visiveis)}"
    )

    em_tooltip = set()
    for no in ast.walk(render):
        if isinstance(no, ast.Call):
            for kw in no.keywords:
                if kw.arg == "ajuda":
                    em_tooltip |= chaves(kw.value)
    assert not ({"nota_independencia", "nota_fragilidade"} & em_tooltip), (
        f"texto visivel virou tooltip de novo: {sorted(em_tooltip)}"
    )


def _pares_exatos(ano, rho, *, n=5):
    """Pares (ano, score, retorno) com Rank-IC EXATAMENTE `rho`.

    A bisseccao de `_pares_do_ano` chega perto, e perto nao serve aqui: o
    ramo que este bloco de testes exercita depende de subamostras
    IDENTICAS, sem dispersao nenhuma. Com n=5, rho = 1 − Σd²/20 assume
    valores exatos; a busca varre as permutacoes ate achar o Σd² pedido.
    """
    import itertools
    alvo = round((1 - rho) * (n * (n * n - 1) / 6) / 1.0)
    for perm in itertools.permutations(range(n)):
        d2 = sum((i - j) ** 2 for i, j in enumerate(perm))
        if d2 == alvo:
            return [(ano, float(i), float(p)) for i, p in enumerate(perm)]
    raise AssertionError(f"rho={rho} nao e alcancavel com n={n}")


def test_fragilidade_sem_margem_nao_afirma_veredito_inconclusivo():
    """N-1: o texto do estado neutro dizia "o veredito e inconclusivo" ao
    lado de um card publicando "Evidencia contra". Sao dois casos opostos
    colados no mesmo ramo: (a) zero viradas sobre veredito inconclusivo e
    (b) zero viradas sobre veredito CONCLUSIVO cuja banda nao e
    calculavel. Em [-0.1, -0.1, -0.1, -0.5] as subamostras identicas ficam
    sem dispersao, o p-valor nem existe, e o texto negava o proprio card
    ao lado."""
    pares = (_pares_exatos(2000, -0.1) + _pares_exatos(2001, -0.1)
             + _pares_exatos(2002, -0.1) + _pares_exatos(2003, -0.5))
    out = _expectativa([{"segmento": "S", "ic_pairs": pares}],
                       _tabela_medida())

    assert out["ic_values"] == pytest.approx([-0.1, -0.1, -0.1, -0.5])
    assert len(set(out["ic_values"][:3])) == 1, (
        "os tres primeiros anos precisam ser IDENTICOS -- e a ausencia "
        "de dispersao na subamostra que apaga o p-valor"
    )
    assert out["veredito"].estado == "evidencia_contra"
    assert out["loo"]["safras_que_viram"] == 0
    assert out["loo"]["banda_de_um_lado"] is None
    assert out["positivo_fragilidade"] is None

    ajuda = out["ajuda_fragilidade"]
    assert "inconclusivo" not in ajuda.lower(), (
        f"o texto contradiz o card ao lado (Evidencia contra): {ajuda!r}"
    )
    assert "Evidência contra" in ajuda, (
        f"o texto nao nomeia o veredito que sobreviveu: {ajuda!r}"
    )
    assert "sem dispersão" in ajuda, (
        f"a causa da margem ausente nao foi medida no texto: {ajuda!r}"
    )


def test_banda_de_p_valores_e_publicada_em_texto_visivel():
    """A banda e o "por quanto passou" — e e ela que impede o selo verde
    de ser lido como salvaguarda testada. Na rodada 2 ela ficou so no
    `ajuda`, ou seja, no `title=` do card: o usuario via "0 de 6 anos" em
    verde e mais nada."""
    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                       _tabela_medida())

    baixo, alto = out["loo"]["p_banda"]
    nota = out["nota_fragilidade"]
    assert _fmt_p(baixo) in nota and _fmt_p(alto) in nota, (
        f"a banda medida nao chegou ao texto visivel: {nota!r}"
    )
    assert "α = 0.10" in nota


def test_limitacao_distingue_pares_ausentes_de_ano_sem_ativos_suficientes():
    """N-3: com `ic_pairs` presentes e nenhum ano alcancando o minimo de
    ativos, a tela dizia "os pares nao vieram nos resultados" — causa nao
    medida, e a frase certa (nenhum ano calculavel) ficava inalcancavel
    tres linhas abaixo. A discriminacao tem que ser pelos PARES, que e o
    que `_ics_por_ano` viu, nao por `rank_ic_values`."""
    poucos = [(2020, float(i), float(i)) for i in range(3)]
    out = _expectativa(
        [{"segmento": "S", "rank_ic_values": [0.3], "ic_pairs": poucos}],
        _tabela_medida())

    assert out["ic_values"] == []
    limitacao = out["limitacao_evidencia"]
    assert "não vieram" not in limitacao, (
        f"culpou a ausencia errada: {limitacao!r}"
    )
    assert "3 observação(ões)" in limitacao, (
        f"a limitacao nao cita o que chegou: {limitacao!r}"
    )
    assert "5 ativos mínimos" in limitacao


def test_tela_explica_por_que_as_duas_contagens_diferem():
    """N-5: "Safras medidas: 3" no Bloco 1 e "0 de 6 anos" no Bloco 3
    ficavam lado a lado sem nada dizendo que sao populacoes diferentes —
    safra mensuravel (janela fechada com pregao) contra ano com Rank-IC
    calculavel (>= 5 ativos no universo)."""
    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                       _tabela_medida(n=3))

    assert out["n_safras_banda"] == 3 and out["loo"]["n_safras"] == 6
    nota = out["nota_fragilidade"]
    assert "6 ano(s) com Rank-IC calculável" in nota, nota
    assert "3 safra(s) mensurável(is)" in nota, nota

    # e some quando as duas contagens coincidem: nota derivada da medicao,
    # nao frase fixa
    igual = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                         _tabela_medida(n=6))
    assert "populações diferentes" not in igual["nota_fragilidade"]


def test_textos_do_bloco_nao_deixam_espaco_orfao():
    """N-6: os textos eram concatenados com `". "` + `_texto_banda_p`, que
    e vazio quando a banda nao e calculavel — sobrava espaco no fim ou
    espaco duplo no meio."""
    amostras = ([0.30, 0.32, 0.28, 0.31, 0.29, 0.33],
                [0.02, -0.05, 0.10, -0.03, 0.06, 0.01],
                [0.30, 0.32, 0.28],
                [-0.20, -0.18, -0.25, -0.22])
    entradas = [[_res_ic(ic)] for ic in amostras]
    # o caso que de fato produz banda VAZIA: subamostras identicas, sem
    # dispersao, `_texto_banda_p` devolve "" e a juncao ingenua deixaria o
    # espaco orfao no fim da frase
    entradas.append([{"segmento": "S", "ic_pairs": (
        _pares_exatos(2000, -0.1) + _pares_exatos(2001, -0.1)
        + _pares_exatos(2002, -0.1) + _pares_exatos(2003, -0.5))}])
    for entrada in entradas:
        out = _expectativa(entrada, _tabela_medida())
        for chave in ("ajuda_ordena", "ajuda_fragilidade",
                      "nota_fragilidade", "nota_independencia",
                      "limitacao_evidencia", "limitacao_banda"):
            texto = out[chave]
            assert texto == texto.strip(), f"{chave} com espaco nas pontas"
            assert "  " not in texto, f"{chave} com espaco duplo: {texto!r}"


# ── Rodada de correção 4 da Task 6 (A-2, A-3, A-5, A-6) ──


def test_banda_de_p_valores_preserva_a_ordem_de_grandeza():
    """A-3: com `.3f` fixo, 2.255 dos 13.040 casos robustos de 20.000
    amostras (17,3% dos selos verdes) imprimiam "entre 0.000 e 0.000" —
    as bandas desses casos estão na casa de 1e-7. O "por quanto passou"
    saiu do tooltip na rodada 3 justamente para ser lido; publicá-lo como
    zero visual devolve o selo verde sem a margem, que é o defeito que a
    rodada 3 fechou.

    A amostra abaixo é exatamente um desses casos."""
    out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                       _tabela_medida())

    baixo, alto = out["loo"]["p_banda"]
    assert 0 < baixo < 1e-3 and 0 < alto < 1e-3, (
        f"a amostra deixou de exercitar a faixa medida: {baixo}, {alto}"
    )
    nota = out["nota_fragilidade"]
    assert "0.000" not in nota, (
        f"a banda voltou a ser publicada como zero visual: {nota!r}"
    )
    assert _fmt_p(baixo) in nota and _fmt_p(alto) in nota, nota

    # e o formato não troca a notação onde o `.3f` já dizia a verdade
    assert _fmt_p(0.05) == "0.050" and _fmt_p(0.10) == "0.100"
    assert "e-" in _fmt_p(9.1e-07)


def test_margem_ausente_e_publicada_em_texto_visivel_nao_so_no_tooltip():
    """A-5: `p_banda == (None, None)` é o ÚNICO ramo em que a banda de
    fato reprova o selo — e era justamente nele que `nota_fragilidade`
    ficava `""` e a razão vivia só no `ajuda=`, isto é, no `title=` do
    card: tooltip de hover, inexistente no toque. O oposto do que a
    rodada 3 consertou, no ramo que mais precisa."""
    pares = (_pares_exatos(2000, -0.1) + _pares_exatos(2001, -0.1)
             + _pares_exatos(2002, -0.1) + _pares_exatos(2003, -0.5))
    out = _expectativa([{"segmento": "S", "ic_pairs": pares}],
                       _tabela_medida())

    assert out["loo"]["medido"] is True
    assert out["loo"]["p_banda"] == (None, None)

    nota = out["nota_fragilidade"]
    assert nota, "o unico ramo em que a banda morde nao publica razao nenhuma"
    assert "sem dispersão" in nota, (
        f"a razao da margem ausente nao foi derivada da medicao: {nota!r}"
    )
    sem_banda = sum(1 for v in out["loo"]["p_loo"] if v is None)
    assert sem_banda > 0 and str(sem_banda) in nota, (
        f"a nota nao cita quantas subamostras ficaram sem p-valor: {nota!r}"
    )


def test_limitacao_nao_culpa_o_minimo_de_ativos_quando_os_anos_o_alcancaram():
    """A-2: `pooled_yearly_ics` descarta o ano por DUAS razões opostas —
    menos de `MIN_ATIVOS_ANO` observações, ou postos degenerados. A frase
    culpava sempre a primeira e contradizia o próprio número que imprimia:
    com 6 pares num único ano saía "6 observação(ões) chegaram, mas nenhum
    ano juntou os 5 ativos mínimos"."""
    degenerados = [(2020, 1.0, 1.0) for _ in range(6)]
    out = _expectativa(
        [{"segmento": "S", "rank_ic_values": [0.3], "ic_pairs": degenerados}],
        _tabela_medida())

    assert out["ic_values"] == []
    limitacao = out["limitacao_evidencia"]
    assert "6 observação(ões)" in limitacao, limitacao
    assert "nenhum ano juntou" not in limitacao, (
        f"a frase contradiz o proprio numero que imprime: {limitacao!r}"
    )
    assert "postos" in limitacao and "2020" in limitacao, (
        f"a causa nao foi derivada da medicao: {limitacao!r}"
    )

    # e a outra causa continua sendo nomeada quando é ela que vale
    poucos = _expectativa(
        [{"segmento": "S", "ic_pairs": [(2020, float(i), float(i))
                                        for i in range(3)]}],
        _tabela_medida())
    assert "5 ativos mínimos" in poucos["limitacao_evidencia"]


def test_pares_de_ic_e_percorrido_uma_vez_so_por_expectativa():
    """A-6: `_expectativa` precisava dos pares para a limitação e chamava
    `_ics_por_ano`, que os montava de novo — a lista mais larga do bloco
    (todos os ativos × todos os anos × todos os segmentos) percorrida duas
    vezes por render, sem nenhuma segurança em troca."""
    import views.portfolio_b3_safras as modulo

    original = modulo._pares_de_ic
    chamadas = []

    def contando(resultados):
        chamadas.append(1)
        return original(resultados)

    modulo._pares_de_ic = contando
    try:
        out = _expectativa([_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])],
                           _tabela_medida())
    finally:
        modulo._pares_de_ic = original

    assert out["ic_values"], "o teste precisa do caminho que de fato mede"
    assert len(chamadas) == 1, (
        f"os pares foram montados {len(chamadas)} vezes por render"
    )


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


def test_tela_b3_passa_os_aprovados():
    """O Bloco 1 reconstrói a carteira que a tela publica: com `resultados`
    no lugar de `aprovados`, a "Safra a safra" mediria o universo inteiro e
    não a carteira — nada visível quebraria.

    Desde 13/11/2026 a chamada mora em `_render_analises_da_carteira`, que a
    rota normal e a de revisão compartilham. A rota normal não passa
    `safras_base`, então o Bloco 1 cai em `aprovados`."""
    arvore = ast.parse((RAIZ / "views" / "portfolio_b3.py")
                       .read_text(encoding="utf-8"))
    # Desde 20/11/2026 há uma segunda chamada, na rota da nota + fatores
    # (`_rota_nota_fatores`); a da líder é a de `_render_analises_da_carteira`.
    analises = next(no for no in ast.walk(arvore)
                    if isinstance(no, ast.FunctionDef)
                    and no.name == "_render_analises_da_carteira")
    chamada = next(
        no for no in ast.walk(analises)
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)
        and no.func.id == "render_safras"
    )
    arg = chamada.args[0]
    assert isinstance(arg, ast.IfExp), ast.dump(arg)
    assert isinstance(arg.orelse, ast.Name) and arg.orelse.id == "aprovados", (
        "o Bloco 1 nao reconstroi a carteira que a tela publica -- primeiro "
        f"argumento: {ast.dump(arg)}"
    )
    render = next(no for no in ast.walk(arvore)
                  if isinstance(no, ast.FunctionDef) and no.name == "render")
    chamadas = [no for no in ast.walk(render)
                if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)
                and no.func.id == "_render_analises_da_carteira"]
    assert chamadas, "render nao chama _render_analises_da_carteira"
    for ch in chamadas:
        assert isinstance(ch.args[1], ast.Name) and ch.args[1].id == "aprovados"
        assert not any(kw.arg == "safras_base" for kw in ch.keywords), (
            "a rota normal nao pode trocar a base das safras")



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
    monkeypatch.setattr(mod, "aviso_lacuna",
                        lambda msg, **k: falso.chamadas.append(("lacuna", (msg,), k)))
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
    monkeypatch.setattr(mod, "render_expectativa", lambda *a, **k: None)

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    mod.render_safras(aprovados, _precos_b3(["AAAA3", "BBBB3"]),
                      selic_por_ano={}, taxa_selic_aa=0.0)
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
    for config in (_column_config_retorno(), _column_config_vies()):
        for col, cfg in config.items():
            assert cfg["type_config"]["format"] == esperado, col
    assert mod_safras._RESOLUCAO_PP == pytest.approx(
        0.5 * 10.0 ** -mod_safras._CASAS_TABELA)


def test_peso_sem_preco_tem_formatador_de_uma_casa():
    """`_pct` não arredonda mais, então a coluna chega com a fração cheia
    (33.333333333333336). As quatro colunas de retorno já tinham
    formatador; esta não tinha, e passaria a imprimir 14 casas na tela."""
    config = _column_config_retorno()
    assert "Peso sem preço (%)" in config, (
        "a coluna de peso sem preço ficou sem formatador depois que o "
        "motor parou de arredondar"
    )
    assert config["Peso sem preço (%)"]["type_config"]["format"] == "%.1f"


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
    apaga os Blocos 1, 2 e 3 de uma vez, e a suíte segue verde — o teste de
    AST existente continua ACHANDO a chamada, porque presença não é alcance.

    `render()` tem 2.000 linhas e toca banco, cache e rede: não é
    executável sob o dublê como `render_safras` e `render_expectativa` são.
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

    # render -> _render_analises_da_carteira -> render_safras, e a rota de
    # revisão -> _render_analises_da_carteira: cada elo tem de estar vivo.
    # Que a rota de revisão não seja um atalho que pula os painéis é provado
    # em tests/test_portfolio_b3_revisao_paineis.py.
    for origem, destino in (("render", "_render_analises_da_carteira"),
                            ("_rota_revisao", "_render_analises_da_carteira"),
                            ("_render_analises_da_carteira", "render_safras")):
        assert any(chama(destino)(x) for x in ast.walk(funcoes[origem])), (
            f"views/portfolio_b3.py::{origem} nao chama {destino}"
        )
        assert _alcancavel(funcoes[origem].body, chama(destino), modulo), (
            f"a chamada de {destino} em {origem} esta em codigo morto -- a "
            "tela de safras inteira (Blocos 1, 2 e 3) nao chega a ser desenhada"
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


def test_render_expectativa_desenha_de_fato(monkeypatch):
    """A-N2: um `return` no topo de `render_expectativa` apaga o Bloco 3
    inteiro sem mudar forma nenhuma. O Bloco 2 já estava provado por
    alcance; este não estava."""
    mod, falso = _tela_de_safras_falsa(monkeypatch)
    tabela = _tabela(
        [_linha(s, completa=True, mensuravel=True) for s in (2021, 2022, 2023)],
        [2021, 2022, 2023])

    mod.render_expectativa([], tabela)

    cartoes = [c for c in falso.chamadas if c[0] == "card"]
    assert cartoes, (
        "render_expectativa terminou sem desenhar nenhum card -- o Bloco 3 "
        "pode estar inalcançável"
    )
    titulos = [c[1][0] for c in cartoes]
    assert "Ordena?" in titulos and "Fragilidade" in titulos
    assert falso.detalhes() or any(c[0] == "warning" for c in falso.chamadas), (
        "o Bloco 3 desenhou os cards sem registrar nenhuma ressalva"
    )
    # A ressalva não aparece na tela: nem como legenda, nem como aviso.
    assert not any(c[0] == "warning" for c in falso.chamadas)


def test_render_safras_executa_o_bloco_3_de_fato(monkeypatch):
    """A-N2, segundo ponto: a chamada de `render_expectativa` dentro de
    `render_safras` também só estava presa por forma."""
    mod, falso = _tela_de_safras_falsa(monkeypatch)
    chamou = []
    monkeypatch.setattr(mod, "render_expectativa",
                        lambda *a, **k: chamou.append(a))
    monkeypatch.setattr(mod, "render_vies_universo", lambda *a, **k: None)

    aprovados = [_resultado_b3("A", 2025, ["AAAA3", "BBBB3"])]
    mod.render_safras(aprovados, _precos_b3(["AAAA3", "BBBB3"]),
                      selic_por_ano={}, taxa_selic_aa=0.0)

    assert chamou, (
        "render_safras terminou sem executar o Bloco 3 -- a chamada pode "
        "estar presente e inalcançável"
    )
    assert isinstance(chamou[0][1], pd.DataFrame)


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


def test_resumo_le_o_excesso_liquido_e_guarda_o_bruto():
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=True, excesso=4.0, arrasto=1.5),
         _linha(2021, completa=True, mensuravel=True, excesso=1.0, arrasto=1.5)],
        [2020, 2021],
    )
    resumo = _resumo_safras(tabela)
    assert resumo["liquido"] is True
    assert resumo["media_excesso"] == pytest.approx(1.0)
    assert resumo["media_excesso_bruto"] == pytest.approx(2.5)
    # 2021 vence a Selic no bruto (+1,0) e perde no líquido (−0,5).
    assert resumo["venceu"] == 1


def test_quadro_sem_colunas_liquidas_cai_no_bruto_e_diz_que_e_bruto():
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=True, liquido=False),
         _linha(2021, completa=True, mensuravel=True, liquido=False)],
        [2020, 2021],
    )
    resumo = _resumo_safras(tabela)
    assert resumo["liquido"] is False
    assert resumo["media_excesso"] == pytest.approx(4.0)
    assert _expectativa([], tabela)["liquido"] is False


def test_banda_do_bloco_3_e_a_do_excesso_liquido():
    linhas = [_linha(2020 + i, completa=True, mensuravel=True, excesso=e,
                     arrasto=2.0)
              for i, e in enumerate([4.0, 5.0, 3.0, 6.0])]
    out = _expectativa([], _tabela(linhas, [2020 + i for i in range(4)]))
    baixo, alto = out["banda"]
    # Líquido = 2..4 pp por safra: a banda inteira fica abaixo de 4,1%; a
    # bruta (3..6 pp) passaria disso.
    assert out["liquido"] is True
    assert alto <= 0.041
    assert out["texto_banda_bruta"] != out["texto_banda"]


def test_rotulo_exibido_marca_as_colunas_brutas():
    config = _column_config_retorno()
    for coluna, rotulo in mod_safras._ROTULOS_BRUTOS.items():
        assert config[coluna]["label"] == rotulo
        assert "brut" in rotulo
    assert config["Estratégia líquida (%)"]["label"] == "Estratégia líquida (%)"


def test_grafico_mostra_liquida_e_bruta_lado_a_lado():
    tabela = _tabela(
        [_linha(2020, completa=True, mensuravel=True, arrasto=1.0)], [2020])
    fig = _grafico_barras(_resumo_safras(tabela)["completas"])
    nomes = {trace.name for trace in fig.data}
    assert {"Estratégia líquida (%)", "Estratégia bruta (%)"} <= nomes


def test_premissas_do_liquido_saem_das_constantes_e_vao_para_a_tela():
    from core.backtest_liquido import premissas_b3

    texto = mod_safras._texto_premissas_liquido_b3()
    p = premissas_b3()
    assert f"{p['emolumentos_bps_por_ponta']:g}" in texto
    assert f"{p['meio_spread_small_bps']:g}" in texto
    assert "15%" in texto and "20 mil" in texto
    assert "brutos" in texto  # benchmarks
    fonte = (RAIZ / "views" / "portfolio_b3_safras.py").read_text(encoding="utf-8")
    # A premissa completa saiu da tela: vai para o log de lacunas.
    assert "st.caption(_texto_premissas_liquido_b3())" not in fonte
    assert "detalhe_tecnico(_texto_premissas_liquido_b3()," in fonte


# ── D13 (17/11/2026): a tela diz qual Selic e qual janela mediu ─────────────


def test_d13_legenda_selic_pela_meta():
    tabela = pd.DataFrame()
    tabela.attrs["selic_fonte"] = "meta"
    texto = mod_safras._legenda_selic(tabela)
    assert "31/03" in texto and "12 meses" in texto
    assert "meta do fim de cada ano" in texto
    assert "realizada" in texto  # diz que a realizada faltou


def test_d13_legenda_selic_realizada_nomeia_os_meses_pela_meta():
    tabela = pd.DataFrame()
    tabela.attrs["selic_fonte"] = "realizada"
    tabela.attrs["selic_meses_pela_meta_por_safra"] = {
        2024: [], 2025: ["2026-02", "2026-03"]}
    texto = mod_safras._legenda_selic(tabela)
    assert "taxa realizada mês a mês" in texto
    assert "2026-02, 2026-03" in texto

    tabela.attrs["selic_meses_pela_meta_por_safra"] = {2024: []}
    assert "Sem dado mensal" not in mod_safras._legenda_selic(tabela)


def test_d13_legenda_selic_sem_attrs_nao_finge_realizada():
    assert "meta do fim de cada ano" in mod_safras._legenda_selic(pd.DataFrame())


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


def test_d13_tela_passa_a_selic_mensal_para_as_safras():
    """Siga a chamada a partir da tela: `views/portfolio_b3.py` lê a série
    mensal e a entrega a `render_safras`, que a passa a `tabela_de_safras`."""
    fonte_tela = (RAIZ / "views" / "portfolio_b3.py").read_text(encoding="utf-8")
    assert "_db.load_selic_mensal()" in fonte_tela
    assert "selic_mensal=selic_mensal" in fonte_tela
    fonte = (RAIZ / "views" / "portfolio_b3_safras.py").read_text(encoding="utf-8")
    assert "st.caption(_legenda_selic(tabela))" in fonte


# ── Acumulado (R$ 1) pelas carteiras escolhidas ano a ano ──
#
# O acumulado lê as medições gravadas (cada safra com a carteira daquele
# abril), não a tabela acima, que usa os segmentos aprovados hoje.

def _medicao_carteira(safras, *, perfil="Equilibrado (padrão)", em_caixa=()):
    return {"perfis": {perfil: {"variantes": {"sem_portao": {
        "safras_em_caixa": list(em_caixa),
        "safras": [{"safra": a, "liquido": c, "ew": e, "selic": s, "ibov": b}
                   for a, c, e, s, b in safras]
                  + [{"safra": 2015, "n_ativos": 0, "sem_carteira": True}],
    }}}}}


def _medicao_nf(safras, *, perfil="Equilibrado (padrão)"):
    return {"perfil": perfil, "nota_fatores": {"safras": [
        {"safra": a, "liquido": n, "equal_weight": e} for a, n, e in safras]}}


def test_series_medidas_le_as_duas_medicoes_na_mesma_regua():
    from views.portfolio_b3_safras import series_medidas
    m = series_medidas(
        _medicao_carteira([(2020, 0.30, 0.10, 0.02, 0.05),
                           (2021, 0.065, 0.04, 0.065, -0.01)], em_caixa=[2021]),
        _medicao_nf([(2020, 0.20, 0.10), (2021, 0.03, 0.04)]))
    assert set(m["series"]) == {"concentrada", "nota_fatores", "equal_weight",
                                "selic", "ibovespa"}
    assert m["series"]["concentrada"] == {2020: 0.30, 2021: 0.065}
    assert m["series"]["nota_fatores"] == {2020: 0.20, 2021: 0.03}
    assert m["series"]["ibovespa"][2021] == pytest.approx(-0.01)
    assert 2015 not in m["series"]["concentrada"]       # safra sem carteira
    assert m["em_caixa"] == [2021] and m["avisos"] == []
    assert m["perfil"] == "Equilibrado (padrão)"


def test_series_medidas_tira_nota_fatores_se_os_pesos_iguais_divergem():
    from views.portfolio_b3_safras import series_medidas
    m = series_medidas(_medicao_carteira([(2020, 0.30, 0.10, 0.02, 0.05)]),
                       _medicao_nf([(2020, 0.20, 0.11)]))
    assert "nota_fatores" not in m["series"]
    assert "concentrada" in m["series"]
    assert len(m["avisos"]) == 1 and "pesos iguais" in m["avisos"][0]


def test_series_medidas_sem_arquivo_e_perfil_ausente():
    from views.portfolio_b3_safras import series_medidas
    vazio = series_medidas(None, None)
    assert vazio["series"] == {} and vazio["perfil"] is None
    so_nf = series_medidas(None, _medicao_nf([(2020, 0.20, 0.10)]))
    assert set(so_nf["series"]) == {"nota_fatores", "equal_weight"}
    outro = series_medidas(_medicao_carteira([(2020, 0.3, 0.1, 0.02, 0.05)],
                                             perfil="Conservador"), None)
    assert outro["series"] == {} and "perfil" in outro["avisos"][0]


def test_series_medidas_nao_usa_a_tabela_de_hoje():
    """Siga a chamada: o acumulado sai das medições gravadas, nunca da
    tabela de safras (que usa os segmentos aprovados hoje)."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"))
    render = next(no for no in ast.walk(arvore)
                  if isinstance(no, ast.FunctionDef) and no.name == "render_safras")
    nomes = {no.func.id for no in ast.walk(render)
             if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)}
    assert {"_render_grafico_safras", "_carregar_medidas"} <= nomes
    grafico = next(no for no in ast.walk(arvore)
                   if isinstance(no, ast.FunctionDef) and no.name == "_render_grafico_safras")
    chamadas = {no.func.id for no in ast.walk(grafico)
                if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)}
    assert {"_grafico_barras", "_grafico_acumulado", "_render_acumulado",
            "acumulado_medido"} <= chamadas
    fonte = ast.get_source_segment(caminho.read_text(encoding="utf-8"), grafico)
    assert "completas" not in fonte.split("acumulado_medido(", 1)[1].split(")", 1)[0]
    # O núcleo (lido também pela web) encadeia só as séries medidas.
    import inspect

    from core.b3_safras_tela import acumulado_medido
    assert 'acumulado_das_safras(medidas.get("series")' in inspect.getsource(
        acumulado_medido)


def test_medicoes_gravadas_reproduzem_o_acumulado_medido():
    """As duas medições do repositório, lidas pela tela, dão o R$ 1 da
    medição (pesos iguais 2,84 nos dois arquivos)."""
    from core.b3_safras import acumulado_das_safras
    from views.portfolio_b3_safras import _carregar_medidas

    m = _carregar_medidas()
    acum = acumulado_das_safras(m["series"])
    assert acum["n"] >= 9 and "nota_fatores" in acum["series"]
    assert acum["series"]["equal_weight"]["valor_final"] == pytest.approx(2.84, abs=0.01)


def test_curva_acumulada_comeca_em_1_e_termina_no_cartao():
    from core.b3_safras import acumulado_das_safras
    from views.portfolio_b3_safras import dados_da_curva_acumulada

    acum = acumulado_das_safras({
        "concentrada": {2020: 0.10, 2021: -0.20, 2022: 0.30},
        "equal_weight": {2020: 0.05, 2021: 0.00, 2022: 0.10},
    })
    pontos = dados_da_curva_acumulada(acum)
    est = pontos[pontos["Série"] == "Líder de cada segmento"]
    assert list(est["Data"]) == ["abr/2020", "mar/2021", "mar/2022", "mar/2023"]
    assert list(est["Valor de R$ 1"]) == pytest.approx([1.0, 1.10, 0.88, 1.144])
    assert est["Valor de R$ 1"].iloc[-1] == pytest.approx(
        acum["series"]["concentrada"]["valor_final"])
    ew = pontos[pontos["Série"] == "Pesos iguais"]
    assert ew["Valor de R$ 1"].iloc[-1] == pytest.approx(1.05 * 1.10)


def test_curva_acumulada_vazia_sem_safras():
    from core.b3_safras import acumulado_das_safras
    from views.portfolio_b3_safras import dados_da_curva_acumulada

    pontos = dados_da_curva_acumulada(acumulado_das_safras({}))
    assert pontos.empty and list(pontos.columns) == ["Data", "Série", "Valor de R$ 1"]


def test_grafico_acumulado_desenha_uma_linha_por_serie():
    from core.b3_safras import acumulado_das_safras
    from views.portfolio_b3_safras import _grafico_acumulado

    acum = acumulado_das_safras({
        "ibovespa": {2020: 0.01, 2021: 0.02},
        "concentrada": {2020: 0.10, 2021: 0.05},
        "nota_fatores": {2020: 0.08, 2021: 0.04},
        "equal_weight": {2020: 0.02, 2021: 0.03},
        "selic": {2020: 0.04, 2021: 0.09},
    })
    fig = _grafico_acumulado(acum)
    assert [t.name for t in fig.data] == ["Líder de cada segmento", "Nota + fatores",
                                          "Pesos iguais", "Selic", "Ibovespa"]
    assert all(len(t.y) == 3 for t in fig.data)


def test_legenda_medidas_nomeia_a_escolha_ano_a_ano_e_o_caixa():
    from core.b3_safras import acumulado_das_safras
    from views.portfolio_b3_safras import legenda_medidas

    acum = acumulado_das_safras({"concentrada": {2017: 0.08, 2018: 0.07},
                                 "equal_weight": {2017: 0.25, 2018: 0.15}})
    txt = legenda_medidas(acum, {"perfil": "Equilibrado (padrão)", "em_caixa": [2017, 2030]})
    assert "escolhida em abril daquele ano" in txt
    assert "Em 2017, a líder" in txt and "2030" not in txt


# ── Barras do ano a ano pelas carteiras escolhidas ano a ano ──

def test_barras_medidas_uma_por_safra_e_serie():
    from views.portfolio_b3_safras import dados_das_barras_medidas
    m = {"series": {"concentrada": {2020: 0.30, 2021: None},
                    "equal_weight": {2020: 0.10, 2021: 0.04}}}
    b = dados_das_barras_medidas(m)
    assert list(b.columns) == ["Safra", "Série", "Retorno da safra (%)"]
    assert len(b) == 3                                   # 2021 sem a líder
    lider = b[b["Série"] == "Líder de cada segmento"]
    assert list(lider["Safra"]) == [2020]
    assert lider["Retorno da safra (%)"].iloc[0] == pytest.approx(30.0)


def test_barras_medidas_vazias_sem_medicao():
    from views.portfolio_b3_safras import dados_das_barras_medidas
    assert dados_das_barras_medidas({"series": {}}).empty
    assert dados_das_barras_medidas({}).empty


def test_grafico_barras_medidas_segue_a_ordem_das_series():
    from views.portfolio_b3_safras import _grafico_barras_medidas
    m = {"series": {"ibovespa": {2020: 0.01}, "concentrada": {2020: 0.10},
                    "selic": {2020: 0.04}, "equal_weight": {2020: 0.02},
                    "nota_fatores": {2020: 0.08}}}
    fig = _grafico_barras_medidas(m)
    assert [t.name for t in fig.data] == ["Líder de cada segmento", "Nota + fatores",
                                          "Pesos iguais", "Selic", "Ibovespa"]


def test_vitorias_sobre_pesos_iguais_conta_so_safras_comuns():
    from views.portfolio_b3_safras import vitorias_sobre_pesos_iguais
    m = {"series": {"concentrada": {2019: -0.073, 2020: 0.2, 2021: 0.01, 2022: None},
                    "nota_fatores": {2020: 0.05},
                    "equal_weight": {2019: -0.074, 2020: 0.1, 2021: 0.02, 2022: 0.0}}}
    assert vitorias_sobre_pesos_iguais(m) == {"concentrada": (2, 3), "nota_fatores": (0, 1)}


def test_legenda_barras_nomeia_escolha_do_ano_e_caixa():
    from views.portfolio_b3_safras import legenda_barras_medidas
    m = {"perfil": "Equilibrado (padrão)", "em_caixa": [2017, 2030],
         "series": {"concentrada": {2017: 0.08, 2018: 0.2},
                    "equal_weight": {2017: 0.25, 2018: 0.15}}}
    txt = legenda_barras_medidas(m)
    assert "escolhida em abril daquele ano" in txt
    assert "1 de 2" in txt and "contagem, não prova" in txt
    assert "Em 2017, a líder" in txt and "2030" not in txt
    # A tabela do topo agora também é a medida: nada de "segmentos de hoje".
    assert "aprova hoje" not in txt


def test_render_grafico_usa_barras_medidas_e_cai_para_a_tabela():
    """Siga a chamada: o ano a ano sai das medições; a tabela de hoje só
    desenha as barras quando não há medição."""
    caminho = RAIZ / "views" / "portfolio_b3_safras.py"
    fonte = caminho.read_text(encoding="utf-8")
    arvore = ast.parse(fonte)
    grafico = next(no for no in ast.walk(arvore)
                   if isinstance(no, ast.FunctionDef) and no.name == "_render_grafico_safras")
    trecho = ast.get_source_segment(fonte, grafico)
    assert trecho.index("_grafico_barras_medidas(medidas)") < trecho.index(
        "_grafico_barras(completas)")
    assert "elif barras_medidas:" in trecho


def test_medicoes_gravadas_dao_as_barras_de_todas_as_safras():
    from views.portfolio_b3_safras import _carregar_medidas, dados_das_barras_medidas
    b = dados_das_barras_medidas(_carregar_medidas())
    por_serie = b.groupby("Série")["Safra"].apply(set)
    assert por_serie["Líder de cada segmento"] >= set(range(2017, 2026))
    assert por_serie["Nota + fatores"] >= set(range(2017, 2026))


# ── Selic pela meta nas medições gravadas (achado do Codex no PR 784) ──
#
# A medição grava os meses em que a Selic usou a meta do ano por falta do
# dado mensal; o gráfico das carteiras escolhidas ano a ano tem de nomeá-los.

def _medicao_com_selic_pela_meta():
    m = _medicao_carteira([(2024, 0.06, -0.07, 0.11, 0.02),
                           (2025, 0.34, 0.34, 0.15, 0.45)])
    linhas = m["perfis"]["Equilibrado (padrão)"]["variantes"]["sem_portao"]["safras"]
    linhas[0]["selic_meses_pela_meta"] = []
    linhas[1]["selic_meses_pela_meta"] = ["2026-03", "2026-02"]
    return m


def test_series_medidas_guarda_os_meses_da_selic_pela_meta():
    from views.portfolio_b3_safras import series_medidas
    m = series_medidas(_medicao_com_selic_pela_meta(), None)
    assert m["selic_pela_meta"] == {2025: ["2026-02", "2026-03"]}
    assert series_medidas(None, None)["selic_pela_meta"] == {}


def test_legendas_nomeiam_a_selic_pela_meta_so_nas_safras_mostradas():
    from views.portfolio_b3_safras import (
        frase_selic_pela_meta,
        legenda_barras_medidas,
        series_medidas,
    )
    m = series_medidas(_medicao_com_selic_pela_meta(), None)
    frase = frase_selic_pela_meta(m, [2024, 2025])
    assert "meta do ano" in frase and "safra 2025, 2026-02 e 2026-03" in frase
    assert frase_selic_pela_meta(m, [2024]) == ""
    assert frase in legenda_barras_medidas(m)


def test_legenda_do_acumulado_nomeia_a_selic_pela_meta():
    import inspect

    from core.b3_safras import acumulado_das_safras
    from views import portfolio_b3_safras as v
    m = v.series_medidas(_medicao_com_selic_pela_meta(), None)
    acum = acumulado_das_safras(m["series"])
    assert "safra 2025, 2026-02 e 2026-03" in v.legenda_medidas(acum, m)
    assert "cartoes_acumulado(" in inspect.getsource(v._render_acumulado)
    from core.b3_safras_tela import cartoes_acumulado
    assert "frase_selic_pela_meta(" in inspect.getsource(cartoes_acumulado)
    selic = [c for c in cartoes_acumulado(acum, m) if "meta do ano" in c["ajuda"]]
    assert selic and "safra 2025, 2026-02 e 2026-03" in selic[0]["ajuda"]
    assert "meta do ano" in v._AJUDA_ACUMULADO["selic"]


def test_medicao_gravada_tem_a_selic_pela_meta_de_2025():
    from views.portfolio_b3_safras import _carregar_medidas, frase_selic_pela_meta
    m = _carregar_medidas()
    assert m["selic_pela_meta"].get(2025) == ["2026-02", "2026-03"]
    assert "2026-02 e 2026-03" in frase_selic_pela_meta(m, range(2017, 2026))


# ── Tabela e cartões do topo pelas escolhas de cada abril (PR 784) ──

def _medicao_completa():
    m = _medicao_carteira([(2019, -0.07, -0.074, 0.055, -0.24),
                           (2020, 0.77, 0.54, 0.024, 0.62),
                           (2021, 0.065, 0.04, 0.065, 0.03)], em_caixa=[2021])
    var = m["perfis"]["Equilibrado (padrão)"]["variantes"]["sem_portao"]
    var["safras_sem_carteira"] = [2015]
    var["safras"][0].update(bruto=-0.068, liquido_com_ir=-0.079, giro=0.76,
                            custo=0.002, n_ativos=13, maiores="BRML3 8%")
    var["safras"][1].update(bruto=0.772, liquido_com_ir=0.77, giro=0.9,
                            custo=0.002, n_ativos=12, maiores="ITSA3 9%")
    var["safras"][2].update(bruto=0.065, liquido_com_ir=0.065, giro=0.0,
                            custo=0.0, n_ativos=0, maiores="caixa a Selic", caixa=True)
    m["custos"] = {"cobrado": "meia spread na compra e na venda",
                   "ir": "15% sobre ganho realizado"}
    return m


def test_tabela_medida_le_a_carteira_de_cada_abril():
    from views.portfolio_b3_safras import series_medidas, tabela_medida
    m = series_medidas(_medicao_completa(),
                       _medicao_nf([(2019, -0.04, -0.074), (2020, 0.58, 0.54)]))
    t = tabela_medida(m)
    assert list(t["Safra"]) == [2019, 2020, 2021]
    linha = t.set_index("Safra").loc[2020]
    assert linha["Líder líquida (%)"] == pytest.approx(77.0)
    assert linha["Líder − Selic (pp)"] == pytest.approx(74.6)
    assert linha["Líder − pesos iguais (pp)"] == pytest.approx(23.0)
    assert linha["Nota + fatores (%)"] == pytest.approx(58.0)
    assert linha["Líder bruta (%)"] == pytest.approx(77.2)
    assert linha["Ações"] == 12 and linha["Maiores posições"] == "ITSA3 9%"
    # Nota + fatores sem a safra 2021: célula vazia, linha mantida.
    assert pd.isna(t.set_index("Safra").loc[2021, "Nota + fatores (%)"])
    assert tabela_medida(series_medidas(None, None)).empty


def test_resumo_medido_conta_safras_e_excesso_sobre_a_selic():
    from views.portfolio_b3_safras import resumo_medido, series_medidas, tabela_medida
    r = resumo_medido(tabela_medida(series_medidas(_medicao_completa(), None)))
    assert r["n_medidas"] == 3 and (r["safra_min"], r["safra_max"]) == (2019, 2021)
    # 2019: -12,5; 2020: +74,6; 2021: 0 (caixa empata, não vence).
    assert r["media_excesso"] == pytest.approx((-12.5 + 74.6 + 0.0) / 3)
    assert r["venceu"] == 1
    assert r["media_excesso_bruto"] == pytest.approx((-12.3 + 74.8 + 0.0) / 3)
    assert r["media_excesso_com_ir"] == pytest.approx((-13.4 + 74.6 + 0.0) / 3)
    vazio = resumo_medido(tabela_medida({}))
    assert vazio["n_medidas"] == 0 and vazio["media_excesso"] is None


def test_legenda_tabela_medida_nomeia_o_que_ficou_de_fora():
    from views.portfolio_b3_safras import (
        legenda_tabela_medida,
        premissas_medidas,
        resumo_medido,
        series_medidas,
        tabela_medida,
    )
    m = series_medidas(_medicao_completa(), None)
    txt = legenda_tabela_medida(m, resumo_medido(tabela_medida(m)))
    assert txt.startswith("3 safra(s) medida(s), de 2019 a 2021.")
    assert "escolhida em abril daquele ano" in txt
    assert "Em 2015, nenhum segmento passou" in txt
    assert "Em 2021, a líder de cada segmento" in txt
    assert "safra vigente ainda não fechou" in txt
    assert "meia spread" in premissas_medidas(m) and "15%" in premissas_medidas(m)
    assert "não traz" in premissas_medidas({})


def test_render_safras_usa_a_tabela_medida_e_so_cai_para_a_reconstrucao_sem_ela():
    """Siga a chamada: o topo medido vem antes; a reconstrução só desenha o
    topo quando não há medição da líder, e segue alimentando o Bloco 3."""
    fonte = (RAIZ / "views" / "portfolio_b3_safras.py").read_text(encoding="utf-8")
    trecho = ast.get_source_segment(fonte, _funcao_da_view("render_safras"))
    assert "topo_da_estrategia(medidas, estrategia)" in trecho
    import inspect

    from core.b3_safras_tela import topo_da_estrategia
    assert "tabela_m = tabela_medida(medidas)" in inspect.getsource(topo_da_estrategia)
    assert trecho.index("_render_topo_medido(medidas, tabela_m,") < trecho.index(
        "_render_topo_reconstruido(resumo, tabela)")
    assert "fontes = _carregar_fontes_expectativa(medidas)" in trecho
    assert "render_expectativa(resultados, tabela, fontes)" in trecho
    # As fontes do Bloco 3 saem antes do topo: a legenda da tabela diz de
    # onde o bloco tira os números.
    assert trecho.index("fontes = _carregar_fontes_expectativa(medidas)") < (
        trecho.index("_render_topo_medido(medidas, tabela_m,"))
    assert "_tela_toda_medida(tabela_m, fontes)" in trecho


def test_medicao_gravada_da_a_tabela_do_topo_de_2017_a_2025():
    from views.portfolio_b3_safras import (
        _carregar_medidas,
        resumo_medido,
        tabela_medida,
    )
    m = _carregar_medidas()
    t = tabela_medida(m)
    assert list(t["Safra"]) == list(range(2017, 2026))
    r = resumo_medido(t)
    assert r["n_medidas"] == 9
    assert m["sem_carteira"] == [2015, 2016] and m["em_caixa"] == [2017]
    assert t["Maiores posições"].str.len().gt(0).all()


# ── Bloco 3 pelas escolhas de cada abril e pelo Rank-IC do universo ──

_VANTAGEM_B3 = {"versao_metodologia": "2.33.0", "medido_em": "2026-11-17",
                "extras": {"ic_por_ano": {"2016": -0.02, "2017": 0.03,
                                          "2018": 0.04, "2019": 0.12,
                                          "2020": 0.05, "2021": 0.20}}}


def _tabela_vazia():
    t = pd.DataFrame(columns=["Safra"])
    t.attrs["safras_completas"] = []
    return t


def test_fontes_medidas_leem_a_carteira_de_cada_abril_e_o_ic_do_universo():
    from views.portfolio_b3_safras import (
        fontes_medidas_da_expectativa,
        series_medidas,
    )
    f = fontes_medidas_da_expectativa(series_medidas(_medicao_completa(), None),
                                      _VANTAGEM_B3, "2.33.0")
    assert f["excessos_medidos"] and f["safras"] == [2019, 2020, 2021]
    # 2020: líquido 0,77 − Selic 0,024; bruto 0,772 − pesos iguais 0,54.
    assert f["excessos"]["selic"][1] == pytest.approx(0.746)
    assert f["excessos"]["ew_bruto"][1] == pytest.approx(0.232)
    assert f["ics_por_ano"] == {2016: -0.02, 2017: 0.03, 2018: 0.04,
                                2019: 0.12, 2020: 0.05, 2021: 0.20}
    assert f["medicao_ic"]["medido_em"] == "17/11/2026" and f["avisos"] == []


def test_ic_gravado_com_outra_versao_nao_entra_e_a_tela_diz_por_que():
    from views.portfolio_b3_safras import (
        fontes_medidas_da_expectativa,
        series_medidas,
    )
    m = series_medidas(_medicao_completa(), None)
    velho = fontes_medidas_da_expectativa(m, _VANTAGEM_B3, "2.34.0")
    assert velho["ics_por_ano"] is None
    assert "2.33.0" in velho["avisos"][0] and "2.34.0" in velho["avisos"][0]
    sem = fontes_medidas_da_expectativa(m, None, "2.33.0")
    assert sem["ics_por_ano"] is None and sem["avisos"]
    vazio = fontes_medidas_da_expectativa(series_medidas(None, None), None, None)
    assert not vazio["excessos_medidos"] and vazio["safras"] == []


def test_expectativa_medida_nao_le_os_segmentos_de_hoje():
    """Com as fontes medidas, nada do Bloco 3 sai dos `ic_pairs` nem da
    tabela reconstruída: os resultados de hoje podem dizer qualquer coisa."""
    from views.portfolio_b3_safras import (
        _expectativa,
        fontes_medidas_da_expectativa,
        series_medidas,
    )
    f = fontes_medidas_da_expectativa(series_medidas(_medicao_completa(), None),
                                      _VANTAGEM_B3, "2.33.0")
    hoje = [{"ic_pairs": [(2020, float(i), -float(i)) for i in range(30)]}]
    e = _expectativa(hoje, _tabela_vazia(), f)
    assert e["anos"] == [2016, 2017, 2018, 2019, 2020, 2021]
    assert e["ic_values"] == [-0.02, 0.03, 0.04, 0.12, 0.05, 0.20]
    assert e["n_safras_banda"] == 3 and e["liquido"]
    assert e["banda_medida"] and e["ic_medido"]
    assert "carteira escolhida naquele abril" in e["fonte"]
    assert "sem portão e fora da amostra, medido em 17/11/2026" in e["fonte"]
    assert "6 ano(s) de Rank-IC do universo inteiro, não as 3 safra(s)" in (
        e["nota_fragilidade"])
    assert "winsorizados" not in e["ajuda_banda_ew"]


def test_expectativa_sem_fontes_segue_na_reconstrucao_e_diz_isso():
    from views.portfolio_b3_safras import _expectativa
    e = _expectativa([], _tabela_vazia())
    assert not e["banda_medida"] and not e["ic_medido"]
    assert "segmentos que o portão aprova hoje" in e["fonte"]


def test_bandas_medidas_reproduzem_o_ic95_gravado():
    """A banda do Bloco 3 tem de ser a mesma que a medição gravou em
    `vs_selic` e `vs_equal_weight` -- duas contas do mesmo número que
    divergem é o defeito do gêmeo esquecido."""
    from core import b3_oos_carteira as oos
    from views.portfolio_b3_safras import (
        _carregar_medidas,
        _expectativa,
        fontes_medidas_da_expectativa,
    )
    gravado = oos.carregar(oos.CAMINHO_MEDICAO)
    var = gravado["perfis"]["Equilibrado (padrão)"]["variantes"]["sem_portao"]
    f = fontes_medidas_da_expectativa(_carregar_medidas(), None, None)
    e = _expectativa([], _tabela_vazia(), f)
    assert list(e["banda"]) == pytest.approx(var["vs_selic"]["ic95"])
    assert list(e["banda_ew"]) == pytest.approx(var["vs_equal_weight"]["ic95"])
    assert e["n_safras_banda"] == var["vs_selic"]["n_safras"]


def test_ic_gravado_do_universo_e_o_da_versao_atual():
    from core.vantagem_oos import carregar_medicao, versao_corrente
    from views.portfolio_b3_safras import (
        _carregar_fontes_expectativa,
        _carregar_medidas,
    )
    f = _carregar_fontes_expectativa(_carregar_medidas())
    med = carregar_medicao("b3")
    assert med["versao_metodologia"] == versao_corrente("b3")
    assert f["ics_por_ano"] is not None and len(f["ics_por_ano"]) == med["n_periodos"]


def test_tela_toda_medida_troca_o_aviso_da_reconstrucao():
    from views.portfolio_b3_safras import (
        _tela_toda_medida,
        fontes_medidas_da_expectativa,
        series_medidas,
        tabela_medida,
    )
    m = series_medidas(_medicao_completa(), None)
    tm = tabela_medida(m)
    assert _tela_toda_medida(tm, fontes_medidas_da_expectativa(m, _VANTAGEM_B3, "2.33.0"))
    assert not _tela_toda_medida(tm, fontes_medidas_da_expectativa(m, None, None))
    assert not _tela_toda_medida(tabela_medida(series_medidas(None, None)),
                                 fontes_medidas_da_expectativa(m, _VANTAGEM_B3, "2.33.0"))


def test_grau_de_confianca_nomeia_as_fontes_da_expectativa():
    """O Grau de Confiança mede o que a tela mostra: a nota das safras
    nomeia a medição do Rank-IC que o Bloco 3 lê."""
    from core.confianca_secao import nota_medicao_acumulado_safras
    nota = nota_medicao_acumulado_safras()
    assert "bandas da expectativa" in nota
    assert "data/vantagem_oos.json" in nota
    assert "ainda refaz" not in nota


def test_legenda_da_tabela_diz_de_onde_o_bloco3_tira_os_numeros():
    """A legenda sob a tabela dizia que o Bloco 3 "ainda refaz as safras com
    os segmentos aprovados hoje" depois que ele passou a ler as carteiras de
    cada abril. A frase segue a fonte de fato usada."""
    from views.portfolio_b3_safras import legenda_colunas_medida
    medido = legenda_colunas_medida(True)
    assert "carteira escolhida em cada abril" in medido
    assert "aprovados hoje" not in medido and "ainda" not in medido
    reconstruido = legenda_colunas_medida(False)
    assert "reconstrução com os segmentos aprovados hoje" in reconstruido
    fonte = (RAIZ / "views" / "portfolio_b3_safras.py").read_text(encoding="utf-8")
    assert "ainda refaz" not in fonte
