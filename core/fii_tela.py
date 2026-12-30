"""Regras da tela Seleção de FIIs que não dependem do Streamlit.

Casa única para o cabeçalho, a montagem do universo e a aba "FIIs
Disponíveis": a view `views/fiis.py` e a API web (`api/fiis_payload.py`)
chamam as mesmas funções, para que as duas telas mostrem os mesmos números e
os mesmos textos. Nada aqui grava, avisa ou registra lacuna: as funções
devolvem textos e códigos, e quem chama decide como mostrá-los.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from core.fii_methodology import (
    FORMULA_VERSION,
    METHODOLOGY_VERSION,
    evaluate_publication_gate,
    score_fiis_by_type,
)
from core.fii_taxonomy import ORDEM_CATEGORIAS_FII, categoria_fii
from core.fii_validation import leitura_do_excesso
from data_pipeline.market import fii as _fz
from data_pipeline.utils.date_utils import fmt_datetime_br

__all__ = [
    "FORMULA_VERSION", "METHODOLOGY_VERSION",
    "TITULO", "SUBTITULO", "TEXTO_APROVADO", "TEXTO_INDISPONIVEL", "TEXTO_SEM_FILTRO",
    "SNAPSHOT_REQUIRED_FIELDS", "TAMANHO_PAGINA_DISPONIVEIS",
    "UniversoFii", "fii_logo_url", "methodology_inputs_to_vitrine", "snapshot_as_of",
    "selection_status_copy", "metadado_do_excesso", "fii_data_health_metrics",
    "publication_gate_message", "texto_versao_metodologia", "texto_qualidade_resumo",
    "texto_qualidade_detalhe", "lacuna_universo_vazio", "lacuna_divergencia",
    "montar_universo", "opcoes_de_filtro", "filtrar_disponiveis", "ordenar_disponiveis",
    "texto_metodologia_ranking", "rotulo_validacao", "faixa_do_score", "card_disponivel",
    "grupos_disponiveis", "texto_contagem_filtro", "ROTULO_SEM_CATEGORIA",
    "TEXTO_BUSCA_LEGENDA", "TEXTO_SEM_HISTORICO", "TEXTO_SERIE_INDISPONIVEL",
    "ROTULO_PVP_MENSAL", "ROTULO_VPA_MENSAL", "ROTULO_PROVENTOS", "LEGENDA_COMPOSICAO",
    "ROTULO_IMOVEIS_POR_REGIAO", "TEXTO_DETALHE_VACANCIA", "TEXTO_DETALHE_LIQUIDEZ",
    "TIPOS_TIJOLO", "KPIS_DA_VITRINE", "fmt_pct", "fmt_money", "data_base",
    "kpis_da_vitrine", "opcoes_busca", "lacuna_busca_sem_fiis", "lacuna_sem_dados",
    "lacuna_sem_serie_mensal", "lacuna_pvp_mensal", "lacuna_imoveis_nao_coletados",
    "tipo_normalizado", "tags_busca", "kpis_busca", "composicao_busca", "detem_imoveis",
    "texto_sem_imoveis", "resumo_imoveis", "imoveis_por_regiao",
]

TITULO = "Seleção de FIIs"
SUBTITULO = ("Universo disponível, busca de ativo, carteira-modelo e avaliação de portfólio "
             "de fundos imobiliários.")
TEXTO_APROVADO = ("Cobertura, confiança e validação atendidas — "
                  "apta à publicação como Carteira Modelo.")
TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."
TEXTO_SEM_FILTRO = "Nenhum FII atende aos filtros."

SNAPSHOT_REQUIRED_FIELDS = (
    "ticker", "tipo", "dy_12m", "pvp", "liquidez_diaria", "history_months",
    "max_drawdown", "vacancia_fisica", "property_count", "region_count",
)

# Universo tem centenas de fundos: a aba mostra de 80 em 80.
TAMANHO_PAGINA_DISPONIVEIS = 80

_B3_LOGO_CDN = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"


def fii_logo_url(ticker: str) -> str:
    tk = (ticker or "").strip().upper().replace(".SA", "")
    return f"{_B3_LOGO_CDN}/{tk}.png"


def methodology_inputs_to_vitrine(inputs: pd.DataFrame) -> pd.DataFrame:
    """Projeta o snapshot metodológico no formato visual sem uma segunda consulta."""
    if inputs.empty:
        return inputs.copy()
    mapping = {
        "ticker": "Ticker", "name": "Nome", "sector": "Segmento", "tipo": "Tipo",
        "price": "Preço", "pvp": "P/VP", "dy_12m": "DY_12m",
        "liquidez_diaria": "Liquidez_Diaria", "patrimonio_liquido": "Patrimonio",
        "vpa": "VPA", "num_cotistas": "Cotistas", "tipo_gestao": "Gestao",
        "pct_imoveis": "Pct_Imoveis", "pct_papel": "Pct_Papel",
        "pct_caixa": "Pct_Caixa", "pct_fundos": "Pct_Fundos",
        "liquidez_origem": "Liquidez_Origem", "price_date": "Price_Date",
        "vpa_ref_date": "Vpa_Ref",
        "dy_date": "Dy_Date", "pl_ref_date": "Pl_Ref",
    }
    classificacoes = inputs.apply(
        lambda row: categoria_fii(
            row.get("tipo"),
            ticker=row.get("ticker"),
            segmento=row.get("sector"),
            nome=row.get("name"),
            mandato=row.get("mandate"),
        ),
        axis=1,
    )
    frame = inputs.rename(columns=mapping).copy()
    for column in (*mapping.values(), "updated_at", "cvm_ref_date", "vacancia_ref_date"):
        if column not in frame:
            frame[column] = pd.NA
    # Não usa o segmento bruto isoladamente: a fonte pode trazer atividade de
    # locatário (ex.: "Alimentação") nesse campo.
    frame["Categoria"] = classificacoes
    return frame[[*mapping.values(), "Categoria", "updated_at", "cvm_ref_date", "vacancia_ref_date"]]


def snapshot_as_of(inputs: pd.DataFrame):
    dates = []
    for row in inputs.to_dict("records"):
        metadata = row.get("snapshot_metadata") or {}
        value = metadata.get("as_of_date") if isinstance(metadata, dict) else None
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.notna(parsed):
            dates.append(parsed.date())
    return min(dates) if dates else None


def selection_status_copy(*, validation_applicable: bool, can_publish: bool) -> dict[str, str]:
    approved = validation_applicable and can_publish
    return {
        "footer": (
            "O universo bruto atende ao gate vigente; a Carteira-modelo ainda "
            "aplica elegibilidade e controles próprios."
            if approved else
            "Esta aba mostra o universo bruto de FIIs disponíveis, antes de qualquer "
            "filtro de elegibilidade; a Carteira-modelo usa somente o subconjunto "
            "elegível e possui gate de publicação próprio."
        ),
    }


def rotulo_validacao(validation_applicable: bool) -> str:
    """Metadado "Validação" do cabeçalho."""
    return "Point-in-time aplicável" if validation_applicable else "Motor atual pendente"


def metadado_do_excesso(validation: dict) -> str:
    """Intervalo 95% do excesso mensal, curto para o cabeçalho da página.

    Era "IC 95%": a sigla colidia com o "IC" de Rank-IC nas outras telas. O
    significado da faixa vai em legenda logo abaixo do cabeçalho
    (`INTERVALO_95_EXCESSO_IFIX`), porque o cabeçalho não comporta tooltip.
    """
    excesso = leitura_do_excesso((validation or {}).get("metrics") or {})
    if not excesso["disponivel"]:
        return "Intervalo indisponível"
    inferior = f"{excesso['inferior'] * 100:+.2f}".replace(".", ",")
    superior = f"{excesso['superior'] * 100:+.2f}".replace(".", ",")
    faixa = f"Intervalo 95% {inferior} a {superior} p.p./mês"
    if excesso["significativo"]:
        return faixa
    # D12: o lado do zero aparece também no cabeçalho -- "não significativo"
    # sozinho fazia o run que perde do IFIX ler igual ao que ganha sem prova.
    if excesso["perde_significativo"]:
        return f"{faixa} · perde do IFIX"
    if excesso["negativo"]:
        return f"{faixa} · negativo, não significativo"
    return f"{faixa} · não significativo"


def fii_data_health_metrics(
    vitrine: pd.DataFrame,
    ranked: pd.DataFrame,
    inputs: pd.DataFrame,
    scored: list[dict],
    gate,
) -> dict[str, float | int | str]:
    """Calcula os números exibidos no informativo de consistência do App 4."""
    source_rows = len(inputs)
    required_coverage: list[float] = []
    for row in inputs.to_dict("records"):
        metadata = row.get("snapshot_metadata") or {}
        snapshot_cov = metadata.get("coverage") if isinstance(metadata, dict) else None
        value = snapshot_cov.get("coverage_pct") if isinstance(snapshot_cov, dict) else None
        if value is not None:
            try:
                required_coverage.append(float(value) / 100.0)
                continue
            except (TypeError, ValueError):
                pass
        present = sum(row.get(field) is not None and pd.notna(row.get(field))
                      for field in SNAPSHOT_REQUIRED_FIELDS)
        required_coverage.append(present / len(SNAPSHOT_REQUIRED_FIELDS))

    ready_count = sum(row.get("data_readiness_status") == "ready" for row in scored)
    confidence_qualified_count = sum(
        float(row.get("confidence") or 0.0) >= .75 for row in scored
    )
    return {
        "snapshot_rows": source_rows,
        "vitrine_rows": len(vitrine),
        "ranked_rows": len(ranked),
        "scoreable_rows": len(scored),
        "required_coverage": sum(required_coverage) / len(required_coverage)
        if required_coverage else 0.0,
        "ready_count": ready_count,
        "ready_fraction": ready_count / len(scored) if scored else 0.0,
        "confidence_qualified_count": confidence_qualified_count,
        "confidence_qualified_fraction": (
            confidence_qualified_count / len(scored) if scored else 0.0
        ),
        "median_confidence": float(getattr(gate, "median_confidence", 0.0) or 0.0),
        "snapshot_version": str(
            next((
                (row.get("snapshot_metadata") or {}).get("schema_version")
                for row in inputs.to_dict("records")
                if isinstance(row.get("snapshot_metadata"), dict)
                and (row.get("snapshot_metadata") or {}).get("schema_version")
            ),
            "fallback_market_tables",
        )),
    }


def publication_gate_message(
    metrics: dict[str, float | int | str],
    gate,
) -> str:
    """Traduz o gate técnico em uma mensagem verificável na própria tela."""
    scoreable = int(metrics["scoreable_rows"])
    ready = int(metrics["ready_count"])
    ready_fraction = float(metrics["ready_fraction"])
    confidence_qualified = int(metrics["confidence_qualified_count"])
    confidence_qualified_fraction = float(metrics["confidence_qualified_fraction"])
    confidence = float(metrics["median_confidence"])
    parts = [
        f"Diagnóstico do universo completo: prontidão metodológica {ready}/{scoreable} "
        f"({ready_fraction:.1%}; mínimo 80%)",
        f"confiança ≥75%: {confidence_qualified}/{scoreable} "
        f"({confidence_qualified_fraction:.1%})",
        f"confiança mediana {confidence:.1%} (mínimo 75%)",
    ]
    if any("backtest" in reason or "robustez" in reason for reason in gate.reasons):
        parts.append("backtest point-in-time/robustez estatística pendente")
    if any("cobertura do universo" in reason for reason in gate.reasons):
        parts.append(f"cobertura do universo {float(gate.universe_coverage):.1%}")
    return " · ".join(parts)


def texto_versao_metodologia() -> str:
    return f"Metodologia de FIIs {METHODOLOGY_VERSION}."


def texto_qualidade_resumo(metrics: dict[str, float | int | str]) -> str:
    return (
        f"Qualidade dos dados · prontidão {int(metrics['ready_count'])}/"
        f"{int(metrics['scoreable_rows'])} · confiança mediana "
        f"{float(metrics['median_confidence']):.0%} · campos essenciais "
        f"{float(metrics['required_coverage']):.0%}"
    )


def texto_qualidade_detalhe(metrics: dict[str, float | int | str], gate) -> str:
    validation_pending = any(
        "backtest" in reason or "robustez" in reason for reason in gate.reasons
    )
    publication_note = (
        "A publicação continua bloqueada enquanto a confiança e a validação point-in-time não forem aprovadas."
        if validation_pending else
        "A validação point-in-time foi aprovada; a publicação continua bloqueada somente pelos gates de "
        "cobertura crítica e confiança dos fundos."
    )
    return (
        f"Snapshot consumido: {metrics['snapshot_rows']} · campos essenciais "
        f"{metrics['required_coverage']:.1%} (média de 10 campos) · FIIs pontuáveis "
        f"{metrics['scoreable_rows']}/{metrics['snapshot_rows']} (ranking exibido: "
        f"{metrics['ranked_rows']}) · prontidão metodológica "
        f"{metrics['ready_count']}/{metrics['scoreable_rows']} · confiança mediana "
        f"{metrics['median_confidence']:.1%} (mínimo 75%). {publication_note} "
        f"Fonte: {metrics['snapshot_version']}."
    )


def lacuna_universo_vazio(inputs: pd.DataFrame) -> dict[str, str]:
    """Lacuna da tela sem universo: falha de leitura ou banco ainda vazio."""
    if inputs.attrs.get("load_error"):
        return {
            "codigo": "tela.fii.universo_falha_leitura",
            "texto": ("Não foi possível consultar o universo de FIIs (leitura somente "
                      "leitura da vitrine falhou)."),
        }
    return {
        "codigo": "tela.fii.universo_vazio",
        "texto": ("Ainda não há FIIs no banco. Rode `python run_market_ingest.py fiis` "
                  "(+ `fiis-cvm`, `fiis-series`) para popular."),
    }


def lacuna_divergencia(metrics: dict[str, float | int | str]) -> dict[str, str] | None:
    """Vitrine e snapshot com contagens diferentes: o ranking pode estar velho."""
    if metrics["vitrine_rows"] == metrics["snapshot_rows"]:
        return None
    return {
        "codigo": "tela.fii.vitrine_snapshot_divergentes",
        "texto": ("Divergência de sincronização: a vitrine usada no ranking contém "
                  f"{metrics['vitrine_rows']} fundos, mas o snapshot metodológico contém "
                  f"{metrics['snapshot_rows']}. O ranking pode estar em cache ou em um build anterior."),
    }


@dataclass(frozen=True)
class UniversoFii:
    """Universo da tela já pontuado: o que a view e a API mostram."""
    df: pd.DataFrame
    ranked: pd.DataFrame
    scored: list[dict]
    gate: Any
    metrics: dict[str, float | int | str]


def montar_universo(inputs: pd.DataFrame, validation_applicable: bool) -> UniversoFii | None:
    """Vitrine, score por tipo, gate de publicação e métricas de saúde.

    Devolve ``None`` quando o snapshot está vazio -- quem chama mostra a
    lacuna de `lacuna_universo_vazio`.
    """
    df = methodology_inputs_to_vitrine(inputs)
    if df.empty:
        return None
    df = df.copy()
    # P/VP efetivo (fix auditoria FII 2026-07): preço ÷ VPA CVM quando
    # disponível — a MESMA fonte da aba Busca; senão o priceToBook da brapi.
    # Score e exibição passam a usar o mesmo número.
    if "VPA" in df.columns:
        df["P/VP"] = [
            _fz.pvp_efetivo(p, v, b)
            for p, v, b in zip(df["Preço"], df["VPA"], df["P/VP"])
        ]
    status = "passed" if validation_applicable else "unvalidated"
    scored = score_fiis_by_type(inputs.to_dict("records"), validation_status=status)
    score_map = {r["ticker"]: r for r in scored}
    df["Score"] = df["Ticker"].map(lambda ticker: (score_map.get(ticker) or {}).get("type_score"))
    df["Confiança"] = df["Ticker"].map(lambda ticker: (score_map.get(ticker) or {}).get("confidence"))
    df["Cobertura"] = df["Ticker"].map(lambda ticker: (score_map.get(ticker) or {}).get("coverage"))
    df["Status_Publicação"] = df["Ticker"].map(
        lambda ticker: (score_map.get(ticker) or {}).get("publication_status", "diligence_only"))
    gate = evaluate_publication_gate(
        scored, expected_universe=len(df),
        validation_status=status,
        snapshot_as_of=snapshot_as_of(inputs),
    )
    ranked = df[df["Score"].notna()].sort_values(
        "Score", ascending=False
    ).reset_index(drop=True)
    metrics = fii_data_health_metrics(df, ranked, inputs, scored, gate)
    return UniversoFii(df=df, ranked=ranked, scored=scored, gate=gate, metrics=metrics)


def opcoes_de_filtro(ranked: pd.DataFrame) -> dict[str, list[str]]:
    """Categorias na ordem canônica e tipos em ordem alfabética, só os presentes."""
    presentes = set(ranked["Categoria"].dropna().tolist()) if "Categoria" in ranked else set()
    categorias = [item for item in ORDEM_CATEGORIAS_FII if item in presentes]
    tipos = sorted(ranked["Tipo"].dropna().unique().tolist()) if "Tipo" in ranked else []
    return {"categorias": categorias, "tipos": tipos}


def filtrar_disponiveis(
    ranked: pd.DataFrame,
    *,
    categoria: str | None = None,
    tipo: str | None = None,
    dy_min: float = 0.0,
    pvp_max: float = 1.3,
) -> pd.DataFrame:
    """Filtros da aba FIIs Disponíveis. ``None`` em categoria/tipo é "todas"."""
    view = ranked.copy()
    if categoria is not None:
        view = view[view["Categoria"] == categoria]
    if tipo is not None:
        view = view[view["Tipo"] == tipo]
    view = view[(view["DY_12m"].fillna(0) * 100 >= dy_min) & (view["P/VP"].fillna(99) <= pvp_max)]
    return view


def ordenar_disponiveis(view: pd.DataFrame) -> pd.DataFrame:
    """Ordem dos cards: categoria canônica, depois score decrescente (estável)."""
    df = view.copy()
    ordem = {categoria: indice for indice, categoria in enumerate(ORDEM_CATEGORIAS_FII)}
    df["_categoria_sort"] = df["Categoria"].map(ordem).fillna(len(ordem)).astype(int)
    df = df.sort_values(["_categoria_sort", "Score"], ascending=[True, False], kind="stable")
    return df.drop(columns="_categoria_sort")


def texto_metodologia_ranking(df: pd.DataFrame, ranked: pd.DataFrame) -> str:
    fora = len(df) - len(ranked)
    ts = df["updated_at"].max() if "updated_at" in df.columns else None
    return (
        f"Metodologia Integrada {METHODOLOGY_VERSION}: comparação somente dentro de cada categoria; "
        f"dados ausentes reduzem cobertura e confiança, sem imputação neutra. "
        f"{fora} fundos ficaram sem score por tipo ausente/inválido. "
        f"Atualizado: {fmt_datetime_br(ts) if ts is not None else '—'}."
    )


ROTULO_SEM_CATEGORIA = "Não classificado"


def faixa_do_score(score: float) -> str:
    """Mesmo limiar de badge das empresas B3 (>=70 alto, >=40 médio)."""
    if score >= 70:
        return "alto"
    if score >= 40:
        return "medio"
    return "baixo"


def card_disponivel(row) -> dict[str, str]:
    """Textos do card de um FII na aba Disponíveis (sem HTML: quem chama escapa)."""
    ticker = str(row.get("Ticker") or "—")
    score = float(row.get("Score") or 0.0)
    dy, pvp, liquidez = row.get("DY_12m"), row.get("P/VP"), row.get("Liquidez_Diaria")
    return {
        "ticker": ticker,
        "nome": str(row.get("Nome") or "—")[:26],
        "categoria": str(row.get("Categoria") or ROTULO_SEM_CATEGORIA),
        "score": f"{score:.0f}",
        "faixa": faixa_do_score(score),
        "dy": f"{dy * 100:.1f}%" if pd.notna(dy) else "—",
        "pvp": f"{pvp:.2f}" if pd.notna(pvp) else "—",
        "liquidez": f"R$ {liquidez / 1000:.0f}k" if pd.notna(liquidez) else "—",
        "logo": fii_logo_url(ticker),
    }


def texto_contagem_filtro(n: int) -> str:
    return f"{n} FIIs no universo com os filtros atuais."


def grupos_disponiveis(ordenado: pd.DataFrame, limite: int) -> list[dict[str, Any]]:
    """Cards visíveis (os ``limite`` primeiros) agrupados por categoria.

    ``total`` conta o grupo inteiro, não só a parte visível -- é o número que
    o cabeçalho da categoria mostra.
    """
    visivel = ordenado.head(limite)
    total_por_categoria = ordenado.groupby("Categoria", dropna=False)["Ticker"].size().to_dict()
    grupos = []
    for categoria, grupo in visivel.groupby("Categoria", sort=False, dropna=False):
        titulo = (str(categoria).strip()
                  if pd.notna(categoria) and str(categoria).strip() else ROTULO_SEM_CATEGORIA)
        grupos.append({
            "titulo": titulo,
            "total": int(total_por_categoria.get(categoria, len(grupo))),
            "cards": [card_disponivel(row) for _, row in grupo.iterrows()],
        })
    return grupos


# ── Aba 🔎 Busca de ativo ─────────────────────────────────────────────────────
# Regras e textos da busca por FII. A view desenha com Streamlit; a API
# devolve os mesmos textos, já formatados. Nada aqui lê banco nem registra
# lacuna: as lacunas saem como {"texto", "codigo"} para quem chama decidir.

TEXTO_BUSCA_LEGENDA = ("Selecione um FII para ver o histórico fundamentalista, vacância, "
                       "composição e a carteira de imóveis (com a região, p/ tijolo/logística).")
TEXTO_SEM_HISTORICO = "O histórico mensal deste FII não está disponível no momento."
TEXTO_SERIE_INDISPONIVEL = "— série indisponível."
ROTULO_PVP_MENSAL = "P/VP mensal (fechamento da B3 ÷ VPA)"
ROTULO_VPA_MENSAL = "VPA mensal (valor patrimonial da cota)"
ROTULO_PROVENTOS = "Proventos pagos por cota (R$)"
LEGENDA_COMPOSICAO = "Participação por classe de ativo sobre o ativo total."
ROTULO_IMOVEIS_POR_REGIAO = "Imóveis por região"
TEXTO_DETALHE_VACANCIA = "Vacância do fundo: fonte Status Invest."
TEXTO_DETALHE_LIQUIDEZ = (
    "Liquidez/dia é a mediana de 6 meses fechados do giro diário na B3; "
    "Fundamentus, Status Invest e Investidor10 usam média de 30 dias ou de "
    "3 meses, então os números não coincidem.")

TIPOS_TIJOLO = frozenset({"tijolo", "hibrido"})

KPIS_DA_VITRINE = ("Preço", "P/VP", "DY_12m", "VPA", "Patrimonio", "Cotistas",
                   "Liquidez_Diaria", "updated_at", "cvm_ref_date", "Liquidez_Origem",
                   "Price_Date", "Vpa_Ref", "Dy_Date", "Pl_Ref")


def fmt_pct(v) -> str:
    return f"{v*100:.1f}%" if v is not None and pd.notna(v) else "—"


def fmt_money(v, dec: int = 2) -> str:
    return f"R$ {v:,.{dec}f}" if v is not None and pd.notna(v) else "—"


def data_base(valor, formato: str = "%d/%m/%Y") -> str | None:
    ts = pd.to_datetime(valor, errors="coerce")
    return None if pd.isna(ts) else ts.strftime(formato)


def kpis_da_vitrine(d: pd.Series, vitrine: pd.DataFrame, ticker: str) -> pd.Series:
    """D5: a Busca lia `market.fiis` do Supabase (dado de 28/10) enquanto o
    Ranking lia a vitrine; os dois discordavam na mesma tela. Os KPIs passam a
    vir da linha da vitrine do Ranking; campo ausente nela fica como estava."""
    out = d.copy()
    if vitrine is None or vitrine.empty or "Ticker" not in vitrine:
        return out
    linha = vitrine[vitrine["Ticker"] == ticker]
    if linha.empty:
        return out
    linha = linha.iloc[0]
    for campo in KPIS_DA_VITRINE:
        if campo in linha.index and pd.notna(linha[campo]):
            out[campo] = linha[campo]
    return out


def opcoes_busca(df: pd.DataFrame) -> list[tuple[str, str]]:
    """(rótulo "TICKER — Nome", ticker) do universo, do maior Score ao menor."""
    if df is None or df.empty or "Ticker" not in df:
        return []
    opts = df.sort_values("Score", ascending=False, na_position="last") if "Score" in df else df
    return [(f"{r['Ticker']} — {r.get('Nome')}", str(r["Ticker"])) for _, r in opts.iterrows()]


def lacuna_busca_sem_fiis() -> dict[str, str]:
    return {"texto": "Não há FIIs disponíveis na vitrine.", "codigo": "tela.fii.busca_sem_fiis"}


def lacuna_sem_dados(ticker: str) -> dict[str, str]:
    return {"texto": f"Sem dados para {ticker}.", "codigo": "tela.fii.sem_dados"}


def lacuna_sem_serie_mensal() -> dict[str, str]:
    return {"texto": "Sem série mensal da CVM para este FII (`fiis-metrics`).",
            "codigo": "tela.fii.sem_serie_mensal_cvm"}


def lacuna_pvp_mensal(falha_leitura: bool) -> dict[str, str]:
    """A-134: separar "não deu para ler" de "não há pregão casado com o VPA"."""
    if falha_leitura:
        return {"texto": "P/VP mensal sem preço: falha ao ler a fita da B3.",
                "codigo": "tela.fii.pvp_falha_leitura_preco"}
    return {"texto": "P/VP mensal sem pregão da B3 casado com o VPA.",
            "codigo": "tela.fii.pvp_sem_pregao_casado"}


def lacuna_imoveis_nao_coletados() -> dict[str, str]:
    return {"texto": ("Ainda não há imóveis coletados para este FII. Rode "
                      "`python run_market_ingest.py fiis-imoveis` (coleta best-effort por scraping)."),
            "codigo": "tela.fii.imoveis_nao_coletados"}


def tipo_normalizado(d) -> str:
    return (d.get("Tipo") or "").strip().lower()


def tags_busca(d) -> list[str]:
    return [str(t) for t in (d.get("Tipo"), d.get("Segmento"), d.get("Gestao")) if t]


def kpis_busca(d) -> dict[str, Any]:
    """Os oito KPIs da Busca, na ordem da tela, e os detalhes técnicos que eles abrem.

    Data-base de cada KPI: cotação (dia da leitura de mercado) e competência
    do Informe Mensal da CVM (VPA e patrimônio). Sem `price_at` (migration
    088) a data da cotação é desconhecida: nunca usar `updated_at` (renovado
    por qualquer UPDATE) nem a data da série.
    """
    tipo = tipo_normalizado(d)
    detalhes: list[dict[str, str]] = []
    pl = d.get("Patrimonio")
    cot = (f"{int(d['Cotistas']):,}".replace(",", ".")
           if pd.notna(d.get("Cotistas")) else "—")
    if tipo in TIPOS_TIJOLO:
        ref = d.get("Vacancia_Ref")
        vac_val, vac_sub = fmt_pct(d.get("Vacancia")), (f"ref. {ref}" if ref else None)
        detalhes.append({"texto": TEXTO_DETALHE_VACANCIA, "codigo": "fii.vacancia_fonte"})
    else:
        vac_val, vac_sub = "n/a", "não se aplica (papel/FoF)"

    dia_preco = data_base(d.get("Price_Date"))
    sub_preco = f"cotação de {dia_preco}" if dia_preco else "data da cotação desconhecida"
    dia_dy = data_base(d.get("Dy_Date"))
    sub_dy = f"DY de {dia_dy}" if dia_dy else "data do DY desconhecida"
    comp_pl = data_base(d.get("Pl_Ref"), "%m/%Y") or data_base(d.get("cvm_ref_date"), "%m/%Y")
    sub_pl = f"CVM {comp_pl}" if comp_pl else None
    comp = data_base(d.get("Vpa_Ref"), "%m/%Y") or data_base(d.get("cvm_ref_date"), "%m/%Y")
    sub_cvm = f"CVM {comp}" if comp else None
    fita_b3 = str(d.get("Liquidez_Origem") or "") == "fita_b3"
    if fita_b3:
        detalhes.append({"texto": TEXTO_DETALHE_LIQUIDEZ, "codigo": "fii.liquidez_mediana_6m"})
    pvp = d.get("P/VP")
    kpis = [
        {"id": "preco", "rotulo": "Preço", "valor": fmt_money(d.get("Preço")), "sub": sub_preco},
        {"id": "pvp", "rotulo": "P/VP", "valor": f"{pvp:.2f}" if pd.notna(pvp) else "—",
         "sub": f"preço ÷ VPA ({sub_cvm})" if sub_cvm else None},
        {"id": "dy", "rotulo": "DY 12m", "valor": fmt_pct(d.get("DY_12m")), "sub": sub_dy},
        {"id": "vpa", "rotulo": "VPA", "valor": fmt_money(d.get("VPA")), "sub": sub_cvm},
        {"id": "patrimonio", "rotulo": "Patrimônio",
         "valor": fmt_money(pl / 1e9, 2) + " bi" if pd.notna(pl) else "—", "sub": sub_pl},
        {"id": "cotistas", "rotulo": "Cotistas", "valor": cot, "sub": None},
        {"id": "vacancia", "rotulo": "Vacância", "valor": vac_val, "sub": vac_sub},
        {"id": "liquidez", "rotulo": "Liquidez/dia",
         "valor": fmt_money(d.get("Liquidez_Diaria"), 0),
         "sub": "mediana de 6 meses" if fita_b3 else None},
    ]
    return {"kpis": kpis, "detalhes": detalhes}


def composicao_busca(d) -> dict[str, float]:
    """Participação por classe de ativo; classe sem número fica de fora."""
    comp = {"Imóveis": d.get("Pct_Imoveis"), "Papel/CRI": d.get("Pct_Papel"),
            "Caixa": d.get("Pct_Caixa"), "Cotas de FII": d.get("Pct_Fundos")}
    return {k: float(v) for k, v in comp.items() if v is not None and pd.notna(v)}


def detem_imoveis(tipo: str) -> bool:
    """Tipo vazio conta como "pode ter": a tela procura os imóveis."""
    return not tipo or tipo in TIPOS_TIJOLO


def texto_sem_imoveis(tipo: str, destaque: str = "") -> str:
    """Aviso de FII de papel/FoF; `destaque="**"` põe o tipo em negrito (Markdown)."""
    return (f"Este FII é do tipo {destaque}{tipo}{destaque} — não detém imóveis diretamente "
            "(carteira de papel/cotas). Sem lista de imóveis.")


AVISO_FALHA_DETALHE = "O detalhe de {tk} não pôde ser lido agora."
AVISO_FALHA_IMOVEIS = "A lista de imóveis deste FII não pôde ser lida agora."


class FalhaDeLeitura(RuntimeError):
    """Leitura que voltou vazia com ``attrs["load_error"]``: falha, não ausência."""


def leitura_falhou(obj: Any) -> bool:
    """True se a leitura do banco falhou e voltou vazia com a marca de erro.

    ``market_read._q`` engole o erro do banco e devolve um quadro vazio com
    ``attrs["load_error"]``. Tratar esse vazio como "sem dados" afirma ausência
    onde houve falha: o fundo vira "sem dados" e a carteira, "0 imóveis".
    """
    return bool(getattr(obj, "attrs", {}).get("load_error"))


def exigir_leitura(obj: Any) -> Any:
    """Devolve ``obj``; levanta ``FalhaDeLeitura`` se a leitura falhou."""
    if leitura_falhou(obj):
        raise FalhaDeLeitura(str(obj.attrs.get("load_error")))
    return obj


def resumo_imoveis(d, imoveis: pd.DataFrame) -> dict[str, Any]:
    """Nº de imóveis, regiões e área total, como os três KPIs da tela.

    Com a leitura dos imóveis em falha, só o número da ficha do fundo fica;
    o resto é "—", nunca zero.
    """
    n = d.get("Num_Imoveis")
    if leitura_falhou(imoveis):
        return {"n": int(n) if pd.notna(n) else "—", "regioes": "—", "area": "—"}
    vazio = imoveis is None or imoveis.empty
    n_val = int(n) if pd.notna(n) else (0 if vazio else len(imoveis))
    regioes = 0 if vazio else int(imoveis["Região"].dropna().nunique())
    area_tot = (f"{imoveis['Área_m2'].sum():,.0f}".replace(",", ".")
                if (not vazio and imoveis["Área_m2"].notna().any()) else "—")
    return {"n": n_val, "regioes": regioes, "area": area_tot}


def imoveis_por_regiao(imoveis: pd.DataFrame) -> pd.Series:
    """Contagem de imóveis por região, da maior para a menor."""
    if imoveis is None or imoveis.empty or not imoveis["Região"].notna().any():
        return pd.Series(dtype="int64")
    return imoveis.groupby("Região").size().sort_values(ascending=False)
