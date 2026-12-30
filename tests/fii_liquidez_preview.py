"""Cenários sintéticos da criação de carteira de FIIs.

Nenhum dado real: fundos, administradores, inquilinos e posições são
inventados. Serve ao AppTest e à inspeção visual local
(``streamlit run tests/fii_liquidez_preview.py``).
"""
import time
from contextlib import ExitStack
from unittest.mock import patch

import pandas as pd
import streamlit as st

TIPOS = ("tijolo", "papel", "fof", "hibrido")


def linha_sintetica(i: int, **extra) -> dict:
    linha = {
        "ticker": f"SINT{i:02d}11", "name": f"Fundo Sintético {i}",
        "tipo": TIPOS[i % 4], "sector": f"Segmento {i % 8}",
        "manager": f"Administradora {i % 6}", "history_months": 60,
        "liquidez_diaria": 2e6 + i * 1e3,
        "liquidez_media_12m": 9e6 - i * 1e5,
        "liquidez_origem": "declarada" if i % 5 == 0 else "fita_b3",
        "dy_12m": round(.08 + i * .001, 4), "pvp": .95, "price": 100.0,
    }
    if linha["tipo"] == "tijolo":
        linha["tenants"] = {"Inquilino Sintético": .5, f"Outro {i}": .5}
    linha.update(extra)
    return linha


def linhas_do_cenario(cenario: str) -> pd.DataFrame:
    if cenario == "falha":
        vazio = pd.DataFrame()
        vazio.attrs["load_error"] = "database_unavailable"
        return vazio
    if cenario == "inviavel":
        linhas = [linha_sintetica(i) for i in range(6)]
    elif cenario == "sem_dados":
        # Vitrine antiga (sem a medida de 12 meses) e sem administrador.
        linhas = [{k: v for k, v in linha_sintetica(i, manager=None).items()
                   if k != "liquidez_media_12m"} for i in range(40)]
    else:
        linhas = [linha_sintetica(i) for i in range(40)]
        # Critérios operacionais: um ilíquido e um com pouco histórico.
        linhas.append(linha_sintetica(90, liquidez_media_12m=2e5))
        linhas.append(linha_sintetica(91, history_months=6))
    tabela = pd.DataFrame(linhas)
    tabela.attrs["snapshot_as_of"] = "2026-11-28"
    return tabela


def rendimentos_sinteticos(tickers, inicio, fim) -> pd.DataFrame:
    """Um rendimento por mês para cada fundo pedido, na janela pedida."""
    meses = pd.date_range(inicio, fim, freq="ME")
    return pd.DataFrame([{"ticker": t, "event_date": m, "amount": 0.9}
                         for t in tickers for m in meses],
                        columns=["ticker", "event_date", "amount"])


def _sem_rendimentos(*_args) -> pd.DataFrame:
    vazio = pd.DataFrame()
    vazio.attrs["load_error"] = "query_failed"
    return vazio


def carteira_sintetica(fonte: str = "real") -> dict:
    if fonte == "error":
        return {"data_source": "error", "posicoes": []}
    return {"data_source": fonte, "posicoes": [
        {"ticker": "SINT0011", "classe": "FII", "valor_mercado": 4000.0,
         "cotacao_fonte": "live"},
        # Sem cotação do dia: o valor vem da última foto da corretora.
        {"ticker": "SINT0111", "classe": "FII", "valor_mercado": 100.0,
         "cotacao_fonte": "snapshot", "data_referencia": "2026-11-20"},
        {"ticker": "FORA9911", "classe": "FII", "valor_mercado": 800.0,
         "cotacao_fonte": "live"},
        {"ticker": "ACAO3", "classe": "Ações BR", "valor_mercado": 9000.0,
         "cotacao_fonte": "live"},
    ]}


def render_liquidez_preview(cenario: str = "normal", fonte_carteira: str = "real"):
    import views.fiis as view

    # O teste troca a vitrine entre reruns por aqui, para provar que a lista
    # montada não muda sozinha quando a vitrine muda.
    cenario = st.session_state.get("_teste_cenario_vitrine", cenario)
    st.session_state["_app4_user"] = {
        "id": "11111111-1111-1111-1111-111111111111",
        "expires_at": time.time() + 600,
    }
    with ExitStack() as stack:
        def mocked(target, **kwargs):
            return stack.enter_context(patch(target, **kwargs))

        mocked("views.fiis._mr.load_fii_methodology_inputs",
               return_value=linhas_do_cenario(cenario))
        mocked("views.fiis._mr.load_fii_rendimentos",
               side_effect=_sem_rendimentos if cenario == "sem_rendimentos"
               else rendimentos_sinteticos)
        carteira = carteira_sintetica(fonte_carteira)
        if "_teste_posicoes" in st.session_state:
            carteira["posicoes"] = st.session_state["_teste_posicoes"]
        mocked("core.investimentos.get_carteira", return_value=carteira)
        mocked("core.fii_portfolio_model.load_active_fii_portfolio_model",
               return_value={})
        mocked("views.fiis._render_portfolio_version_history", return_value=None)
        st.markdown(view._CSS, unsafe_allow_html=True)
        st.title("Carteira-modelo · Seleção de FIIs")
        st.caption("VALIDAÇÃO LOCAL — fundos e posições sintéticos.")
        view._tab_carteira(pd.DataFrame())


if __name__ == "__main__":
    st.set_page_config(layout="wide", page_title="FIIs · carteira sintética")
    render_liquidez_preview(st.query_params.get("cenario", "normal"))
