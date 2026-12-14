"""
views/portfolio_b3_nota_fatores.py — carteira ampla "nota + fatores" na aba B3.

Estratégia padrão da aba de 20/11/2026 a 26/11/2026; desde então é a
segunda opção do seletor, depois da rota de valor
(`views/portfolio_b3_rota_valor.py`, escolha do usuário após a §29 do guia).
Em vez de escolher o líder de cada segmento, tira
os 30% de pior sinal do universo comprável e divide igualmente entre o resto. A regra mora em `core/b3_nota_fatores.py` (a mesma que a
medição usa); a evidência vem gravada em `data/oos_nota_fatores_b3.json` por
`scripts/medir_nota_fatores_b3.py`.

A parte sem tela (`formar_hoje`, `tabela_para_exibicao`,
`series_do_acumulado`, `avisos_da_medicao` e os textos da seção) mora em
`core/b3_nota_fatores_tela.py`, que a API da web também lê; este módulo a
reexporta e desenha a seção no Streamlit. Nesta base, teste via AppTest vaza
atribuição de módulo (nota `apptest-vaza-atribuicao-de-modulo`).
"""
from __future__ import annotations

import html
import logging
from pathlib import Path

import streamlit as st

import core.b3_nota_fatores as nf
from core.b3_nota_fatores_tela import (  # noqa: F401 -- reexporta a parte sem tela
    AJUDA,
    AJUDA_ESTRATEGIA,
    CAMINHO_MEDICAO,
    ESTRATEGIA_LIDER,
    ESTRATEGIA_NOTA_FATORES,
    ESTRATEGIA_ROTA_VALOR,
    ESTRATEGIAS,
    LEGENDA,
    SEM_LISTA,
    SEM_UNIVERSO,
    TITULO,
    acumulado,
    avisos_da_medicao,
    cartoes_evidencia,
    detalhe_medicao,
    fmt_pp,
    formar_hoje,
    leitura_evidencia,
    rodape_evidencia,
    series_do_acumulado,
    tabela_para_exibicao,
    texto_cobertura,
    texto_previa,
    texto_safra,
)
from design.componentes import card_metrica
from design.lacunas import aviso_lacuna, detalhe_tecnico

logger = logging.getLogger(__name__)

#: Chave do estado da sessão onde o "Rodar" da aba guarda a carteira de hoje.
CHAVE_ESTADO = "pb3_nota_fatores"

#: Filtro nota + fatores na rota líder (22/11/2026): caixa desligada por
#: padrão até a medição de `scripts/medir_lider_filtro_nota_fatores_b3.py`
#: mostrar ganho (regra de decisão no próprio JSON).
CHAVE_FILTRO_LIDER = "pb3_filtro_nf"
CAMINHO_MEDICAO_FILTRO = (Path(__file__).resolve().parents[1] / "data"
                          / "oos_lider_filtro_nota_fatores_b3.json")

CHAVE_ESTRATEGIA = "pb3_estrategia"


def escolher_estrategia() -> str:
    """Seletor da estratégia; abre na rota de valor."""
    escolha = st.radio(
        "Estratégia",
        options=list(ESTRATEGIAS),
        index=0,
        format_func=ESTRATEGIAS.get,
        horizontal=True,
        key=CHAVE_ESTRATEGIA,
        help=AJUDA_ESTRATEGIA,
    )
    return escolha if escolha in ESTRATEGIAS else ESTRATEGIA_ROTA_VALOR


_AJUDA = AJUDA


def _column_config() -> dict:
    cfg = {"Ticker": st.column_config.TextColumn("Ticker")}
    for col, ajuda in _AJUDA.items():
        cfg[col] = st.column_config.NumberColumn(col, help=ajuda, format="%.1f")
    return cfg


_fmt_pp = fmt_pp


def _cartoes(cartoes: list[dict]) -> None:
    for col, c in zip(st.columns(len(cartoes), gap="small"), cartoes):
        with col:
            card_metrica(c["titulo"], c["valor"], delta=c["delta"],
                         positivo=c["positivo"], ajuda=c["ajuda"])


def _render_acumulado(dados: dict) -> None:
    """R$ 1 encadeado pelas safras medidas: resultado, ao lado do ano a ano."""
    acum = acumulado(dados)
    if not acum["cartoes"]:
        return
    _cartoes(acum["cartoes"])
    st.caption(acum["legenda"])


def render_nota_fatores(perfil_ativo: str | None = None) -> None:
    """Seção "Carteira nota + fatores" da aba de Criação de Portfólio B3.

    Desenhada logo abaixo do seletor de estratégia (``escolher_estrategia``),
    que já traz o divisor.
    """
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    st.markdown(
        '<div style="font-size:0.75rem;font-weight:700;color:var(--app-text);'
        f'margin:18px 0 8px;">{html.escape(TITULO)}</div>',
        unsafe_allow_html=True)
    st.caption(LEGENDA)

    dados = oos.carregar(CAMINHO_MEDICAO)
    motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                          versao_medicao=nf.VERSAO) if dados else []
    for aviso in avisos_da_medicao(dados, motivos, perfil_ativo):
        st.warning(aviso, icon="⚠️")

    if dados:
        _cartoes(cartoes_evidencia(dados))
        st.caption(leitura_evidencia(dados))
        _render_acumulado(dados)
        st.caption(rodape_evidencia(dados))
        detalhe_tecnico(
            detalhe_medicao(dados),
            codigo="portfolio_b3.nota_fatores_medicao")

    estado = st.session_state.get(CHAVE_ESTADO)
    if not estado:
        st.caption(SEM_LISTA)
        return
    tabela = estado.get("tabela")
    exibir = tabela_para_exibicao(tabela)
    if exibir.empty:
        aviso_lacuna("Nenhum nome com nota para montar a carteira ampla.",
                     codigo="tela.portfolio_b3.nota_fatores_sem_universo")
        return
    previa = texto_previa(estado)
    if previa:
        st.info(previa, icon="🕒")
    st.caption(texto_safra(estado, len(exibir)))
    st.dataframe(exibir, width="stretch", hide_index=True, column_config=_column_config())
    detalhe_tecnico(
        texto_cobertura(estado),
        codigo="portfolio_b3.nota_fatores_cobertura")


def piores_de_hoje(estado: dict | None) -> frozenset[str] | None:
    """Os piores 30% da carteira nota + fatores formada no Rodar.

    ``None`` quando a carteira de hoje não se formou: o filtro não tem com o
    que filtrar e a tela tem de dizer isso, nunca filtrar com lista vazia.
    """
    tabela = (estado or {}).get("tabela")
    if tabela is None or len(tabela) == 0:
        return None
    return frozenset(nf.piores_da_tabela(tabela))


def texto_medicao_filtro(dados: dict | None, motivos_vencida: list[str],
                         perfil_ativo: str | None = None) -> str:
    """Uma frase sobre o que a medição do filtro mostrou, ou que falta medir.

    A medição é de um perfil só; com ``perfil_ativo`` diferente, o texto diz
    que o número não é do perfil da tela.
    """
    if not dados:
        return ("Ainda não medido fora da amostra. Fica desligado até a medição "
                "mostrar ganho sobre a líder sem o filtro.")
    dif = ((dados.get("diferenca_pareada") or {}).get("liquido") or {})
    media, ic = dif.get("media"), dif.get("ic95") or [None, None]
    if media is None:
        return "A medição gravada não tem safras comparáveis."
    texto = (f"Medido em {dados.get('medido_em', '?')[:10]}: com o filtro, a carteira "
             f"rendeu {media * 100:+.1f} pp por ano a mais que sem ele (líquido de "
             f"custos), em {dif.get('n_safras', 0)} safras.")
    if ic[0] is not None and ic[1] is not None:
        texto += f" IC 95%: {ic[0] * 100:+.1f} a {ic[1] * 100:+.1f} pp."
    texto += f" Decisão pela regra registrada antes: {dados.get('decisao', '?')}."
    perfil_medido = dados.get("perfil")
    if perfil_ativo and perfil_medido and perfil_ativo != perfil_medido:
        texto += (f" Atenção: a medição usou o perfil “{perfil_medido}”; a aba "
                  f"rodou com “{perfil_ativo}”. O número não vale para este perfil.")
    if motivos_vencida:
        texto += (" A medição é de uma versão anterior ("
                  + "; ".join(motivos_vencida) + ").")
    return texto


def escolher_filtro_lider() -> tuple[bool, frozenset[str] | None]:
    """Caixa do filtro na rota líder e os piores que ele tira.

    Devolve ``(ligado, piores)``. Ligado sem a carteira de hoje devolve
    ``piores=None`` e avisa na tela: o filtro não roda.
    """
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    dados = oos.carregar(CAMINHO_MEDICAO_FILTRO)
    motivos = (oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                           versao_medicao=nf.VERSAO_FILTRO_LIDER) if dados else [])
    ligado = bool(st.checkbox(
        "🧪 Filtro nota + fatores (em teste)",
        value=False,
        key=CHAVE_FILTRO_LIDER,
        help="Tira da carteira da líder quem está entre os 30% piores do sinal "
             "nota + fatores do universo. Quem sai é trocado pelo próximo do "
             "ranking do mesmo segmento que passe na guarda de entrada e no "
             "piso de qualidade. Sem substituto, o segmento perde a vaga.",
    ))
    estado = st.session_state.get(CHAVE_ESTADO)
    st.caption(texto_medicao_filtro(dados, motivos,
                                    perfil_ativo=(estado or {}).get("perfil")))
    if not ligado:
        return False, None
    piores = piores_de_hoje(estado)
    if piores is None:
        msg = ("O filtro nota + fatores está ligado, mas a carteira nota + fatores "
               "de hoje não se formou nesta rodada. A carteira abaixo saiu SEM o "
               "filtro. Rode a análise de novo para tentar formar.")
        st.warning(msg, icon="⚠️")
        aviso_lacuna(msg, codigo="portfolio_b3.filtro_nf_sem_carteira")
    return True, piores


def render_trocas_filtro(trocas: list[dict], n_piores: int) -> None:
    """Quem o filtro tirou e quem entrou no lugar."""
    if not trocas:
        st.caption(f"Filtro nota + fatores: nenhuma líder estava entre os "
                   f"{n_piores} piores do universo.")
        return
    perdidas = [t for t in trocas if not t.get("entra")]
    with st.expander(f"🧪 Filtro nota + fatores: {len(trocas)} troca(s)"
                     + (f", {len(perdidas)} vaga(s) perdida(s)" if perdidas else ""),
                     expanded=False):
        linhas = [f"- **{html.escape(str(t['sai']))}** → "
                  + (f"**{html.escape(str(t['entra']))}**" if t.get("entra")
                     else "ninguém (segmento perde a vaga)")
                  + (f" · {html.escape(str(t['segmento']))}" if t.get("segmento") else "")
                  for t in trocas]
        st.markdown("\n".join(linhas))
