"""Regra dos controles da Criação de Portfólio B3 (core/criacao_portfolio_b3).

O teste de ouro lê ``views/portfolio_b3.py::render`` pela árvore sintática e
confere que cada widget ``pb3_*`` tem, no core, o mesmo rótulo, faixa,
opções, padrão e ajuda -- a tela Streamlit e a API web descrevem os mesmos
controles. Dados sintéticos: nenhum ticker.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import core.criacao_portfolio_b3 as cr
from core.b3_portfolio_presets import PERSONALIZADO, PRESETS, RECOMENDADO

VIEW = Path(__file__).resolve().parents[1] / "views" / "portfolio_b3.py"
FORA_DA_SPEC = {"pb3_rodar", "pb3_save_model", "pb3_gate_quali"}


def _fonte() -> str:
    return VIEW.read_text(encoding="utf-8")


def _widgets_do_render() -> list[dict]:
    arvore = ast.parse(_fonte())
    render = next(n for n in arvore.body
                  if isinstance(n, ast.FunctionDef) and n.name == "render")
    achados = []
    for no in ast.walk(render):
        if not isinstance(no, ast.Call):
            continue
        kws = {k.arg: k.value for k in no.keywords if k.arg}
        chave = kws.get("key")
        if not isinstance(chave, ast.Constant) or not str(chave.value).startswith("pb3_"):
            continue
        achados.append({
            "linha": no.lineno,
            "chave": chave.value,
            "widget": no.func.attr if isinstance(no.func, ast.Attribute) else "",
            "args": no.args,
            "kws": kws,
        })
    achados.sort(key=lambda w: w["linha"])
    return achados


def _literal(no: ast.AST):
    if isinstance(no, ast.Name) and no.id == "_ANO_INICIO_DEFAULT":
        return cr.ANO_INICIO_PADRAO
    return ast.literal_eval(no)


def test_ano_inicio_padrao_igual_ao_da_view():
    achado = re.search(r"^_ANO_INICIO_DEFAULT = (\d+)$", _fonte(), re.M)
    assert achado and int(achado.group(1)) == cr.ANO_INICIO_PADRAO


def test_spec_espelha_os_widgets_do_render():
    widgets = [w for w in _widgets_do_render() if w["chave"] not in FORA_DA_SPEC]
    assert [w["chave"] for w in widgets] == [p["chave"] for p in cr.PARAMETROS]
    for w in widgets:
        spec = cr._POR_CHAVE[w["chave"]]
        kws = w["kws"]
        assert _literal(w["args"][0]) == spec["rotulo"], w["chave"]
        ajuda = kws.get("help")
        assert (_literal(ajuda) if ajuda is not None else None) == spec["ajuda"], w["chave"]
        if w["widget"] in ("number_input", "slider"):
            minimo, maximo, padrao, passo = (_literal(a) for a in w["args"][1:5])
            assert spec["tipo"] == "numero"
            assert (spec["min"], spec["max"], spec["padrao"], spec["passo"]) == (
                minimo, maximo, padrao, passo), w["chave"]
            assert spec["inteiro"] == all(
                isinstance(v, int) for v in (minimo, maximo, padrao, passo)), w["chave"]
            assert spec.get("deslizante", False) == (w["widget"] == "slider"), w["chave"]
        elif w["widget"] == "selectbox":
            opcoes = _literal(w["args"][1])
            indice = _literal(kws["index"]) if "index" in kws else 0
            assert spec["tipo"] == "opcao"
            assert [o["valor"] for o in spec["opcoes"]] == opcoes, w["chave"]
            assert spec["padrao"] == opcoes[indice], w["chave"]
            if "format_func" in kws:
                rotulos = _literal(kws["format_func"].value)  # {...}.get
                assert {o["valor"]: o["rotulo"] for o in spec["opcoes"]} == rotulos
        elif w["widget"] == "checkbox":
            assert spec["tipo"] == "booleano"
            assert spec["padrao"] == _literal(kws["value"]), w["chave"]
        else:
            pytest.fail(f"widget inesperado {w['widget']} em {w['chave']}")


def test_gate_quali_espelha_a_view_e_fica_fora_da_spec():
    w = next(w for w in _widgets_do_render() if w["chave"] == "pb3_gate_quali")
    assert _literal(w["args"][0]) == cr.PARAMETRO_GATE_QUALI["rotulo"]
    assert _literal(w["kws"]["help"]) == cr.PARAMETRO_GATE_QUALI["ajuda"]
    assert "pb3_gate_quali" not in cr._POR_CHAVE


def test_view_usa_a_regra_do_core():
    fonte = _fonte()
    for trecho in ("_criacao.estado_perfil(st.session_state)",
                   "_criacao.modo_criterio(_criterio)",
                   "_criacao.janela_validacao(_janela_label)",
                   "_criacao.usa_piso_ew(uso_ew)",
                   "_criacao.TAMANHOS[_liq_label]",
                   "_criacao.LIQUIDEZES[_adtv_label]",
                   "_criacao.textos_aprovacao(criterio_modo, usar_ew_como_criterio)",
                   "help=_criacao.AJUDA_PERFIL"):
        assert trecho in fonte, trecho
    assert [o["valor"] for o in cr._POR_CHAVE["pb3_min_mcap"]["opcoes"]] == list(cr.TAMANHOS)
    assert [o["valor"] for o in cr._POR_CHAVE["pb3_min_adtv"]["opcoes"]] == list(cr.LIQUIDEZES)


def test_textos_fixos_iguais_aos_da_view():
    fonte_sem_quebra = re.sub(r'"\s*\n\s*"', "", _fonte())
    for texto in (cr.INTRO, cr.LEGENDA_PARAMETROS, cr.ROTULO_BOTAO,
                  cr.TITULO_PARAMETROS, cr.ROTULO_APLICAR):
        assert texto in fonte_sem_quebra, texto[:40]


def test_valores_iniciais_semeiam_o_recomendado():
    valores = cr.valores_iniciais()
    for chave, valor in PRESETS[RECOMENDADO].valores.items():
        assert valores[chave] == valor
    assert set(valores) == {p["chave"] for p in cr.PARAMETROS}


def test_preset_so_usa_valores_validos():
    for preset in PRESETS.values():
        assert cr.normalizar_valores(preset.valores)


@pytest.mark.parametrize("brutos, erro", [
    ({"pb3_desconhecido": "1"}, "controle desconhecido"),
    ({"pb3_min_mcap": "≥ R$ 3 bi"}, "opção inválida"),
    ({"pb3_aporte": "abc"}, "número inválido"),
    ({"pb3_aporte": "nan"}, "número inválido"),
    ({"pb3_aporte": "50"}, "abaixo de"),
    ({"pb3_teto_setor": "101"}, "acima de"),
    ({"pb3_min_empresas": "2.5"}, "precisa ser inteiro"),
    ({"pb3_resiliencia": "talvez"}, "valor lógico inválido"),
])
def test_normalizar_rejeita(brutos, erro):
    with pytest.raises(ValueError, match=erro):
        cr.normalizar_valores(brutos)


def test_normalizar_aceita_e_converte():
    valores = cr.normalizar_valores({
        "pb3_aporte": "2500", "pb3_min_empresas": "3", "pb3_resiliencia": "sim",
        "pb3_macro_mode": "scenario", "pb3_corr_threshold": "0.7",
        "pb3_audit": None,
    })
    assert valores["pb3_aporte"] == 2500.0
    assert valores["pb3_min_empresas"] == 3 and isinstance(valores["pb3_min_empresas"], int)
    assert valores["pb3_resiliencia"] is True
    assert valores["pb3_macro_mode"] == "scenario"
    assert valores["pb3_audit"] is True


def test_params_de_valores_converte_rotulos_e_porcentagens():
    valores = cr.normalizar_valores({
        "pb3_criterio_aprov2": "Sinal fundamental (Rank-IC)",
        "pb3_janela_val": "~36 meses",
        "pb3_ew_floor_mode2": "Exigir margem mínima",
        "pb3_min_mcap": "≥ R$ 2 bi", "pb3_min_adtv": "≥ R$ 5 mi",
        "pb3_roic_spread": "5", "pb3_cheapness": "30", "pb3_corr_alpha": "40",
        "pb3_teto_setor": "35",
    })
    p = cr.params_de_valores(valores)
    assert p["criterio_modo"] == "sinal" and p["usar_gate_sinal"] is True
    assert (p["walk_forward"], p["janela_val_anos"]) == (False, 3)
    assert p["usar_ew_como_criterio"] is True
    assert (p["min_mcap"], p["min_adtv"]) == (2e9, 5e6)
    assert p["thr_roic_spread"] == pytest.approx(0.05)
    assert p["cheapness_weight"] == pytest.approx(0.30)
    assert p["corr_alpha"] == pytest.approx(0.40)
    assert p["teto_setor"] == pytest.approx(0.35)


def test_modo_e_janela_cobrem_todas_as_opcoes():
    assert [cr.modo_criterio(c) for c in cr.CRITERIOS] == ["economico", "sinal", "retorno"]
    assert [cr.janela_validacao(j) for j in cr.JANELAS] == [(False, 2), (False, 3), (True, 2)]


def test_textos_aprovacao_por_modo():
    eco = cr.textos_aprovacao("economico", True)
    assert eco["legendas"][0] == cr.APROVACAO_EW_LIGADO and not eco["detalhes"]
    assert cr.textos_aprovacao("economico", False)["legendas"][0] == cr.APROVACAO_EW_DESLIGADO
    est = cr.textos_aprovacao("sinal", False)
    assert est["legendas"] == [cr.APROVACAO_ESTATISTICO, cr.GLOSSARIO_APROVACAO]
    assert est["detalhes"] == [cr.DETALHE_ESTATISTICO]


def test_estado_perfil_recomendado_e_personalizado():
    inicial = cr.estado_perfil(cr.valores_iniciais())
    assert inicial["ativo"] == RECOMENDADO and inicial["selo"] == RECOMENDADO
    assert inicial["personalizado"] is None
    assert inicial["tom"] in ("positivo", "alerta")

    mexido = cr.valores_iniciais()
    mexido["pb3_teto_setor"] = 45
    estado = cr.estado_perfil(mexido)
    assert estado["ativo"] == PERSONALIZADO and estado["selo"] == "Personalizada"
    assert estado["personalizado"] == cr.TEXTO_PERSONALIZADO
    assert estado["tom"] in ("alerta", "info")


def test_perfis_listam_todos_os_presets():
    lista = cr.perfis()
    assert [p["nome"] for p in lista] == list(PRESETS)
    assert all(isinstance(p["evidencias"], list) for p in lista)
    assert set(cr.chaves_de_perfil()) == {
        c for p in PRESETS.values() for c in p.valores}


@pytest.mark.parametrize("brutos, ligado", [
    (None, False), ({}, False), ({"pb3_filtro_nf": "true"}, True),
    ({"pb3_filtro_nf": True}, True), ({"pb3_filtro_nf": "0"}, False)])
def test_separar_filtro_nf(brutos, ligado):
    resto, filtro = cr.separar_filtro_nf(brutos)
    assert filtro is ligado and "pb3_filtro_nf" not in resto


def test_separar_filtro_nf_recusa_valor_invalido():
    with pytest.raises(ValueError, match="valor lógico inválido"):
        cr.separar_filtro_nf({"pb3_filtro_nf": "talvez"})


def test_filtro_nf_fica_fora_dos_parametros():
    assert cr.PARAMETRO_FILTRO_NF["chave"] not in cr._POR_CHAVE
    assert cr.PARAMETRO_FILTRO_NF["padrao"] is False
