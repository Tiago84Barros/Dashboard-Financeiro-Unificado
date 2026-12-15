"""Recorte do Desempenho por Categoria para as subabas de classe da Análise."""
import copy

from core import investimentos_desempenho_tela as dt


def _payload():
    return {
        "periodos": [], "periodo": "12M", "titulo": "t", "subtitulo": "s",
        "tem_series": True, "vazio": dt.VAZIO, "rodape": "r", "avisos": ["a"],
        "eventos_titulo": "e", "eventos_nota": "n",
        "series": [
            {"nome": "Ações", "cor": "#1", "visivel": True, "final": 1.0, "final_texto": "+1%"},
            {"nome": "Empresas Americanas", "cor": "#2", "visivel": False, "final": 2.0,
             "final_texto": "+2%"},
            {"nome": "ETFs Americanos", "cor": "#3", "visivel": True, "final": 3.0,
             "final_texto": "+3%"},
        ],
        "pontos": [
            {"data": "2026-01-01", "valores": {"Ações": 0.0, "Empresas Americanas": None,
                                               "ETFs Americanos": None},
             "textos": {"Ações": "+0%"}},
            {"data": "2026-02-01", "valores": {"Ações": 1.0, "Empresas Americanas": 0.0,
                                               "ETFs Americanos": 0.0},
             "textos": {"Ações": "+1%", "Empresas Americanas": "+0%", "ETFs Americanos": "+0%"}},
            {"data": "2026-03-01", "valores": {"Ações": 2.0, "Empresas Americanas": 2.0,
                                               "ETFs Americanos": 3.0},
             "textos": {"Ações": "+2%", "Empresas Americanas": "+2%", "ETFs Americanos": "+3%"}},
        ],
        "cartoes": [
            {"pos": 1, "nome": "ETFs Americanos", "retorno": 3.0},
            {"pos": 2, "nome": "Empresas Americanas", "retorno": 2.0},
            {"pos": 3, "nome": "Ações", "retorno": 1.0},
        ],
        "eventos": [{"data": "2026-01-15", "rotulo": "x", "descricao": "d", "tom": "t"},
                    {"data": "2026-02-15", "rotulo": "y", "descricao": "d", "tom": "t"}],
        "metodologia": {"titulo": "m", "colunas": [], "caption": "c",
                        "linhas": [{"categoria": "Ações"}, {"categoria": "ETFs Americanos"},
                                   {"categoria": "Empresas Americanas"}]},
    }


def test_exterior_junta_as_duas_categorias_e_renumera_o_placar():
    p = dt.recorte_da_subaba(_payload(), "exterior")
    assert [s["nome"] for s in p["series"]] == ["Empresas Americanas", "ETFs Americanos"]
    assert all(s["visivel"] for s in p["series"])
    assert [(c["pos"], c["nome"]) for c in p["cartoes"]] == [
        (1, "ETFs Americanos"), (2, "Empresas Americanas")]
    # o ponto em que nenhuma das duas tinha valor sai; os eventos antes do primeiro ponto também
    assert [x["data"] for x in p["pontos"]] == ["2026-02-01", "2026-03-01"]
    assert set(p["pontos"][0]["valores"]) == {"Empresas Americanas", "ETFs Americanos"}
    assert [e["rotulo"] for e in p["eventos"]] == ["y"]
    assert [lin["categoria"] for lin in p["metodologia"]["linhas"]] == [
        "ETFs Americanos", "Empresas Americanas"]
    assert p["titulo"] == f"{dt.ICONE} {dt.TITULO_SUBABA['exterior']}"
    assert p["tem_series"] is True and p["avisos"] == ["a"] and p["rodape"] == "r"


def test_mesmo_numero_do_payload_cheio_e_sem_mexer_nele():
    cheio = _payload()
    guardado = copy.deepcopy(cheio)
    p = dt.recorte_da_subaba(cheio, "acoes")
    assert cheio == guardado
    assert p["pontos"][-1]["valores"] == {"Ações": 2.0}
    assert p["cartoes"] == [{"pos": 1, "nome": "Ações", "retorno": 1.0}]


def test_classe_sem_serie_vira_vazio_da_subaba():
    p = dt.recorte_da_subaba(_payload(), "fiis")
    assert p["tem_series"] is False
    assert p["series"] == p["pontos"] == p["cartoes"] == p["eventos"] == []
    assert p["vazio"] == dt.VAZIO_SUBABA


def test_payload_cheio_vazio_mantem_a_mensagem_dele():
    cheio = dict(_payload(), tem_series=False, vazio="sem carteira")
    assert dt.recorte_da_subaba(cheio, "acoes")["vazio"] == "sem carteira"


def test_subaba_desconhecida_devolve_o_payload_como_veio():
    cheio = _payload()
    assert dt.recorte_da_subaba(cheio, "renda_fixa") is cheio


def test_subabas_sao_as_da_analise_e_categorias_existem():
    from api.investimentos_payload import SUBABAS_ANALISE
    from core import desempenho_categorias as dc

    ids = {s["id"] for s in SUBABAS_ANALISE}
    assert set(dt.CATEGORIAS_DA_SUBABA) <= ids
    nomes = {c.nome for c in dc.CATEGORIAS}
    for categorias in dt.CATEGORIAS_DA_SUBABA.values():
        assert set(categorias) <= nomes
