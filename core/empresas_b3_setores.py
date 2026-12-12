"""Aba 🏢 Empresas por Setor da B3: filtro de ações, logos e textos.

Regra única da tela Empresas B3 do Streamlit (``views/empresas_b3.py``) e da
API da web (``api/empresas_b3_payload.py``). A grade por setor em si sai de
``core.empresas_por_setor``, a mesma das Empresas Americanas.
"""
from __future__ import annotations

import re

import pandas as pd

#: Logos das empresas da B3 (público, sem autenticação).
CDN_LOGOS = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"

#: Grupo das empresas sem setor na taxonomia da B3.
ROTULO_SEM_SETOR_B3 = "Sem classificação setorial B3"

# Variável que realmente resolve a conexão desde o cutover de 2026-07;
# `SUPABASE_DB_URL_B3` só alimenta o fallback legado de `core/b3_db.py`.
VAR_CONEXAO = (
    "`SUPABASE_UNIFICADO_URL` (ou `DATABASE_URL` / `SUPABASE_DB_URL`) "
    "no `.env` ou nos secrets do Streamlit Cloud"
)

#: Cabeçalho da tela quando o cadastro de setores não tem nenhuma ação.
AVISO_CADASTRO_VAZIO = ("Cadastro de setores vazio — o app não conseguiu ler o banco. "
                        "Confira " + VAR_CONEXAO + ".")
#: Cabeçalho da tela quando os setores vieram da fonte legada.
AVISO_TAXONOMIA_LEGADA = (
    "Taxonomia setorial via fonte legada (`public.setores`, banco "
    "resolvido separadamente do restante do app) — a fonte primária "
    "(`market.*`) falhou ou está vazia. Classificação de setor/subsetor "
    "pode divergir/estar desatualizada em relação às demais telas.")
#: Aba vazia: o que a aba mostra no lugar da grade.
INFO_INDISPONIVEL = "Esta análise não está disponível no momento."
#: Aba vazia: o aviso que acompanha ``INFO_INDISPONIVEL``.
AVISO_CADASTRO_VAZIO_ABA = ("O cadastro de setores voltou vazio — o app não conseguiu ler o "
                            "banco. Confira " + VAR_CONEXAO + ".")
#: Cadastro com linhas, mas nenhuma ação depois do filtro.
SEM_ACOES = "Nenhuma ação encontrada na lista de setores."

_CODIGO_B3 = re.compile(r"[A-Z0-9]{4}\d{1,2}")
_SUFIXO = re.compile(r"(\d+)$")


def logo_url(ticker: str) -> str:
    """Endereço do logo da empresa no CDN de ícones da B3."""
    tk = str(ticker).strip().upper().replace(".SA", "")
    return f"{CDN_LOGOS}/{tk}.png"


def eh_acao(ticker: str, nome: str = "") -> bool:
    """
    True só para AÇÕES (ON/PN/units de empresas); filtra FIIs, ETFs, BDRs e
    subscrições do card. Critério por sufixo do ticker B3:
      3/4/5/6/7/8 → ON/PN/PNA/PNB/PNC/PND (ação);
      11          → unit: ação só se tiver nome real (senão é FII/ETF);
      demais (34/35/32, 3511, 211, 12…) → BDR/subscrição/outro → não-ação.
    """
    ticker_norm = str(ticker).strip().upper().replace(".SA", "")
    # Código padrão B3: raiz de quatro caracteres alfanuméricos + classe.
    # Evita resíduos corrompidos do legado como "C3" e "K3".
    if not _CODIGO_B3.fullmatch(ticker_norm):
        return False
    m = _SUFIXO.search(ticker_norm)
    if not m:
        return False
    num = m.group(1)
    if num in {"3", "4", "5", "6", "7", "8"}:
        return True
    if num == "11":
        n = str(nome or "").strip()
        return n != "" and n.upper() != str(ticker).strip().upper()
    return False


def so_acoes(df_set: pd.DataFrame) -> pd.DataFrame:
    """Mantém só ações no card de Empresas B3 (remove FIIs/ETFs/BDRs)."""
    if df_set.empty or "ticker" not in df_set.columns:
        return df_set
    mask = df_set.apply(
        lambda r: eh_acao(r["ticker"], r.get("nome_empresa", "")), axis=1)
    return df_set[mask].reset_index(drop=True)


def aviso_do_cadastro(df_acoes: pd.DataFrame, fallback_legado: bool) -> str | None:
    """Aviso do cabeçalho sobre o cadastro, já filtrado por :func:`so_acoes`."""
    if df_acoes.empty:
        return AVISO_CADASTRO_VAZIO
    if fallback_legado:
        return AVISO_TAXONOMIA_LEGADA
    return None
