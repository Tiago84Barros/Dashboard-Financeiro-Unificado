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


def test_a_lista_do_estudo_pode_ser_salva_com_nome_proprio():
    linhas = [_linha("AAAA3", 90), _linha("BBBB3", 80)]
    estudo = le.estado_do_estudo(_estado(linhas), {}, set())
    itens = [{"tk": t, "peso": p} for t, p in estudo["pesos"].items()]
    modelo = gravacao.modelo_pesos_iguais(itens, estudo, le.ESTRATEGIA)
    assert modelo["nome"] == "B3 · Lista do estudo · 2027"
    assert modelo["params"]["estrategia"] == "rota_valor_estudo"


def test_textos_dizem_o_tamanho_o_peso_e_os_limites():
    linhas = [_linha("AAAA3", 90), _linha("BBBB3", 80)]
    estudo = le.estado_do_estudo(_estado(linhas), {}, set())
    texto = le.texto_lista(estudo)
    assert "**2**" in texto and "50,0%" in texto
    assert "menos de 20" in texto
    limites = " ".join(le.LIMITES)
    assert "não provada" in limites and "setor" in limites


def test_parte_da_carteira_que_a_tela_forma_hoje():
    from tests.test_portfolio_b3_rota_valor_view import _quadro
    quadro = _quadro()
    res = [{"score_proximo": {str(t): 50.0 for t in quadro["Ticker"]}}]
    estado = rv.formar_hoje(res, quadro, selic=0.1, perfil="p", hoje="2027-05-01")
    lista = le.estado_do_estudo(estado, {}, set())
    assert lista is not None and set(lista["pesos"]) <= set(estado["pesos"])
