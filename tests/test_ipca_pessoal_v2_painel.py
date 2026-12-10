"""Regras da aba IPCA Pessoal v2 compartilhadas entre a view Streamlit e a API web."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction

import pytest

from core.ipca_pessoal_v2 import painel
from core.ipca_pessoal_v2.catalogo import (
    CatalogoIpca,
    ItemCatalogo,
    parse_sidra,
    serializar_catalogo,
)
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal
from tests.test_ipca_pessoal_v2_catalogo import CABECALHO, linha

M1, M2, M3 = date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)


def _geral(mes, v):
    return ((mes, "7169"), ItemCatalogo(
        codigo="7169", nome="Indice geral", pai=None, nivel="indice_geral",
        peso_pct=Decimal("100"), variacao_pct=v, competencia=mes))


def _cat_geral(*pares):
    """Catálogo só com o índice geral: ``pares`` são (mes, variacao)."""
    return CatalogoIpca(itens=dict(_geral(m, v) for m, v in pares))


def _linhas_mes(mes, geral, v104, v105):
    return [
        linha(mes, cod, nome, var, val)
        for cod, nome, peso, variacao in (
            ("100", "Índice geral", "100", geral),
            ("101", "1. Grupo", "100", geral),
            ("102", "10. Subgrupo", "100", geral),
            ("103", "1001. Item", "100", geral),
            ("104", "1001001. Café", "75", v104),
            ("105", "1001002. Pão", "25", v105),
        )
        for var, val in (("63", variacao), ("66", peso))
    ]


def _catalogo(*meses_e_variacoes):
    """`meses_e_variacoes`: tuplas (mes, geral, v104, v105) em texto SIDRA ('0,35')."""
    linhas = [CABECALHO]
    for mes, geral, v104, v105 in meses_e_variacoes:
        linhas += _linhas_mes(mes, geral, v104, v105)
    return parse_sidra(linhas)


def _snapshot(catalogo, base, valid_from):
    return SnapshotPessoal(
        base=base,
        created_at=datetime(2021, 12, 31, tzinfo=timezone.utc),
        valid_from=valid_from,
        catalogo_sha256=catalogo.sha256,
        pesos={"104": 3, "105": 1},
    )


def test_textos_sao_os_da_view():
    assert painel.AVISO_BETA.startswith("⚠️ **Validação da reconstrução do IPCA por subitens pendente.**")
    assert "377 folhas SIDRA" in painel.AVISO_BETA
    assert "**Regra de ouro:**" in painel.EXPLICACAO_3_DEGRAUS
    assert "**Limitações conhecidas**" in painel.EXPLICACAO_3_DEGRAUS


def test_serie_oficial_acumula_mes_a_mes():
    assert painel.serie_oficial(CatalogoIpca(itens={}), []) == []
    cat = _cat_geral((M1, Decimal("1")), (M2, Decimal("2")))
    s = painel.serie_oficial(cat, [M1, M2])
    assert s == [Fraction(1, 100), Fraction(101, 100) * Fraction(102, 100) - 1]


def test_serie_oficial_mes_faltando_zera_ele_e_os_seguintes():
    cat = _cat_geral((M1, Decimal("1")), (M3, Decimal("1")))
    assert painel.serie_oficial(cat, [M1, M2, M3]) == [Fraction(1, 100), None, None]
    sem_valor = _cat_geral((M1, None))
    assert painel.serie_oficial(sem_valor, [M1]) == [None]


def test_acumulado_oficial_e_o_ultimo_da_serie_em_todo_prefixo():
    cat = _cat_geral((M1, Decimal("0.5")), (M2, Decimal("-0.2")), (M3, Decimal("1.1")))
    meses = [M1, M2, M3]
    serie = painel.serie_oficial(cat, meses)
    for i in range(1, 4):
        assert painel.acumulado_oficial(cat, meses[:i]) == serie[i - 1]
    assert painel.acumulado_oficial(cat, []) is None
    assert painel.acumulado_oficial(cat, [M1, date(2026, 4, 1)]) is None


def test_serie_variacoes_so_com_valor():
    cat = _cat_geral((M1, Decimal("1")), (M2, None))
    assert painel.serie_variacoes(cat) == {(M1, "7169"): Decimal("1")}


def test_catalogo_do_calculo_igual_estendido_e_diferente():
    base = date(2021, 12, 1)
    jan = date(2022, 1, 1)
    antigo = _catalogo((base, "0,35", "0,10", "0,20"))
    novo = _catalogo((base, "0,35", "0,10", "0,20"), (jan, "0,50", "0,30", "0,40"))
    snap = _snapshot(antigo, base, jan)
    # mesmo catálogo: devolve o próprio
    assert painel.catalogo_do_calculo(antigo, snap) is antigo
    # o IBGE publicou mês novo: o passado até a base é idêntico, atesta o SHA da cesta
    estendido = painel.catalogo_do_calculo(novo, snap)
    assert estendido is not None and estendido.sha256 == snap.catalogo_sha256
    assert estendido.itens == novo.itens
    # passado alterado: incompatível
    alterado = _catalogo((base, "9,99", "0,10", "0,20"), (jan, "0,50", "0,30", "0,40"))
    assert painel.catalogo_do_calculo(alterado, snap) is None


def test_cesta_mais_recente_desempata_por_sha():
    cat = _catalogo((date(2021, 12, 1), "0,35", "0,10", "0,20"))

    def cesta(dia, sha):
        s = _snapshot(cat, date(2021, 12, 1), date(2022, 1, 1))
        object.__setattr__(s, "created_at", datetime(2021, 12, dia, tzinfo=timezone.utc))
        object.__setattr__(s, "sha256", sha)
        return s

    velha, nova = cesta(10, "a"), cesta(20, "b")
    assert painel.cesta_mais_recente([velha, nova]) is nova
    assert painel.cesta_mais_recente([]) is None
    # mesmo instante: desempata pelo SHA
    igual_a, igual_b = cesta(15, "a"), cesta(15, "b")
    assert painel.cesta_mais_recente([igual_b, igual_a]) is igual_b


def test_catalogo_publicado_estrito(tmp_path, monkeypatch):
    monkeypatch.setattr(painel, "CAMINHO_CATALOGO", tmp_path / "nao_existe.json.gz")
    with pytest.raises(FileNotFoundError):
        painel.catalogo_publicado_estrito()
    cat = _catalogo((date(2021, 12, 1), "0,35", "0,10", "0,20"))
    arq = tmp_path / "ipca_catalogo.json.gz"
    arq.write_bytes(serializar_catalogo(cat))
    monkeypatch.setattr(painel, "CAMINHO_CATALOGO", arq)
    assert painel.catalogo_publicado_estrito().sha256 == cat.sha256
    arq.write_bytes(b"lixo")
    with pytest.raises(Exception):
        painel.catalogo_publicado_estrito()


class _RepoSoLeitura:
    """Falso repositório: só `listar` existe. Qualquer escrita levantaria AttributeError."""

    def __init__(self, cestas):
        self._cestas = cestas
        self.listou_para = None

    def listar(self, user_id, *, estrito=False):
        self.listou_para = user_id
        self.estrito = estrito
        return self._cestas


def test_cestas_do_dono_estrito_so_lista(monkeypatch):
    repo = _RepoSoLeitura(["cesta"])
    monkeypatch.setattr(painel, "get_engine", lambda: object())
    monkeypatch.setattr(painel, "RepositorioSnapshotsSqlAlchemy", lambda engine: "remoto")
    monkeypatch.setattr(painel, "ArmazemLocalCriptografado", lambda: "local")
    monkeypatch.setattr(painel, "RepositorioSnapshotsIpca", lambda remoto, local: repo)
    assert painel.cestas_do_dono_estrito("00000000-0000-0000-0000-000000000001") == ["cesta"]
    assert repo.listou_para == "00000000-0000-0000-0000-000000000001"
    assert repo.estrito is True


def test_cestas_do_dono_estrito_sem_chave_local_segue_so_remoto(monkeypatch):
    vistos = {}

    def armazem():
        raise RuntimeError("sem chave Fernet")

    monkeypatch.setattr(painel, "get_engine", lambda: object())
    monkeypatch.setattr(painel, "RepositorioSnapshotsSqlAlchemy", lambda engine: "remoto")
    monkeypatch.setattr(painel, "ArmazemLocalCriptografado", armazem)

    def fabrica(remoto, local):
        vistos["args"] = (remoto, local)
        return _RepoSoLeitura([])

    monkeypatch.setattr(painel, "RepositorioSnapshotsIpca", fabrica)
    assert painel.cestas_do_dono_estrito("u") == []
    assert vistos["args"] == ("remoto", None)


def test_cestas_do_dono_estrito_levanta_sem_dono_ou_sem_banco(monkeypatch):
    with pytest.raises(ValueError):
        painel.cestas_do_dono_estrito("")
    monkeypatch.setattr(painel, "get_engine", lambda: None)
    with pytest.raises(RuntimeError):
        painel.cestas_do_dono_estrito("u")


def test_resumo_do_resultado_comeca_na_vigencia_e_bate_com_as_pecas():
    from core.ipca_pessoal_v2 import calcular_laspeyres

    base, jan, fev = date(2021, 12, 1), date(2022, 1, 1), date(2022, 2, 1)
    cat = _catalogo((base, "0,35", "0,10", "0,20"), (jan, "1,00", "2,00", "2,00"),
                    (fev, "2,00", "3,00", "3,00"))
    for vigencia, meses in ((jan, [jan, fev]), (fev, [fev])):
        snap = _snapshot(cat, base, vigencia)
        res = calcular_laspeyres(catalogo=painel.catalogo_do_calculo(cat, snap), snapshot=snap,
                                 serie_variacoes=painel.serie_variacoes(cat), fim=fev)
        resumo = painel.resumo_do_resultado(res, cat)
        assert (resumo.inicio, resumo.fim) == (meses[0], meses[-1])
        assert resumo.serie_oficial == tuple(painel.serie_oficial(cat, meses))
        assert resumo.oficial == painel.acumulado_oficial(cat, meses)
        assert resumo.pessoal == res.pontos[-1].acumulado
        assert resumo.diferenca == resumo.pessoal - resumo.oficial


def test_resumo_do_resultado_sem_oficial_deixa_diferenca_vazia():
    from core.ipca_pessoal_v2 import calcular_laspeyres

    base, jan, fev = date(2021, 12, 1), date(2022, 1, 1), date(2022, 2, 1)
    cat = _catalogo((base, "0,35", "0,10", "0,20"), (jan, "1,00", "2,00", "2,00"),
                    (fev, "2,00", "3,00", "3,00"))
    snap = _snapshot(cat, base, jan)
    res = calcular_laspeyres(catalogo=painel.catalogo_do_calculo(cat, snap), snapshot=snap,
                             serie_variacoes=painel.serie_variacoes(cat), fim=fev)
    so_jan = _cat_geral((jan, Decimal("1")))  # índice geral sem fevereiro
    resumo = painel.resumo_do_resultado(res, so_jan)
    assert resumo.oficial is None and resumo.diferenca is None
    assert resumo.pessoal == res.pontos[-1].acumulado


def test_resumo_do_resultado_sem_pontos_levanta():
    from dataclasses import dataclass

    @dataclass
    class _Vazio:
        pontos: tuple = ()

    with pytest.raises(ValueError):
        painel.resumo_do_resultado(_Vazio(), _cat_geral())
