"""Golden da tela de Imposto de Renda e testes do núcleo da tela.

O gravador troca ``st``, os cartões, os títulos e as chamadas de lacuna da tela
e registra tudo o que cada caso desenha. O golden foi gravado com o código
antigo, que fazia a regra dentro da própria view: depois da extração para
``core/ir_renda_variavel_tela.py``, o desenho e as lacunas têm de sair
idênticos, com duas diferenças conferidas e regravadas de propósito:

- "Como o cálculo é feito" passou a ter uma regra por linha; o texto, com os
  espaços normalizados, é o mesmo (``test_regras_mesmo_texto_do_original``).
- Todo cifrão do markdown sai escapado, inclusive o da descrição do código 20
  ("R$ 20.000,00"), que o original deixava cru. O Streamlit desenha os dois
  iguais; o escapado não vira fórmula se a descrição ganhar um segundo "$".

O golden de módulos garante que cada lacuna continua registrada pela mesma
função da view (o registro guarda o chamador como módulo).

Dados sintéticos: nenhum ticker, CNPJ ou valor aqui vem de carteira real.
"""
from __future__ import annotations

import json
import os
from contextlib import nullcontext
from datetime import date
from pathlib import Path

import pytest

import views.ir_renda_variavel as tela
from core.ir_renda_variavel import apurar

GOLDEN = Path(__file__).parent / "fixtures" / "ir_renda_variavel_golden.json"
GOLDEN_MODULO = Path(__file__).parent / "fixtures" / "ir_renda_variavel_modulo_golden.json"

HOJE = date(2026, 9, 24)
CORTES = tuple(f"{a}-12-31" for a in range(2023, 2027))
EMISSORES = {
    "AAAA3": ["11.111.111/0001-11", "EMPRESA ALFA S.A."],
    "BBBB4": ["22.222.222/0001-22", "EMPRESA BETA S.A."],
}
MERCADO = {"CCCC11": ("33.333.333/0001-33", "FUNDO GAMA FII")}


class _Hoje(date):
    @classmethod
    def today(cls):
        return HOJE


def tx(dia, ticker, lado, qtd, preco, classe="stock", fees=0):
    return {"transaction_date": date.fromisoformat(dia), "ticker": ticker,
            "classe": classe, "type": lado, "quantity": qtd,
            "unit_price": preco, "fees": fees}


def prov(dia, ticker, tipo, valor, nome=None):
    return {"data": date.fromisoformat(dia), "ticker": ticker, "tipo": tipo,
            "valor": valor, "nome": nome}


def pos(dia, ticker, investido, tipo="tesouro", qtd=1, nome=""):
    return {"data": date.fromisoformat(dia), "ticker": ticker, "nome": nome, "tipo": tipo,
            "quantidade": qtd, "investido": investido, "instituicao": "XP", "fonte": None,
            "ativo": ticker}


def _insumos(transacoes, proventos=(), posicoes=(), falhas=()):
    return {"apuracao": apurar(transacoes, hoje=HOJE, cortes=CORTES),
            "transacoes": transacoes, "eventos": [], "proventos": list(proventos),
            "posicoes": list(posicoes), "emissores": EMISSORES, "mercado": MERCADO,
            "etfs": set(), "nomes_fii": {}, "falhas": list(falhas)}


_TX_COMPLETO = [
    tx("2024-02-10", "AAAA3", "buy", 3000, 10, fees=5),
    tx("2024-03-10", "BBBB4", "buy", 1000, 20),
    tx("2024-04-10", "CCCC11", "buy", 100, 100, classe="reit"),
    tx("2025-01-15", "AAAA3", "sell", 1000, 9),            # prejuízo, isento (< 20 mil)
    tx("2025-03-10", "AAAA3", "sell", 2000, 15, fees=4),   # 30 mil vendidos: tributável
    tx("2025-04-10", "CCCC11", "sell", 50, 120, classe="reit"),
    tx("2025-05-12", "BBBB4", "buy", 100, 21),
    tx("2025-05-12", "BBBB4", "sell", 100, 23),            # day-trade
    tx("2025-06-10", "DDDD3", "sell", 100, 10),            # sem custo: mês incompleto
    tx("2025-07-10", "ZZZZ34", "buy", 10, 50, classe="bdr"),
    tx("2026-08-03", "BBBB4", "sell", 900, 30),            # 2026: DARF a vencer
    tx("2026-09-02", "CCCC11", "sell", 10, 130, classe="reit"),
]
_PROV_COMPLETO = [
    prov("2025-03-01", "AAAA3", "dividend", 100),
    prov("2025-06-01", "BBBB4", "jcp", 85),
    prov("2025-05-15", "CCCC11", "reit_income", 110),
    prov("2025-05-15", "EEEE11", "reit_income", 40),       # sem CNPJ: conferir
]
_POS_COMPLETO = [
    pos("2025-12-31", "TIPCA2029", 1000),
    pos("2025-12-31", "AAAA3", 0, tipo="stock", qtd=10),
]


def _completo(falhas=()):
    return _insumos(_TX_COMPLETO, _PROV_COMPLETO, _POS_COMPLETO, falhas)


def _so_posicao():
    return _insumos([], [], [pos("2025-12-31", "TIPCA2029", 1000)])


def _so_provento():
    return _insumos([], [prov("2025-03-01", "AAAA3", "dividend", 100)], [])


def _sem_dado():
    return _insumos([], [], [])


def _com_alerta():
    """Alertas da Movimentação e prejuízo incerto sem mês incompleto: o motor
    raramente produz os dois juntos, então eles entram direto na apuração."""
    ins = _insumos([tx("2025-02-10", "AAAA3", "buy", 10, 10),
                    tx("2025-03-10", "AAAA3", "sell", 10, 9),
                    tx("2025-03-10", "OPCX1", "buy", 1, 1, classe="option")])
    res = ins["apuracao"]
    res["alertas"] = [*res["alertas"],
                      {"ticker": "AAAA3", "type": "evento", "detail": "grupamento sem fator"},
                      {"ticker": None, "type": "evento", "detail": "evento sem ativo"}]
    res["meses"][-1]["cestas"]["comum"]["prejuizo_incerto"] = True
    return ins


def _falha():
    raise RuntimeError("banco caiu")


# caso -> (insumos, escolha do seletor; None = a sugerida)
_CASOS = {
    "completo_ano_sugerido": (_completo, None),
    "completo_com_falha_de_fonte": (lambda: _completo(["proventos", "posicoes"]), None),
    "completo_ano_corrente": (_completo, 2026),
    "completo_ano_antigo": (_completo, 2024),
    "completo_visao_geral": (_completo, tela._VISAO_GERAL),
    "so_posicao": (_so_posicao, None),
    "so_provento_visao_geral": (_so_provento, tela._VISAO_GERAL),
    "sem_dado": (_sem_dado, None),
    "sem_banco": (lambda: None, None),
    "falha_de_carga": (_falha, None),
    "com_alerta": (_com_alerta, None),
}


class _ColumnConfig:
    @staticmethod
    def TextColumn(**k):  # noqa: N802 -- nome da API do Streamlit
        return {"TextColumn": k}

    @staticmethod
    def NumberColumn(**k):  # noqa: N802
        return {"NumberColumn": k}


def _df(df):
    return {"colunas": [str(c) for c in df.columns],
            "linhas": df.astype(object).where(df.notna(), None).values.tolist()}


class _St:
    column_config = _ColumnConfig()

    def __init__(self, log, escolha):
        self._log = log
        self._escolha = escolha

    def _reg(self, nome, args, kwargs):
        self._log.append((nome, list(args), dict(kwargs)))

    def markdown(self, *a, **k):
        self._reg("markdown", a, k)

    def caption(self, *a, **k):
        self._reg("caption", a, k)

    def info(self, *a, **k):
        self._reg("info", a, k)

    def warning(self, *a, **k):
        self._reg("warning", a, k)

    def error(self, *a, **k):
        self._reg("error", a, k)

    def dataframe(self, df, **k):
        self._reg("dataframe", (_df(df),), k)

    def columns(self, n, **k):
        self._reg("columns", (n,), k)
        return [nullcontext() for _ in range(n)]

    def tabs(self, rotulos):
        self._reg("tabs", (list(rotulos),), {})
        return [nullcontext() for _ in rotulos]

    def expander(self, *a, **k):
        self._reg("expander", a, k)
        return nullcontext()

    def selectbox(self, rotulo, opcoes, index=0, **k):
        fmt = k.pop("format_func")
        self._reg("selectbox", (rotulo, [fmt(o) for o in opcoes]), {"index": index, **k})
        return opcoes[index] if self._escolha is None else self._escolha


def _preparar(monkeypatch, caso, log):
    carregar, escolha = _CASOS[caso]
    monkeypatch.setattr(tela, "st", _St(log, escolha))
    monkeypatch.setattr(tela, "date", _Hoje)
    monkeypatch.setattr(tela, "_dados", carregar)


def _gravar(monkeypatch, caso):
    log, lac = [], []
    _preparar(monkeypatch, caso, log)
    for nome in ("aviso_lacuna", "detalhe_tecnico", "falha_de_acao"):
        monkeypatch.setattr(
            tela, nome,
            (lambda n: lambda *a, **k: lac.append((n, [str(x) for x in a], dict(k))))(nome))
    monkeypatch.setattr(tela, "secao_titulo",
                        lambda *a, **k: log.append(("secao_titulo", list(a), dict(k))))
    monkeypatch.setattr(tela, "card_metrica",
                        lambda *a, **k: log.append(("card_metrica", list(a), dict(k))))
    tela.render()
    return json.loads(json.dumps({"st": log, "lacunas": lac}, ensure_ascii=False, default=str))


def _gravar_registros(monkeypatch, caso):
    """Registros que chegam ao ``registrar_lacuna``: o ``modulo`` sai do frame
    de quem chamou ``aviso_lacuna``/``detalhe_tecnico`` e compõe a impressão
    digital da lacuna na triagem."""
    import design.lacunas as dl

    registros = []
    monkeypatch.setattr(dl, "registrar_lacuna", lambda fonte, codigo, mensagem, **k: registros.append(
        [fonte, codigo, mensagem, k.get("entidade"), k.get("modulo")]))
    _preparar(monkeypatch, caso, [])
    monkeypatch.setattr(tela, "falha_de_acao", lambda *a, **k: None)
    monkeypatch.setattr(tela, "secao_titulo", lambda *a, **k: None)
    monkeypatch.setattr(tela, "card_metrica", lambda *a, **k: None)
    tela.render()
    return json.loads(json.dumps(registros, ensure_ascii=False, default=str))


def _conferir_golden(caminho, variavel, caso, obtido):
    if os.environ.get(variavel) == "1":
        atual = json.loads(caminho.read_text("utf-8")) if caminho.exists() else {}
        atual[caso] = obtido
        caminho.write_text(json.dumps(atual, ensure_ascii=False, indent=1, sort_keys=True),
                           "utf-8")
        pytest.skip("golden gravado")
    assert obtido == json.loads(caminho.read_text("utf-8"))[caso]


@pytest.mark.parametrize("caso", sorted(_CASOS))
def test_golden_da_tela(caso, monkeypatch):
    _conferir_golden(GOLDEN, "GERAR_GOLDEN_IR", caso, _gravar(monkeypatch, caso))


@pytest.mark.parametrize("caso", sorted(_CASOS))
def test_modulo_das_lacunas_igual_ao_original(caso, monkeypatch):
    _conferir_golden(GOLDEN_MODULO, "GERAR_GOLDEN_IR", caso,
                     _gravar_registros(monkeypatch, caso))


def _ajudantes():
    """As funções da view que outros testes usam, com a declaração completa."""
    from core.irpf_declaracao import montar

    ins = _completo()
    res = ins["apuracao"]
    saida = {}
    for ano in (2024, 2025, 2026):
        d = montar(res, ano, ins["proventos"], ins["posicoes"], ins["emissores"],
                   ins["mercado"], ins["etfs"], ins["nomes_fii"])
        saida[str(ano)] = {
            "fichas": {k: _df(v) for k, v in tela.ficha_rv_tabelas(d["renda_variavel"]).items()},
            "bens": _df(tela.tabela_bens(d["bens"], ano)),
            "conferencias": tela._conferencias(d),
        }
    saida["mensal"] = _df(tela._tabela_mensal(res["meses"]))
    saida["anual"] = _df(tela._tabela_anual(res["anos"]))
    saida["mensal_vazio"] = _df(tela._tabela_mensal([]))
    saida["bens_vazio"] = _df(tela.tabela_bens([], 2025))
    saida["n"] = [tela._n(v) for v in (0, 1234.5, -0.004, None)]
    return json.loads(json.dumps(saida, ensure_ascii=False, default=str))


def test_golden_dos_ajudantes_da_view():
    _conferir_golden(GOLDEN, "GERAR_GOLDEN_IR", "_ajudantes", _ajudantes())


# ─────────────────────────────────────────────────────────────────────────────
# Núcleo da tela, direto (o que a API web usa)
# ─────────────────────────────────────────────────────────────────────────────

from core import ir_renda_variavel_tela as nucleo  # noqa: E402


def test_regras_mesmo_texto_do_original():
    import re
    original = (
        "\n**Regras** (Lei 11.033/2004 e IN RFB 1.585/2015):\n- Operações comuns em ações, "
        "units, ETF e BDR: **15%** sobre o ganho líquido do mês.\n- Day trade: **20%**. FII, "
        "comum ou day trade: **20%**.\n- Ganho em **ações** é isento no mês em que o total "
        "vendido de ações fica em até R\\$ 20 mil.\n  ETF, BDR, FII, day trade e direito de "
        "subscrição não têm isenção.")

    def norm(t):
        return re.sub(r"\s+", " ", t.replace("\\$", "$")).strip()
    assert norm(nucleo.REGRAS_CALCULO).startswith(norm(original))
    assert "\\$" not in nucleo.REGRAS_CALCULO


def test_opcoes_ano_sugere_o_ano_passado_e_termina_na_visao_geral():
    opcoes, padrao = nucleo.opcoes_ano(_completo(), HOJE)
    assert opcoes[-1] == nucleo.VISAO_GERAL
    assert opcoes[padrao] == HOJE.year - 1
    so_futuro, padrao2 = nucleo.opcoes_ano(_so_posicao(), date(2030, 1, 1))
    assert padrao2 == 0 and so_futuro[-1] == nucleo.VISAO_GERAL


def test_tem_dado_e_cortes():
    assert nucleo.tem_dado(_completo()) and nucleo.tem_dado(_so_posicao())
    assert not nucleo.tem_dado(_sem_dado())
    cortes = nucleo.cortes_31_12(_completo(), HOJE)
    assert cortes[0] == "2023-12-31" and cortes[-1] == "2026-12-31"
    assert nucleo.cortes_31_12(_sem_dado(), HOJE) == ("2025-12-31", "2026-12-31")


def test_montar_tela_visao_geral_traz_resumo_sem_declaracao():
    t = nucleo.montar_tela(_completo(), nucleo.VISAO_GERAL, HOJE)
    assert t["declaracao"] is None and t["vazio"] is None and t["info"] is None
    assert [c["id"] for c in t["cards"]] == ["darf", "mes", "prejuizo", "isento"]
    assert t["apuracao"]["resumo"]["colunas"] == nucleo.COLUNAS_ANUAL
    assert t["apuracao"]["titulo"] == "Apuração mensal"


def test_montar_tela_visao_geral_sem_vendas_e_vazia():
    t = nucleo.montar_tela(_so_provento(), nucleo.VISAO_GERAL, HOJE)
    assert t == {"info": None, "vazio": nucleo.SEM_VENDAS_GERAL, "cards": [],
                 "declaracao": None, "apuracao": None}


def test_montar_tela_ano_fechado_e_ano_corrente():
    fechado = nucleo.montar_tela(_completo(), 2025, HOJE)
    assert fechado["info"] is None
    assert [c["id"] for c in fechado["cards"]] == ["darf", "irrf", "prejuizo", "isento"]
    assert fechado["cards"][0]["titulo"] == "DARFs de 2025"
    assert fechado["apuracao"]["resumo"] is None
    assert [a["id"] for a in fechado["declaracao"]["abas"]] == [
        "renda_variavel", "fii", "isentos", "exclusiva", "pago_retido", "bens", "conferir"]
    corrente = nucleo.montar_tela(_completo(), 2026, HOJE)
    assert corrente["info"] == "2026 ainda não terminou: a tela mostra o ano até hoje."
    assert corrente["cards"][1]["id"] == "mes"


def test_ano_sem_venda_vem_sem_cards_e_com_texto_de_vazio():
    t = nucleo.montar_tela(_so_posicao(), 2025, HOJE)
    assert t["cards"] == []
    assert t["apuracao"]["linhas"] == []
    assert t["apuracao"]["vazio"] == (
        "Nenhuma venda em 2025: não há imposto de renda variável a apurar.")


def test_declaracao_falha_de_fonte_vira_aviso_e_lacuna_antes():
    d = nucleo.montar_tela(_completo(["proventos"]), 2025, HOJE)["declaracao"]
    assert d["aviso_falha"].startswith("Parte dos dados não carregou (proventos)")
    assert d["lacunas_antes"] == [{"tipo": "aviso", "codigo": "tela.ir.fonte_da_declaracao",
                                   "texto": "IRPF: fonte não carregou: proventos",
                                   "entidade": None}]
    conferir = d["abas"][-1]
    assert conferir["rotulo"].startswith("Conferir antes de enviar (")
    assert {b["tipo"] for a in d["abas"] for b in a["blocos"]} <= {
        "legenda", "texto", "subtitulo", "tabela", "lista"}


def test_lacunas_apuracao_ordem_e_entidade():
    lac = nucleo.lacunas_apuracao(_completo()["apuracao"])
    assert lac[0]["codigo"] == "ir.venda_sem_custo_origem"
    assert lac[1] == {"tipo": "aviso", "codigo": "tela.ir.venda_sem_custo",
                      "texto": "Venda de DDDD3 sem custo de aquisição conhecido.",
                      "entidade": "DDDD3"}
    alerta = nucleo.lacunas_apuracao(_com_alerta()["apuracao"])
    assert alerta[0]["codigo"] == "tela.ir.prejuizo_incerto"
    eventos = [x for x in alerta if x["codigo"] == "tela.ir.evento_nao_aplicado"]
    assert [x["entidade"] for x in eventos][-2:] == ["AAAA3", None]


def test_cards_darf_cores():
    cards = nucleo.cards_darf(_completo()["apuracao"], None, HOJE)
    por_id = {c["id"]: c for c in cards}
    assert por_id["isento"]["positivo"] is True and por_id["isento"]["ajuda"] is None
    assert por_id["prejuizo"]["positivo"] is None
    assert por_id["darf"]["positivo"] in (True, False)
