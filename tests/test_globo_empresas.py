"""Localizações do globo: nunca inventar lugar, nunca usar registro legal."""
import gzip
import json

import pytest

from api import globo_payload
from scripts.gerar_globo_empresas import (
    endereco_comercial,
    estado_principal,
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


def test_estado_principal_usa_uma_fonte_e_declara_os_demais():
    linhas = [{"uf": "SP", "fonte": "a"}, {"uf": "SP", "fonte": "a"}, {"uf": "RJ", "fonte": "a"},
              {"uf": "RJ", "fonte": "b"}, {"uf": "RJ", "fonte": "b"}, {"uf": None, "fonte": "a"}]
    assert estado_principal(linhas) == ("SP", "Imóveis: SP 2, RJ 1")
    assert estado_principal([{"uf": None, "fonte": "a"}, {"uf": "XX", "fonte": "a"}]) is None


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


@pytest.mark.parametrize("mercado", ["eua", "b3", "fiis"])
def test_arquivo_publicado_e_coerente(mercado):
    dado = globo_payload.montar_globo(mercado)
    assert dado["disponivel"] and dado["empresas"]
    vistos = set()
    for tickers, nome, setor, lugar, *_ in dado["empresas"]:
        assert nome and 0 <= lugar < len(dado["lugares"]) and -1 <= setor < len(dado["setores"])
        assert not vistos & set(tickers.split())
        vistos |= set(tickers.split())
    assert not vistos & set(dado["sem_lugar"])


def test_arquivo_publicado_nao_confunde_registro_legal_com_sede():
    """Delaware e Nevada lideram em registro legal, nunca em sede."""
    dado = globo_payload.montar_globo("eua")
    nomes = [dado["lugares"][e[3]][0] for e in dado["empresas"]]
    assert nomes.count("Delaware") < 0.02 * len(nomes)
    assert nomes.count("Nevada") < 0.05 * len(nomes)


def test_arquivo_ausente_ou_quebrado_nao_derruba(tmp_path, monkeypatch):
    monkeypatch.setattr(globo_payload, "ARQUIVO", tmp_path / "nao_existe.gz")
    assert globo_payload.montar_globo("b3") == {"disponivel": False}
    quebrado = tmp_path / "x.gz"
    quebrado.write_bytes(b"nada")
    monkeypatch.setattr(globo_payload, "ARQUIVO", quebrado)
    assert globo_payload.montar_globo("b3") == {"disponivel": False}
    quebrado.write_bytes(gzip.compress(json.dumps({"gerado_em": "x", "mercados": {}}).encode()))
    assert globo_payload.montar_globo("b3") == {"disponivel": False}
