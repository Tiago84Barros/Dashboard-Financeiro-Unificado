"""Liquidez de cada abril na medição da carteira de 20 empresas da B3."""
from datetime import date

import pandas as pd
import pytest

from scripts.medir_rota_valor_20_b3 import volumes_e_parados


def _mensal(linhas):
    return pd.DataFrame(linhas, columns=["ticker", "mes", "financeiro"])


def test_serie_mensal_nao_marca_todo_papel_como_parado():
    """O armazém guarda uma barra por mês: contar pregões zerava a carteira."""
    meses = [date(2024, 10, 1), date(2024, 11, 1), date(2024, 12, 1),
             date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 1)]
    linhas = [("CMIG4", m, 2100.0) for m in meses]
    linhas += [("SUMI3", date(2024, 6, 1), 500.0)]
    linhas += [("CMIG4", date(2025, 4, 1), 9e9)]  # depois de abril: não se vê
    volumes, parados = volumes_e_parados(_mensal(linhas), 2025)
    assert parados >= {"SUMI3"}
    assert "CMIG4" not in parados
    assert volumes == {"CMIG4": 100.0}  # mediana de 6 meses ÷ 21 pregões


def test_volume_e_mediana_e_nao_media():
    linhas = [("AAAA3", date(2025, 1, 1), 210.0), ("AAAA3", date(2025, 2, 1), 210.0),
              ("AAAA3", date(2025, 3, 1), 2.1e6)]
    assert volumes_e_parados(_mensal(linhas), 2025)[0] == {"AAAA3": 10.0}


def test_abril_so_com_banco_elegivel_nao_vira_caixa(monkeypatch):
    """A rota sem nenhuma empresa ainda pode ter banco que a regra põe na lista."""
    import core.b3_value_route as rota
    from scripts.medir_rota_valor_20_b3 import carteira_da_safra

    banco = {"Ticker": "BANK3", "classificacao": rota.SEM_EVIDENCIA, "valor_score": float("nan"),
             "margem_valor": 0.5, "forca_solvencia": float("nan"), "falhas_solvencia": [],
             "criticos_ausentes": ["P_FCO"], "ROE": 0.1, "n_anos_com_dividendo": 6,
             "explicacao": ""}
    tabela = pd.DataFrame([banco])
    monkeypatch.setattr(rota, "rank_value_opportunities", lambda quadro, selic: tabela)
    setores = pd.DataFrame({"ticker": ["BANK3"], "SETOR": ["Financeiro"]})
    assert carteira_da_safra(tabela, 0.1, 2020, {}, set(), setores) == (["BANK3"], ["BANK3"])
    assert carteira_da_safra(tabela.iloc[:0], 0.1, 2020, {}, set(), setores) == ([], [])


def test_fontes_fora_da_base_nao_trazem_dado_de_depois_do_corte():
    from datetime import date

    from scripts.medir_rota_valor_20_b3 import externas_do_corte

    assert externas_do_corte(date(2026, 12, 19)) == {
        "market.brapi_raw_payloads": "fetched_at < DATE '2026-12-20'",
        # Cotação ao vivo: a versão a deixa fora de propósito, e a medição a lê vazia.
        "market.b3_cotacao_atual": "FALSE"}


def test_rodada_da_base_viva_ou_de_outra_versao_nao_e_reaproveitada(tmp_path):
    """O pickle sem selo é aceito pela leitura comum; a pasta por versão o isola."""
    from scripts.medir_nota_fatores_b3 import caminho_do_cache
    from scripts.medir_oos_carteira_b3 import ler_rodada_em_cache
    from scripts.medir_rota_valor_20_b3 import cache_da_versao

    (tmp_path / caminho_do_cache(tmp_path, "Padrão").name).write_bytes(b"rodada viva sem selo")
    a, b = (cache_da_versao(tmp_path, v) for v in ("base_a", "base_b"))
    assert len({tmp_path, a, b}) == 3
    for pasta in (a, b):
        assert ler_rodada_em_cache(caminho_do_cache(pasta, "Padrão"), {}) is None
    assert cache_da_versao(None, "base_a") is None


@pytest.fixture
def rodar(tmp_path, monkeypatch):
    """``main()`` com a guarda de verdade e a conta trocada por uma de mentira."""
    from sqlalchemy import create_engine, text

    import scripts.medir_rota_valor_20_b3 as mod
    from core.base_validada import versao
    from core.base_validada.versao import BaseNaoValidada

    class _Leitor:
        versao, data_corte, engine = "base_a", date(2026, 12, 19), create_engine("sqlite://")
        _manifesto: dict = {}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def fonte_congelada(self, nome):
            raise BaseNaoValidada(nome)

    saida, cache = tmp_path / "medicao.json", tmp_path / "cache"
    saida.write_text("a medição anterior", encoding="utf-8")
    monkeypatch.setenv("SUPABASE_DB_URL_B3", "")
    monkeypatch.setattr(versao, "LeitorBase", _Leitor)
    monkeypatch.setattr(mod, "CAMINHO", saida)
    vistos = []

    def _rodar(*, engole_falha=False, extra=()):
        def conta(leitor, pasta):
            vistos.append(sorted(p.name for p in pasta.glob("oos_*")))
            if engole_falha:
                try:
                    with leitor.engine.connect() as con:
                        con.execute(text("SELECT 1 FROM market.fora_da_versao"))
                except BaseNaoValidada:
                    pass
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / "oos_x.pkl").write_bytes(b"rodada")
            return "medição nova"

        monkeypatch.setattr(mod, "_medir", conta)
        monkeypatch.setattr("sys.argv", ["medir", "--cache-dir", str(cache), *extra])
        return mod.main()

    return _rodar, saida, vistos, BaseNaoValidada


def test_falha_engolida_nao_troca_o_arquivo_nem_deixa_rodada_para_a_proxima(rodar):
    """A guarda só recusa a medição no fim: nada dela pode ter sido publicado antes."""
    _rodar, saida, vistos, recusa = rodar
    with pytest.raises(recusa):
        _rodar(engole_falha=True)
    assert saida.read_text(encoding="utf-8") == "a medição anterior"
    _rodar()
    assert vistos == [[], []]
    assert saida.read_text(encoding="utf-8") == "medição nova\n"


def test_rodada_conferida_e_reaproveitada_e_dry_run_nao_grava(rodar):
    _rodar, saida, vistos, _ = rodar
    _rodar(extra=("--dry-run",))
    _rodar(extra=("--dry-run",))
    assert vistos == [[], ["oos_x.pkl"]]
    assert saida.read_text(encoding="utf-8") == "a medição anterior"


def _cadastro(*tickers):
    return pd.DataFrame({"ticker": list(tickers), "SETOR": ["Financeiro"] * len(tickers)})


def test_cadastro_de_setores_e_o_da_tela(monkeypatch):
    """A tabela só traz a ON de vários bancos; a tela dá o setor também à PN e à Unit."""
    from scripts.medir_rota_valor_20_b3 import cadastro_de_setores

    monkeypatch.setattr("core.b3_db.load_setores", lambda: _cadastro("ITUB3"))
    monkeypatch.setattr("core.market_read.load_setores", lambda: _cadastro("ITUB3", "ITUB4"))
    assert set(cadastro_de_setores()["ticker"]) == {"ITUB3", "ITUB4"}


def test_sem_o_cadastro_da_tela_a_medicao_para(monkeypatch):
    """A tela aceita a tabela antiga como reserva; o estudo mediria outra carteira."""
    from scripts.medir_rota_valor_20_b3 import cadastro_de_setores

    monkeypatch.setattr("core.b3_db.load_setores", lambda: _cadastro("ITUB3"))
    monkeypatch.setattr("core.market_read.load_setores", lambda: pd.DataFrame())
    with pytest.raises(RuntimeError, match="cadastro"):
        cadastro_de_setores()
