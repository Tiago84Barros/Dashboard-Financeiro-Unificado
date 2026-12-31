"""A lista de até 20 empresas do estudo, tirada da rota de valor."""
from __future__ import annotations

import pandas as pd

from core import b3_carteira_gravacao as gravacao
from core import b3_lista_estudo as le
from core import b3_rota_valor as rv


def _linha(ticker: str, nota: float, margem: float = 0.3, classe: str = "oportunidade") -> dict:
    return {"Ticker": ticker, "classificacao": classe, "valor_score": nota,
            "margem_valor": margem, "forca_solvencia": 0.5, "explicacao": f"motivo {ticker}"}


def _estado(linhas: list[dict]) -> dict:
    nomes = [ln["Ticker"] for ln in linhas if ln["classificacao"] == "oportunidade"]
    return {"safra": 2027, "previa": False, "perfil": "p", "n_universo": 90,
            "pesos": {n: 1 / len(nomes) for n in nomes}, "tabela": pd.DataFrame(linhas)}


def _nomes(estado: dict) -> list[str]:
    return list(rv.tabela_para_exibicao(estado["tabela"])["Ticker"])


def test_pega_as_20_primeiras_na_ordem_da_rota_em_partes_iguais():
    linhas = [_linha(f"A{chr(65 + i)}XX3", 100 - i) for i in range(25)]
    estudo = le.estado_do_estudo(_estado(linhas[::-1]), {}, set())
    assert _nomes(estudo) == [ln["Ticker"] for ln in linhas[:20]]
    assert set(estudo["pesos"].values()) == {1 / 20}
    assert estudo["n_rota"] == 25
    assert estudo["safra"] == 2027


def test_uma_classe_por_empresa_a_mais_negociada_na_posicao_da_primeira():
    linhas = [_linha("AAAA3", 90), _linha("BBBB3", 80), _linha("AAAA4", 70)]
    estudo = le.estado_do_estudo(_estado(linhas), {"AAAA3": 1.0, "AAAA4": 9.0, "BBBB3": 5.0}, set())
    assert list(estudo["pesos"]) == ["AAAA4", "BBBB3"]
    assert estudo["sem_volume"] == []


def test_sem_volume_fica_a_classe_de_maior_nota_e_o_nome_e_dito():
    linhas = [_linha("AAAA3", 90), _linha("AAAA4", 70), _linha("BBBB3", 60)]
    estudo = le.estado_do_estudo(_estado(linhas), {}, set())
    assert list(estudo["pesos"]) == ["AAAA3", "BBBB3"]
    assert estudo["sem_volume"] == ["AAAA3"]
    assert "AAAA3" in le.texto_sem_volume(estudo)


def test_papel_parado_e_quem_nao_e_oportunidade_ficam_fora():
    linhas = [_linha("AAAA3", 90), _linha("BBBB3", 80),
              _linha("CCCC3", 95, classe="armadilha_potencial")]
    estudo = le.estado_do_estudo(_estado(linhas), {}, {"AAAA3.SA"})
    assert list(estudo["pesos"]) == ["BBBB3"]


def test_sem_estado_ou_sem_oportunidade_nao_ha_lista():
    assert le.estado_do_estudo(None, {}, set()) is None
    vazio = {"safra": 2027, "pesos": {},
             "tabela": pd.DataFrame([_linha("AAAA3", 9, classe="sem_margem")])}
    assert le.estado_do_estudo(vazio, {}, set()) is None


def test_a_carteira_da_tela_e_a_lista_de_20_empresas():
    linhas = [_linha(f"A{chr(65 + i)}XX3", 100 - i) for i in range(25)]
    carteira = le.carteira_da_tela(_estado(linhas), {}, set())
    assert carteira["ordem"] == [ln["Ticker"] for ln in linhas[:20]]
    assert len(le.tabela_para_exibicao(carteira)) == 20
    itens = [{"tk": t, "peso": p} for t, p in carteira["pesos"].items()]
    assert gravacao.modelo_pesos_iguais(itens, carteira, "rota_valor")["params"][
        "estrategia"] == "rota_valor"


def test_sem_empresa_aprovada_a_carteira_vem_vazia_e_nao_some():
    """Sem lista formada é uma coisa; lista formada e vazia é outra."""
    assert le.carteira_da_tela(None, {}, set()) is None
    vazia = _estado([_linha("AAAA3", 9, classe="sem_margem"), _linha("BBBB3", 9)])
    carteira = le.carteira_da_tela(vazia, {}, {"BBBB3"})
    assert carteira["ordem"] == [] and carteira["pesos"] == {}
    assert carteira["safra"] == 2027 and carteira["n_universo"] == 90
    assert le.tabela_para_exibicao(carteira).empty


def test_parte_da_carteira_que_a_tela_forma_hoje():
    from tests.test_portfolio_b3_rota_valor_view import _quadro
    quadro = _quadro()
    res = [{"score_proximo": {str(t): 50.0 for t in quadro["Ticker"]}}]
    estado = rv.formar_hoje(res, quadro, selic=0.1, perfil="p", hoje="2027-05-01")
    lista = le.estado_do_estudo(estado, {}, set())
    assert lista is not None and set(lista["pesos"]) <= set(estado["pesos"])


# ── Bancos, seguradoras e holdings (regra "ausente" do estudo de 30/12/2026) ──

_SETORES = pd.DataFrame({"ticker": ["BANK3", "FABR3"],
                         "SETOR": ["Financeiro", "Bens Industriais"]})


def _sem_evidencia(ticker: str, margem: float = 0.5, **muda) -> dict:
    linha = _linha(ticker, float("nan"), margem, classe="sem_evidencia")
    linha.update({"forca_solvencia": float("nan"), "falhas_solvencia": [],
                  "criticos_ausentes": ["P_FCO", "Liquidez_Corrente"], "ROE": 0.15,
                  "n_anos_payout": 8, "n_anos_com_dividendo": 8, "Patrimonio_Negativo": 0.0,
                  "explicacao": "Falta dado crítico"})
    return {**linha, **muda}


def _lista_com(linha: dict, setores=_SETORES) -> list[str]:
    estado = _estado([_linha("AAAA3", 60), linha])
    return le.estado_do_estudo(estado, {}, set(), setores)["ordem"]


def test_banco_barrado_so_por_falta_de_dado_entra_com_a_nota_da_rota():
    from core.b3_value_route import nota_de_valor
    estado = _estado([_linha("AAAA3", 60), _sem_evidencia("BANK3")])
    estudo = le.estado_do_estudo(estado, {}, set(), _SETORES)
    # Folga de solvência sem medida vale 50, como na rota.
    esperada = nota_de_valor(0.5, float("nan"))
    linha = le.tabela_para_exibicao(estudo).set_index("Ticker").loc["BANK3"]
    assert linha["Nota da rota"] == esperada > 60
    assert estudo["ordem"] == ["BANK3", "AAAA3"]
    assert estudo["financeiras"] == ["BANK3"]
    # A rota continua com a contagem dela, e o estado recebido não muda.
    assert estudo["n_rota"] == 1
    assert list(estado["tabela"]["classificacao"]) == ["oportunidade", "sem_evidencia"]


def test_a_explicacao_do_banco_diz_o_que_falta_medir():
    estudo = le.estado_do_estudo(_estado([_sem_evidencia("BANK3")]), {}, set(), _SETORES)
    porque = le.tabela_para_exibicao(estudo)["Por quê"].iloc[0]
    assert "50% acima do preço" in porque and "lucro" in porque
    assert "fluxo de caixa" in porque and "liquidez" in porque
    assert "8 anos com dividendos pagos" in porque
    assert "P_FCO" not in porque


def test_so_entra_financeira_que_cumpre_a_regra_inteira():
    assert "BANK3" in _lista_com(_sem_evidencia("BANK3"))
    for motivo, muda in {
        "falha de solvência": {"falhas_solvencia": ["dívida alta"]},
        "prejuízo": {"ROE": -0.02},
        "sem ROE": {"ROE": float("nan")},
        "poucos anos": {"n_anos_com_dividendo": 4},
        "anos conhecidos, mas sem dividendo": {"n_anos_com_dividendo": 0},
        "sem histórico": {"n_anos_com_dividendo": float("nan")},
        "patrimônio negativo": {"Patrimonio_Negativo": 1.0},
        "sem desconto": {"margem_valor": 0.19},
        "sem valor justo": {"margem_valor": float("nan")},
    }.items():
        assert _lista_com(_sem_evidencia("BANK3", **muda)) == ["AAAA3"], motivo


def test_empresa_de_outro_setor_sem_dado_continua_fora():
    assert _lista_com(_sem_evidencia("FABR3")) == ["AAAA3"]


def test_holding_de_banco_entra_mesmo_sem_o_cadastro_de_setores():
    assert "ITSA4" in _lista_com(_sem_evidencia("ITSA4"), None)
    assert "ITSA4" in _lista_com(_sem_evidencia("ITSA4"), pd.DataFrame())
    assert _lista_com(_sem_evidencia("BANK3"), None) == ["AAAA3"]


def test_diz_quem_entrou_quem_deu_lugar_e_guarda_a_lista_sem_financeiras():
    linhas = [_linha(f"A{chr(65 + i)}XX3", 60 - i) for i in range(20)]
    estudo = le.estado_do_estudo(_estado([*linhas, _sem_evidencia("BANK3")]), {}, set(), _SETORES)
    assert len(estudo["ordem"]) == 20 and "ATXX3" not in estudo["ordem"]
    assert estudo["sem_financeiras"] == [ln["Ticker"] for ln in linhas]
    assert estudo["deram_lugar"] == ["ATXX3"]
    texto = le.texto_financeiras(estudo)
    assert "BANK3" in texto and "ATXX3" in texto


def test_sem_financeira_na_regra_o_texto_diz_isso():
    estudo = le.estado_do_estudo(
        _estado([_linha("AAAA3", 60), _sem_evidencia("BANK3", ROE=-1.0)]), {}, set(), _SETORES)
    assert estudo["financeiras"] == [] and estudo["deram_lugar"] == []
    assert "nenhum banco" in le.texto_financeiras(estudo)


def test_rota_vazia_ainda_da_lista_quando_ha_financeira():
    estudo = le.estado_do_estudo(_estado([_sem_evidencia("BANK3")]), {}, set(), _SETORES)
    assert estudo["ordem"] == ["BANK3"] and estudo["n_rota"] == 0
    assert estudo["sem_financeiras"] == []


def test_o_cuidado_com_banco_so_aparece_quando_ha_banco():
    com = le.carteira_da_tela(_estado([_sem_evidencia("BANK3")]), {}, set(), _SETORES)
    sem = le.carteira_da_tela(_estado([_linha("AAAA3", 60)]), {}, set(), _SETORES)
    assert "dívida" in le.texto_cuidados(com) and "repetir" in le.texto_cuidados(com)
    assert "dívida" not in le.texto_cuidados(sem) and "repetir" in le.texto_cuidados(sem)


def test_nota_de_valor_e_a_mesma_conta_da_rota():
    from core import b3_value_route as R
    from tests.test_portfolio_b3_rota_valor_view import _quadro
    r = R.rank_value_opportunities(_quadro())
    r = r[r["classificacao"] == R.OPORTUNIDADE]
    assert len(r)
    for _, ln in r.iterrows():
        assert R.nota_de_valor(ln["margem_valor"], ln["forca_solvencia"]) == ln["valor_score"]


def test_nomeia_a_financeira_que_passou_e_nao_coube_nas_20_vagas():
    linhas = [_linha(f"A{chr(65 + i)}XX3", 99 - i * 0.1) for i in range(20)]
    bancos = [_sem_evidencia("BANK3"), _sem_evidencia("BANK4")]
    setores = pd.DataFrame({"ticker": ["BANK3", "BANK4"], "SETOR": ["Financeiro"] * 2})
    estudo = le.estado_do_estudo(_estado([*linhas, *bancos]), {"BANK4": 9e6}, set(), setores)
    assert estudo["financeiras"] == []
    # uma por empresa, a mais negociada, como na lista
    assert estudo["financeiras_fora"] == ["BANK4"]
    texto = le.texto_financeiras(estudo)
    assert "nenhum banco" in texto and "nota menor" in texto and "BANK4" in texto
    parado = le.estado_do_estudo(_estado([*linhas, *bancos]), {}, {"BANK3", "BANK4"}, setores)
    assert parado["financeiras_fora"] == []
