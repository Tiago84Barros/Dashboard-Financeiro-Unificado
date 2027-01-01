"""Rendimentos dos FIIs, armazém → Supabase: só insere, e não conta duas vezes."""
from __future__ import annotations

import inspect
from datetime import date, datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest

from core.dividend_types import proventos_por_evento
from scripts import publish_fii_rendimentos_from_local as pub


def linha(ticker="AAAA11", ex=date(2026, 12, 14), pag=date(2026, 12, 21), valor="0.65",
          tipo="RENDIMENTO", visto=datetime(2026, 12, 17)):
    return {"ticker": ticker, "ex_date": ex, "payment_date": pag, "amount": Decimal(valor),
            "type": tipo, "source": "brapi.dev", "created_at": visto}


def test_so_vai_o_que_o_destino_nao_tem():
    velha, nova = linha(), linha(ex=date(2026, 12, 30), pag=date(2027, 1, 15))
    assert pub.escolher_novas([velha, nova], [velha]) == ([nova], 1)  # a velha já está lá


def test_data_de_pagamento_corrigida_nao_entra_de_novo():
    # A fonte corrige a data e grava outra linha: somadas, o rendimento dobra.
    assert pub.escolher_novas([linha(pag=date(2026, 12, 23))], [linha()]) == ([], 1)


def test_parcelas_do_mesmo_valor_entram_todas():
    # Mesma data-com e mesmo valor, pagas em meses diferentes: são dois pagamentos.
    dez, mar = linha(pag=date(2026, 12, 21)), linha(pag=date(2027, 3, 21))
    assert pub.escolher_novas([dez, mar], []) == ([dez, mar], 0)
    assert pub.escolher_novas([dez, mar], [dez]) == ([mar], 1)


@pytest.mark.parametrize("dias, entra", [(31, False), (32, True)])
def test_correcao_e_parcela_usam_o_mesmo_prazo_da_leitura(dias, entra):
    base = linha()
    outra = linha(pag=base["payment_date"] + timedelta(days=dias))
    novas, _ = pub.escolher_novas([outra], [base])
    assert bool(novas) is entra
    lido = proventos_por_evento(pd.DataFrame([base, outra]))
    assert len(lido) == (2 if entra else 1)


@pytest.mark.parametrize("sem_data", [None, date(2026, 12, 14)])
def test_linha_sem_data_nao_entra_ao_lado_da_que_tem(sem_data):
    certa = linha(pag=date(2027, 3, 21))
    assert pub.escolher_novas([linha(pag=sem_data)], [certa]) == ([], 1)


def test_diferenca_de_arredondamento_nao_e_outro_rendimento():
    assert pub.escolher_novas([linha(valor="1.775891")], [linha(valor="1.77589")]) == ([], 1)


def test_repeticao_dentro_do_armazem_fica_com_a_vista_por_ultimo():
    errada = linha(pag=date(2026, 12, 23), visto=datetime(2026, 12, 15))
    certa = linha(pag=date(2026, 12, 21), visto=datetime(2026, 12, 17))
    assert pub.escolher_novas([errada, certa], []) == ([certa], 1)
    assert pub.escolher_novas([certa, errada], []) == ([certa], 1)


@pytest.mark.parametrize("outra", [
    {"valor": "0.21"}, {"tipo": "AMORTIZAÇÃO"}, {"ticker": "BBBB11"}, {"ex": date(2026, 11, 14)}])
def test_pagamento_de_fato_diferente_entra(outra):
    nova = linha(**outra)
    assert pub.escolher_novas([nova], [linha()]) == ([nova], 0)


def test_sem_data_com_compara_pela_de_pagamento():
    a = linha(ex=None)
    assert pub.escolher_novas([a], [a]) == ([], 1)


def test_janela_recua_ate_a_ultima_data_do_destino():
    hoje = date(2027, 1, 1)
    assert pub.inicio_da_janela(hoje, date(2026, 12, 30)) == date(2026, 9, 1)
    assert pub.inicio_da_janela(hoje, date(2026, 6, 30)) == date(2026, 3, 2)
    assert pub.inicio_da_janela(hoje, date(2027, 2, 1)) == date(2026, 9, 3)  # data futura não encurta
    assert pub.inicio_da_janela(hoje, None) == date.min


def test_so_escreve_em_dividends_e_nunca_altera_nem_apaga():
    """A autorização de 01/01/2027 é só para INSERIR rendimento de FII."""
    fonte = inspect.getsource(pub).upper()
    assert fonte.count("INSERT INTO") == 1 and "INSERT INTO MARKET.DIVIDENDS" in fonte
    assert "ON CONFLICT DO NOTHING" in fonte
    for proibido in ("DELETE FROM", "UPDATE MARKET", "TRUNCATE", "DO UPDATE", "DROP "):
        assert proibido not in fonte


class _Con:
    def __init__(self):
        self.confirmou = False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def commit(self):
        self.confirmou = True


def _preparar(monkeypatch, origem, destino, usado=400_000_000):
    gravadas = []
    con = _Con()
    monkeypatch.setattr(pub, "_abrir", lambda: (_Con(), con))
    monkeypatch.setattr(pub, "_fiis", lambda c: ["AAAA11"])
    monkeypatch.setattr(pub, "_ultima_data", lambda c, t: date(2026, 12, 14))
    monkeypatch.setattr(pub, "_ler", lambda c, t, d: destino if c is con else origem)
    monkeypatch.setattr(pub, "_usado", lambda c: usado)
    monkeypatch.setattr(pub, "_bytes_por_linha", lambda c, t: 300.0)
    monkeypatch.setattr(pub, "_inserir", lambda c, linhas: gravadas.extend(linhas) or len(linhas))
    return gravadas, con


NOVA = linha(ex=date(2026, 12, 30), pag=date(2027, 1, 15))


@pytest.mark.parametrize("sem_data", [None, date(2026, 12, 30)])
def test_pagamento_com_data_vence_a_copia_mais_nova_sem_data(sem_data):
    """Mesma precedência de ``proventos_por_evento``: a data real antes da mais nova."""
    com = linha(ex=date(2026, 12, 30), pag=date(2027, 1, 15), visto=datetime(2026, 12, 20))
    sem = linha(ex=date(2026, 12, 30), pag=sem_data, visto=datetime(2026, 12, 31))
    assert pub.escolher_novas([com, sem], []) == ([com], 1)


@pytest.mark.parametrize("sem_data", [None, date(2026, 12, 30)])
def test_data_que_chega_depois_passa_pela_linha_sem_data_do_site(sem_data):
    com = linha(ex=date(2026, 12, 30), pag=date(2027, 1, 15))
    sem = linha(ex=date(2026, 12, 30), pag=sem_data)
    assert pub.escolher_novas([com], [sem]) == ([com], 0)
    assert pub.escolher_novas([com, sem], [sem, com]) == ([], 2)  # e só uma vez
    lido = proventos_por_evento(pd.DataFrame([sem, com]))
    assert list(lido["payment_date"]) == [pd.Timestamp(2027, 1, 15)]


def test_parcela_de_data_com_antiga_e_comparada_com_o_site(monkeypatch):
    """Parcela paga agora, com data-com antiga: entra, e só uma vez."""
    antiga = linha(ex=date(2026, 5, 15), pag=date(2026, 12, 21))
    gravadas, destino = _preparar(monkeypatch, [], [])
    pedidos = {}

    def ler(c, t, d):
        lado = "site" if c is destino else "armazem"
        pedidos[lado] = d
        return [antiga] if lado == "armazem" or d <= antiga["ex_date"] else []

    monkeypatch.setattr(pub, "_ler", ler)
    saida = pub.publicar(apply=True, hoje=date(2027, 1, 1))
    assert pedidos == {"armazem": date(2026, 8, 16), "site": date(2026, 5, 15)}
    assert saida["ja_publicadas_ou_repetidas"] == 1 and not gravadas


def test_janela_olha_pagamento_e_gravacao_alem_da_data_com():
    class Con:
        def execute(self, sql, _):
            self.sql = str(sql)
            return self

        def mappings(self):
            return []

    con = Con()
    pub._ler(con, ["AAAA11"], date(2026, 9, 1))
    assert "GREATEST(ex_date, payment_date) >= :d" in con.sql  # no Postgres, ignora o nulo
    assert "created_at >= :d" in con.sql  # fundo recém-cadastrado traz o histórico


def test_sem_apply_nao_grava(monkeypatch):
    gravadas, con = _preparar(monkeypatch, [NOVA], [])
    saida = pub.publicar(hoje=date(2027, 1, 1))
    assert saida["novas"] == 1 and saida["inseridas"] == 0
    assert not gravadas and not con.confirmou


def test_com_apply_grava_e_confirma(monkeypatch):
    gravadas, con = _preparar(monkeypatch, [NOVA, linha()], [linha()])
    saida = pub.publicar(apply=True, hoje=date(2027, 1, 1))
    assert gravadas == [NOVA] and con.confirmou and saida["inseridas"] == 1


def test_para_antes_de_encher_o_banco(monkeypatch):
    gravadas, _ = _preparar(monkeypatch, [NOVA], [], usado=485_000_000)
    assert "erro" in pub.publicar(apply=True, hoje=date(2027, 1, 1))
    assert not gravadas


def test_armazem_vazio_e_falha_e_nao_nada_a_fazer(monkeypatch):
    _preparar(monkeypatch, [], [linha()])
    assert "erro" in pub.publicar(apply=True, hoje=date(2027, 1, 1))
    assert pub.main(["--apply"]) == 1
