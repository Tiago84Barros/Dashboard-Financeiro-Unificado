"""Núcleo da Correlação entre ativos (etapa 4c): a conta saiu da view igual.

As funções ``_antiga_*`` são cópias literais do código de
views/investimentos.py antes da extração (``_corr_pairs``, ``_legenda_par`` e
o render da seção, sem Streamlit). Dado sintético.
"""
from __future__ import annotations

import pandas as pd
import pytest

from core import investimentos_correlacao as nc
from core.correlation_analysis import (
    JANELA_CORR_MESES,
    MIN_CORR_MONTHS,
    classificar_correlacao,
    correlacao_media_ponderada,
    intervalo_confianca_correlacao,
)

# ── Cópias literais do código antigo de views/investimentos.py ──────────────

_COR_POSITIVO = "#00C896"
_COR_NEGATIVO = "#FC5C7D"
_COR_INFO     = "#4A9EFF"
_COR_ALERTA   = "#F6C90E"
_COR_NEUTRO   = "#9CA3AF"
_TOM = {_COR_INFO: "info", _COR_NEUTRO: "neutro", _COR_NEGATIVO: "negativo",
        _COR_ALERTA: "alerta", _COR_POSITIVO: "positivo"}


def _antiga_corr_pairs(corr: pd.DataFrame, overlap: pd.DataFrame | None = None) -> pd.DataFrame:
    """Lista pares com direção, cobertura e incerteza da correlação."""
    if corr.empty:
        return pd.DataFrame()

    rows = []
    cols = list(corr.columns)
    for i, ativo_a in enumerate(cols):
        for ativo_b in cols[i + 1:]:
            val = corr.loc[ativo_a, ativo_b]
            if pd.isna(val):
                continue
            abs_val = abs(float(val))
            observacoes = (
                int(overlap.loc[ativo_a, ativo_b])
                if overlap is not None
                and ativo_a in overlap.index
                and ativo_b in overlap.columns
                else None
            )
            ic = (
                intervalo_confianca_correlacao(float(val), observacoes)
                if observacoes is not None
                else None
            )
            rows.append({
                "Par": f"{ativo_a} x {ativo_b}",
                "Correlação": float(val),
                "|Correlação|": abs_val,
                "Observações": observacoes,
                "Intervalo 95%": f"{ic[0]:.2f} a {ic[1]:.2f}" if ic is not None else "—",
                "Leitura": classificar_correlacao(float(val)),
            })
    return pd.DataFrame(rows).sort_values("|Correlação|", ascending=False)


def _antiga_legenda_par(row) -> tuple[str, bool]:
    if row is None:
        return "", False
    par = str(row["Par"])
    n = row.get("Observações")
    if n is None or pd.isna(n):
        return par, False
    n = int(n)
    ic = intervalo_confianca_correlacao(float(row["Correlação"]), n)
    if ic is None:
        return f"{par} · {n} meses", False
    incerto = ic[0] < 0 < ic[1]
    texto = f"{par} · {n} meses · intervalo 95% {ic[0]:.2f} a {ic[1]:.2f}"
    if incerto:
        texto += " — não distinguível de independência"
    return texto, incerto


def _antiga_secao(corr_data: dict) -> dict:
    """O que o render antigo calculava, no formato de ``secao``."""
    vazio = {"vazio": True, "kpis": [], "detalhe_ic": None, "grupos": [],
             "aviso_fora": None, "legenda_janela": None, "metodologia": None,
             "aviso_sem_cambio": None}
    corr = corr_data.get("corr", pd.DataFrame())
    overlap = corr_data.get("overlap", pd.DataFrame())
    if corr.empty:
        return vazio
    out = {"vazio": False, "kpis": [], "detalhe_ic": None, "grupos": [],
           "aviso_fora": None, "aviso_sem_cambio": None}
    pares = _antiga_corr_pairs(corr, overlap)
    if not pares.empty:
        positivas = pares[pares["Correlação"] > 0].sort_values("Correlação", ascending=False)
        inversas = pares[pares["Correlação"] < 0].sort_values("Correlação")
        independentes = pares.sort_values("|Correlação|")
        dependencia_ponderada = correlacao_media_ponderada(
            corr,
            corr_data.get("weights", {}),
        )
        maior_positiva = positivas.iloc[0] if not positivas.empty else None
        maior_inversa = inversas.iloc[0] if not inversas.empty else None
        sub_pos, pos_incerta = _antiga_legenda_par(maior_positiva)
        sub_inv, inv_incerta = _antiga_legenda_par(maior_inversa)
        out["kpis"] = [
            {"id": "dependencia", "titulo": "Dependência ponderada",
             "valor": dependencia_ponderada,
             "detalhe": "Média de |corr.| ponderada pelos pesos; diagnóstico, não nota",
             "tom": _TOM[_COR_INFO]},
            {"id": "maior_positiva", "titulo": "Maior positiva",
             "valor": maior_positiva["Correlação"] if maior_positiva is not None else None,
             "detalhe": sub_pos or "Nenhum par positivo",
             "tom": _TOM[_COR_NEUTRO if pos_incerta
                         else (_COR_NEGATIVO if maior_positiva is not None
                               and maior_positiva["Correlação"] >= 0.70 else _COR_ALERTA)]},
            {"id": "inversa_mais_forte", "titulo": "Inversa mais forte",
             "valor": maior_inversa["Correlação"] if maior_inversa is not None else None,
             "detalhe": sub_inv or "Nenhum par inverso",
             "tom": _TOM[_COR_NEUTRO if inv_incerta or maior_inversa is None
                         else _COR_POSITIVO]},
        ]
        n_incertos = 0
        for _, _r in pares.iterrows():
            _, _inc = _antiga_legenda_par(_r)
            n_incertos += int(_inc)
        if n_incertos:
            out["detalhe_ic"] = (
                f"{n_incertos} de {len(pares)} pares têm IC 95% cruzando "
                "zero: a correlação medida não é distinguível de "
                "independência, e a proteção que ela sugere pode não "
                "existir. Janela curta infla |correlação|, então o par de "
                "menos histórico tende a vencer o destaque."
            )
        colunas_pares = ["Par", "Correlação", "Observações", "Intervalo 95%", "Leitura"]
        out["grupos"] = [
            {"id": gid, "rotulo": rot, "tabela": df[colunas_pares].head(8)}
            for gid, rot, df in (("positivas", "Positivas", positivas),
                                 ("inversas", "Inversas", inversas),
                                 ("independentes", "Independentes", independentes))
        ]
    pulados = corr_data.get("skipped", [])
    if pulados:
        out["aviso_fora"] = (
            "Fora da matriz de correlação: " + ", ".join(pulados[:12]) +
            ("..." if len(pulados) > 12 else "") +
            ". Normalmente são renda fixa privada, Tesouro com histórico curto de PU "
            "ou ativos sem série de preços comparável."
        )
    obs_validas = [int(v) for v in pares.get("Observações", []) if pd.notna(v)]
    faixa_obs = (
        f"{min(obs_validas)}–{max(obs_validas)} observações sobrepostas por par"
        if obs_validas else "cobertura não disponível"
    )
    pesos = corr_data.get("weights", {})
    total_carteira = float(corr_data.get("portfolio_market_total") or 0.0)
    valor_coberto = sum(float(pesos.get(str(tk), 0.0) or 0.0) for tk in corr.columns)
    cobertura_peso = valor_coberto / total_carteira * 100 if total_carteira > 0 else None
    convertidos = corr_data.get("converted", [])
    sem_cambio = corr_data.get("missing_fx", [])
    jan = corr_data.get("janela_meses", JANELA_CORR_MESES)
    medido = corr_data.get("periodo_medido")
    janela_txt = (f"janela comum: últimos {jan} meses" if jan
                  else "janela: histórico completo")
    if medido:
        janela_txt += (f" ({medido[0]:%m/%Y} a {medido[1]:%m/%Y})")
    out["legenda_janela"] = "Correlação de Pearson sobre retornos mensais; " + janela_txt + "."
    out["metodologia"] = (
        f"Correlação de Pearson sobre retornos mensais ({corr_data.get('return_kind', 'preço')}); "
        f"{janela_txt}; "
        f"fonte: {corr_data.get('source', 'não identificada')}; moeda-base: "
        f"{corr_data.get('base_currency', 'não identificada')}; {faixa_obs}; mínimo exigido: "
        f"{corr_data.get('min_obs', MIN_CORR_MONTHS)} meses"
        + (f"; cobertura: {cobertura_peso:.1f}% do valor da carteira" if cobertura_peso is not None else "")
        + (f"; convertidos por {corr_data.get('fx_source')}: {', '.join(convertidos)}" if convertidos else "")
        + (f"; sem câmbio histórico e fora da matriz: {', '.join(sem_cambio)}" if sem_cambio else "")
        + ". Pares insuficientes não são exibidos; os intervalos de 95% são aproximações de Fisher."
    )
    if sem_cambio:
        out["aviso_sem_cambio"] = ("Sem câmbio histórico e fora da matriz de correlação: "
                                   + ", ".join(sem_cambio) + ".")
    return out


# ── dados sintéticos ────────────────────────────────────────────────────────

_ATIVOS = ["AAAA3", "BBBB4", "CCCC11", "DDDD3", "TIPCA2029"]


def _matriz(valores: dict[tuple[str, str], float], ativos=_ATIVOS, diag=1.0) -> pd.DataFrame:
    m = pd.DataFrame(float("nan"), index=ativos, columns=ativos)
    for a in ativos:
        m.loc[a, a] = diag
    for (a, b), v in valores.items():
        m.loc[a, b] = m.loc[b, a] = v
    return m


def _corr_5x5() -> pd.DataFrame:
    return _matriz({
        ("AAAA3", "BBBB4"): 0.80, ("AAAA3", "CCCC11"): 0.30, ("AAAA3", "DDDD3"): -0.325,
        ("AAAA3", "TIPCA2029"): 0.10, ("BBBB4", "CCCC11"): 0.55, ("BBBB4", "DDDD3"): -0.60,
        ("BBBB4", "TIPCA2029"): 0.05, ("CCCC11", "DDDD3"): 0.20, ("CCCC11", "TIPCA2029"): -0.15,
        ("DDDD3", "TIPCA2029"): 0.40,
    })


def _overlap_5x5() -> pd.DataFrame:
    return _matriz({
        ("AAAA3", "BBBB4"): 60, ("AAAA3", "CCCC11"): 40, ("AAAA3", "DDDD3"): 26,
        ("AAAA3", "TIPCA2029"): 3, ("BBBB4", "CCCC11"): 60, ("BBBB4", "DDDD3"): 60,
        ("BBBB4", "TIPCA2029"): 30, ("CCCC11", "DDDD3"): 24, ("CCCC11", "TIPCA2029"): 30,
        ("DDDD3", "TIPCA2029"): 36,
    }, diag=60)


def _comparar_secao(nova: dict, antiga: dict) -> None:
    assert nova["vazio"] == antiga["vazio"]
    assert len(nova["kpis"]) == len(antiga["kpis"])
    for kn, ka in zip(nova["kpis"], antiga["kpis"]):
        assert {k: kn[k] for k in ("id", "titulo", "detalhe", "tom")} == \
               {k: ka[k] for k in ("id", "titulo", "detalhe", "tom")}
        if ka["valor"] is None:
            assert kn["valor"] is None
        else:
            assert kn["valor"] == pytest.approx(float(ka["valor"]))
            assert f"{kn['valor']:.2f}" == f"{ka['valor']:.2f}"
    for chave in ("detalhe_ic", "aviso_fora", "legenda_janela", "metodologia", "aviso_sem_cambio"):
        assert nova[chave] == antiga[chave], chave
    assert [g["id"] for g in nova["grupos"]] == [g["id"] for g in antiga["grupos"]]
    for gn, ga in zip(nova["grupos"], antiga["grupos"]):
        assert gn["rotulo"] == ga["rotulo"]
        tab = ga["tabela"]
        assert len(gn["pares"]) == len(tab)
        for linha, (_, row) in zip(gn["pares"], tab.iterrows()):
            assert linha["par"] == row["Par"]
            assert linha["correlacao"] == pytest.approx(row["Correlação"])
            obs = row["Observações"]
            assert linha["observacoes"] == (None if obs is None or pd.isna(obs) else int(obs))
            assert linha["intervalo"] == row["Intervalo 95%"]
            assert linha["leitura"] == row["Leitura"]


# ── 1 e 2: tabela de pares ──────────────────────────────────────────────────

def test_tabela_pares_igual_a_antiga_com_e_sem_overlap():
    corr, overlap = _corr_5x5(), _overlap_5x5()
    nova = nc.tabela_pares(corr, overlap)
    pd.testing.assert_frame_equal(nova, _antiga_corr_pairs(corr, overlap))
    assert (nova.loc[nova["Par"] == "AAAA3 x TIPCA2029", "Intervalo 95%"] == "—").all()
    pd.testing.assert_frame_equal(nc.tabela_pares(corr), _antiga_corr_pairs(corr))


def test_tabela_pares_sem_par_valido_devolve_vazio():
    corr = _matriz({}, ativos=["AAAA3", "BBBB4", "CCCC11"])
    with pytest.raises(KeyError):
        _antiga_corr_pairs(corr)
    pares = nc.tabela_pares(corr)
    assert pares.empty
    assert list(pares.columns) == ["Par", "Correlação", "|Correlação|", "Observações",
                                   "Intervalo 95%", "Leitura"]


# ── 3 e 4: legenda do cartão ────────────────────────────────────────────────

@pytest.mark.parametrize("row", [
    None,
    pd.Series({"Par": "AAAA3 x BBBB4", "Correlação": 0.5, "Observações": None}),
    pd.Series({"Par": "AAAA3 x BBBB4", "Correlação": 0.5, "Observações": 3}),
    pd.Series({"Par": "AAAA3 x DDDD3", "Correlação": -0.325, "Observações": 26}),
    pd.Series({"Par": "AAAA3 x BBBB4", "Correlação": 0.80, "Observações": 60}),
])
def test_legenda_par_igual_a_antiga(row):
    assert nc.legenda_par(row) == _antiga_legenda_par(row)


def test_legenda_par_com_virgula_troca_so_o_separador():
    row = pd.Series({"Par": "AAAA3 x DDDD3", "Correlação": -0.325, "Observações": 26})
    texto, incerto = nc.legenda_par(row, decimal=",")
    assert incerto is True
    assert texto == ("AAAA3 x DDDD3 · 26 meses · intervalo 95% -0,63 a 0,07"
                     " — não distinguível de independência")
    assert texto.replace(",", ".") == _antiga_legenda_par(row)[0]


# ── 5 e 6: a seção inteira ──────────────────────────────────────────────────

def _dados_carteira() -> dict:
    return {
        "corr": _corr_5x5(),
        "overlap": _overlap_5x5(),
        "weights": {"AAAA3": 300.0, "BBBB4": 200.0, "CCCC11": 100.0, "DDDD3": 100.0,
                    "TIPCA2029": 100.0},
        "portfolio_market_total": 1000.0,
        "skipped": [f"ZZZ{i:02d}" for i in range(13)],
        "converted": ["EEEE"],
        "missing_fx": ["FFFF"],
        "fx_source": "yfinance: USDBRL=X",
        "source": "yfinance",
        "return_kind": "retorno de preço ajustado em BRL",
        "base_currency": "BRL",
        "min_obs": 24,
        "janela_meses": 60,
        "periodo_medido": (pd.Timestamp("2021-01-31"), pd.Timestamp("2025-12-31")),
    }


def test_secao_igual_a_antiga_carteira_completa():
    dados = _dados_carteira()
    nova = nc.secao(dados)
    _comparar_secao(nova, _antiga_secao(dados))
    assert nova["aviso_fora"].count("ZZZ") == 12 and "..." in nova["aviso_fora"]
    assert "(01/2021 a 12/2025)" in nova["legenda_janela"]
    assert nova["detalhe_ic"] is not None


def test_secao_igual_a_antiga_so_positivas():
    ativos = ["AAAA3", "BBBB4", "CCCC11"]
    dados = {
        "corr": _matriz({("AAAA3", "BBBB4"): 0.80, ("AAAA3", "CCCC11"): 0.30,
                         ("BBBB4", "CCCC11"): 0.50}, ativos=ativos),
        "overlap": _matriz({("AAAA3", "BBBB4"): 60, ("AAAA3", "CCCC11"): 60,
                            ("BBBB4", "CCCC11"): 60}, ativos=ativos, diag=60),
        "weights": {"AAAA3": 100.0, "BBBB4": 100.0, "CCCC11": 100.0},
        "portfolio_market_total": 300.0,
    }
    nova = nc.secao(dados)
    _comparar_secao(nova, _antiga_secao(dados))
    pos, inv = nova["kpis"][1], nova["kpis"][2]
    assert pos["tom"] == "negativo"
    assert inv == {"id": "inversa_mais_forte", "titulo": "Inversa mais forte", "valor": None,
                   "detalhe": "Nenhum par inverso", "tom": "neutro"}


def test_secao_igual_a_antiga_sem_matriz():
    dados = {"corr": pd.DataFrame(), "returns": pd.DataFrame(), "symbols_ok": [],
             "skipped": ["AAAA3"]}
    nova = nc.secao(dados)
    assert nova == _antiga_secao(dados)
    assert nova["vazio"] is True


def test_secao_com_virgula():
    ativos = ["AAAA3", "BBBB4"]
    dados = {
        "corr": _matriz({("AAAA3", "BBBB4"): 0.29}, ativos=ativos),
        "overlap": _matriz({("AAAA3", "BBBB4"): 120}, ativos=ativos, diag=120),
        "weights": {"AAAA3": 400.0, "BBBB4": 225.0},
        "portfolio_market_total": 1000.0,
    }
    s = nc.secao(dados, decimal=",")
    assert "cobertura: 62,5% do valor da carteira" in s["metodologia"]
    assert s["grupos"][0]["pares"][0]["intervalo"] == "0,12 a 0,45"
    assert "intervalo 95% 0,12 a 0,45" in s["kpis"][1]["detalhe"]
    # O padrão segue com ponto, como na tela Streamlit.
    assert "cobertura: 62.5% do valor da carteira" in nc.secao(dados)["metodologia"]


def test_aviso_sem_cambio_da_view_e_o_mesmo_do_nucleo():
    # A view mantém a linha do aviso_lacuna (a guarda de lacunas lê a linha);
    # o texto tem de continuar igual ao que o núcleo entrega à web.
    from pathlib import Path
    fonte = (Path(__file__).resolve().parents[1] / "views" / "investimentos.py"
             ).read_text(encoding="utf-8")
    prefixo = "Sem câmbio histórico e fora da matriz de correlação: "
    assert f'aviso_lacuna("{prefixo}"' in fonte
    assert nc.secao(_dados_carteira())["aviso_sem_cambio"] == prefixo + "FFFF."


# ── 7: escalas do mapa de calor ─────────────────────────────────────────────

def test_escalas_correlacao_devolve_as_duas():
    from design import tema_canvas as tc

    escalas = tc.escalas_correlacao()
    assert set(escalas) == {"claro", "escuro"}
    for nome, lista in (("claro", tc._ESCALA_CORR_CLARA), ("escuro", tc._ESCALA_CORR_ESCURA)):
        assert len(escalas[nome]) == 5
        assert escalas[nome][0][0] == 0.0 and escalas[nome][-1][0] == 1.0
        assert escalas[nome] == lista
        assert escalas[nome] is not lista
