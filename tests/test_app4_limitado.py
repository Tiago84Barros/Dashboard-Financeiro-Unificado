import base64
import json
import re
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from scripts.gerar_token_app4_limitado import gerar_chave, gerar_token

_BASE = Path(__file__).parents[1] / "supabase_unificado"
_SQL = (_BASE / "schema/094_app4_limitado_correcoes.sql").read_text(encoding="utf-8")


_SQL_VERIFICACAO = (Path(__file__).resolve().parents[1] / "supabase_unificado"
                    / "verificacao" / "094_verificacao_somente_leitura.sql")


def _sem_comentarios(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def test_migracao_nao_apaga_nem_atualiza_em_massa():
    sql = _sem_comentarios(_SQL)
    assert not re.search(r"\b(DROP|DELETE|TRUNCATE)\b", sql, re.I)
    # O único UPDATE de dado é o do desfazer, sempre por id.
    for comando in re.findall(r"'UPDATE public[^']*'", sql):
        assert "WHERE id = $2" in comando
    assert not re.search(r"^\s*UPDATE\s+\w", sql, re.I | re.M)


def test_update_so_em_categoria_e_descricao():
    concedidas = re.findall(r"GRANT UPDATE \(([^)]*)\)", _sem_comentarios(_SQL))
    colunas = [c.strip() for grupo in concedidas for c in grupo.split(",")]
    assert len(colunas) == 9
    assert all(re.search(r"categor|descri", c) for c in colunas)


def test_migracao_fecha_tabelas_de_login_e_default_privileges():
    sql = _sem_comentarios(_SQL)
    assert "'profiles', 'usuarios', 'user_settings'" in sql
    assert re.search(r"REVOKE ALL ON TABLE %s FROM app4_limitado", sql)
    assert re.search(r"IN SCHEMA public\s+REVOKE SELECT, INSERT ON TABLES FROM app4_limitado", sql)


def _dec(texto):
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


_USUARIO = "00000000-0000-0000-0000-000000000001"


def test_token_es256_confere_com_a_chave_publica():
    jwk = gerar_chave()
    cabecalho, corpo, assinatura = gerar_token(jwk, 30, _USUARIO, agora=1000).split(".")
    assert json.loads(_dec(cabecalho)) == {"alg": "ES256", "kid": jwk["kid"], "typ": "JWT"}
    assert json.loads(_dec(corpo)) == {"role": "app4_limitado", "sub": _USUARIO, "iat": 1000,
                                       "exp": 1000 + 30 * 86400}
    publica = ec.EllipticCurvePublicNumbers(
        int.from_bytes(_dec(jwk["x"]), "big"), int.from_bytes(_dec(jwk["y"]), "big"),
        ec.SECP256R1()).public_key()
    bruta = _dec(assinatura)
    publica.verify(  # levanta InvalidSignature se não conferir
        encode_dss_signature(int.from_bytes(bruta[:32], "big"), int.from_bytes(bruta[32:], "big")),
        f"{cabecalho}.{corpo}".encode(), ec.ECDSA(hashes.SHA256()))


@pytest.mark.parametrize("dias", [0, 91])
def test_token_recusa_validade_fora_do_limite(dias):
    with pytest.raises(ValueError):
        gerar_token(gerar_chave(), dias, _USUARIO)


def test_migracao_tira_bypassrls_e_verificacao_usa_os_mesmos_criterios():
    sql = _sem_comentarios(_SQL)
    verificacao = (_SQL_VERIFICACAO).read_text(encoding="utf-8")
    assert "ALTER ROLE app4_limitado NOBYPASSRLS" in sql
    for criterio in (r"'^(user_id|usuario_id|owner_id|owner_key|",
                     "'macro_portfolio_assets', 'macro_portfolio_impacts'",
                     "'security_invoker=(true|on|1)'"):
        assert criterio in sql and criterio in verificacao


def test_historico_e_macro_nao_se_abrem_por_id_repetido_em_outra_tabela():
    sql = _sem_comentarios(_SQL)
    assert "('historico_correcoes', 'dono = auth.uid()')" in sql
    assert "EXECUTE format('SELECT user_id FROM public.%I WHERE id = $1', NEW.tabela)" in sql
    for classe in ("b3", "us", "fii"):
        assert sql.count(f"asset_class = ''{classe}''") == 2
