"""Balanços de emissores estrangeiros (20-F/40-F) no leitor do companyfacts.

O que se garante aqui:
  1. o caminho americano (10-K, USD) não muda: mesmas linhas, mesmo hash, mesmo
     rótulo de versão, sem colunas de procedência;
  2. o emissor estrangeiro sai na MOEDA DE ORIGEM, sem conversão, com formulário,
     taxonomia e data de arquivamento (ponto no tempo);
  3. uma linha nunca mistura moedas nem taxonomias;
  4. quem não é emissor estrangeiro (só 10-K, só 6-K, fundo sem `Assets`) não vira
     linha.
"""
from datetime import date

import data_pipeline.us.edgar_facts as ef
from data_pipeline.us.edgar_facts import LEITURA_US, Leitura


def _serie(valores: dict[str, float], filed: dict[str, str], *, form="20-F",
           duracao: bool, accn_prefixo="0001") -> list[dict]:
    out = []
    for i, (end, val) in enumerate(valores.items()):
        e = {"end": end, "val": val, "filed": filed[end], "form": form,
             "accn": f"{accn_prefixo}-{end}"}
        if duracao:
            e["start"] = f"{int(end[:4]) - 1}-{end[5:]}"
            # 1 dia depois: o ano fiscal de 365 dias fecha em `end`
            e["start"] = f"{int(end[:4])}-01-01" if end.endswith("12-31") else e["start"]
        out.append(e)
    return out


def _tag(unit, entradas):
    return {"units": {unit: entradas}}


_FILED = {"2022-12-31": "2023-03-30", "2023-12-31": "2024-03-28"}


def _cf_ifrs_cad(form="40-F"):
    ass = _serie({"2022-12-31": 1000.0, "2023-12-31": 1200.0}, _FILED, form=form, duracao=False)
    eq_pai = _serie({"2022-12-31": 400.0, "2023-12-31": 500.0}, _FILED, form=form, duracao=False)
    eq_tot = _serie({"2022-12-31": 450.0, "2023-12-31": 560.0}, _FILED, form=form, duracao=False)
    lucro = _serie({"2022-12-31": 80.0, "2023-12-31": 95.0}, _FILED, form=form, duracao=True)
    lucro_pai = _serie({"2022-12-31": 70.0, "2023-12-31": 90.0}, _FILED, form=form, duracao=True)
    lpa = _serie({"2022-12-31": 0.7, "2023-12-31": 0.9}, _FILED, form=form, duracao=True)
    rec = _serie({"2022-12-31": 900.0, "2023-12-31": 1000.0}, _FILED, form=form, duracao=True)
    cfo = _serie({"2022-12-31": 120.0, "2023-12-31": 150.0}, _FILED, form=form, duracao=True)
    return {"cik": 9999, "facts": {"ifrs-full": {
        "Assets": _tag("CAD", ass),
        "EquityAttributableToOwnersOfParent": _tag("CAD", eq_pai),
        "Equity": _tag("CAD", eq_tot),
        "ProfitLoss": _tag("CAD", lucro),
        "ProfitLossAttributableToOwnersOfParent": _tag("CAD", lucro_pai),
        "BasicEarningsLossPerShare": _tag("CAD/shares", lpa),
        "Revenue": _tag("CAD", rec),
        "CashFlowsFromUsedInOperatingActivities": _tag("CAD", cfo),
    }}}


# ── 1. caminho americano intacto ──────────────────────────────────────────────
def _cf_us():
    ass = _serie({"2022-12-31": 10.0, "2023-12-31": 12.0}, _FILED, form="10-K", duracao=False)
    ni = _serie({"2022-12-31": 1.0, "2023-12-31": 2.0}, _FILED, form="10-K", duracao=True)
    return {"cik": 1, "facts": {"us-gaap": {
        "Assets": _tag("USD", ass), "NetIncomeLoss": _tag("USD", ni)}}}


def test_americano_igual_com_leitura_explicita_e_sem_procedencia():
    cf = _cf_us()
    for build in (ef.build_balance_rows, ef.build_income_rows, ef.build_cashflow_rows):
        assert build(cf, "X") == build(cf, "X", LEITURA_US)
    for r in ef.build_balance_rows(cf, "X"):
        assert r["currency"] == "USD" and r["source_version"] == ef.PARSER_VERSION
        assert "source_form" not in r and "source_taxonomy" not in r


def test_americano_ignora_20f_e_estrangeiro_ignora_10k():
    assert ef.build_balance_rows(_cf_ifrs_cad("20-F")) == []
    assert ef.build_foreign_rows(_cf_us())["balance_sheets"] == []


def test_hash_ignora_procedencia_mas_enxerga_a_moeda():
    # o mesmo numero em 20-F e em 40-F tem o mesmo hash (formulario e metadado de
    # procedencia, fora do hash); a moeda e insumo, entra no hash
    def h(cf):
        return ef.build_foreign_rows(cf)["balance_sheets"][-1]["content_hash"]
    assert h(_cf_ifrs_cad("20-F")) == h(_cf_ifrs_cad("40-F"))
    outra = _cf_ifrs_cad("20-F")
    for tag in outra["facts"]["ifrs-full"].values():
        tag["units"] = {("USD" if u == "CAD" else "USD/shares" if u == "CAD/shares" else u): v
                        for u, v in tag["units"].items()}
    assert h(outra) != h(_cf_ifrs_cad("20-F"))


# ── 2. estrangeiro: moeda de origem, procedência e PIT ────────────────────────
def test_ifrs_cad_sai_em_cad_com_procedencia_e_pit():
    out = ef.build_foreign_rows(_cf_ifrs_cad("40-F"), "ABC")
    bal = {r["fiscal_year"]: r for r in out["balance_sheets"]}
    assert set(bal) == {2022, 2023}
    r = bal[2023]
    assert r["currency"] == "CAD"                      # sem conversao
    assert r["total_assets"] == 1200.0
    assert r["total_equity"] == 500.0                  # controlador, nao o consolidado
    assert r["total_equity_incl_nci"] == 560.0
    assert r["source_form"] == "40-F" and r["source_taxonomy"] == "ifrs-full"
    assert r["source_version"] == ef.PARSER_VERSION_ESTRANGEIRO
    assert r["available_at"] == date(2024, 3, 28)      # arquivamento = PIT
    assert r["reference_date"] == date(2023, 12, 31)

    inc = {r["fiscal_year"]: r for r in out["income_statements"]}[2023]
    assert inc["net_income"] == 90.0                   # do controlador
    assert inc["eps"] == 0.9                           # CAD/shares lido, nao USD/shares
    assert inc["revenue"] == 1000.0 and inc["currency"] == "CAD"
    cash = {r["fiscal_year"]: r for r in out["cash_flow_statements"]}[2023]
    assert cash["operating_cash_flow"] == 150.0


def test_lucro_consolidado_so_na_falta_do_controlador():
    cf = _cf_ifrs_cad()
    del cf["facts"]["ifrs-full"]["ProfitLossAttributableToOwnersOfParent"]
    inc = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["income_statements"]}[2023]
    assert inc["net_income"] == 95.0


def test_20f_a_emenda_conta_como_20f_e_a_mais_antiga_vence():
    cf = _cf_ifrs_cad("20-F")
    cf["facts"]["ifrs-full"]["Assets"]["units"]["CAD"].append(
        {"end": "2023-12-31", "val": 1300.0, "filed": "2024-09-01",
         "form": "20-F/A", "accn": "0001-emenda"})
    r = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["balance_sheets"]}[2023]
    assert r["total_assets"] == 1200.0 and r["available_at"] == date(2024, 3, 28)


def test_divida_so_de_emprestimos_arrendamento_fica_de_fora():
    cf = _cf_ifrs_cad()
    f = _FILED
    cf["facts"]["ifrs-full"]["Borrowings"] = _tag(
        "CAD", _serie({"2023-12-31": 300.0}, f, duracao=False))
    cf["facts"]["ifrs-full"]["LeaseLiabilities"] = _tag(
        "CAD", _serie({"2023-12-31": 77.0}, f, duracao=False))
    r = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["balance_sheets"]}[2023]
    assert r["total_debt"] == 300.0


def test_borrowings_total_nao_soma_com_as_partes():
    cf = _cf_ifrs_cad()
    f = _FILED
    cf["facts"]["ifrs-full"]["Borrowings"] = _tag(
        "CAD", _serie({"2023-12-31": 300.0}, f, duracao=False))
    cf["facts"]["ifrs-full"]["LongtermBorrowings"] = _tag(
        "CAD", _serie({"2023-12-31": 220.0}, f, duracao=False))
    cf["facts"]["ifrs-full"]["ShorttermBorrowings"] = _tag(
        "CAD", _serie({"2023-12-31": 80.0}, f, duracao=False))
    r = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["balance_sheets"]}[2023]
    assert r["total_debt"] == 300.0                    # 220 + 80, nao 600


def test_acoes_pela_capa_do_20f():
    cf = _cf_ifrs_cad("20-F")
    cf["facts"]["dei"] = {"EntityCommonStockSharesOutstanding": _tag("shares", [
        {"end": "2024-03-01", "val": 111.0, "filed": "2024-03-28", "form": "20-F",
         "accn": "0001-2023-12-31"}])}
    r = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["balance_sheets"]}[2023]
    assert r["shares_outstanding"] == 111.0


# ── 3. nunca mistura moeda nem taxonomia ──────────────────────────────────────
def test_moeda_de_conveniencia_nao_entra_onde_a_principal_cobre():
    cf = _cf_ifrs_cad("20-F")
    # a mesma data tambem publicada em USD (conveniencia); 2021 so existe em USD
    usd = _serie({"2021-12-31": 700.0, "2023-12-31": 880.0},
                 {"2021-12-31": "2022-03-30", "2023-12-31": "2024-03-28"},
                 form="20-F", duracao=False)
    cf["facts"]["ifrs-full"]["Assets"]["units"]["USD"] = usd
    bal = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["balance_sheets"]}
    assert bal[2023]["currency"] == "CAD" and bal[2023]["total_assets"] == 1200.0
    assert bal[2021]["currency"] == "USD" and bal[2021]["total_assets"] == 700.0
    assert [x.moeda for x in ef.perfil_estrangeiro(cf)] == ["CAD", "USD"]


def test_uma_taxonomia_por_emissor():
    cf = _cf_ifrs_cad("20-F")
    cf["facts"]["us-gaap"] = {"Assets": _tag("CAD", _serie(
        {"2023-12-31": 5.0}, _FILED, form="20-F", duracao=False))}
    (leitura, *_) = ef.perfil_estrangeiro(cf)
    assert leitura.taxonomias[0] == "ifrs-full"        # cobre mais periodos


def test_us_gaap_em_20f_usd_funciona_com_mapa_us_gaap():
    ass = _serie({"2023-12-31": 50.0}, _FILED, form="20-F", duracao=False)
    ni = _serie({"2023-12-31": 5.0}, _FILED, form="20-F", duracao=True)
    cf = {"cik": 7, "facts": {"us-gaap": {
        "Assets": _tag("USD", ass), "NetIncomeLoss": _tag("USD", ni)}}}
    out = ef.build_foreign_rows(cf)
    b, i = out["balance_sheets"][0], out["income_statements"][0]
    assert b["currency"] == "USD" and b["source_taxonomy"] == "us-gaap"
    assert b["source_form"] == "20-F" and i["net_income"] == 5.0


# ── 4. quem não é emissor estrangeiro não vira linha ─────────────────────────
def test_sem_assets_de_20f_nao_ha_linha():
    so_6k = _cf_ifrs_cad("6-K")
    so_10q = _cf_ifrs_cad("10-Q")
    sem_assets = _cf_ifrs_cad("20-F")
    del sem_assets["facts"]["ifrs-full"]["Assets"]          # fundo: so lucro/capa
    for cf in (so_6k, so_10q, sem_assets, {"cik": 1, "facts": {}}, {}):
        assert ef.perfil_estrangeiro(cf) == []
        out = ef.build_foreign_rows(cf)
        assert all(rows == [] for rows in out.values())


def test_valor_por_acao_nao_vira_moeda_do_balanco():
    cf = _cf_ifrs_cad("20-F")
    cf["facts"]["ifrs-full"]["Assets"]["units"]["CAD/shares"] = _serie(
        {"2023-12-31": 1.0}, _FILED, form="20-F", duracao=False)
    assert [x.moeda for x in ef.perfil_estrangeiro(cf)] == ["CAD"]


# ── Leitura: unidade ──────────────────────────────────────────────────────────
def test_unidade_acompanha_a_moeda():
    cad = Leitura(forms=("20-F",), moeda="CAD", estrangeira=True)
    assert cad.unidade("USD") == "CAD"
    assert cad.unidade("USD/shares") == "CAD/shares"
    assert cad.unidade("shares") == "shares"
    assert LEITURA_US.unidade("USD/shares") == "USD/shares"


# ── script de carga: modo `estrangeiras` ──────────────────────────────────────
import gzip  # noqa: E402
import json  # noqa: E402

from data_pipeline.us import repository as repo  # noqa: E402
from scripts import ingerir_fundamentos_deslistadas_por_cik_us as mod  # noqa: E402


def test_sem_sic_nao_exclui_estrangeiro_mas_investimento_exclui():
    assert mod.classificar("", exigir_sic=False) is None
    assert mod.classificar(None, exigir_sic=False) is None
    assert mod.classificar("6799", exigir_sic=False) == "sic_investimento"
    assert mod.classificar("6189", exigir_sic=False) == "sic_securitizacao"
    assert mod.classificar("") == "sem_sic"            # o modo americano nao mudou


def test_separar_alvos_estrangeiro_mantem_cik_sem_perfil():
    saidas = [{"cik": "0000000001"}, {"cik": "0000000002"}, {"cik": "0000000003"}]
    ents = {"0000000002": {"sic": "6799", "http_status": 200}}
    alvos, cont = mod.separar_alvos(saidas, ents, True, exigir_sic=False)
    assert [a["cik"] for a in alvos] == ["0000000001", "0000000003"]
    assert cont == {"sic_investimento": 1}


def test_fundo_so_com_balanco_fica_de_fora_pelos_fatos():
    cf = _cf_ifrs_cad("20-F")
    for t in ("ProfitLoss", "ProfitLossAttributableToOwnersOfParent", "Revenue",
              "BasicEarningsLossPerShare", "CashFlowsFromUsedInOperatingActivities"):
        del cf["facts"]["ifrs-full"][t]
    assert mod.montar_linhas_estrangeira(cf) == ({}, "so_balanco")
    assert mod.montar_linhas_estrangeira(_cf_us()) == ({}, "sem_20f_40f")
    linhas, motivo = mod.montar_linhas_estrangeira(_cf_ifrs_cad("40-F"))
    assert motivo == "" and mod._moeda_principal(linhas) == "CAD"


def test_perfil_estrangeiro_leva_a_moeda_do_emissor():
    p = mod.perfil_da_entidade("0000000009", {"nome": "X", "sic": ""}, ativa=True,
                               moeda="BRL")
    assert p["currency"] == "BRL" and p["is_active"] is True


def test_baixar_estrangeira_usa_o_cache_e_nao_toca_a_rede(tmp_path):
    cf = _cf_ifrs_cad("40-F")
    with gzip.open(tmp_path / "0000009999.json.gz", "wt", encoding="utf-8") as fh:
        json.dump(cf, fh)

    class _SemRede:
        def _get(self, url):
            raise AssertionError("nao devia ir a rede")

    estado, linhas = mod._baixar(_SemRede(), "0000009999", estrangeira=True,
                                 cache=tmp_path)
    assert estado == "ok" and linhas["balance_sheets"][0]["currency"] == "CAD"


def test_baixar_estrangeira_grava_no_cache_o_que_baixou(tmp_path):
    cf = _cf_ifrs_cad("20-F")

    class _Rede:
        def _get(self, url):
            return cf

    cache = tmp_path / "novo"
    assert mod._baixar(_Rede(), "0000009999", estrangeira=True, cache=cache)[0] == "ok"
    assert (cache / "0000009999.json.gz").exists()
    assert mod._baixar(_Rede(), "0000009999", estrangeira=False)[0] == "sem_demonstracoes"


# ── repositorio: procedencia ──────────────────────────────────────────────────
class _Conn:
    pass


def test_faltam_colunas_de_procedencia(monkeypatch):
    monkeypatch.setattr(repo, "colunas_da_tabela",
                        lambda conn, t: {"id"} if t == "balance_sheets"
                        else {"source_form", "source_taxonomy"})
    assert repo.faltam_colunas_de_procedencia(_Conn()) == [
        "balance_sheets.source_form", "balance_sheets.source_taxonomy"]
    monkeypatch.setattr(repo, "colunas_da_tabela",
                        lambda conn, t: {"source_form", "source_taxonomy"})
    assert repo.faltam_colunas_de_procedencia(_Conn()) == []


def test_upsert_tira_a_procedencia_quando_a_coluna_nao_existe(monkeypatch):
    vistos = {}
    monkeypatch.setattr(repo, "colunas_da_tabela", lambda conn, t: {"company_id"})
    monkeypatch.setattr(repo, "_exec_many",
                        lambda conn, table, payload, conflict=None: vistos.setdefault("p", payload) or len(payload))
    row = ef.build_foreign_rows(_cf_ifrs_cad("40-F"), None)["balance_sheets"][0]
    assert "source_form" in row
    repo.upsert_statements(_Conn(), "balance_sheets", 1, None, [row])
    assert all("source_form" not in p and "source_taxonomy" not in p for p in vistos["p"])
    # com as colunas presentes, a procedencia segue
    vistos.clear()
    monkeypatch.setattr(repo, "colunas_da_tabela",
                        lambda conn, t: {"source_form", "source_taxonomy"})
    repo.upsert_statements(_Conn(), "balance_sheets", 1, None, [row])
    assert vistos["p"][0]["source_form"] == "40-F"


# ── achados do Codex no #884 ──────────────────────────────────────────────────
def _filed_anos(*anos):
    return {f"{a}-12-31": f"{a + 1}-03-30" for a in anos}


def test_troca_de_moeda_linha_so_de_acoes_nao_cobre_o_periodo():
    """Achado 1: EPS na moeda antiga nao pode tirar a DRE da moeda nova."""
    f = _filed_anos(2021, 2022, 2023)
    ifrs = {
        # BRL tem mais periodos de balanco: e a moeda principal
        "Assets": {"units": {
            "BRL": _serie({"2021-12-31": 10.0, "2022-12-31": 11.0, "2023-12-31": 12.0},
                          f, duracao=False),
            "USD": _serie({"2023-12-31": 2.4}, f, duracao=False)}},
        "Revenue": {"units": {
            "BRL": _serie({"2021-12-31": 100.0, "2022-12-31": 110.0}, f, duracao=True),
            "USD": _serie({"2023-12-31": 24.0}, f, duracao=True)}},
        # 2023 em BRL so tem LPA (valor por acao), sem nenhuma demonstracao
        "BasicEarningsLossPerShare": {"units": {
            "BRL/shares": _serie({"2023-12-31": 0.5}, f, duracao=True)}},
    }
    cf = {"cik": 1234, "facts": {"ifrs-full": ifrs}}
    assert [x.moeda for x in ef.perfil_estrangeiro(cf)] == ["BRL", "USD"]
    dre = {r["fiscal_year"]: r for r in ef.build_foreign_rows(cf)["income_statements"]}
    assert dre[2023]["currency"] == "USD" and dre[2023]["revenue"] == 24.0
    assert dre[2022]["currency"] == "BRL" and dre[2022]["revenue"] == 110.0


def test_linha_so_de_acoes_ainda_sai_quando_ninguem_tem_demonstracao():
    f = _filed_anos(2023)
    cf = {"cik": 1234, "facts": {"ifrs-full": {
        "Assets": _tag("BRL", _serie({"2023-12-31": 12.0}, f, duracao=False)),
        "BasicEarningsLossPerShare": {"units": {
            "BRL/shares": _serie({"2023-12-31": 0.5}, f, duracao=True)}}}}}
    dre = ef.build_foreign_rows(cf)["income_statements"]
    assert [r["fiscal_year"] for r in dre] == [2023]       # nao some, so nao cobre


def _cf_com_divida(**tags):
    cf = _cf_ifrs_cad()
    for nome, val in tags.items():
        cf["facts"]["ifrs-full"][nome] = _tag(
            "CAD", _serie({"2023-12-31": val}, _FILED, duracao=False))
    return {r["fiscal_year"]: r
            for r in ef.build_foreign_rows(cf)["balance_sheets"]}[2023]


def test_curto_prazo_em_partes_soma_as_duas():
    """Achado 2: emprestimo de curto prazo + parcela circulante do longo se somam."""
    r = _cf_com_divida(ShorttermBorrowings=80.0, CurrentPortionOfLongtermBorrowings=20.0)
    assert r["short_term_debt"] == 100.0 and r["total_debt"] == 100.0


def test_curto_prazo_so_uma_parte_vale_sozinha():
    assert _cf_com_divida(ShorttermBorrowings=80.0)["short_term_debt"] == 80.0
    assert _cf_com_divida(
        CurrentPortionOfLongtermBorrowings=20.0)["short_term_debt"] == 20.0


def test_curto_prazo_combinado_vence_as_partes():
    r = _cf_com_divida(CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings=150.0,
                       ShorttermBorrowings=80.0,
                       CurrentPortionOfLongtermBorrowings=20.0)
    assert r["short_term_debt"] == 150.0                   # as partes ja estao nele


def test_curto_prazo_em_partes_nao_soma_com_o_total_borrowings():
    r = _cf_com_divida(Borrowings=300.0, ShorttermBorrowings=80.0,
                       CurrentPortionOfLongtermBorrowings=20.0)
    assert r["short_term_debt"] == 100.0 and r["long_term_debt"] is None
    assert r["total_debt"] == 100.0                        # Borrowings so vale sem partes


def test_cache_truncado_conta_como_ausente_e_baixa_de_novo(tmp_path):
    """Achado 3: gzip cortado nao derruba o lote."""
    cf = _cf_ifrs_cad("20-F")
    bom = tmp_path / "bom.gz"
    with gzip.open(bom, "wt", encoding="utf-8") as fh:
        json.dump(cf, fh)
    dados = bom.read_bytes()
    (tmp_path / "0000009999.json.gz").write_bytes(dados[: len(dados) // 2])
    (tmp_path / "0000008888.json.gz").write_bytes(b"isto nao e gzip")
    with gzip.open(tmp_path / "0000007777.json.gz", "wt", encoding="utf-8") as fh:
        fh.write('{"facts": {')                            # gzip ok, JSON cortado
    baixados = []

    class _Rede:
        def _get(self, url):
            baixados.append(url)
            return cf

    for cik in ("0000009999", "0000008888", "0000007777"):
        assert mod._facts_do_cache(tmp_path, cik) is None
        assert mod._baixar(_Rede(), cik, estrangeira=True, cache=tmp_path)[0] == "ok"
    assert len(baixados) == 3
    # a baixa de novo regravou o cache: agora le sem rede
    assert mod._facts_do_cache(tmp_path, "0000009999") == cf
