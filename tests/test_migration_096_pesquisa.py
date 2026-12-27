"""Migration 096: o arquivo é o texto aprovado e fecha o acesso como a 095.

O comportamento no banco é provado em ``tests/test_supabase_novos.py``, que
precisa de um PostgreSQL descartável; aqui fica o que o CI consegue conferir.
"""
import hashlib
import re
from pathlib import Path

_ARQUIVO = Path(__file__).parents[1] / "supabase_unificado/schema/096_pesquisa_de_imoveis.sql"
_SQL = _ARQUIVO.read_text(encoding="utf-8")


def test_arquivo_e_o_texto_aprovado():
    # O dono aprovou o texto; o hash trava os bytes. Mudou o SQL, precisa de nova aprovação.
    assert hashlib.sha256(_ARQUIVO.read_bytes()).hexdigest() == (
        "d56c68f643aa0f63c860c77a6c175ff961026ec0346033ccc964bcd482c63acb")


def test_tabela_nova_tem_rls_politica_de_dono_e_so_a_pessoa_logada_entra():
    nova = ["real_asset_research"]
    assert re.findall(r"CREATE TABLE public\.(\w+)", _SQL) == nova
    assert re.findall(r"ALTER TABLE public\.(\w+) ENABLE ROW LEVEL SECURITY", _SQL) == nova
    assert re.findall(r"CREATE POLICY \w+_dono ON public\.(\w+)", _SQL) == nova
    assert re.findall(r"GRANT ([^;]+);", _SQL) == [
        "SELECT, INSERT ON public.real_asset_research TO authenticated"]
