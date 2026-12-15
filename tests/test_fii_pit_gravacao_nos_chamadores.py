"""Trava da H6b-2: quem decide pela PIT só pode ver o provento já gravado.

A H6b criou o motor que filtra ``market.dividends`` por ``created_at`` (opção
``dividendos_gravados`` de ``reconstruct_snapshots``). A opção nasceu desligada
e os dois caminhos que alimentam a tela -- a validação PIT e as safras --
seguiram lendo o provento de hoje em toda decisão: a renda futura entrava na
decisão passada. Esta trava garante, pela AST, que toda chamada de produção a
``reconstruct_snapshots`` passa o quadro, para o defeito não voltar por uma
terceira cópia do caminho.
"""
from __future__ import annotations

import ast
import pathlib

_RAIZ = pathlib.Path(__file__).resolve().parents[1]

#: Chamadores que decidem pela PIT e alimentam número publicado ou persistido.
CHAMADORES = (
    _RAIZ / "data_pipeline/market/fii_pit.py",
    _RAIZ / "scripts/medir_safras_fii.py",
    _RAIZ / "scripts/estudo_fii_corte_score.py",
)
#: Mede o número velho de propósito (compara com o motor novo).
DE_PROPOSITO_SEM_O_QUADRO = (_RAIZ / "scripts/medir_h6_idade_observacao.py",)


def _chamadas_do_motor(fonte: pathlib.Path) -> list[ast.Call]:
    arvore = ast.parse(fonte.read_text(encoding="utf-8"))
    achadas = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        f = no.func
        nome = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
        if nome == "reconstruct_snapshots":
            achadas.append(no)
    return achadas


def test_todo_chamador_de_producao_passa_os_proventos_gravados():
    for fonte in CHAMADORES:
        chamadas = _chamadas_do_motor(fonte)
        assert chamadas, f"{fonte.name}: nenhuma chamada achada (a trava ficou cega)"
        for c in chamadas:
            nomes = {k.arg for k in c.keywords}
            assert "dividendos_gravados" in nomes, (
                f"{fonte.name}:{c.lineno} chama reconstruct_snapshots sem "
                "dividendos_gravados: a decisao veria renda gravada depois dela")


def test_nenhum_outro_chamador_escapa_da_trava():
    conhecidos = {p.resolve() for p in (*CHAMADORES, *DE_PROPOSITO_SEM_O_QUADRO)}
    for pasta in ("core", "data_pipeline", "scripts", "services", "views"):
        base = _RAIZ / pasta
        if not base.exists():
            continue
        for fonte in base.rglob("*.py"):
            if fonte.resolve() in conhecidos:
                continue
            texto = fonte.read_text(encoding="utf-8", errors="ignore")
            if "reconstruct_snapshots(" in texto:
                assert not _chamadas_do_motor(fonte), (
                    f"{fonte.relative_to(_RAIZ)} chama reconstruct_snapshots: "
                    "inclua-o em CHAMADORES e passe dividendos_gravados")


def test_safras_entregam_ao_motor_as_linhas_gravadas_do_banco(monkeypatch):
    """Comportamento, nao so a forma: ``coletar`` passa ao motor exatamente o
    quadro que ``_load_dividendos_gravados`` leu (com ``created_at``), e nao o
    quadro de proventos de hoje que ``_load_frames`` entrega para os precos."""
    import sys

    import pandas as pd

    sys.path.insert(0, str(_RAIZ))
    from scripts import medir_safras_fii as m

    meses = pd.date_range("2019-01-31", periods=30, freq="ME")
    prices = pd.DataFrame({"ticker": "AAA11", "date": meses, "close": 100.0,
                           "adjusted_close": 100.0, "volume": 1.0, "source": "t"})
    hoje = pd.DataFrame({"ticker": ["AAA11"], "type": ["RENDIMENTO"],
                         "ex_date": ["2020-01-10"], "event_date": ["2020-01-10"],
                         "payment_date": ["2020-01-31"], "amount": [0.8]})
    gravados = hoje.assign(created_at=pd.Timestamp("2026-12-01", tz="UTC"))
    vistos: dict = {}

    def espiao(*args, **kwargs):
        vistos.update(kwargs)
        return []

    monkeypatch.setattr(m, "_load_frames", lambda conn: (
        prices, hoje, pd.DataFrame(), pd.DataFrame(),
        pd.DataFrame([{"ticker": "AAA11", "tipo": "tijolo"}])))
    monkeypatch.setattr(m, "_load_dividendos_gravados", lambda conn: gravados)
    monkeypatch.setattr(m, "_load_fita_mensal", lambda conn: None)
    monkeypatch.setattr(m, "_load_fita_diaria", lambda conn: None)
    monkeypatch.setattr(m, "reconstruct_snapshots", espiao)
    m.coletar(object())
    assert vistos.get("dividendos_gravados") is gravados


def test_gravacao_so_depois_da_decisao_bloqueia_com_a_causa_escrita():
    """Banco que so gravou proventos depois da decisao nao tem renda conhecida
    nela: o vazio e data de carga, e tem de aparecer escrito, nao como
    "nenhum fundo elegivel"."""
    import pandas as pd

    from data_pipeline.market.fii_pit import aviso_gravacao_tardia

    gravados = pd.DataFrame({"created_at": [pd.Timestamp("2026-06-05", tz="UTC"),
                                            pd.Timestamp("2026-09-01", tz="UTC")]})
    texto = aviso_gravacao_tardia(gravados, "2026-03-31")
    assert texto and "2026-06-05" in texto and "2026-03-31" in texto


def test_gravacao_anterior_a_decisao_nao_bloqueia():
    import pandas as pd

    from data_pipeline.market.fii_pit import aviso_gravacao_tardia

    gravados = pd.DataFrame({"created_at": [pd.Timestamp("2020-01-05", tz="UTC")]})
    assert aviso_gravacao_tardia(gravados, "2026-03-31") is None
    # sem coluna, sem linhas ou sem data: nada a afirmar (o motor ja recusa a falta da coluna)
    assert aviso_gravacao_tardia(pd.DataFrame(), "2026-03-31") is None
    assert aviso_gravacao_tardia(pd.DataFrame({"created_at": [None]}), "2026-03-31") is None


def test_amortizacao_ou_ticker_de_fora_nao_esconde_gravacao_tardia():
    """Codex P2 (#854): uma amortizacao gravada cedo, ou o provento de um ticker
    fora do universo, nao pode esconder que a RENDA dos fundos so foi gravada
    depois da decisao."""
    import pandas as pd

    from data_pipeline.market.fii_pit import aviso_gravacao_tardia

    gravados = pd.DataFrame({
        "ticker": ["AAAA11", "AAAA11", "ZZZZ11"],
        "type": ["AMORTIZAÇÃO", "RENDIMENTO", "RENDIMENTO"],
        "created_at": [pd.Timestamp("2020-01-05", tz="UTC"),
                       pd.Timestamp("2026-06-05", tz="UTC"),
                       pd.Timestamp("2020-02-01", tz="UTC")],
    })
    # sem a correcao o minimo seria 2020-01-05 e o aviso sumia
    texto = aviso_gravacao_tardia(gravados, "2026-03-31", ["AAAA11"])
    assert texto and "2026-06-05" in texto
    # sem universo, ainda so a renda conta: o ZZZZ11 de 2020 e renda e vale
    assert aviso_gravacao_tardia(gravados, "2026-03-31") is None
