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
]

TITULO = "Seleção de FIIs"
SUBTITULO = ("Universo disponível, busca de ativo, carteira-modelo e retrospectiva "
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
