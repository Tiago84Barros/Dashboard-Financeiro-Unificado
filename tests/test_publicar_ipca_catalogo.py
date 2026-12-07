"""Publicador do catálogo do IPCA por subitem (rotina de publicação)."""
from datetime import date
from decimal import Decimal

from core.ipca_pessoal_v2.catalogo import (
    CatalogoIpca,
    ItemCatalogo,
    serializar_catalogo,
)
from scripts import publicar_ipca_catalogo as pub


def _blob(*meses):
    """Catálogo sintético com um índice geral por mês."""
    itens = {}
    for m in meses:
        itens[(m, "7169")] = ItemCatalogo("7169", "Índice geral", None, "indice_geral",
                                          Decimal("100"), Decimal("0.5"), m)
    return serializar_catalogo(CatalogoIpca(itens=itens))


REAL = _blob(date(2025, 1, 1), date(2025, 2, 1))


def _coletor(chamadas, falha_em=()):
    def coletar(inicio, fim, destino):
        chamadas.append((inicio, fim))
        if fim in falha_em:
            raise RuntimeError("mes ainda nao publicado")
        destino.write_bytes(REAL)
    return coletar


def test_grava_ate_o_mes_passado(tmp_path):
    chamadas = []
    saida = tmp_path / "c.json.gz"
    rc = pub.main(["--saida", str(saida)], coletar=_coletor(chamadas), hoje=date(2026, 12, 7))
    assert rc == 0
    assert chamadas == [(pub.INICIO_PADRAO, date(2026, 11, 1))]
    assert saida.read_bytes() == REAL


def test_mes_passado_ainda_nao_saiu_tenta_o_retrasado(tmp_path):
    chamadas = []
    rc = pub.main(["--saida", str(tmp_path / "c.json.gz")],
                  coletar=_coletor(chamadas, falha_em={date(2026, 11, 1)}),
                  hoje=date(2026, 12, 7))
    assert rc == 0
    assert [f for _, f in chamadas] == [date(2026, 11, 1), date(2026, 10, 1)]


def test_falha_nos_dois_meses_preserva_o_arquivo(tmp_path):
    saida = tmp_path / "c.json.gz"
    saida.write_bytes(b"antigo")
    rc = pub.main(["--saida", str(saida)],
                  coletar=_coletor([], falha_em={date(2026, 11, 1), date(2026, 10, 1)}),
                  hoje=date(2026, 12, 7))
    assert rc == 1
    assert saida.read_bytes() == b"antigo"


def test_dry_run_nao_grava_e_recomeca_do_primeiro_mes_do_arquivo(tmp_path):
    saida = tmp_path / "c.json.gz"
    saida.write_bytes(REAL)
    chamadas = []
    rc = pub.main(["--saida", str(saida), "--dry-run"], coletar=_coletor(chamadas),
                  hoje=date(2026, 12, 7))
    assert rc == 0
    assert chamadas[0][0] == date(2025, 1, 1)
    assert saida.read_bytes() == REAL


def test_recusa_catalogo_que_perderia_meses_ja_publicados(tmp_path):
    """Novembro falhou, outubro passou: não pode trocar o arquivo por um menor."""
    saida = tmp_path / "c.json.gz"
    completo = _blob(date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 1))
    saida.write_bytes(completo)
    rc = pub.main(["--saida", str(saida)], coletar=_coletor([]), hoje=date(2026, 12, 7))
    assert rc == 1
    assert saida.read_bytes() == completo


def test_falha_na_escrita_nao_trunca_o_arquivo_bom(tmp_path, monkeypatch):
    saida = tmp_path / "c.json.gz"
    antigo = _blob(date(2025, 1, 1))
    saida.write_bytes(antigo)
    original = type(saida).write_bytes

    def quebra(self, dados):
        if self.suffix == ".tmp":
            original(self, dados[:5])
            raise OSError("disco cheio")
        return original(self, dados)

    monkeypatch.setattr(type(saida), "write_bytes", quebra)
    try:
        pub.main(["--saida", str(saida)], coletar=_coletor([]), hoje=date(2026, 12, 7))
    except OSError:
        pass
    assert saida.read_bytes() == antigo
    assert not list(tmp_path.glob("*.tmp"))


def test_agenda_e_carimbo_conhecem_o_alvo():
    from core.publicacao_agenda import ALVOS
    from scripts import atualizar_vitrines as av

    alvo = next(a for a in ALVOS if a.chave == "ipca_catalogo")
    assert alvo.artefatos == ("data/public/ipca_catalogo.json.gz",)
    assert av.CARIMBO["ipca_catalogo"][0] == "arquivo"
    # Arquivo canônico não tem data de geração: o carimbo é None, não erro.
    assert av._carimbo_do_arquivo("data/public/ipca_catalogo.json.gz") is None
