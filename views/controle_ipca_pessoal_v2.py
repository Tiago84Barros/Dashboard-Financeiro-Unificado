"""Aba "🧺  IPCA Pessoal v2" do Controle Financeiro: seleção hierárquica, formulário de pesos e exibição três degraus.

O núcleo v2 mora em core/ipca_pessoal_v2/; a view apenas orquestra formulário, leitura do catálogo/snapshot e apresentação.
Aberta para todos desde 06/12/2026 (sem feature flag); lê o catálogo publicado em data/public.
"""
from __future__ import annotations

from datetime import date

import plotly.graph_objects as go
import streamlit as st

from core.database import get_engine
from core.ipca_pessoal_v2 import (
    PREREGISTRO_IDENTIDADE,
)
from core.ipca_pessoal_v2.catalogo import CatalogoIpca, desserializar_catalogo
from core.ipca_pessoal_v2.motor import ResultadoLaspeyres, calcular_laspeyres
from core.ipca_pessoal_v2.repositorio import (
    ArmazemLocalCriptografado,
    RepositorioSnapshotsIpca,
    RepositorioSnapshotsSqlAlchemy,
)
from core.ipca_pessoal_v2.snapshot import (
    criar_snapshot,
)
from core.user_context import require_user
from design.componentes import card_metrica

_COR_PESSOAL = "#FC5C7D"
_COR_OFICIAL = "#4A9EFF"
_COR_RESTRITO = "#F59E0B"

_AVISO_BETA = (
    "⚠️ **Validação da reconstrução do IPCA por subitens pendente.** "
    "O motor v2 ainda não foi confrontado com o IPCA oficial em nível de subitens (377 folhas SIDRA). "
    "Os números abaixo baseiam-se em propriedades matemáticas e teste de identidade em grupos (9 grupos). "
    "Consulte a documentação para detalhes."
)

_EXPLICACAO_3_DEGRAUS = """
**Como os números são calculados**

1. **IPCA oficial** — o índice geral publicado pelo IBGE (SIDRA tabela 7060, variável 63).
2. **Restrito ao seu subconjunto (pesos oficiais)** — usa apenas os subitens que você escolheu, mas com os pesos *oficiais* do IBGE renormalizados para somar 100%. Mostra o efeito da *composição* da cesta.
3. **Sua cesta (pesos pessoais)** — aplica as mesmas variações de preço do IBGE aos *seus* pesos informados (participação no orçamento mapeado). Mostra o efeito dos *pesos*.

**Regra de ouro:** gastar mais por comprar mais **não** vira inflação. As quantidades ficam fixas no mês-base; só o preço varia.

**Limitações conhecidas**
- **Viés de substituição** — tende a *superestimar* a variação do custo de vida (Laspeyres com quantidades fixas).
- **Qualidade e produtos novos** — não tratados.
- **Preços médios do IBGE** ≠ preços que você pagou.
- **Despesas fora do IPCA** e representatividade da cesta.
- **Validação em nível de subitem pendente** (badge β) — a identidade com o IPCA geral foi testada apenas em 9 grupos agregados.
"""


def _pct_br(x: float | None, casas: int = 2) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:.{casas}f}".replace(".", ",") + "%"


def _pp_br(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{float(x) * 100:+.2f}".replace(".", ",") + " p.p."


def _carregar_catalogo_publicado() -> CatalogoIpca | None:
    """Lê o catálogo publicado em data/public/ipca_catalogo.json.gz."""
    from pathlib import Path
    caminho = Path(__file__).resolve().parents[1] / "data" / "public" / "ipca_catalogo.json.gz"
    if not caminho.exists():
        return None
    try:
        return desserializar_catalogo(caminho.read_bytes())
    except Exception:
        return None


def _obter_repositorio() -> RepositorioSnapshotsIpca | None:
    """Instancia o repositório com engine e contingência local (se chave disponível)."""
    try:
        engine = get_engine()
        remoto = RepositorioSnapshotsSqlAlchemy(engine)
    except Exception:
        return None

    try:
        local = ArmazemLocalCriptografado()
    except RuntimeError:
        # Chave Fernet não configurada — só remoto
        local = None

    if local:
        return RepositorioSnapshotsIpca(remoto, local)
    return RepositorioSnapshotsIpca(remoto, None)


def _render_formulario_snapshot(catalogo: CatalogoIpca, competencias: tuple) -> None:
    """Formulário de seleção hierárquica e pesos."""
    st.markdown("##### Criar nova cesta pessoal")

    # Última competência disponível no catálogo
    if not competencias:
        st.error("Catálogo sem competências disponíveis.")
        return

    competencia_base = competencias[-1]
    folhas = [it for it in catalogo.folhas(competencia_base) if it.is_folha]

    if not folhas:
        st.error("Nenhum subitem folha encontrado na competência base.")
        return

    # Árvore hierárquica simplificada: agrupar por grupo/subgrupo
    from collections import defaultdict

    grupos = defaultdict(list)
    for folha in folhas:
        # Encontrar grupo ancestral
        item = folha
        while item.pai and item.nivel not in ("grupo", "indice_geral"):
            pai = catalogo.item(competencia_base, item.pai)
            if pai:
                item = pai
            else:
                break
        if item.nivel == "grupo":
            grupos[item.nome].append(folha)
        else:
            grupos["Outros"].append(folha)

    # Seleção de folhas
    with st.form("form_snapshot"):
        st.caption("Selecione os subitens e informe a participação de cada um no seu orçamento mapeado.")

        pesos_selecionados = {}
        for grupo, folhas_grupo in grupos.items():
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
            if abs(soma - 1.0) > 0.001:
                st.warning(f"Os pesos devem somar 1.0 (atual: {soma:.4f}). Serão normalizados ao confirmar.")

        confirmado = st.form_submit_button("Criar cesta e calcular", type="primary")

    if confirmado:
        if not pesos_selecionados:
            st.error("Selecione pelo menos um subitem com peso > 0.")
            return

        # Normalizar pesos
        soma = sum(pesos_selecionados.values())
        pesos_normalizados = {k: v / soma for k, v in pesos_selecionados.items()}

        # Criar snapshot
        from datetime import datetime, timezone
        base = max(catalogo.competencias())
        created_at = datetime.now(timezone.utc)
        valid_from = _inicio_vigencia(base, created_at)

        try:
            snapshot = criar_snapshot(
                base=base,
                created_at=created_at,
                valid_from=valid_from,
                pesos_entrada=pesos_normalizados,
                catalogo_sha256=catalogo.sha256,
            )
        except Exception as exc:
            st.error(f"Erro ao criar snapshot: {exc}")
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

    # Top metrics: pessoal e oficial sobre os MESMOS meses da janela calculada
    ultimo = resultado.pontos[-1]
    oficial = _acumulado_oficial(catalogo, [p.competencia for p in resultado.pontos])
    diferenca = (
        ultimo.acumulado - oficial
        if ultimo.acumulado is not None and oficial is not None
        else None
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        card_metrica("IPCA Pessoal (acumulado)", _pct_br(ultimo.acumulado))
    with col2:
        card_metrica("IPCA Oficial (acumulado)", _pct_br(oficial))
    with col3:
        card_metrica("Diferença", _pp_br(diferenca))

    st.caption(f"Janela: {resultado.base:%m/%Y} a {resultado.valid_to or resultado.pontos[-1].competencia:%m/%Y}.")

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


def _acumulado_oficial(catalogo: CatalogoIpca, competencias: list[date]):
    """IPCA oficial acumulado nos mesmos meses da cesta; None se faltar algum mês."""
    from fractions import Fraction

    nivel = Fraction(1)
    for comp in competencias:
        geral = next(
            (it for (c, _cod), it in catalogo.itens.items()
             if c == comp and it.nivel == "indice_geral"),
            None,
        )
        if geral is None or geral.variacao_pct is None:
            return None
        nivel *= 1 + Fraction(geral.variacao_pct) / 100
    return nivel - 1 if competencias else None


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
    return max(cestas, key=lambda c: (c.created_at, c.sha256)) if cestas else None


def _somar_meses(d: date, n: int) -> date:
    total = d.year * 12 + (d.month - 1) + n
    return date(total // 12, total % 12 + 1, 1)


def _inicio_vigencia(base: date, criada_em) -> date:
    """Primeiro mês de vigência da cesta: depois da base e depois do dia da criação.

    O snapshot exige ``created_at < valid_from``; então a cesta criada em dezembro
    sobre um catálogo de outubro vale a partir de janeiro, não de novembro.
    """
    proximo_mes = _somar_meses(criada_em.date().replace(day=1), 1)
    return max(_somar_meses(base, 1), proximo_mes)


def render_ipca_pessoal_v2() -> None:
    """Ponto de entrada da aba IPCA Pessoal v2."""
    st.markdown("#### 🧺 IPCA Pessoal v2")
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

    # Abas: Formulário | Resultados
    tab_form, tab_result = st.tabs(["📝 Criar/Atualizar cesta", "📊 Resultados"])

    with tab_form:
        _render_formulario_snapshot(catalogo, catalogo.competencias())

    with tab_result:
        if snapshot is None:
            st.info("Nenhuma cesta criada ainda. Use a aba 'Criar/Atualizar cesta'.")
        else:
            # Validar snapshot vs catálogo
            catalogo_calculo = catalogo
            if snapshot.catalogo_sha256 != catalogo.sha256 and (
                catalogo.sha256_ate(snapshot.base) == snapshot.catalogo_sha256
            ):
                # O IBGE publicou meses novos: o passado até a base é idêntico ao da cesta.
                catalogo_calculo = catalogo.com_sha(snapshot.catalogo_sha256)
            if snapshot.catalogo_sha256 != catalogo_calculo.sha256:
                st.error("Snapshot refere catálogo diferente. Crie uma nova cesta.")
            else:
                # Variações oficiais do IBGE publicadas no próprio catálogo.
                serie_variacoes = {
                    chave: item.variacao_pct
                    for chave, item in catalogo.itens.items()
                    if item.variacao_pct is not None
                }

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
                        serie_variacoes=serie_variacoes,
                        fim=fim,
                    )
                    _render_resultados(resultado, catalogo, snapshot, competencias)
                except Exception as exc:
                    st.error(f"Erro no cálculo: {exc}")
                    st.exception(exc)