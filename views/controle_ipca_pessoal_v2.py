"""Aba "🧺  Inflação pessoal" do Controle Financeiro: seleção hierárquica, formulário de pesos e exibição três degraus.

O núcleo v2 mora em core/ipca_pessoal_v2/; a view apenas orquestra formulário, leitura do catálogo/snapshot e apresentação.
Aberta para todos desde 06/12/2026 (sem feature flag); lê o catálogo publicado em data/public.
"""
from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from core.ipca_pessoal_v2 import (
    PREREGISTRO_IDENTIDADE,
    cesta_por_grupos,
    criacao,
    retrospectiva,
)
from core.ipca_pessoal_v2.catalogo import CatalogoIpca
from core.ipca_pessoal_v2.motor import ResultadoLaspeyres, calcular_laspeyres
from core.ipca_pessoal_v2.painel import (
    AVISO_BETA as _AVISO_BETA,
)
from core.ipca_pessoal_v2.painel import (
    EXPLICACAO_3_DEGRAUS as _EXPLICACAO_3_DEGRAUS,
)
from core.ipca_pessoal_v2.painel import (
    catalogo_do_calculo,
    catalogo_publicado_estrito,
    cesta_mais_recente,
    resumo_do_resultado,
    serie_variacoes,
)
from core.ipca_pessoal_v2.repositorio import RepositorioSnapshotsIpca
from core.user_context import require_user
from design.componentes import card_metrica

_COR_PESSOAL = "#FC5C7D"
_COR_OFICIAL = "#4A9EFF"
_COR_RESTRITO = "#F59E0B"

def _pct_br(x: float | None, casas: int = 2) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:.{casas}f}".replace(".", ",") + "%"


def _pp_br(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:+.2f}".replace(".", ",") + " p.p."


def _carregar_catalogo_publicado() -> CatalogoIpca | None:
    """Lê o catálogo publicado; ausente ou ilegível vira ``None`` (a tela mostra o erro)."""
    try:
        return catalogo_publicado_estrito()
    except Exception:
        return None


def _obter_repositorio() -> RepositorioSnapshotsIpca | None:
    """Repositório com engine e contingência local (regra em ``core.ipca_pessoal_v2.criacao``)."""
    return criacao.repositorio_de_gravacao()


def _render_formulario_snapshot(catalogo: CatalogoIpca, competencias: tuple) -> None:
    """Formulário de seleção hierárquica e pesos."""
    st.markdown("##### Criar nova cesta pessoal")

    # Última competência disponível no catálogo
    if not competencias:
        st.error("Catálogo sem competências disponíveis.")
        return

    # Árvore hierárquica simplificada: folhas agrupadas pelo grupo do IPCA (regra em core/)
    grupos = criacao.folhas_por_grupo(catalogo, criacao.competencia_base(catalogo))
    if not grupos:
        st.error(criacao.MSG_SEM_FOLHAS)
        return

    # Seleção de folhas
    with st.form("form_snapshot"):
        st.caption("Selecione os subitens e informe a participação de cada um no seu orçamento mapeado.")

        pesos_selecionados = {}
        for grupo, folhas_grupo in grupos:
            with st.expander(f"{grupo} ({len(folhas_grupo)} subitens)", expanded=True):
                for folha in folhas_grupo:
                    cols = st.columns([3, 1])
                    with cols[0]:
                        st.write(f"**{folha.nome}**")
                    with cols[1]:
                        valor = st.number_input(
                            "Peso",
                            min_value=0.0,
                            max_value=1.0,
                            step=0.01,
                            format="%.4f",
                            key=f"peso_{folha.codigo}",
                            label_visibility="collapsed",
                        )
                        if valor > 0:
                            pesos_selecionados[folha.codigo] = valor

        # Validação de soma
        soma = sum(pesos_selecionados.values())
        if soma > 0:
            st.caption(f"Soma dos pesos informados: {soma:.4f}")
            if abs(soma - 1.0) > criacao.TOLERANCIA_SOMA:
                st.warning(f"Os pesos devem somar 1.0 (atual: {soma:.4f}). Serão normalizados ao confirmar.")

        confirmado = st.form_submit_button("Criar cesta e calcular", type="primary")

    if confirmado:
        # Normaliza os pesos e monta o snapshot (regra em core/, a mesma da web)
        from datetime import datetime, timezone
        try:
            snapshot = criacao.montar_cesta(catalogo, pesos_selecionados, datetime.now(timezone.utc))
        except criacao.CestaInvalida as exc:
            st.error(str(exc))
            return

        # Salvar no repositório
        try:
            user_id = require_user()
        except PermissionError:
            st.error("Usuário não autenticado.")
            return

        repo = _obter_repositorio()
        if repo:
            try:
                resultado = repo.salvar(user_id, snapshot)
                if resultado.criado:
                    st.success(f"Cesta criada ({resultado.destino}). Hash: {resultado.snapshot_hash[:16]}...")
                else:
                    st.info(f"Cesta já existia ({resultado.destino}).")
            except Exception as exc:
                st.warning(f"Snapshot criado localmente, mas falha ao salvar remoto: {exc}")

        # Armazenar no session_state para cálculo imediato
        st.session_state["ipca_v2_ultimo_snapshot"] = snapshot
        st.rerun()


# Nomes antigos, mantidos para quem importa da tela: a regra mora em core/.
_somar_meses = criacao.somar_meses
_inicio_vigencia = criacao.inicio_vigencia


def _render_resultados(
    resultado: ResultadoLaspeyres,
    catalogo: CatalogoIpca,
    snapshot,
    competencias: tuple,
) -> None:
    """Exibe os três degraus: IPCA oficial, restrito, pessoal."""
    if not resultado.pontos:
        st.warning("Nenhum ponto calculado.")
        return

    # Top metrics: pessoal e oficial sobre os MESMOS meses da janela calculada (regra em core/)
    resumo = resumo_do_resultado(resultado, catalogo)
    col1, col2, col3 = st.columns(3)
    with col1:
        card_metrica("IPCA Pessoal (acumulado)", _pct_br(resumo.pessoal))
    with col2:
        card_metrica("IPCA Oficial (acumulado)", _pct_br(resumo.oficial))
    with col3:
        card_metrica("Diferença", _pp_br(resumo.diferenca))

    st.caption(f"Janela: {resumo.inicio:%m/%Y} a {resumo.fim:%m/%Y}.")

    # Gráfico dos três degraus
    st.markdown("##### Série mensal — três degraus")

    meses = [p.competencia for p in resultado.pontos]
    fig = go.Figure()

    # Pessoal
    fig.add_trace(go.Scatter(
        x=meses,
        y=[float(p.acumulado) * 100 if p.acumulado is not None else None for p in resultado.pontos],
        name="Sua cesta",
        mode="lines+markers",
        line=dict(color=_COR_PESSOAL, width=3),
    ))

    # Oficial (placeholder - seria carregado da fixture real)
    # fig.add_trace(go.Scatter(...))

    # Restrito (placeholder)
    # fig.add_trace(go.Scatter(...))

    fig.update_layout(
        height=350, margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#9CA3AF", separators=",.", hovermode="x unified",
        legend=dict(orientation="h", y=-0.25),
        xaxis=dict(tickformat="%m/%Y", gridcolor="#1E2533"),
        yaxis=dict(ticksuffix="%", gridcolor="#1E2533"),
    )
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    # Tabela por subitem
    st.markdown("##### Por subitem selecionado")

    # TODO: carregar decomposição real do motor
    st.info("Decomposição por subitem será exibida aqui após integração completa do motor v2.")

    # Pesos vs oficiais
    st.markdown("##### Seus pesos × pesos do IPCA (último mês)")
    st.info("Comparação de pesos será exibida aqui.")

    # Limitações e badge β
    st.markdown("---")
    st.warning(_AVISO_BETA)

    with st.expander("Limitações e metodologia completa"):
        st.markdown(_EXPLICACAO_3_DEGRAUS)

    # Prerregistro da identidade
    with st.expander("Pré-registro da validação de identidade"):
        st.json(PREREGISTRO_IDENTIDADE)


def _cesta_salva(user_id) -> object | None:
    """Última cesta guardada do usuário (a sessão nova não perde a cesta criada antes)."""
    repo = _obter_repositorio()
    if repo is None:
        return None
    try:
        cestas = repo.listar(user_id)
    except Exception:
        st.warning("Não foi possível consultar suas cestas salvas agora. Tente de novo em instantes.")
        return None
    return cesta_mais_recente(cestas)


def _render_retrospectiva(catalogo: CatalogoIpca) -> None:
    """Seus últimos 12 meses pelos gastos reais (mesma conta da API: ``core.ipca_pessoal_v2.retrospectiva``)."""
    from datetime import date

    st.markdown("##### Seus últimos 12 meses, pelos gastos reais")
    hoje = date.today()
    inicio, fim = cesta_por_grupos.janela(hoje)
    try:
        linhas = cesta_por_grupos.ler_lancamentos(require_user(), inicio, fim)
    except Exception:
        st.warning("Não foi possível ler seus gastos agora. Tente de novo em instantes.")
        return
    pesos = cesta_por_grupos.calcular_pesos_reais(linhas, hoje)
    try:
        r = retrospectiva.calcular_retrospectiva(catalogo, pesos)
    except criacao.CestaInvalida:
        st.info("Sem gasto na janela: não há como pesar os grupos.")
        return
    c1, c2, c3 = st.columns(3)
    with c1:
        card_metrica("Sua inflação (12 meses)", _pct_br(r.pessoal))
    with c2:
        card_metrica("IPCA oficial (12 meses)", _pct_br(r.oficial))
    with c3:
        card_metrica("Diferença", _pp_br(r.diferenca))
    st.caption(
        f"Preços de {r.inicio:%m/%Y} a {r.fim:%m/%Y}. "
        f"Pesos pelos gastos de {pesos.inicio:%m/%Y} a {pesos.fim:%m/%Y}."
    )
    st.dataframe(
        [{"Grupo": g.nome, "Peso nos seus gastos": _pct_br(float(g.peso), 1), "Alta no período": _pct_br(None if g.variacao is None else float(g.variacao))} for g in r.grupos],
        hide_index=True,
        use_container_width=True,
    )
    fig = go.Figure()
    meses = [c for c, _, _ in r.serie]
    fig.add_scatter(x=meses, y=[None if p is None else float(p) * 100 for _, p, _ in r.serie], name="Sua inflação", line={"color": _COR_PESSOAL})
    fig.add_scatter(x=meses, y=[None if o is None else float(o) * 100 for _, _, o in r.serie], name="IPCA oficial", line={"color": _COR_OFICIAL})
    fig.update_layout(yaxis_title="Acumulado (%)", height=320, margin={"l": 10, "r": 10, "t": 10, "b": 10})
    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "Simulação para trás: gastos reais dos últimos 12 meses como pesos fixos sobre as altas oficiais por grupo. "
        "Não é a cesta salva, que só vale a partir do mês seguinte à criação."
    )


def render_ipca_pessoal_v2() -> None:
    """Ponto de entrada da aba Inflação pessoal."""
    st.markdown("#### 🧺 Inflação pessoal")
    st.caption("A inflação da sua cesta declarada de subitens, medida pelo método Laspeyres puro com variações oficiais do IBGE.")

    # Badge β + aviso
    st.warning(_AVISO_BETA)

    # Carregar catálogo publicado
    catalogo = _carregar_catalogo_publicado()
    if catalogo is None:
        st.error(
            "Catálogo SIDRA 7060 não encontrado. Execute `python scripts/coletar_catalogo_sidra.py` "
            "ou aguarde a publicação automática (cadência 7 dias)."
        )
        return

    competencias = catalogo.competencias()
    if not competencias:
        st.error("Catálogo sem competências válidas.")
        return

    # Verificar se há snapshot no session_state
    snapshot = st.session_state.get("ipca_v2_ultimo_snapshot")
    if snapshot is None:
        try:
            salva = _cesta_salva(require_user())
        except PermissionError:
            salva = None
        if salva is not None:
            st.session_state["ipca_v2_ultimo_snapshot"] = snapshot = salva

    _render_retrospectiva(catalogo)

    # Abas: Formulário | Resultados
    tab_form, tab_result = st.tabs(["📝 Criar/Atualizar cesta", "📊 Resultados"])

    with tab_form:
        _render_formulario_snapshot(catalogo, catalogo.competencias())

    with tab_result:
        if snapshot is None:
            st.info("Nenhuma cesta criada ainda. Use a aba 'Criar/Atualizar cesta'.")
        else:
            # Validar snapshot vs catálogo
            catalogo_calculo = catalogo_do_calculo(catalogo, snapshot)
            if catalogo_calculo is None:
                st.error("Snapshot refere catálogo diferente. Crie uma nova cesta.")
            else:
                # Variações oficiais do IBGE publicadas no próprio catálogo.
                serie_var = serie_variacoes(catalogo)

                # Calcular até a última competência do catálogo
                fim = max(competencias)
                if fim < snapshot.valid_from:
                    st.info(
                        f"Cesta criada. Ela vale a partir de {snapshot.valid_from:%m/%Y}; "
                        f"o último mês publicado pelo IBGE é {fim:%m/%Y}. "
                        "O resultado aparece quando o IBGE publicar esse mês."
                    )
                    return
                try:
                    resultado = calcular_laspeyres(
                        catalogo=catalogo_calculo,
                        snapshot=snapshot,
                        serie_variacoes=serie_var,
                        fim=fim,
                    )
                    _render_resultados(resultado, catalogo, snapshot, competencias)
                except Exception as exc:
                    st.error(f"Erro no cálculo: {exc}")
                    st.exception(exc)