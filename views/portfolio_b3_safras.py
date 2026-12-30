"""
views/portfolio_b3_safras.py — relatorio de desempenho safra a safra.

Renderizacao apenas: as tabelas, cartoes, legendas e dados dos graficos da
secao moram em core/b3_safras_tela.py, que a web (api/empresas_b3_safras.py)
tambem le, e saem das medicoes gravadas da rota de valor com ate 20 empresas.

O Bloco 2 (`render_vies_universo`, "Tamanho do vies de universo") saiu da tela
por pedido do dono do projeto (30/10/2026); a funcao continua aqui e testada.
O Bloco 3 ("O que esperar da safra vigente") media a carteira da lider de cada
segmento e saiu com ela em 30/12/2026.
"""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from core.b3_safras import tabela_de_safras
from core.b3_safras_tela import (
    _CASAS_TABELA,
    _FORMATO_TABELA,
    _SERIES_ACUMULADO,
    _VISAO_ACUMULADA,
    _VISAO_ANUAL,
    LEGENDA_LINHA_ACUMULADA,
    TEXTO_SEM_PRECO_MEDIDO,
    VAZIO_SEM_MEDICAO,
    _carregar_medidas,
    acumulado_medido,
    cartoes_acumulado,
    cartoes_topo_medido,
    dados_da_curva_acumulada,
    dados_das_barras_medidas,
    legenda_barras_medidas,
    legenda_colunas_medida,
    legenda_medidas,
    legenda_tabela_medida,
    premissas_medidas,
    resumo_medido,
    tabela_medida,
)
from design.componentes import card_metrica
from design.lacunas import detalhe_tecnico
from views.empresas_b3 import _plot_layout


def _column_config_medida(tabela: pd.DataFrame) -> dict:
    """Uma casa decimal nas colunas em % e pp da ``tabela``, sem mudar o
    dtype."""
    cfg = {col: st.column_config.NumberColumn(col, format=_FORMATO_TABELA)
           for col in tabela.columns if col.endswith(("(%)", "(pp)"))}
    cfg["Safra"] = st.column_config.NumberColumn("Safra", format="%d")
    cfg["Ações"] = st.column_config.NumberColumn("Ações", format="%d")
    return cfg


def _render_cartoes(cartoes: list[dict], n_colunas: int) -> None:
    """Os cartões montados no core (`core.b3_safras_tela`), lado a lado."""
    if not cartoes:
        return
    cols = st.columns(n_colunas)
    for col, c in zip(cols, cartoes):
        with col:
            card_metrica(c["titulo"], c["valor"], delta=c["delta"],
                         positivo=c["positivo"], ajuda=c["ajuda"])


def _render_topo_medido(medidas: dict, tabela_m: pd.DataFrame) -> None:
    """Legenda, os três cartões e a tabela das safras medidas."""
    resumo = resumo_medido(tabela_m)
    st.caption(legenda_tabela_medida(medidas, resumo))
    _render_cartoes(cartoes_topo_medido(resumo), 3)
    st.dataframe(tabela_m, width="stretch", hide_index=True,
                 column_config=_column_config_medida(tabela_m))
    st.caption(legenda_colunas_medida())


def _grafico_barras_medidas(medidas: dict):
    """Barras por safra das carteiras escolhidas ano a ano e das réguas."""
    barras = dados_das_barras_medidas(medidas)
    cores = {rotulo: cor for _chave, rotulo, cor in _SERIES_ACUMULADO}
    ordem = [rotulo for _chave, rotulo, _cor in _SERIES_ACUMULADO]
    fig = px.bar(barras, x="Safra", y="Retorno da safra (%)", color="Série",
                 barmode="group", color_discrete_map=cores,
                 category_orders={"Série": ordem})
    fig.update_traces(
        hovertemplate="Safra %{x}: %{y:.1f}%<extra>%{fullData.name}</extra>")
    fig.update_layout(**_plot_layout(380))
    fig.update_xaxes(type="category")
    return fig


def _grafico_acumulado(acum: dict):
    """Uma linha por série com o R$ 1 encadeado safra a safra."""
    pontos = dados_da_curva_acumulada(acum)
    cores = {rotulo: cor for _chave, rotulo, cor in _SERIES_ACUMULADO}
    fig = px.line(pontos, x="Data", y="Valor de R$ 1", color="Série",
                  markers=True, color_discrete_map=cores)
    fig.update_traces(hovertemplate="%{x}: R$ %{y:.2f}<extra>%{fullData.name}</extra>")
    fig.update_layout(**_plot_layout(380))
    fig.update_yaxes(tickprefix="R$ ", tickformat=".2f")
    fig.update_xaxes(type="category")
    return fig


def _render_acumulado(acum: dict, medidas: dict) -> None:
    """Cartões do R$ 1 encadeado, um por série, e a legenda."""
    if not acum["n"]:
        return
    cartoes = cartoes_acumulado(acum, medidas)
    _render_cartoes(cartoes, len(cartoes))
    st.caption(legenda_medidas(acum, medidas))


def _render_grafico_safras(medidas: dict) -> None:
    """Um gráfico só, com a escolha entre cada safra sozinha (barras) e o
    R$ 1 encadeado (linha), das medições gravadas (``medidas``)."""
    acum = acumulado_medido(medidas)
    opcoes = [_VISAO_ANUAL] + ([_VISAO_ACUMULADA] if acum["n"] else [])
    visao = st.segmented_control(
        "Ver o desempenho", opcoes, default=_VISAO_ANUAL,
        key="pb3_safras_visao", label_visibility="collapsed",
    ) or _VISAO_ANUAL
    if visao == _VISAO_ACUMULADA:
        st.plotly_chart(_grafico_acumulado(acum), width="stretch",
                        config={"displayModeBar": False},
                        key="pb3_safras_acumulado")
        st.caption(LEGENDA_LINHA_ACUMULADA)
        _render_acumulado(acum, medidas)
    else:
        st.plotly_chart(_grafico_barras_medidas(medidas), width="stretch",
                        config={"displayModeBar": False},
                        key="pb3_safras_barras")
        st.caption(legenda_barras_medidas(medidas))


def render_safras() -> None:
    """Cartões, tabela e gráfico das safras já fechadas da rota de valor
    contra pesos iguais, Selic e Ibovespa. Premissas e avisos de medição
    antiga vão para a aba Restrições."""
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    st.markdown(
        '<div style="font-weight:700;font-size:1.05rem;color:var(--app-text);'
        'margin-bottom:8px;">🗂️ Desempenho safra a safra</div>',
        unsafe_allow_html=True,
    )
    medidas = _carregar_medidas()
    for aviso in medidas["avisos"]:
        detalhe_tecnico(aviso, codigo="portfolio_b3.safras_aviso_medicao")
    tabela_m = tabela_medida(medidas)
    if tabela_m.empty:
        st.caption(VAZIO_SEM_MEDICAO)
        detalhe_tecnico(
            "A medição gravada da rota de valor não está disponível; a tela não "
            "mostra desempenho de outra carteira no lugar dela.",
            codigo="portfolio_b3.safras_sem_medicao")
        return
    _render_topo_medido(medidas, tabela_m)
    _render_grafico_safras(medidas)
    detalhe_tecnico(premissas_medidas(medidas),
                    codigo="portfolio_b3.safras_premissas_medidas")
    detalhe_tecnico(TEXTO_SEM_PRECO_MEDIDO,
                    codigo="portfolio_b3.safras_preco_ausente_medido")


# ── Bloco 2: o tamanho do viés de universo ──────────────────────────────────

# Nivel BILATERAL do teste sobre as diferencas por safra. O vies pode ser
# positivo (o gate adiciona) ou negativo (o gate subtrai), e as duas
# direcoes sao igualmente um vies de selecao de universo -- entao sao duas
# caudas. `teste_t_unilateral` e unilateral a direita por construcao (a
# conta mora em core/b3_evidence.py e NAO e copiada aqui), entao a cauda
# esquerda se obtem invertendo o sinal das observacoes e cada cauda e lida
# contra `_ALPHA_VIES / 2`. Ler as duas caudas contra `_ALPHA_VIES` cheio
# seria um teste de 20% com o rotulo de 10%.
_ALPHA_VIES = 0.10

_COLUNAS_VIES = ["Estratégia (%) com gate", "Estratégia (%) sem gate",
                 "Viés (pp)"]


# Teto de casas da prosa. Alem dele a frase nao ganha precisao: ganha
# ruido binario com cara de medicao.
_CASAS_MAX = 6


def _fmt_p(valor: float) -> str:
    """p-valor sem perder a ordem de grandeza: abaixo de 0,001 vai em notação
    científica, porque o `.3f` fixo imprimiria zero."""
    return f"{valor:.1e}" if abs(valor) < 0.001 else f"{valor:.3f}"


def _arredonda(valor: float, casas: int) -> float:
    """O valor COMO ELE SERÁ PUBLICADO, de volta como número.

    A conversão é a mesma que a frase faz (`f"{v:.{casas}f}"`), então o
    que esta função devolve é exatamente o que o leitor vai ver — é isso
    que permite a `_casas_para` medir distinção sobre o publicado, e não
    sobre o float cru (NOVO-1).

    **Arredonda** para o vizinho mais próximo; não trunca. Truncar em
    direção a zero (rodada 3) errava o dobro e sempre para o mesmo lado:
    num bloco cujo produto É o tamanho do viés, isso é enviesar a medida
    do viés (NOVO-3). E `math.trunc(v * 10**casas)` opera sobre um produto
    binário, publicando o último dígito errado — `0.29` com 2 casas saía
    `0.28`, em 69 de 999 valores da forma `i/100` (NOVO-2). Arredondando,
    o publicado nunca se afasta do medido mais que meia casa, nas duas
    direções.
    """
    return float(f"{float(valor):.{casas}f}")


def _casas_para(valores) -> int:
    """Quantas casas a FRASE inteira usa — uma só, para todos os números.

    Três exigências, todas medidas sobre os próprios valores:

    1. nenhum valor não-nulo pode sair como zero (A-N4: significância sem
       tamanho não é acionável). Na prática a frase mostra ao menos o
       primeiro algarismo significativo do menor módulo não-nulo, o que
       também impede `0.05` de sair `+0.1` (R2-2);
    2. valores DIFERENTES não podem sair iguais (R2-1: com 2,97 a 3,04 a
       faixa saía "de +3.0 a +3.0 pp", afirmando de novo a uniformidade
       que o A-T7-02 acabou de tirar do valor — o mesmo defeito, um andar
       acima, agora no texto);
    3. a casa é a mesma para todos os números da frase (R2-2: "de +0.02 a
       +0.1 pp" misturava precisões dentro de uma frase só).

    **Prioridade explícita quando as três não cabem juntas** (NOVO-6):

    - a regra 3 nunca cede: é a forma da frase, e misturar precisões é o
      próprio R2-2;
    - a regra 2 é sempre satisfazível, por construção: "diferentes" é
      medido sobre o valor COMO ELE SERÁ PUBLICADO no teto de casas, de
      modo que dois valores que só divergem em ruído binário não são
      distintos para efeito de publicação (NOVO-1: `[3.0,
      3.0000000000000995]` pedia seis casas e publicava "+3.000000"). E
      quem afirma distinção é a frase: `_vies_universo` só diz "de X a Y"
      quando X e Y saem diferentes;
    - a regra 1 é a única que pode ser impossível: um não-nulo cujo
      primeiro algarismo significativo cai além do teto (1,95e-14). Aí o
      teto vence e ele sai "+0.0" na casa da frase — nunca em notação
      exponencial, que seria outro formato dentro de uma frase decimal
      (NOVO-1: "+2.0e-14" no meio de "+1.520000" e "+3.040000").

    O piso é a resolução da tabela publicada (`_CASAS_TABELA`) para que a
    prosa nunca seja *menos* precisa que a coluna ao lado.
    """
    finitos = [float(v) for v in valores
               if v is not None and np.isfinite(float(v))]
    if not finitos:
        return _CASAS_TABELA
    publicaveis = [_arredonda(v, _CASAS_MAX) for v in finitos]
    distintos = len(set(publicaveis))
    piso = _CASAS_TABELA
    modulos = [abs(p) for p in publicaveis if p != 0.0]
    if modulos:
        # Casa do primeiro algarismo significativo do MENOR modulo: abaixo
        # dela a frase publica zero (regra 1) ou dobra o numero (0,05 ->
        # +0.1, o sintoma que o R2-2 nomeia).
        piso = max(piso, -math.floor(math.log10(min(modulos))))
    piso = max(_CASAS_TABELA, min(piso, _CASAS_MAX))
    for casas in range(piso, _CASAS_MAX + 1):
        if len({_arredonda(v, casas) for v in finitos}) == distintos:
            return casas
    return _CASAS_MAX


def _fmt_pp(valor: float | None, casas: int | None = None) -> str:
    """Valor em pp com casas SUFICIENTES para não publicar zero onde a
    medição não é zero (A-N4), e nunca a mais de meia casa do medido.

    Com `{:+.1f}` fixo, um viés de +0,036 pp significante (p = 0,002) saía
    na manchete como **"+0,0 pp" em vermelho**: significância sem tamanho,
    que é exatamente o que este bloco existe para evitar. A escolha aqui é
    a primeira das duas que a revisão admitiu — publicar a grandeza real —
    porque a outra (dizer só "abaixo da resolução") esconde o tamanho, e o
    tamanho é o produto deste bloco. A ressalva sobre a resolução da
    tabela vem junto, em `_vies_universo`, não no lugar do número.

    `casas` vem de `_casas_para` quando o número divide a frase com
    outros: a mesma frase não pode misturar precisões. Sem ele, a decisão
    é tomada para este valor sozinho — e é `_casas_para`, pela regra do
    primeiro algarismo significativo, quem garante que `0.05` não sai
    `+0.1` (R2-2); truncar era remédio para uma causa que essa regra já
    resolve, e cobrava o dobro de erro, sempre para o mesmo lado.

    Zero medido continua "+0.0": é o número certo, não um arredondamento.
    """
    if valor is None or not np.isfinite(float(valor)):
        return "—"
    valor = float(valor)
    if valor == 0.0:
        return "+0.0"
    if casas is None:
        casas = _casas_para([valor])
    # Sem escape exponencial: um "+2.0e-14" no meio de uma frase decimal
    # nao e uma casa a mais, e outro formato (NOVO-1). Valor cujo primeiro
    # algarismo significativo cai alem do teto sai "+0.0" na casa da
    # frase, e e o unico caso em que a regra 1 cede -- ver `_casas_para`.
    return f"{_arredonda(valor, casas):+.{casas}f}"


# Resolução da tabela publicada, DERIVADA do formato das colunas (R2-5):
# com `_CASAS_TABELA` casas, qualquer viés com módulo abaixo de meia casa
# aparece como 0,0 lá. Mudar o formato move as duas coisas juntas.
_RESOLUCAO_PP = 0.5 * 10.0 ** (-_CASAS_TABELA)


def _lista_safras(safras) -> str:
    return ", ".join(str(int(s)) for s in sorted(safras))


def _causa_sem_teste(vies: list[float], casas: int | None = None) -> str:
    """Por que o teste t não saiu — derivado das próprias observações.

    As duas causas são opostas e a frase tem que separá-las: *não há
    safras suficientes* e *há safras, mas as diferenças são todas iguais*.
    Uma frase única culparia sempre a primeira, e com 5 safras de viés
    idêntico ela diria que faltaram safras.
    """
    n = len(vies)
    if n < 2:
        return (f"Com {n} safra(s) comparável(is) não há dispersão entre "
                "safras para testar se essa diferença se distingue de zero.")
    return (f"As {n} diferenças não têm dispersão entre si (todas em torno "
            f"de {_fmt_pp(vies[0], casas)} pp), e sem dispersão o teste t não "
            "existe — não há erro-padrão a estimar.")


def _vies_universo(com_gate: pd.DataFrame, sem_gate: pd.DataFrame) -> dict:
    """Tudo que o Bloco 2 publica, derivado das duas reconstruções — puro.

    O que este bloco mede: o score de cada safra é point-in-time, mas o
    CONJUNTO de segmentos que entra na carteira sai do teste OOS com FDR
    sobre a amostra inteira, até hoje. A safra mais antiga é reconstruída
    com segmentos aprovados por evidência de hoje. Tornar isso PIT é
    inviável (nas primeiras safras não há janela OOS e nenhum segmento
    seria aprovado), então o bloco mede o TAMANHO: as mesmas safras, sem
    o gate.

    Regras fechadas nesta task:

    - a população é a INTERSEÇÃO de `attrs["safras_completas"]` dos dois
      lados, nunca `df["Completa"]`. Uma safra pode ter a janela civil
      fechada e zero pregão observado; a coluna mente e o `attrs` não. E a
      safra precisa ser mensurável dos DOIS lados: subtrair um retorno
      medido de um `NaN` não é um viés de zero, é uma comparação que não
      aconteceu;
    - o portão de significância CHAMA `teste_t_unilateral` /
      `sinal_significante` (`core/b3_evidence.py`), a mesma conta do resto
      da tela. A guarda de dispersão relativa vem junto, de graça;
    - **nunca selo verde.** Verde afirmaria "não há viés", e não haver
      significância é ausência de evidência, não evidência de ausência. O
      card fica vermelho quando o viés é demonstrado e neutro quando a
      amostra não permite concluir — nunca verde. A alternativa descartada
      era `positivo=abs(medio) < 1.0`: 1,0 pp é constante escrita à mão,
      sem medição atrás, e um viés de 0,9 pp saía com selo de aprovação;
    - todo texto de ressalva sai da medição (contagem de safras, faixa
      observada, p-valor, causa da ausência de teste), nunca de calendário
      ou constante.
    """
    from core.b3_evidence import sinal_significante, teste_t_unilateral

    medidas_com = set(com_gate.attrs.get("safras_completas", []))
    medidas_sem = set(sem_gate.attrs.get("safras_completas", []))
    comparaveis = medidas_com & medidas_sem

    comparacao = com_gate[["Safra", "Janela", "Estratégia (%)"]].merge(
        sem_gate[["Safra", "Estratégia (%)"]], on="Safra",
        suffixes=(" com gate", " sem gate"), how="inner",
    )
    # `to_numeric` nao e paranoia: `tabela_de_safras` sem safra nenhuma
    # devolve as colunas de `COLUNAS_TABELA` com dtype `object`, e a
    # subtracao direta estoura `TypeError: Expected numeric dtype, got
    # object instead` no `.round(1)` -- o bloco morreria justamente no
    # caso em que ele deveria dizer "nao houve o que comparar".
    # O arredondamento e de EXIBICAO. A conta roda no valor cheio: com
    # `[3.04, 3.02, 2.97]` o teste t da p = 2,4e-05, e a mesma amostra
    # arredondada para `[3.0, 3.0, 3.0]` perde toda a dispersao e volta
    # `(None, None)` -- a tela imprimiria "nao ha dispersao entre si", que
    # e falso sobre o dado, e rebaixaria um vies demonstrado a "nao
    # testavel". Apresentacao nao pode apagar evidencia.
    vies_cheio = (
        pd.to_numeric(comparacao["Estratégia (%) com gate"], errors="coerce")
        - pd.to_numeric(comparacao["Estratégia (%) sem gate"], errors="coerce")
    )
    comparacao["Viés (pp)"] = vies_cheio.round(1)
    comparavel = comparacao["Safra"].isin(comparaveis)
    comparacao["Comparável"] = comparavel
    # Fora da populacao nao se publica numero: com um dos lados nao medido
    # a subtracao ja e `NaN`, mas a linha tambem pode ter os dois lados com
    # numero e mesmo assim estar fora (janela aberta), e ai o `NaN` tem que
    # ser posto de proposito -- senao a tela publica um vies para uma safra
    # que ela mesma declara nao comparavel.
    if not comparacao.empty:
        comparacao.loc[~comparavel, "Viés (pp)"] = np.nan
        vies = [float(v) for v in vies_cheio[comparavel] if pd.notna(v)]
    else:
        vies = []
    n = len(vies)
    medio = float(np.mean(vies)) if n else None

    _, p_mais = teste_t_unilateral(vies)
    _, p_menos = teste_t_unilateral([-v for v in vies])
    meia_cauda = _ALPHA_VIES / 2
    significante = (sinal_significante(p_mais, alpha=meia_cauda)
                    or sinal_significante(p_menos, alpha=meia_cauda))
    p_bilateral = None
    if p_mais is not None and p_menos is not None:
        p_bilateral = min(1.0, 2.0 * min(p_mais, p_menos))

    # Uma casa decimal só para TODOS os números que a tela vai publicar
    # desta medição (R2-1/R2-2): média, mínimo e máximo saem com a mesma
    # precisão, e a precisão é a menor que ainda distingue o mínimo do
    # máximo. Com 2,97 a 3,04 a frase saía "de +3.0 a +3.0 pp entre as
    # safras" — afirmando uniformidade onde há dispersão, que é o A-T7-02
    # de novo, um andar acima.
    casas = (_casas_para([medio, min(vies), max(vies)]) if n
             else _CASAS_TABELA)

    notas: list[str] = []
    if n:
        medidas_na_tabela = sorted(
            int(s) for s in comparacao.loc[comparavel
                                           & comparacao["Viés (pp)"].notna(),
                                           "Safra"])
        # A frase so afirma faixa quando os dois extremos SAEM diferentes
        # (NOVO-6). "de +3.0 a +3.0 pp entre as safras" afirma uma
        # distincao que o texto nao mostra; quando a casa escolhida nao
        # separa os extremos, o certo e dizer que eles nao se separam na
        # casa publicada, e nao inventar mais casas para forcar a faixa.
        pub_min = _fmt_pp(min(vies), casas)
        pub_max = _fmt_pp(max(vies), casas)
        faixa_txt = (f"de {pub_min} a {pub_max} pp entre as safras"
                     if pub_min != pub_max else
                     f"todas as safras em {pub_min} pp, na casa publicada")
        notas.append(
            f"Nas {n} safra(s) mensurável(is) dos dois lados "
            f"({_lista_safras(medidas_na_tabela)}), reconstruir a carteira "
            f"com os segmentos aprovados hoje move o retorno em "
            f"{_fmt_pp(medio, casas)} pp por safra, em média "
            f"({faixa_txt}). Essa diferença **não era "
            "conhecida na época** de cada safra: ela vem de saber, hoje, "
            "quais segmentos passaram no teste OOS. É o tamanho do viés, não "
            "um resultado da estratégia.")
        if p_bilateral is None:
            notas.append(_causa_sem_teste(vies, casas))
        elif significante:
            notas.append(
                f"O teste t bilateral sobre as {n} diferenças dá "
                f"p = {_fmt_p(p_bilateral)} (α = {_ALPHA_VIES:.2f}, "
                f"{meia_cauda:.2f} por cauda): nesta amostra a diferença **se "
                "distingue de zero**. O viés tem tamanho medido.")
            # Significancia sem tamanho nao e acionavel (A-N4): sem esta
            # frase, um vies de +0,04 pp por safra sai com card vermelho e
            # a tabela ao lado mostrando uma coluna de zeros, sem nada
            # explicando a contradicao aparente.
            if abs(medio) < _RESOLUCAO_PP:
                notas.append(
                    f"O tamanho medido, porém, é de {_fmt_pp(medio, casas)} pp por "
                    f"safra — abaixo da resolução de {_CASAS_TABELA} casa(s) "
                    "decimal(is) da tabela "
                    "abaixo, onde ele aparece como 0,0. O viés se distingue "
                    "de zero e é **desprezível em tamanho**: significância "
                    "não é magnitude.")
        else:
            notas.append(
                f"O teste t bilateral sobre as {n} diferenças dá "
                f"p = {_fmt_p(p_bilateral)} (α = {_ALPHA_VIES:.2f}, "
                f"{meia_cauda:.2f} por cauda): nesta amostra a diferença não "
                "se distingue de zero. Isso **não é o mesmo que não haver "
                f"viés** — com {n} safra(s) o teste enxerga pouco, e o viés "
                "observado continua sendo o da frase acima.")

    # A ausencia de populacao tem causas opostas, e a frase tem que dizer
    # QUAL delas foi observada -- "sem safras suficientes para medir" cobre
    # todas e nao informa nenhuma.
    limitacao = ""
    if not n:
        so_com = sorted(medidas_com - medidas_sem)
        so_sem = sorted(medidas_sem - medidas_com)
        if comparacao.empty:
            limitacao = ("Viés não medido: as duas reconstruções não têm "
                         "nenhuma safra em comum — sem safra comum não há o "
                         "que subtrair.")
        elif not medidas_com and not medidas_sem:
            limitacao = (
                f"Viés não medido: {len(comparacao)} safra(s) existe(m) nas "
                "duas reconstruções, mas nenhuma delas é mensurável de "
                "nenhum dos dois lados (janela em curso ou nenhum pregão "
                "observado na janela).")
        else:
            limitacao = (
                "Viés não medido: as safras mensuráveis dos dois lados não "
                f"se cruzam — {len(medidas_com)} com gate"
                + (f" ({_lista_safras(so_com)} só desse lado)" if so_com else "")
                + f" e {len(medidas_sem)} sem gate"
                + (f" ({_lista_safras(so_sem)} só desse lado)" if so_sem else "")
                + ". Subtrair um retorno medido de um não medido publicaria "
                  "como viés uma comparação que não aconteceu.")
        notas.append(limitacao)

    # Safra que EXISTE de um lado so. Nao e um vies de tamanho pequeno: o
    # gate nao muda o retorno dela, apaga a safra inteira -- e a subtracao
    # nunca mostraria isso, porque a linha simplesmente nao aparece.
    safras_com = {int(s) for s in com_gate["Safra"]}
    safras_sem = {int(s) for s in sem_gate["Safra"]}
    ausentes_com_gate = sorted(safras_sem - safras_com)
    ausentes_sem_gate = sorted(safras_com - safras_sem)
    if ausentes_com_gate:
        notas.append(
            f"A(s) safra(s) {_lista_safras(ausentes_com_gate)} só existe(m) "
            "sem o gate: nenhum segmento aprovado tinha líder nelas. Nessas "
            "safras o gate não muda o retorno — ele apaga a safra inteira, e "
            "por isso elas não entram na média acima.")
    if ausentes_sem_gate:
        notas.append(
            f"A(s) safra(s) {_lista_safras(ausentes_sem_gate)} só existe(m) "
            "com o gate, o que não deveria acontecer: os aprovados são um "
            "subconjunto dos resultados. Trate como defeito de dado, não "
            "como medição.")

    # Linhas em comum que ficaram sem vies publicado: a tabela mostra a
    # linha, e sem esta frase a celula vazia nao tem explicacao ao lado.
    sem_vies = (sorted(int(s) for s in comparacao.loc[~comparavel, "Safra"])
                if not comparacao.empty else [])
    if sem_vies:
        notas.append(
            f"A(s) safra(s) {_lista_safras(sem_vies)} aparece(m) na tabela "
            "sem viés: ela(s) não é(são) mensurável(is) dos dois lados "
            "(janela em curso ou nenhum pregão observado na janela).")

    return {
        "comparacao": comparacao,
        "vies": vies,
        "n_safras": n,
        "medio": medio,
        "faixa": (min(vies), max(vies)) if n else (None, None),
        "p_bilateral": p_bilateral,
        "significante": significante,
        "texto_medio": (f"{_fmt_pp(medio, casas)} pp"
                        if medio is not None else "—"),
        # Nunca `True`: ver a docstring. Vermelho = vies demonstrado;
        # neutro = a amostra nao permite concluir.
        "positivo": False if significante else None,
        "ajuda": (f"Com gate menos sem gate, nas {n} safra(s) mensurável(is) "
                  "dos dois lados"
                  if n else "Nenhuma safra comparável entre as duas "
                            "reconstruções"),
        "notas": notas,
        "limitacao": limitacao,
    }


def _serializa(obj) -> str:
    """Texto estável que representa o CONTEÚDO de uma entrada da medição.

    `DataFrame` entra pelos valores (hash por linha), não pelo `shape`:
    dois quadros de mesma forma e números diferentes produzem retornos
    diferentes, e eram indistinguíveis para a assinatura anterior (A-N3).
    O resto vai por `json` com chaves ordenadas — `default=str` cobre
    `Timestamp`, `numpy` e afins sem quebrar, e o `repr` só entra como
    último recurso (objeto que nem `str` serializa igual entre reruns é
    conservador: muda a assinatura e manda remedir, nunca o contrário).
    """
    if isinstance(obj, pd.DataFrame):
        if obj.empty:
            return f"df:vazio:{list(obj.columns)}"
        digitos = int(pd.util.hash_pandas_object(
            obj.astype(str), index=True).sum()) & 0xFFFFFFFFFFFFFFFF
        return f"df:{list(obj.columns)}:{obj.shape}:{digitos}"
    if isinstance(obj, pd.Series):
        return _serializa(obj.to_frame())
    try:
        return json.dumps(obj, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(obj)


def _assinatura_vies(com_gate: pd.DataFrame | None,
                     resultados_aprovados: list[dict] | None,
                     resultados_todos: list[dict] | None,
                     df_precos: pd.DataFrame | None,
                     selic_por_ano: dict | None,
                     taxa_selic_aa: float | None,
                     selic_mensal: dict | None = None) -> str:
    """Impressao digital das ENTRADAS da medição do viés.

    A medição fica em `session_state` e sobrevive a um novo "Rodar": sem
    esta assinatura, o Bloco 1 passa a mostrar a população nova e o Bloco 2
    redesenha a antiga com carimbo de hora velho — duas populações lado a
    lado na mesma tela, sem aviso.

    A invalidação é por CONTEÚDO, não por uma lista de chaves escrita à
    mão em outro módulo: lista de purga e código que grava a chave são
    duas estruturas que divergem (este projeto já se queimou com
    verificador e escritor lendo listas diferentes). Aqui quem decide se a
    medição ainda vale é a própria entrada que a produziu.

    E o conjunto de entradas é o que `render_vies_universo` REALMENTE
    passa para `tabela_de_safras` / `_vies_universo`, não uma lista de
    propriedades escolhida à mão (A-N3): a primeira versão resumia as duas
    listas de resultados pelo TAMANHO, e duas listas de mesmo tamanho e
    composição diferente — medições de −7,5 pp e −87,5 pp — recebiam a
    mesma assinatura. Os preços entravam só por `shape`, e a Selic não
    entrava.
    """
    partes = [
        _serializa(resultados_aprovados or []),
        _serializa(resultados_todos or []),
        _serializa(df_precos) if df_precos is not None else "precos=-",
        _serializa(selic_por_ano or {}),
        _serializa(taxa_selic_aa),
    ]
    # A Selic mensal (D13) so entra quando existe: sem ela a assinatura
    # continua a mesma de antes, e medicoes guardadas nao caducam a toa.
    if selic_mensal:
        partes.append("selic_mensal=" + _serializa(
            {f"{a:04d}-{m:02d}": v for (a, m), v in sorted(selic_mensal.items())}))
    if com_gate is not None:
        partes.append(_serializa(com_gate))
        # `attrs` nao entra no hash das celulas, e e ele que define a
        # populacao das medias -- a mesma tabela com outra lista de safras
        # mensuraveis e outra medicao.
        partes.append("medidas=" + _lista_safras(
            com_gate.attrs.get("safras_completas", [])))
    else:
        partes.append("tabela=-")
    impressao = hashlib.blake2b(digest_size=16)
    for parte in partes:
        impressao.update(parte.encode("utf-8", "replace"))
        impressao.update(b"\x00")
    return impressao.hexdigest()


def _column_config_vies() -> dict:
    """1 casa decimal nas colunas de retorno/viés sem mexer no dtype — mesma
    convenção de `_column_config_retorno` (a ordenação por clique de
    cabeçalho tem que continuar numérica, não alfabética)."""
    return {col: st.column_config.NumberColumn(format=_FORMATO_TABELA)
            for col in _COLUNAS_VIES}


def _desenha_vies(medicao: dict, quando: str | None = None) -> None:
    """Desenha o que `_vies_universo` mediu. Só desenha.

    Existe separada porque a medição guardada em `session_state` é
    redesenhada nos reruns seguintes, e ela tem que voltar com as MESMAS
    ressalvas: republicar só a tabela publicaria os números sem o texto
    que diz o que eles não são.
    """
    if quando:
        st.caption(f"Última medição: {quando}")
    cols = st.columns(1)
    with cols[0]:
        card_metrica("Viés médio de universo", medicao["texto_medio"],
                     positivo=medicao["positivo"], ajuda=medicao["ajuda"])
    # Ressalvas em `st.caption` VISÍVEL, nunca em `ajuda=`: `ajuda` vira o
    # `title=` do card, tooltip de hover, invisível no toque.
    for nota in medicao["notas"]:
        detalhe_tecnico(str(nota), codigo="portfolio_b3.safras_vies_nota")
    if not medicao["comparacao"].empty:
        st.dataframe(medicao["comparacao"], width="stretch", hide_index=True,
                     column_config=_column_config_vies())


def render_vies_universo(resultados_aprovados: list[dict],
                         resultados_todos: list[dict],
                         df_precos: pd.DataFrame, *,
                         selic_por_ano: dict[int, float],
                         taxa_selic_aa: float,
                         tabela_com_gate: pd.DataFrame | None = None,
                         selic_mensal: dict[tuple[int, int], float] | None = None) -> None:
    """Bloco 2: o tamanho do viés de seleção de universo, SOB DEMANDA.

    Atrás de um botão por decisão do dono do projeto: reconstruir todas as
    safras com o universo inteiro é a conta mais cara desta tela, e ela
    não é paga a cada rerun.

    `tabela_com_gate` entra pronta quando quem chama já a tem (o Bloco 1
    acabou de calculá-la com os mesmos argumentos): assim o lado "com
    gate" desta comparação é literalmente a mesma medição que a tela
    publicou acima, e não uma segunda reconstrução que pode divergir dela.

    A medição inteira está em `_vies_universo`, que é pura e testada
    direto — AppTest, nesta base, vaza atribuição de módulo e falha só
    dentro da suíte completa no CI.
    """
    st.markdown(
        '<div style="font-weight:700;font-size:1.05rem;color:var(--app-text);'
        'margin:20px 0 8px;">🔍 Tamanho do viés de universo</div>',
        unsafe_allow_html=True,
    )
    detalhe_tecnico(
        "O score de cada safra é point-in-time, mas o **conjunto de "
        "segmentos** que compõe a carteira foi escolhido com o teste OOS "
        "sobre a amostra inteira, até hoje. A safra mais antiga é "
        "reconstruída com segmentos aprovados por evidência de hoje. Tornar "
        "isso point-in-time é inviável — nas primeiras safras não há janela "
        "OOS e nenhum segmento seria aprovado —, então aqui se mede o "
        "tamanho: as mesmas safras, com todos os segmentos que tinham score "
        "naquele ano, sem gate de aprovação.",
        codigo="portfolio_b3.safras_vies_universo_premissa",
    )

    clicou = st.button("Medir o viés de universo", key="pb3_btn_vies")
    medido = st.session_state.get("pb3_vies_universo")

    # PORTAO. Nada acima desta linha custa mais que desenhar texto (R2-3):
    # `_assinatura_vies` custa 0,34 s e ~8 MB por rerun e era calculada
    # ANTES do botao e ANTES do early-return. "Sob demanda, com botao" e
    # decisao do dono do projeto; computar sempre e so esconder o resultado
    # cumpre a aparencia da decisao, nao a decisao.
    if not clicou and medido is None:
        return

    # A assinatura continua comparavel entre reruns -- ela so e calculada
    # nos dois caminhos que PUBLICAM numero: quem clicou (e vai medir) e
    # quem tem medicao guardada para redesenhar (e precisa saber se ela
    # ainda vale). O rerun comum, sem clique e sem medicao, nao paga nada.
    assinatura = _assinatura_vies(tabela_com_gate, resultados_aprovados,
                                  resultados_todos, df_precos,
                                  selic_por_ano, taxa_selic_aa,
                                  selic_mensal)

    if not clicou:
        # Medição de OUTRA análise não volta para a tela: ela responde a uma
        # população que o Bloco 1 acima não mostra mais.
        if medido.get("assinatura") != assinatura:
            st.caption(
                "A medição anterior do viés foi feita sobre outra análise e "
                "não vale para a população atual. Clique em **Medir o viés "
                "de universo** para refazê-la."
            )
            return
        _desenha_vies(medido["medicao"], quando=medido["quando"])
        return

    with st.spinner("Reconstruindo as safras sem o gate de aprovação…"):
        com_gate = tabela_com_gate
        if com_gate is None:
            com_gate = tabela_de_safras(resultados_aprovados, df_precos,
                                        selic_por_ano=selic_por_ano,
                                        taxa_selic_aa=taxa_selic_aa,
                                        selic_mensal=selic_mensal)
        sem_gate = tabela_de_safras(resultados_todos, df_precos,
                                    selic_por_ano=selic_por_ano,
                                    taxa_selic_aa=taxa_selic_aa,
                                    selic_mensal=selic_mensal)
        medicao = _vies_universo(com_gate, sem_gate)

    st.session_state["pb3_vies_universo"] = {
        "quando": pd.Timestamp.now().strftime("%d/%m/%Y %H:%M"),
        "assinatura": assinatura,
        "medicao": medicao,
    }
    _desenha_vies(medicao)
