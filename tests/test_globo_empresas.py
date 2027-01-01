"""Localizações do globo: nunca inventar lugar, nunca usar registro legal."""
import gzip
import json

import pytest

from api import globo_payload
from scripts.gerar_globo_empresas import (
    conferir,
    endereco_comercial,
    estados_do_fundo,
    locais_do_relatorio,
    montar_mercado,
    normalizar,
    pais_guardado,
)
from scripts.globo_lugares import LUGARES_SEC, LUGARES_UF


def test_endereco_comercial_ignora_incorporacao():
    resposta = {"stateOfIncorporation": "DE", "addresses": {"business": {"stateOrCountry": "IL"}}}
    assert endereco_comercial(resposta) == "IL"
    assert endereco_comercial({"stateOfIncorporation": "DE", "addresses": {"mailing": {"stateOrCountry": "DE"}}}) is None
    assert endereco_comercial({"addresses": {"business": {"stateOrCountry": None, "countryCode": "M0"}}}) == "M0"
    assert endereco_comercial({}) is None


def test_atualizacao_posterior_nao_transforma_registro_legal_em_sede():
    """`updated_at` muda em qualquer UPDATE; só a data de criação identifica o lote."""
    lote = {"country": "DE", "criada": "2026-12-11"}
    for dia in ("2026-12-11", "2026-12-24"):
        assert pais_guardado({**lote, "dia": dia}) is None
    assert pais_guardado({"country": "DE", "criada": "2027-01-05", "dia": "2027-01-05"}) is None
    assert pais_guardado({"country": "ca", "criada": "2026-07-18", "dia": "2026-12-11"}) == "CA"
    assert pais_guardado({"country": None, "criada": "2026-07-18", "dia": "2026-12-01"}) is None


def _cvm(uf, peso, dia="2026-09-30", publicado="2026-11-14", total=None):
    return {"uf": uf, "peso": peso, "dia": dia, "publicado": publicado, "total": total}


def _lista(uf, n=1, fonte="a", dia="2026-07-16"):
    return [{"uf": uf, "fonte": fonte, "dia": dia}] * n


def test_fundo_aparece_em_todos_os_estados_com_a_parte_de_cada_um():
    estados, detalhe = estados_do_fundo([_cvm("SP", 0.3), _cvm("MT", 0.7)], [], hoje="2027-01-01")
    assert estados == [("MT", 0.7), ("SP", 0.3)]
    assert detalhe == "Parte na renda do fundo (ou no valor investido, se falta a renda), informe de 09/2026"


def test_parte_sem_estado_informado_nao_e_repartida_entre_os_conhecidos():
    """O armazém guarda os pesos somando 1; ``total`` diz quanto do fundo eles são."""
    estados, detalhe = estados_do_fundo([_cvm("SP", 0.75, total=0.56), _cvm("MG", 0.25, total=0.56)], [], hoje="2027-01-01")
    assert [(uf, round(p, 4)) for uf, p in estados] == [("SP", 0.42), ("MG", 0.14)]
    assert detalhe.endswith("informe de 09/2026. Sem estado informado: 44%")


def test_soma_acima_do_todo_so_vale_como_proporcao():
    estados, detalhe = estados_do_fundo([_cvm("SP", 0.5, total=8.9), _cvm("MG", 0.5, total=8.9)], [], hoje="2027-01-01")
    assert estados == [("MG", 0.5), ("SP", 0.5)] and "Sem estado" not in detalhe


def test_informe_que_localiza_menos_da_metade_cede_a_lista():
    informe = [_cvm("RS", 1.0, total=0.02)]
    estados, detalhe = estados_do_fundo(informe, _lista("SP", 3) + _lista("BA"), hoje="2027-01-01")
    assert estados == [("SP", 0.75), ("BA", 0.25), ("RS", None)]
    assert detalhe == "Parte no número de imóveis, lista de 07/2026"
    sem_lista, detalhe = estados_do_fundo(informe, _lista(None, 4), hoje="2027-01-01")
    assert sem_lista == [("RS", 0.02)] and detalhe.endswith("Sem estado informado: 98%")


def test_vale_o_informe_mais_recente_e_a_sua_ultima_versao():
    linhas = [_cvm("RJ", 1.0, dia="2026-06-30"), _cvm("SP", 0.9, publicado="2026-11-14"),
              _cvm("MG", 0.1, publicado="2026-11-14"), _cvm("SP", 1.0, publicado="2026-12-20")]
    assert estados_do_fundo(linhas, [], hoje="2027-01-01")[0] == [("SP", 1.0)]


def test_lista_de_imoveis_mais_nova_acrescenta_estado_sem_inventar_a_parte():
    linhas = [_cvm("SP", 0.6, dia="2025-12-31"), _cvm("MG", 0.4, dia="2025-12-31")]
    estados, _ = estados_do_fundo(linhas, _lista("RJ", 3) + _lista("SP", 2), hoje="2027-01-01")
    assert estados == [("SP", 0.6), ("MG", 0.4), ("RJ", None)]
    # Informe mais novo que a lista: o estado que sumiu pode ter sido vendido.
    recente = [_cvm("SP", 0.6), _cvm("MG", 0.4)]
    assert estados_do_fundo(recente, _lista("RJ", 3), hoje="2027-01-01")[0] == [("SP", 0.6), ("MG", 0.4)]


def test_sem_informe_recente_vale_a_lista_contada_por_imovel():
    lista = _lista("SP", 3) + _lista("RJ") + _lista("RJ", 2, fonte="b") + _lista(None, 5) + _lista("XX")
    estados, detalhe = estados_do_fundo([_cvm("BA", 1.0, dia="2021-09-30")], lista, hoje="2027-01-01")
    assert estados == [("SP", 0.3), ("RJ", 0.1)]
    assert detalhe == "Parte no número de imóveis, lista de 07/2026. Sem estado informado: 60%"


def test_informe_antigo_so_vale_sem_lista_e_diz_a_data():
    estados, detalhe = estados_do_fundo([_cvm("BA", 1.0, dia="2021-09-30")], [], hoje="2027-01-01")
    assert estados == [("BA", 1.0)] and detalhe.endswith("09/2021")
    assert estados_do_fundo([], _lista(None, 3), hoje="2027-01-01") is None
    assert estados_do_fundo([_cvm("XX", 1.0), _cvm("SP", 0.0)], [], hoje="2027-01-01") is None


def test_montar_mercado_guarda_todos_os_estados_do_fundo():
    x, y = ("X", 1.0, 2.0), ("Y", 3.0, 4.0)
    m = montar_mercado("teste", [
        {"tickers": ["AAA11"], "nome": "A", "setor": "S", "lugar": x, "detalhe": "d", "locais": [(x, 0.66667), (y, None)]},
        {"tickers": ["BBB11"], "nome": "B", "setor": "S", "lugar": y, "detalhe": None, "locais": [(y, 1.0)]},
    ])
    assert m["empresas"] == [["AAA11", "A", 0, 0, "d", [[0, 0.667], [1, None]]], ["BBB11", "B", 0, 1, "", [[1, 1]]]]
    conferir({"fiis": m})


def test_sem_lugar_nao_ganha_ponto():
    m = montar_mercado("teste", [
        {"tickers": ["AAA3", "AAA4"], "nome": "A", "setor": "S", "lugar": ("X", 1.0, 2.0)},
        {"tickers": ["BBB3"], "nome": "B", "setor": "", "lugar": ("X", 1.0, 2.0)},
        {"tickers": ["CCC3"], "nome": "C", "setor": "S", "lugar": None},
    ])
    assert m["empresas"] == [["AAA3 AAA4", "A", 0, 0], ["BBB3", "B", -1, 0]]
    assert m["lugares"] == [["X", 1.0, 2.0]]
    assert m["sem_lugar"] == ["CCC3"]


def test_normalizar_municipio():
    assert normalizar(" São Paulo ") == normalizar("SAO PAULO")
    assert normalizar("Mogi-Mirim") == "MOGI MIRIM"


@pytest.mark.parametrize("lugares", [LUGARES_SEC, LUGARES_UF])
def test_lugares_tem_coordenada_valida(lugares):
    assert all(nome and -90 <= lat <= 90 and -180 <= lon <= 180 for nome, lat, lon in lugares.values())


def _mercado(**muda) -> dict:
    return {"fonte": "teste", "lugares": [["Lugar X", 1.0, 2.0], ["Delaware", 3.0, 4.0]], "setores": ["S"],
            "empresas": [["AAA3 AAA4", "A", 0, 0], ["BBB3", "B", -1, 0]], "sem_lugar": ["CCC3"], **muda}


def test_arquivo_coerente_e_aceito_e_servido(tmp_path, monkeypatch):
    mercados = {"eua": _mercado(), "b3": _mercado(), "fiis": _mercado()}
    conferir(mercados)
    arquivo = tmp_path / "globo.json.gz"
    arquivo.write_bytes(gzip.compress(json.dumps({"gerado_em": "2026-01-01", "mercados": mercados}).encode()))
    monkeypatch.setattr(globo_payload, "ARQUIVO", arquivo)
    for mercado in mercados:
        dado = globo_payload.montar_globo(mercado)
        assert dado["disponivel"] and dado["empresas"] == _mercado()["empresas"]


@pytest.mark.parametrize("muda", [
    {"empresas": []},
    {"empresas": [["AAA3", "A", 0, 9]]},
    {"empresas": [["AAA3", "A", 7, 0]]},
    {"empresas": [["AAA3", "", 0, 0]]},
    {"empresas": [["AAA3", "A", 0, 0], ["AAA3", "B", 0, 0]]},
    {"sem_lugar": ["BBB3"]},
    {"empresas": [["AAA3", "A", 0, 0, "", [[9, 1.0]]]]},
    {"empresas": [["AAA3", "A", 0, 0, "", [[1, 1.0]]]]},
    {"empresas": [["AAA3", "A", 0, 0, "", [[0, 0.5], [0, 0.5]]]]},
    {"empresas": [["AAA3", "A", 0, 0, "", [[0, 0.9], [1, 0.9]]]]},
    {"empresas": [["AAA3", "A", 0, 0, "", []]]},
])
def test_arquivo_incoerente_nao_e_publicado(muda):
    with pytest.raises(ValueError):
        conferir({"b3": _mercado(**muda)})


def test_registro_legal_no_lugar_da_sede_nao_e_publicado():
    """Delaware lidera em registro legal, nunca em sede; na B3 o teto não vale."""
    empresas = [[f"T{i}", f"Empresa {i}", 0, 1 if i < 3 else 0] for i in range(100)]
    with pytest.raises(ValueError, match="Delaware"):
        conferir({"eua": _mercado(empresas=empresas)})
    conferir({"b3": _mercado(empresas=empresas)})
    conferir({"eua": _mercado(empresas=empresas[2:])})


def test_arquivo_ausente_ou_quebrado_nao_derruba(tmp_path, monkeypatch):
    monkeypatch.setattr(globo_payload, "ARQUIVO", tmp_path / "nao_existe.gz")
    assert globo_payload.montar_globo("b3") == {"disponivel": False}
    quebrado = tmp_path / "x.gz"
    quebrado.write_bytes(b"nada")
    monkeypatch.setattr(globo_payload, "ARQUIVO", quebrado)
    assert globo_payload.montar_globo("b3") == {"disponivel": False}
    quebrado.write_bytes(gzip.compress(json.dumps({"gerado_em": "x", "mercados": {}}).encode()))
    assert globo_payload.montar_globo("b3") == {"disponivel": False}


def _relatorio(partes, tipo="devedores", mes="2026-11"):
    return {"tipo": tipo, "mes": mes, "partes": partes}


def test_relatorio_do_gestor_diz_que_o_lugar_nao_e_imovel_do_fundo():
    partes, detalhe, tipo = locais_do_relatorio(
        _relatorio({"SP": 0.626, "DF": 0.08, "MS": 0.0}, "garantias", "2026-10"), "2027-01-01")
    assert partes == [("SP", 0.626), ("DF", 0.08), ("MS", 0.0)]
    assert tipo == "imóveis ligados aos empréstimos"
    assert "não são imóveis do fundo" in detalhe and "10/2026" in detalhe
    assert detalhe.endswith("Sem estado informado: 29%")


def test_relatorio_so_com_a_lista_de_estados_nao_inventa_parte():
    partes, detalhe, tipo = locais_do_relatorio(_relatorio({"TO": None, "AL": None}), "2027-01-01")
    assert partes == [("AL", None), ("TO", None)]
    assert tipo == "quem tomou os empréstimos"
    assert "Sem estado informado" not in detalhe and "não diz a parte" in detalhe


@pytest.mark.parametrize("ruim", [
    _relatorio({"XX": 0.5}), _relatorio({"SP": 0.8, "RJ": 0.4}), _relatorio({"SP": -0.1}),
    _relatorio({"SP": 0.5}, "outro"), _relatorio({}), _relatorio({"SP": 0.5, "RJ": None}),
])
def test_relatorio_errado_para_a_geracao(ruim):
    with pytest.raises(ValueError):
        locais_do_relatorio(ruim, "2027-01-01")


def test_relatorio_velho_sai_do_globo():
    ficha = _relatorio({"SP": 1.0}, mes="2024-12")
    assert locais_do_relatorio(ficha, "2026-12-31") is not None
    assert locais_do_relatorio(ficha, "2027-01-01") is None


def test_arquivo_dos_relatorios_e_lido_sem_erro():
    from scripts.gerar_globo_empresas import RELATORIOS

    corpo = json.loads(RELATORIOS.read_text(encoding="utf-8"))
    for ticker, ficha in corpo["fundos"].items():
        assert locais_do_relatorio(ficha, f"{ficha['mes']}-28"), ticker
    for imoveis in corpo["imoveis_proprios"].values():
        assert set(imoveis["por_estado"]) <= set(LUGARES_UF)


def test_tipo_do_lugar_vai_na_linha_do_fundo():
    m = montar_mercado("x", [{"tickers": ["AAA11"], "nome": "A", "setor": None, "lugar": LUGARES_UF["SP"],
                              "locais": [(LUGARES_UF["SP"], 1.0)], "detalhe": "d", "tipo": "usinas"}])
    assert m["empresas"][0][4:] == ["d", [[0, 1.0]], "usinas"]
    conferir({"fiis": m})
