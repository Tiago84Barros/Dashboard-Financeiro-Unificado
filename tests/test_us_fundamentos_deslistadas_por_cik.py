# -*- coding: utf-8 -*-
"""Testes do filtro e do perfil da ingestao de empresas extintas pelo CIK.

O que importa aqui: quem fica de fora e contado com um motivo, a empresa nasce
inativa e sem simbolo, e o baixar() nunca deixa uma falha de rede passar por
"sem dado".
"""
from __future__ import annotations

from scripts import ingerir_fundamentos_deslistadas_por_cik_us as mod


def test_sem_sic_fica_de_fora_com_motivo():
    assert mod.classificar(None) == "sem_sic"
    assert mod.classificar("") == "sem_sic"


def test_veiculo_de_investimento_e_securitizacao_ficam_de_fora():
    assert mod.classificar("6799") == "sic_investimento"
    assert mod.classificar("6770") == "sic_investimento"
    assert mod.classificar("6189") == "sic_securitizacao"


def test_empresa_operacional_segue():
    assert mod.classificar("2834") is None
    assert mod.classificar("6798") is None      # REIT: entra, marcada como REIT


def test_perfil_nasce_inativo_e_com_fonte_sec():
    p = mod.perfil_da_entidade("0000012345", {
        "nome": "ACME CORP", "sic": "6798",
        "sic_descricao": "Real Estate Investment Trusts",
        "estado_incorporacao": "DE"})
    assert p["cik"] == "0000012345"
    assert p["is_active"] is False
    assert p["source"] == "sec_edgar"
    assert p["is_reit"] is True
    assert p["is_investment_company"] is False
    assert p["country"] == "DE"


def test_perfil_sem_nome_nao_quebra():
    p = mod.perfil_da_entidade("0000000042", {"sic": "2834"})
    assert p["name"] == "CIK 0000000042"
    assert p["is_reit"] is False


class _ProviderFalso:
    def __init__(self, resposta=None, erro=None):
        self.resposta, self.erro = resposta, erro

    def _get(self, url):
        if self.erro:
            raise self.erro
        return self.resposta


def test_baixar_separa_404_de_erro_de_rede():
    assert mod._baixar(_ProviderFalso(resposta=None), "0000000001") == ("sem_xbrl", None)
    estado, linhas = mod._baixar(_ProviderFalso(erro=OSError("x")), "0000000001")
    assert estado.startswith("erro_rede") and linhas is None


def test_baixar_facts_vazio_e_sem_demonstracoes():
    estado, linhas = mod._baixar(_ProviderFalso(resposta={"facts": {}}), "0000000001")
    assert estado == "sem_demonstracoes" and linhas is None


def test_montar_linhas_sem_simbolo():
    linhas = mod.montar_linhas({"facts": {}})
    assert set(linhas) == {"income_statements", "balance_sheets", "cash_flow_statements"}
    assert all(v == [] for v in linhas.values())


def test_guarda_de_disco_mede_um_caminho_real():
    assert mod._disco_livre_gb(".") > 0


def test_perfil_de_ativo_vivo_nasce_ativo():
    p = mod.perfil_da_entidade("0000012345", {"nome": "ACME", "sic": "2834"}, ativa=True)
    assert p["is_active"] is True
    assert p["source"] == "sec_edgar"


class _ProvSub:
    def __init__(self, sub=None, falha=False):
        self.sub, self.falha = sub, falha

    def submissions(self, cik):
        if self.falha:
            raise RuntimeError("rede")
        return self.sub


def test_entidade_da_sec_le_nome_e_sic():
    ent = mod._entidade_da_sec(_ProvSub({"name": "ACME", "sic": "2834",
                                         "sicDescription": "Pharma",
                                         "stateOfIncorporation": "DE"}), "0000012345")
    assert ent == {"nome": "ACME", "sic": "2834", "sic_descricao": "Pharma",
                   "estado_incorporacao": "DE"}


def test_entidade_da_sec_404_ou_erro_devolve_none():
    assert mod._entidade_da_sec(_ProvSub(None), "0000012345") is None
    assert mod._entidade_da_sec(_ProvSub(falha=True), "0000012345") is None


def _saida(cik, symbol):
    return {"cik": cik, "symbol": symbol}


def test_perfil_em_cache_com_falha_nao_vira_sem_sic_em_ativos():
    # `sec_entidade` guarda tambem a consulta que falhou (http_status != 200, campos nulos)
    ent_falho = {"nome": None, "sic": None, "sic_descricao": None,
                 "estado_incorporacao": None, "http_status": 503}
    ent_ok = {"nome": "Acme", "sic": "3571", "sic_descricao": "x",
              "estado_incorporacao": "DE", "http_status": 200}
    saidas = [_saida("0000000001", "AAA"), _saida("0000000002", "BBB"),
              _saida("0000000003", "CCC")]
    alvos, excluidos = mod.separar_alvos(
        saidas, {"0000000001": ent_falho, "0000000002": ent_ok}, ativos=True)
    por_cik = {a["cik"]: a["ent"] for a in alvos}
    assert por_cik["0000000001"] is None      # falhou: buscado de novo no submissions
    assert por_cik["0000000003"] is None      # sem linha em cache: idem
    assert por_cik["0000000002"] == ent_ok    # perfil bom segue do cache
    assert "sem_sic" not in excluidos


def test_perfil_em_cache_com_falha_em_deslistadas_fica_contado_a_parte():
    ent_falho = {"nome": None, "sic": None, "sic_descricao": None,
                 "estado_incorporacao": None, "http_status": 429}
    alvos, excluidos = mod.separar_alvos(
        [_saida("0000000001", "AAA")], {"0000000001": ent_falho}, ativos=False)
    assert alvos == []
    assert excluidos == {"perfil_em_cache_com_falha": 1}


def test_sic_realmente_ausente_com_perfil_200_continua_sem_sic():
    ent = {"nome": "Acme", "sic": None, "sic_descricao": None,
           "estado_incorporacao": None, "http_status": 200}
    alvos, excluidos = mod.separar_alvos(
        [_saida("0000000001", "AAA")], {"0000000001": ent}, ativos=True)
    assert alvos == [] and sum(excluidos.values()) == 1
