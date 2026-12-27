"""Migration 095: o arquivo é o aprovado e ninguém esquece as tabelas dele.

O comportamento no banco é provado em ``tests/test_supabase_novos.py``, que
precisa de um PostgreSQL descartável; aqui fica o que o CI consegue conferir.
"""
import hashlib
import re
from pathlib import Path

from scripts.espelhar_supabase_local import TABELAS

_ARQUIVO = Path(__file__).parents[1] / "supabase_unificado/schema/095_imoveis_e_dividas.sql"
_SQL = _ARQUIVO.read_text(encoding="utf-8")
_NOVAS = {"real_assets", "real_asset_valuations", "debt_balance_snapshots",
          "transaction_asset_links"}


def test_arquivo_e_o_texto_aprovado():
    # Aprovado pelo dono por este hash. Mudou o SQL, precisa de nova aprovação.
    assert hashlib.sha256(_ARQUIVO.read_bytes()).hexdigest() == (
        "c82417dec633b50a744255030bb66897e8f78766a7185ce6c8cf1cdf4534babb")


def test_toda_tabela_nova_tem_rls_politica_de_dono_e_entra_no_espelho():
    criadas = set(re.findall(r"CREATE TABLE public\.(\w+)", _SQL))
    assert criadas == _NOVAS
    assert set(re.findall(r"ALTER TABLE public\.(\w+) ENABLE ROW LEVEL SECURITY", _SQL)) == criadas
    assert set(re.findall(r"CREATE POLICY \w+_dono ON public\.(\w+)", _SQL)) == criadas
    assert criadas <= set(TABELAS)


def test_anonimo_nao_recebe_acesso():
    concessoes = re.findall(r"GRANT [^;]+;", _SQL)
    assert len(concessoes) == 1
    assert concessoes[0].rstrip(";").split(" TO ")[1].strip() == "authenticated"
