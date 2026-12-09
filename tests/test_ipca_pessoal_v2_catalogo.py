import gzip
import hashlib
import json
from datetime import date
from decimal import Decimal

import pytest

from core.ipca_pessoal_v2.catalogo import (
    desserializar_catalogo,
    parse_sidra,
    serializar_catalogo,
)
from scripts.coletar_catalogo_sidra import coletar_catalogo

BASE = date(2021, 12, 1)
JANEIRO = date(2022, 1, 1)
CABECALHO = {
    "D1C": "Brasil (Código)", "D1N": "Brasil", "D2C": "Variável (Código)",
    "D2N": "Variável", "D3C": "Mês (Código)", "D3N": "Mês",
    "D4C": "Classificação (Código)", "D4N": "Classificação",
    "NC": "Nível Territorial (Código)", "NN": "Nível Territorial",
    "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida", "V": "Valor",
}


def linha(mes, codigo, nome, variavel, valor):
    return {
        "D1C": "1", "D1N": "Brasil", "D2C": variavel,
        "D2N": {"63": "Variação mensal", "66": "Peso mensal"}[variavel],
        "D3C": mes.strftime("%Y%m"), "D3N": mes.isoformat(),
        "D4C": codigo, "D4N": nome, "NC": "1", "NN": "Brasil",
        "MC": "2", "MN": "%", "V": valor,
    }


def resposta(mes, *, nova_folha=False):
    codigo = "105" if nova_folha else "104"
    nome_folha = "1001002. Item novo" if nova_folha else "1001001. Café"
    return [CABECALHO, *[
        linha(mes, cod, nome, variavel, valor)
        for cod, nome, peso, variacao in (
            ("100", "Índice geral", "100", "0,35"),
            ("101", "1. Grupo", "100", "0,35"),
            ("102", "10. Subgrupo", "100", "0,35"),
            ("103", "1001. Item", "100", "0,35"),
            (codigo, nome_folha, "100", "-"),
        )
        for variavel, valor in (("63", variacao), ("66", peso))
    ]]


def test_catalogo_constroi_hierarquia_e_folhas_por_competencia():
    catalogo = parse_sidra(resposta(BASE) + resposta(JANEIRO, nova_folha=True))
    assert catalogo.competencias() == (BASE, JANEIRO)
    folha, = catalogo.folhas(BASE)
    assert (folha.codigo, folha.nome, folha.pai, folha.nivel, folha.peso_pct) == (
        "104", "Café", "103", "subitem", Decimal("100"),
    )
    assert catalogo.item(BASE, "103").pai == "102"
    assert catalogo.item(BASE, "102").pai == "101"
    assert catalogo.item(BASE, "101").pai == "100"
    assert catalogo.item(JANEIRO, "104") is None
    assert [folha.codigo for folha in catalogo.folhas(JANEIRO)] == ["105"]


@pytest.mark.parametrize(("publicado", "esperado"), [
    ("-", Decimal("0")), ("..", None), ("...", None), ("X", None),
    ("-0,25", Decimal("-0.25")),
])
def test_parse_conserva_zero_e_ausencia_na_serie(publicado, esperado):
    dados = resposta(BASE)
    dados[-2] = dict(dados[-2], V=publicado)
    assert parse_sidra(dados).variacoes()[(BASE, "104")] == esperado


def test_parse_rejeita_observacoes_duplicadas_ou_hierarquia_incompleta():
    dados = resposta(BASE)
    with pytest.raises(ValueError, match="duplicada"):
        parse_sidra(dados + [dados[-1]])
    with pytest.raises(ValueError, match="pai"):
        parse_sidra([linha for linha in dados if linha["D4C"] != "103"])


def test_artifact_usa_json_canonico_gzip_e_hash_reprodutiveis():
    dados = resposta(BASE)
    catalogo = parse_sidra(dados)
    blob = serializar_catalogo(catalogo)
    json_bruto = gzip.decompress(blob)
    documento = json.loads(json_bruto)
    assert blob[4:8] == bytes(4)
    assert json_bruto == json.dumps(
        documento, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    assert catalogo.sha256 == hashlib.sha256(json_bruto).hexdigest()
    assert blob == serializar_catalogo(parse_sidra(list(reversed(dados))))
    assert blob == serializar_catalogo(desserializar_catalogo(blob))


def test_coletor_consulta_mes_a_mes_e_entrega_artefato(tmp_path):
    def obter(url, timeout):
        assert timeout == 15
        for mes in (BASE, JANEIRO):
            if url.endswith(f"/p/{mes:%Y%m}/c315/all"):
                assert "/t/7060/n1/1/v/63,66/" in url
                return resposta(mes)
        pytest.fail(f"consulta inesperada: {url}")

    destino = tmp_path / "catalogo.json.gz"
    coletar_catalogo(BASE, JANEIRO, destino, timeout=15, obter=obter)
    assert desserializar_catalogo(destino.read_bytes()).competencias() == (BASE, JANEIRO)


def test_coletor_preserva_ultimo_artefato_se_download_falhar(tmp_path):
    def obter(url, timeout):
        raise TimeoutError("SIDRA indisponível")

    destino = tmp_path / "catalogo.json.gz"
    anterior = serializar_catalogo(parse_sidra(resposta(BASE)))
    destino.write_bytes(anterior)
    with pytest.raises(TimeoutError):
        coletar_catalogo(BASE, JANEIRO, destino, obter=obter)
    assert destino.read_bytes() == anterior


def test_catalogo_real_classifica_pelo_codigo_de_consumo_do_nome():
    """ids soltos do SIDRA (7169...) não carregam hierarquia: o nome carrega."""
    itens = (
        ("7169", "Índice geral", "100", "0.5"),
        ("7170", "1.Alimentação e bebidas", "30", "0.6"),
        ("7171", "11.Alimentação no domicílio", "30", "0.6"),
        ("7172", "1101.Cereais", "30", "0.6"),
        ("7173", "1101002.Arroz", "10", "0.4"),
        ("7175", "1101051.Feijão", "20", "0.8"),
        ("7200", "2.Habitação", "70", "0.4"),
        ("7201", "21.Encargos", "70", "0.4"),
        ("7202", "2101.Energia", "70", "0.4"),
    )
    linhas = [{"D1C": "Brasil (Código)", "D2C": "x"}]
    for cod, nome, peso, var in itens:
        linhas.append(linha(date(2026, 10, 1), cod, nome, "66", peso))
        linhas.append(linha(date(2026, 10, 1), cod, nome, "63", var))
    cat = parse_sidra(linhas)
    comp = cat.competencias()[0]
    assert cat.item(comp, "7173").nivel == "subitem" and cat.item(comp, "7173").pai == "7172"
    assert cat.item(comp, "7173").nome == "Arroz"
    assert cat.item(comp, "7172").nivel == "item"
    assert cat.item(comp, "7170").nivel == "grupo" and cat.item(comp, "7170").pai == "7169"
    # item sem subitens (Energia) é folha
    assert {f.codigo for f in cat.folhas(comp)} == {"7173", "7175", "7202"}


def test_sha_ate_a_base_sobrevive_a_meses_novos():
    """Catálogo estendido muda o SHA do arquivo, mas não o do passado até a base."""
    from pathlib import Path

    from core.ipca_pessoal_v2.catalogo import desserializar_catalogo

    cat = desserializar_catalogo((Path(__file__).resolve().parents[1] / "data" / "public" / "ipca_catalogo.json.gz").read_bytes())
    comps = cat.competencias()
    assert cat.sha256_ate(comps[-1]) == cat.sha256
    assert cat.sha256_ate(comps[-2]) != cat.sha256
    assert cat.com_sha("x").sha256 == "x" and cat.com_sha("x").itens is cat.itens
