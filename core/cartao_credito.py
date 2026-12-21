"""Regras da aba Cartão de Crédito, sem Streamlit.

Saíram de ``views/controle_financeiro.py`` com o corpo idêntico e o nome sem o
``_`` inicial; a view as importa de volta sob os nomes antigos. A API web usa as
mesmas funções, então tela e API não têm como divergir.

Cada função recebe a lista de lançamentos do cartão (``core.controle``) ou o
quadro que ``card_rows_dataframe`` monta a partir dela.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from core.card_categorization import nome_unificado
from core.dashboard_geral_calc import MESES_PT
from core.utils import fmt_moeda

CC_IMPORTED_SOURCES = {"csv", "open_banking"}
# Quando a mesma fatura (cartão + mês de vencimento) tem as duas origens, vale o CSV:
# é o extrato oficial. O Open Finance entra só nas faturas que o CSV não cobre.
CC_FONTE_PREFERIDA = "csv"
CC_FEE_TERMS = ("anuidade", "iof", "juros", "multa", "tarifa", "encargo")
CC_PAYMENT_TERMS = ("pag fatura", "pagamento fatura", "pagamento de cartao", "boleto fatura")
CC_REFUND_TERMS = ("estorno", "credito", "creditos", "reembolso", "cashback")
CC_MERCHANT_PREFIXES = {
    "ec", "ecommerce", "mp", "mercadopago", "pag", "pagseguro", "ifd", "paypal",
    "br", "www", "loja", "compra", "debito", "credito",
}
CC_MERCHANT_SUFFIXES = {
    "sa", "s", "a", "ltda", "me", "epp", "eireli", "brasil", "br",
}


def is_credit_card_invoice_source(value: object) -> bool:
    return str(value or "").strip().casefold() in CC_IMPORTED_SOURCES


def norm_ui_text(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.replace("_", " ").replace("-", " ").strip().casefold()
    return " ".join(text.split())


def to_timestamp(value: object) -> object:
    if value is None or value == "":
        return pd.NaT
    try:
        return pd.to_datetime(value)
    except Exception:
        return pd.NaT


def extract_card_final(description: object) -> str:
    desc = str(description or "")
    match = re.search(r"Cart\S*\s+(\d{4})", desc, flags=re.IGNORECASE)
    return match.group(1) if match else "Não informado"


def clean_card_description(description: object) -> str:
    desc = str(description or "").strip()
    if " | Compra " in desc:
        desc = desc.split(" | Compra ", 1)[0].strip()
    desc = re.sub(r"\s*\|\s*Cart\S*\s+\d{4}.*$", "", desc, flags=re.IGNORECASE).strip()
    desc = re.sub(r"\s*\|\s*Parcela\s+.*$", "", desc, flags=re.IGNORECASE).strip()
    return desc or "Sem descricao"


def normalize_merchant_name(description: object) -> str:
    merchant = clean_card_description(description)
    text = norm_ui_text(merchant)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    tokens = [t for t in text.split() if t]

    while tokens and tokens[0] in CC_MERCHANT_PREFIXES:
        tokens.pop(0)
    while tokens and (tokens[-1] in CC_MERCHANT_SUFFIXES or tokens[-1].isdigit()):
        tokens.pop()

    cleaned = []
    for token in tokens:
        if token.isdigit() or (len(token) <= 1 and token not in {"i"}):
            continue
        cleaned.append(token)

    if len(cleaned) >= 4 and cleaned[-1] in {"loja", "site", "app"}:
        cleaned = cleaned[:-1]
    return " ".join(cleaned[:6]) or norm_ui_text(merchant) or "sem descricao"


def best_merchant_label(values: pd.Series) -> str:
    clean = [str(v or "").strip() for v in values if str(v or "").strip()]
    if not clean:
        return "Sem descricao"
    counts = pd.Series(clean).value_counts()
    top_count = counts.iloc[0]
    candidates = [idx for idx, value in counts.items() if value == top_count]
    return sorted(candidates, key=lambda s: (-len(s), s))[0]


def classify_card_movement(tx: dict) -> str:
    tipo_fluxo = tx.get("tipo_fluxo")
    text = norm_ui_text(f"{tx.get('categoria', '')} {tx.get('descricao', '')}")

    if tipo_fluxo == "expense":
        if any(term in text for term in CC_FEE_TERMS):
            return "tarifa"
        return "compra"
    if any(term in text for term in CC_PAYMENT_TERMS):
        return "pagamento"
    if any(term in text for term in CC_REFUND_TERMS):
        return "estorno"
    if tipo_fluxo == "transfer":
        return "ajuste"
    return "ajuste"


def movement_invoice_value(movement: str, amount: float) -> float:
    value = abs(float(amount or 0.0))
    if movement in {"compra", "tarifa"}:
        return value
    if movement in {"pagamento", "estorno", "ajuste"}:
        return -value
    return float(amount or 0.0)


def annotate_card_recurrence(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["recorrencia_qtd"] = 0
    df["recorrencia_meses"] = 0
    df["recorrencia_valor_medio"] = 0.0
    df["recorrencia_cv"] = 0.0
    df["recorrencia_status"] = "-"
    df["possivel_recorrente"] = False

    compras = df[(df["tipo_lancamento"] == "compra") & (df["estabelecimento_norm"] != "sem descricao")].copy()
    if compras.empty:
        return df

    stats = (
        compras.groupby("estabelecimento_norm", as_index=False)
        .agg(
            recorrencia_qtd=("id", "count"),
            recorrencia_meses=("ano_mes", "nunique"),
            recorrencia_valor_medio=("valor_fatura", "mean"),
            recorrencia_valor_std=("valor_fatura", "std"),
            categoria_ref=("categoria", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
        )
    )
    stats["recorrencia_valor_std"] = stats["recorrencia_valor_std"].fillna(0.0)
    stats["recorrencia_cv"] = (
        stats["recorrencia_valor_std"] / stats["recorrencia_valor_medio"].replace(0, pd.NA)
    ).fillna(0.0)

    def _status(row: pd.Series) -> str:
        cat_norm = norm_ui_text(row["categoria_ref"])
        is_subscription = any(term in cat_norm for term in ("assinatura", "streaming", "recorrente"))
        stable_value = float(row["recorrencia_cv"]) <= 0.25
        if int(row["recorrencia_meses"]) >= 3 or (int(row["recorrencia_meses"]) >= 2 and stable_value):
            return "recorrente"
        if int(row["recorrencia_qtd"]) >= 3 and stable_value:
            return "recorrente"
        if int(row["recorrencia_meses"]) >= 2 or (is_subscription and int(row["recorrencia_qtd"]) >= 1):
            return "possivel"
        return "-"

    stats["recorrencia_status"] = stats.apply(_status, axis=1)
    stats["possivel_recorrente"] = stats["recorrencia_status"].isin(["recorrente", "possivel"])

    merged = df.merge(
        stats[[
            "estabelecimento_norm", "recorrencia_qtd", "recorrencia_meses",
            "recorrencia_valor_medio", "recorrencia_cv", "recorrencia_status",
            "possivel_recorrente",
        ]],
        on="estabelecimento_norm",
        how="left",
        suffixes=("", "_calc"),
    )
    merged["recorrencia_qtd"] = merged["recorrencia_qtd_calc"].fillna(merged["recorrencia_qtd"]).astype(int)
    merged["recorrencia_meses"] = merged["recorrencia_meses_calc"].fillna(merged["recorrencia_meses"]).astype(int)
    merged["recorrencia_valor_medio"] = merged["recorrencia_valor_medio_calc"].fillna(merged["recorrencia_valor_medio"]).astype(float)
    merged["recorrencia_cv"] = merged["recorrencia_cv_calc"].fillna(merged["recorrencia_cv"]).astype(float)
    merged["recorrencia_status"] = merged["recorrencia_status_calc"].fillna(merged["recorrencia_status"])
    merged["possivel_recorrente"] = merged["possivel_recorrente_calc"].where(
        merged["possivel_recorrente_calc"].notna(),
        merged["possivel_recorrente"],
    ).astype(bool)
    return merged.drop(columns=[
        "recorrencia_qtd_calc", "recorrencia_meses_calc", "recorrencia_valor_medio_calc",
        "recorrencia_cv_calc", "recorrencia_status_calc", "possivel_recorrente_calc",
    ])


def _sem_fatura_em_dobro(df: pd.DataFrame) -> pd.DataFrame:
    """Tira as linhas do Open Finance das faturas que o CSV já cobre (nada conta duas vezes).

    A chave é cartão + mês de vencimento. As linhas seguem gravadas no banco com a
    origem delas; só deixam de entrar na conta da aba.
    """
    csv_keys = {
        (c, m) for c, m, s in zip(df["conta_id"], df["ano_mes"], df["source"])
        if str(s).casefold() == CC_FONTE_PREFERIDA
    }
    if not csv_keys:
        return df
    dup = [
        str(s).casefold() != CC_FONTE_PREFERIDA and (c, m) in csv_keys
        for c, m, s in zip(df["conta_id"], df["ano_mes"], df["source"])
    ]
    return df[~pd.Series(dup, index=df.index)].reset_index(drop=True)


def card_rows_dataframe(transacoes: list[dict]) -> pd.DataFrame:
    rows = []
    for tx in transacoes or []:
        if tx.get("account_type") != "credit_card":
            continue
        if not is_credit_card_invoice_source(tx.get("source")):
            continue

        due_ts = to_timestamp(tx.get("data") or tx.get("due_date"))
        purchase_ts = to_timestamp(tx.get("data_compra") or tx.get("payment_date") or tx.get("data"))
        if pd.isna(purchase_ts):
            purchase_ts = due_ts

        movement = classify_card_movement(tx)
        amount = float(tx.get("valor") or 0.0)
        invoice_value = movement_invoice_value(movement, amount)
        inst_current = int(tx.get("installment_current") or 1)
        inst_total = int(tx.get("installment_total") or 1)
        desc = str(tx.get("descricao") or "")
        estabelecimento = clean_card_description(desc)
        estabelecimento_norm = normalize_merchant_name(desc)

        rows.append({
            "id": tx.get("id"),
            "data_vencimento": due_ts,
            "data_compra": purchase_ts,
            "ano_vencimento": int(due_ts.year) if not pd.isna(due_ts) else None,
            "mes_vencimento": int(due_ts.month) if not pd.isna(due_ts) else None,
            "ano_mes": due_ts.strftime("%Y-%m") if not pd.isna(due_ts) else "-",
            "mes_label": f"{MESES_PT[int(due_ts.month)]}/{int(due_ts.year)}" if not pd.isna(due_ts) else "-",
            "descricao": desc,
            "estabelecimento_raw": estabelecimento,
            "estabelecimento": estabelecimento,
            "estabelecimento_norm": estabelecimento_norm,
            "categoria": tx.get("categoria") or "Sem categoria",
            "categoria_id": tx.get("categoria_id"),
            "conta": tx.get("conta") or "Sem cartão",
            "conta_id": tx.get("conta_id"),
            "final_cartao": extract_card_final(desc),
            "tipo_lancamento": movement,
            "valor_original": amount,
            "valor_abs": abs(amount),
            "valor_fatura": round(invoice_value, 2),
            "installment_current": inst_current,
            "installment_total": inst_total,
            "installment_label": f"{inst_current}/{inst_total}" if inst_total > 1 else "Unica",
            "installment_group": tx.get("installment_group") or tx.get("id"),
            "is_parcelada": inst_total > 1,
            "parcelas_restantes": max(inst_total - inst_current, 0),
            "source": tx.get("source") or "manual",
            "status": tx.get("status") or "-",
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = _sem_fatura_em_dobro(df)

    df["valor_pendente_estimado"] = df["valor_fatura"].clip(lower=0) * df["parcelas_restantes"]
    return annotate_card_recurrence(df)


def apply_card_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    out = df.copy()
    if filters["year"] != "Todos":
        out = out[out["ano_vencimento"] == int(filters["year"])]
    if filters["month"]:
        out = out[out["mes_vencimento"] == int(filters["month"])]
    if filters["card"] != "Todos":
        out = out[out["final_cartao"] == filters["card"]]
    if filters["category"] != "Todas":
        out = out[out["categoria"] == filters["category"]]
    if filters["movement"] != "Todos":
        out = out[out["tipo_lancamento"] == filters["movement"]]
    if filters["search"]:
        needle = norm_ui_text(filters["search"])
        out = out[out["descricao"].map(norm_ui_text).str.contains(needle, na=False, regex=False)]
    if filters["only_installments"]:
        out = out[out["is_parcelada"]]
    if filters["min_value"] > 0:
        out = out[out["valor_abs"] >= filters["min_value"]]
    return out


def prepare_category_analysis(df: pd.DataFrame) -> pd.DataFrame:
    compras = df[df["tipo_lancamento"] == "compra"]
    if compras.empty:
        return pd.DataFrame(columns=["Categoria", "Total (R$)", "Transações", "Ticket médio", "% compras"])
    total = compras["valor_fatura"].sum() or 1.0
    out = (
        compras.groupby("categoria", as_index=False)
        .agg(total=("valor_fatura", "sum"), transacoes=("id", "count"), ticket=("valor_fatura", "mean"))
        .sort_values("total", ascending=False)
    )
    out["pct"] = out["total"] / total * 100
    return out.rename(columns={
        "categoria": "Categoria",
        "total": "Total (R$)",
        "transacoes": "Transações",
        "ticket": "Ticket médio",
        "pct": "% compras",
    })


def prepare_merchant_analysis(df: pd.DataFrame) -> pd.DataFrame:
    compras = df[df["tipo_lancamento"] == "compra"]
    if compras.empty:
        return pd.DataFrame(columns=[
            "Estabelecimento", "Categoria principal", "Total (R$)", "Transações",
            "Maior compra", "% compras", "Recorrência", "Meses recorrentes",
        ])
    total = compras["valor_fatura"].sum() or 1.0
    out = (
        compras.groupby("estabelecimento_norm", as_index=False)
        .agg(
            estabelecimento=("estabelecimento", best_merchant_label),
            categoria=("categoria", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
            total=("valor_fatura", "sum"),
            transacoes=("id", "count"),
            maior=("valor_fatura", "max"),
            recorrencia=("recorrencia_status", lambda s: "recorrente" if "recorrente" in set(s) else "possivel" if "possivel" in set(s) else "-"),
            meses_recorrentes=("recorrencia_meses", "max"),
        )
        .sort_values("total", ascending=False)
    )
    out["pct"] = out["total"] / total * 100
    return out.rename(columns={
        "estabelecimento": "Estabelecimento",
        "categoria": "Categoria principal",
        "total": "Total (R$)",
        "transacoes": "Transações",
        "maior": "Maior compra",
        "recorrencia": "Recorrência",
        "meses_recorrentes": "Meses recorrentes",
        "pct": "% compras",
    })[[
        "Estabelecimento", "Categoria principal", "Total (R$)", "Transações",
        "Maior compra", "% compras", "Recorrência", "Meses recorrentes",
    ]]


def prepare_recurring_analysis(df: pd.DataFrame) -> pd.DataFrame:
    base = df[(df["tipo_lancamento"] == "compra") & (df["possivel_recorrente"])].copy()
    if base.empty:
        return pd.DataFrame(columns=[
            "Estabelecimento", "Categoria principal", "Recorrência",
            "Meses", "Transações", "Valor médio", "Total (R$)",
        ])
    out = (
        base.groupby("estabelecimento_norm", as_index=False)
        .agg(
            estabelecimento=("estabelecimento", best_merchant_label),
            categoria=("categoria", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
            recorrencia=("recorrencia_status", lambda s: "recorrente" if "recorrente" in set(s) else "possivel"),
            meses=("recorrencia_meses", "max"),
            transacoes=("id", "count"),
            valor_medio=("valor_fatura", "mean"),
            total=("valor_fatura", "sum"),
        )
    )
    out["_ordem"] = out["recorrencia"].map({"recorrente": 0, "possivel": 1}).fillna(2)
    out = out.sort_values(["_ordem", "total"], ascending=[True, False]).drop(columns=["_ordem"])
    return out.rename(columns={
        "estabelecimento": "Estabelecimento",
        "categoria": "Categoria principal",
        "recorrencia": "Recorrência",
        "meses": "Meses",
        "transacoes": "Transações",
        "valor_medio": "Valor médio",
        "total": "Total (R$)",
    })[[
        "Estabelecimento", "Categoria principal", "Recorrência",
        "Meses", "Transações", "Valor médio", "Total (R$)",
    ]]


def _ultima_parcela_de_cada_compra(parcelas: pd.DataFrame) -> pd.DataFrame:
    """As linhas da fatura mais recente de cada compra parcelada (``installment_group``).

    Com várias faturas na tela (mês "Todos"), a mesma compra aparece uma vez por
    fatura: 1/3, 2/3 e 3/3. Cada linha carrega as parcelas que faltavam NAQUELA
    fatura; somar ou projetar todas conta de novo o que já foi pago. Quem diz o
    que ainda falta é a foto mais recente: a fatura (vencimento) e a parcela mais
    novas do grupo. Todas as linhas dessa foto ficam, porque duas compras iguais
    no mesmo dia (mesmo final, loja e número de parcelas) dividem o grupo e
    continuam sendo duas compras. Linha sem grupo fica como está.
    """
    if parcelas.empty:
        return parcelas
    sem_grupo = parcelas[parcelas["installment_group"].isna()]
    com_grupo = parcelas[parcelas["installment_group"].notna()]
    chave = (com_grupo["data_vencimento"].astype(str) + "|"
             + com_grupo["installment_current"].astype(str))
    ultima = (com_grupo.assign(_chave=chave)
              .sort_values(["data_vencimento", "installment_current"],
                           kind="stable", na_position="first")
              .groupby("installment_group")["_chave"].last())
    na_foto = chave == com_grupo["installment_group"].map(ultima)
    return pd.concat([com_grupo[na_foto], sem_grupo]).sort_index()


def prepare_future_invoice_projection(df: pd.DataFrame, months: int = 6) -> pd.DataFrame:
    parceladas = _ultima_parcela_de_cada_compra(
        df[(df["tipo_lancamento"] == "compra") & (df["is_parcelada"])])
    parcelas = parceladas[parceladas["parcelas_restantes"] > 0].copy()
    if parcelas.empty:
        return pd.DataFrame(columns=["Mês", "Valor projetado", "Parcelas futuras"])

    rows = []
    for _, row in parcelas.iterrows():
        due = row["data_vencimento"]
        if pd.isna(due):
            continue
        remaining = min(int(row["parcelas_restantes"]), int(months))
        for offset in range(1, remaining + 1):
            future = due + pd.DateOffset(months=offset)
            rows.append({
                "ano_mes": future.strftime("%Y-%m"),
                "Mês": f"{MESES_PT[int(future.month)]}/{int(future.year)}",
                "Valor projetado": float(row["valor_fatura"]),
                "Parcelas futuras": 1,
            })
    if not rows:
        return pd.DataFrame(columns=["Mês", "Valor projetado", "Parcelas futuras"])
    return (
        pd.DataFrame(rows)
        .groupby(["ano_mes", "Mês"], as_index=False)
        .agg({"Valor projetado": "sum", "Parcelas futuras": "sum"})
        .sort_values("ano_mes")
        [["Mês", "Valor projetado", "Parcelas futuras"]]
    )


def _mes_anterior(ano: int, mes: int, passos: int = 1) -> str:
    """``ano_mes`` ISO de ``passos`` meses antes de ``ano``/``mes``."""
    indice = ano * 12 + (mes - 1) - passos
    return f"{indice // 12:04d}-{indice % 12 + 1:02d}"


def _pct_sobre(atual: float, base: float | None) -> float | None:
    """Variação percentual de ``atual`` sobre ``base``; sem base positiva não há variação."""
    if base is None or base <= 0:
        return None
    return round((atual / base - 1.0) * 100.0, 1)


def comparativo_fatura(
    df_all: pd.DataFrame, filters: dict, ano: int | None, mes: int | None, janela: int = 12,
) -> dict | None:
    """Compras da fatura de ``ano``/``mes`` contra o mês anterior e a média dos meses anteriores.

    Só vale para um mês escolhido: sem ``ano`` e ``mes`` devolve ``None``. O histórico
    respeita os demais filtros da tela (final, categoria, tipo, busca, parceladas, valor
    mínimo); só o ano e o mês saem do filtro. A conta é a mesma de
    ``evolucao_mensal_compras``: soma de ``valor_fatura`` das compras por mês de vencimento.

    A média divide pelo número de **faturas importadas** na janela (meses com qualquer
    lançamento em ``df_all`` do cartão escolhido, ou de qualquer cartão sem final no
    filtro), não por ``janela``: mês sem fatura não vira zero, e mês com
    fatura mas sem compra no filtro entra como zero. ``meses_media`` diz quantos meses
    entraram. Sem fatura no mês anterior, ``anterior`` e ``variacao_anterior_pct`` são
    ``None``; sem fatura na janela, ``media`` e ``dif_media_pct`` são ``None``.

    ``por_categoria`` traz, para cada categoria, a média na janela e a diferença do mês.
    ``compras_novas`` e ``parcelas_antigas`` repartem o total: parcela atual 1 (ou compra
    à vista) contra parcela 2 em diante de compras feitas antes.
    """
    if df_all is None or df_all.empty or ano is None or not mes:
        return None
    ano, mes = int(ano), int(mes)
    alvo = f"{ano:04d}-{mes:02d}"
    anterior = _mes_anterior(ano, mes)
    janela_meses = {_mes_anterior(ano, mes, k) for k in range(1, int(janela) + 1)}
    # Fatura importada é medida no escopo do cartão escolhido: o mês importado só para outro
    # final não pode virar zero no histórico deste cartão.
    escopo = df_all
    if filters.get("card", "Todos") != "Todos":
        escopo = df_all[df_all["final_cartao"] == filters["card"]]
    faturas = set(escopo["ano_mes"].dropna().astype(str))

    hist = apply_card_filters(df_all, {**filters, "year": "Todos", "month": None})
    compras = hist[hist["tipo_lancamento"] == "compra"]
    por_mes = compras.groupby("ano_mes")["valor_fatura"].sum()

    def total_do_mes(chave: str) -> float:
        return round(float(por_mes.get(chave, 0.0)), 2)

    atual = total_do_mes(alvo)
    meses_media = sorted(janela_meses & faturas)
    media = (round(sum(total_do_mes(m) for m in meses_media) / len(meses_media), 2)
             if meses_media else None)
    total_anterior = total_do_mes(anterior) if anterior in faturas else None

    do_mes = compras[compras["ano_mes"] == alvo]
    parcelas_antigas = round(float(
        do_mes.loc[do_mes["is_parcelada"] & (do_mes["installment_current"] > 1), "valor_fatura"].sum()), 2)

    por_categoria: dict[str, dict] = {}
    if meses_media:
        na_janela = compras[compras["ano_mes"].isin(meses_media)]
        somas = na_janela.groupby("categoria")["valor_fatura"].sum()
        atuais = do_mes.groupby("categoria")["valor_fatura"].sum()
        for categoria in atuais.index:
            media_cat = round(float(somas.get(categoria, 0.0)) / len(meses_media), 2)
            por_categoria[str(categoria)] = {
                "media": media_cat,
                "dif_pct": _pct_sobre(float(atuais[categoria]), media_cat),
            }

    return {
        "ano_mes": alvo,
        "rotulo": f"{MESES_PT[mes]}/{ano}",
        "total": atual,
        "compras_novas": round(atual - parcelas_antigas, 2),
        "parcelas_antigas": parcelas_antigas,
        "anterior_ano_mes": anterior,
        "anterior_rotulo": f"{MESES_PT[int(anterior[5:])]}/{int(anterior[:4])}",
        "anterior": total_anterior,
        "variacao_anterior_pct": _pct_sobre(atual, total_anterior),
        "media": media,
        "meses_media": len(meses_media),
        "janela": int(janela),
        "dif_media_pct": _pct_sobre(atual, media),
        "por_categoria": por_categoria,
    }


def compromisso_parcelas(df: pd.DataFrame) -> dict:
    """Quanto das compras parceladas ainda vai cair nas próximas faturas.

    Soma do pendente estimado (parcela da fatura x parcelas restantes), lido na
    fatura mais recente de cada compra (``_ultima_parcela_de_cada_compra``), e o
    número de compras com parcela por vir. Dá o mesmo total que a coluna
    ``Pendente estimado`` de ``prepare_installment_analysis``.
    """
    parceladas = df[(df["tipo_lancamento"] == "compra") & (df["is_parcelada"])]
    foto = _ultima_parcela_de_cada_compra(parceladas)
    if foto.empty:
        return {"pendente": 0.0, "compras": 0}
    abertas = foto[foto["parcelas_restantes"] > 0]
    return {"pendente": round(float(abertas["valor_pendente_estimado"].sum()), 2),
            "compras": int(len(abertas))}


def prepare_installment_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por compra parcelada.

    ``Restantes`` e ``Pendente estimado`` saem da fatura mais recente da compra
    (``_ultima_parcela_de_cada_compra``): com várias faturas na tela, somar o
    pendente de cada uma contaria de novo as parcelas já pagas. Duas compras que
    dividem o grupo somam o pendente das duas.
    """
    parcelas = df[(df["tipo_lancamento"] == "compra") & (df["is_parcelada"])].copy()
    if parcelas.empty:
        return pd.DataFrame(columns=[
            "Estabelecimento", "Categoria", "Final", "Parcela atual",
            "Total parcelas", "Valor no mês", "Restantes", "Pendente estimado",
        ])
    out = (
        parcelas.groupby("installment_group", as_index=False)
        .agg(
            estabelecimento=("estabelecimento", "first"),
            categoria=("categoria", "first"),
            final=("final_cartao", "first"),
            parcela_atual=("installment_current", "max"),
            total_parcelas=("installment_total", "max"),
            valor_mes=("valor_fatura", "sum"),
        )
    )
    foto = _ultima_parcela_de_cada_compra(parcelas).groupby("installment_group")
    out["restantes"] = out["installment_group"].map(foto["parcelas_restantes"].max())
    out["pendente"] = out["installment_group"].map(foto["valor_pendente_estimado"].sum())
    out = out.sort_values("pendente", ascending=False)
    return out.rename(columns={
        "estabelecimento": "Estabelecimento",
        "categoria": "Categoria",
        "final": "Final",
        "parcela_atual": "Parcela atual",
        "total_parcelas": "Total parcelas",
        "valor_mes": "Valor no mês",
        "restantes": "Restantes",
        "pendente": "Pendente estimado",
    }).drop(columns=["installment_group"], errors="ignore")


def prepare_non_consumption(df: pd.DataFrame) -> pd.DataFrame:
    base = df[df["tipo_lancamento"].isin(["tarifa", "estorno", "pagamento", "ajuste"])].copy()
    if base.empty:
        return pd.DataFrame(columns=["Data", "Tipo", "Descrição", "Categoria", "Valor (R$)"])
    base["Data"] = base["data_compra"].dt.strftime("%d/%m/%Y")
    base["Tipo"] = base["tipo_lancamento"].str.title()
    base["Descrição"] = base["estabelecimento"]
    base["Categoria"] = base["categoria"]
    base["Valor (R$)"] = base["valor_abs"]
    return base[["Data", "Tipo", "Descrição", "Categoria", "Valor (R$)"]].sort_values("Valor (R$)", ascending=False)


TIPOS_FORA_DO_CONSUMO = ("tarifa", "estorno", "pagamento", "ajuste")

# O status é chave interna ("possivel"); o rótulo com acento é traduzido só na exibição.
ROTULO_RECORRENCIA = {"recorrente": "Recorrente", "possivel": "Possível"}

COLUNAS_TABELA_DETALHADA = [
    "Vencimento", "Compra", "Final", "Tipo", "Descrição", "Categoria", "Parcela",
    "Recorrência", "Valor fatura", "Origem",
]


def totais_fora_do_consumo(df: pd.DataFrame) -> pd.DataFrame:
    """Total por tipo de tarifa, estorno, pagamento e ajuste, do menor para o maior.

    Colunas ``tipo_lancamento`` e ``total``. É a conta do gráfico "Tarifas, estornos
    e pagamentos".
    """
    base = df[df["tipo_lancamento"].isin(TIPOS_FORA_DO_CONSUMO)]
    return (
        base.groupby("tipo_lancamento", as_index=False)
        .agg(total=("valor_abs", "sum"))
        .sort_values("total", ascending=True)
    )


def evolucao_mensal_compras(df: pd.DataFrame) -> pd.DataFrame:
    """Compras por mês de vencimento, em ordem de mês.

    Colunas ``ano_mes``, ``mes_label`` e ``total`` (soma de ``valor_fatura``). É a
    conta do gráfico "Evolução mensal dos gastos no cartão".
    """
    compras = df[df["tipo_lancamento"] == "compra"]
    return (
        compras.groupby(["ano_mes", "mes_label"], as_index=False)
        .agg(total=("valor_fatura", "sum"))
        .sort_values("ano_mes")
    )


def ordenar_lancamentos_cartao(df: pd.DataFrame) -> pd.DataFrame:
    """Lançamentos do mais novo para o mais antigo (vencimento, depois compra)."""
    return df.sort_values(["data_vencimento", "data_compra"], ascending=[False, False]).copy()


def tabela_detalhada_cartao(detail: pd.DataFrame) -> pd.DataFrame:
    """Quadro do expander "Tabela detalhada de lançamentos" (modo leitura).

    Recebe o quadro já ordenado por ``ordenar_lancamentos_cartao`` e devolve as
    colunas de ``COLUNAS_TABELA_DETALHADA``, na mesma ordem de linhas.
    """
    detail = detail.copy()
    detail["Vencimento"] = detail["data_vencimento"].dt.strftime("%d/%m/%Y")
    detail["Compra"] = detail["data_compra"].dt.strftime("%d/%m/%Y")
    detail["Tipo"] = detail["tipo_lancamento"].str.title()
    detail["Valor fatura"] = detail["valor_fatura"]
    detail["Recorrência"] = detail["recorrencia_status"].map(ROTULO_RECORRENCIA).fillna("—")
    cols = [
        "Vencimento", "Compra", "final_cartao", "Tipo", "estabelecimento",
        "categoria", "installment_label", "Recorrência", "Valor fatura", "source",
    ]
    return detail[cols].rename(columns={
        "final_cartao": "Final",
        "estabelecimento": "Descrição",
        "categoria": "Categoria",
        "installment_label": "Parcela",
        "source": "Origem",
    })


def summary_credit_card(df: pd.DataFrame) -> dict:
    compras = df[df["tipo_lancamento"] == "compra"]
    tarifas = df[df["tipo_lancamento"] == "tarifa"]
    estornos = df[df["tipo_lancamento"] == "estorno"]
    pagamentos = df[df["tipo_lancamento"] == "pagamento"]
    parceladas = compras[compras["is_parcelada"]]

    maior = compras.sort_values("valor_fatura", ascending=False).head(1)
    cat = prepare_category_analysis(df).head(1)
    return {
        "total_compras": round(float(compras["valor_fatura"].sum()), 2),
        "total_liquido": round(float(df["valor_fatura"].sum()), 2),
        "ticket_medio": round(float(compras["valor_fatura"].mean()), 2) if not compras.empty else 0.0,
        "maior_valor": round(float(maior["valor_fatura"].iloc[0]), 2) if not maior.empty else 0.0,
        "maior_desc": str(maior["estabelecimento"].iloc[0]) if not maior.empty else "-",
        "parceladas_total": round(float(parceladas["valor_fatura"].sum()), 2),
        "parceladas_qtd": int(len(parceladas)),
        "tarifas": round(float(tarifas["valor_fatura"].sum()), 2),
        "estornos": round(float(estornos["valor_abs"].sum()), 2),
        "pagamentos": round(float(pagamentos["valor_abs"].sum()), 2),
        "categoria_dominante": str(cat["Categoria"].iloc[0]) if not cat.empty else "-",
        "categoria_pct": round(float(cat["% compras"].iloc[0]), 1) if not cat.empty else 0.0,
        "compras_qtd": int(len(compras)),
    }


TIPOS_LANCAMENTO = ["Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste"]


def _anos_do_quadro(df: pd.DataFrame) -> list[int]:
    if "ano_vencimento" not in df.columns:
        return []
    return sorted([int(y) for y in df["ano_vencimento"].dropna().unique()], reverse=True)


def padrao_ano_mes(df: pd.DataFrame, ano_ref: int, mes_ref: int) -> tuple[int | None, int | None]:
    """Ano e mês que o filtro do cartão abre selecionados.

    Ano: o de referência se há lançamento nele, senão o mais recente dos dados
    (``None`` se não há nenhum). Mês: o de referência se há lançamento nele no
    ano escolhido, senão o último mês com lançamento (o de referência se não
    há nenhum).
    """
    years = _anos_do_quadro(df)
    default_year = ano_ref if ano_ref in years else (years[0] if years else None)

    if default_year is None:
        available_months: list[int] = []
    else:
        available_months = sorted(
            int(m) for m in df.loc[df["ano_vencimento"] == int(default_year), "mes_vencimento"].dropna().unique()
        )
    default_month = mes_ref if mes_ref in available_months else (available_months[-1] if available_months else mes_ref)
    return default_year, default_month


def padrao_filtros_cartao(df: pd.DataFrame, ano_ref: int, mes_ref: int) -> tuple[int | str, int | None]:
    """Ano e mês que os filtros abrem selecionados: ``padrao_ano_mes`` com ``"Todos"`` no lugar de ``None``."""
    ano_padrao, mes_padrao = padrao_ano_mes(df, ano_ref, mes_ref)
    return (ano_padrao if ano_padrao is not None else "Todos"), mes_padrao


def opcoes_filtros_cartao(df: pd.DataFrame) -> dict:
    """Listas que alimentam os seletores do filtro (sem a opção "Todos")."""
    def _valores(coluna: str) -> list[str]:
        if coluna not in df.columns:
            return []
        return sorted(v for v in df[coluna].dropna().unique() if v)

    return {
        "anos": _anos_do_quadro(df),
        "finais": _valores("final_cartao"),
        "categorias": _valores("categoria"),
        "tipos": list(TIPOS_LANCAMENTO),
    }


def insights_cartao(
    df: pd.DataFrame,
    projection_df: pd.DataFrame | None = None,
    escapar=str,
) -> list[tuple[str, str]]:
    """Alertas do filtro atual: lista de (nível, texto), no máximo 5.

    Nível é ``"info"``, ``"warning"`` ou ``"success"``. ``escapar`` é aplicado
    ao nome da categoria e do estabelecimento que entram no texto (a view
    passa o escape de HTML). Quadro vazio devolve ``[]``.
    """
    if df.empty:
        return []

    s = summary_credit_card(df)
    insights = []
    if s["total_compras"] <= 0 and s["total_liquido"] < 0:
        insights.append(("info", "O filtro atual mostra mais abatimentos/pagamentos do que consumo real."))
    if s["categoria_pct"] >= 40:
        insights.append(("warning", f"A categoria {escapar(s['categoria_dominante'])} concentra {s['categoria_pct']:.1f}% das compras reais."))
    if s["tarifas"] > 0:
        insights.append(("warning", f"Foram identificados {fmt_moeda(s['tarifas'])} em tarifas/encargos. Vale conferir anuidade, IOF ou juros."))
    if s["total_compras"] > 0 and s["parceladas_total"] / s["total_compras"] >= 0.30:
        share = s["parceladas_total"] / s["total_compras"] * 100
        insights.append(("warning", f"Compras parceladas representam {share:.1f}% das compras reais do filtro."))

    if projection_df is not None and not projection_df.empty:
        peak = projection_df.sort_values("Valor projetado", ascending=False).iloc[0]
        insights.append(("info", f"Parcelas já contratadas projetam {fmt_moeda(peak['Valor projetado'])} para {peak['Mês']}."))

    recorrentes = prepare_recurring_analysis(df)
    if not recorrentes.empty:
        top = recorrentes.iloc[0]
        insights.append(("info", f"Gasto recorrente detectado: {escapar(top['Estabelecimento'])} aparece em {int(top['Meses'])} mês(es), somando {fmt_moeda(top['Total (R$)'])}."))
    if not insights:
        insights.append(("success", "Nenhum alerta relevante no filtro atual. A fatura está bem segmentada entre consumo, ajustes e parcelas."))

    return insights[:5]


# ── Assinaturas: nomes canônicos por marca ────────────────────────────────────
# A operadora muda o descritor do mesmo serviço entre meses (ex.: "CLAUDE.AI
# SUBSCRIPTION SA" vs "ANTHROPIC* CLAUDE SUB SA"), o que quebra a detecção de
# recorrência por estabelecimento. Este mapa canoniza variantes conhecidas para
# um nome único, e também identifica marcas de assinatura fora da categoria
# "Assinaturas" (ex.: Wellhub, que fica em Saúde).
# (palavra-chave em MAIÚSCULO sem acento) -> nome exibido
SUBSCRIPTION_BRANDS = [
    ("ANTHROPIC", "Claude (Anthropic)"), ("CLAUDE", "Claude (Anthropic)"),
    ("CHATGPT", "OpenAI"), ("OPENAI", "OpenAI"),
    ("IFOOD", "iFood Club"), ("LIVELO", "Clube Livelo"), ("SMILES", "Smiles"),
    ("WELLHUB", "Wellhub"), ("GYMPASS", "Wellhub"),
    ("SUPABASE", "Supabase"), ("BRAPI", "Brapi"), ("JUSBRASIL", "JusBrasil"),
    ("GOOGLE", "Google"), ("SPOTIFY", "Spotify"), ("NETFLIX", "Netflix"),
    ("DISNEY", "Disney+"), ("AMAZON PRIME", "Amazon Prime"), ("PRIME VIDEO", "Prime Video"),
    ("YOUTUBE", "YouTube Premium"), ("NIO FIBRA", "Nio Fibra"), ("MICROSOFT", "Microsoft"),
    ("APPLE", "Apple"), ("ICLOUD", "Apple iCloud"),
]


def subscription_brand(description: object) -> str | None:
    """Nome canônico da assinatura se a descrição casar uma marca conhecida."""
    up = norm_ui_text(description).upper()
    for kw, nome in SUBSCRIPTION_BRANDS:
        if kw in up:
            return nome
    return None


def prepare_subscriptions(df: pd.DataFrame) -> list[dict]:
    """
    Lista consolidada de ASSINATURAS/serviços recorrentes, agrupada por marca
    canônica. Fonte confiável: tudo na categoria 'Assinaturas' (ou no nome antigo
    da fatura, ainda não migrado) MAIS qualquer compra cuja descrição case uma marca de assinatura conhecida
    (ex.: Wellhub, que fica em Saúde). Agrega as linhas de IOF junto do principal.
    """
    if df.empty:
        return []
    compras = df[df["tipo_lancamento"] == "compra"].copy()
    if compras.empty:
        return []
    marca = compras["descricao"].map(subscription_brand)
    eh_assinatura_cat = compras["categoria"].map(nome_unificado) == "Assinaturas"
    # Guarda anti-marketplace: uma compra PARCELADA (installment_total > 1) sem
    # marca de assinatura conhecida quase nunca é assinatura — é compra avulsa
    # que pode ter caído na categoria por engano. Só entra por marca conhecida.
    nao_parcelada = ~compras["is_parcelada"].fillna(False).astype(bool)
    base = compras[(eh_assinatura_cat & nao_parcelada) | marca.notna()].copy()
    if base.empty:
        return []
    base["_marca"] = base["descricao"].map(
        lambda d: subscription_brand(d) or clean_card_description(d))

    # Referência de "atividade": ordinal (ano*12+mês) da fatura MAIS RECENTE entre
    # TODAS as compras do cartão. Uma assinatura é ATIVA se sua última cobrança
    # está na fatura mais recente ou na anterior (gap <= 1). Assim, assinaturas
    # canceladas/pontuais (ex.: um mês só, há vários meses) não são contadas como
    # "em uso" — evita inflar o total mensal atual.
    def _ord(ano, mes) -> int:
        return int(ano) * 12 + int(mes)

    comp_ok = compras.dropna(subset=["ano_vencimento", "mes_vencimento"])
    global_last = int((comp_ok["ano_vencimento"].astype(int) * 12
                       + comp_ok["mes_vencimento"].astype(int)).max()) if not comp_ok.empty else 0

    linhas = []
    for nome, grupo in base.groupby("_marca"):
        g_ok = grupo.dropna(subset=["ano_vencimento", "mes_vencimento"])
        meses = sorted({int(m) for m in grupo["mes_vencimento"].dropna()})
        total = float(grupo["valor_fatura"].sum())
        n_meses = len(meses) or 1
        cat = grupo["categoria"].mode()
        last_ord = int((g_ok["ano_vencimento"].astype(int) * 12
                        + g_ok["mes_vencimento"].astype(int)).max()) if not g_ok.empty else 0
        ativa = bool(global_last and (global_last - last_ord) <= 1)
        ult_ano, ult_mes = (last_ord // 12, last_ord % 12) if last_ord else (0, 0)
        linhas.append({
            "Assinatura": str(nome),
            "Categoria": str(cat.iloc[0]) if not cat.empty else "-",
            "Total (R$)": round(total, 2),
            "Meses": n_meses,
            "Média mensal": round(total / n_meses, 2),
            "Lancamentos": int(len(grupo)),
            "Ativa": ativa,
            "Ultima cobranca": f"{MESES_PT.get(ult_mes, '')}/{ult_ano}" if last_ord else "-",
        })
    # Ativas primeiro, depois por custo mensal.
    linhas.sort(key=lambda x: (not x["Ativa"], -x["Média mensal"]))
    return linhas


def evolucao_compras_serie(df: pd.DataFrame) -> list[dict]:
    """Série [{label, total}] das compras do cartão por mês de vencimento."""
    grp = evolucao_mensal_compras(df)
    return [{"label": str(r["mes_label"]), "total": round(float(r["total"]), 2)}
            for _, r in grp.iterrows()]
