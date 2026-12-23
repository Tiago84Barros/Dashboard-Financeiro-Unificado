import base64
import hashlib
import hmac
import json
import re
from pathlib import Path

import pytest

from scripts.gerar_token_app4_limitado import gerar_token

_BASE = Path(__file__).parents[1] / "supabase_unificado"
_SQL = (_BASE / "schema/094_app4_limitado_correcoes.sql").read_text(encoding="utf-8")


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


def test_token_tem_papel_validade_e_assinatura():
    token = gerar_token("segredo-de-teste", 30, agora=1000)
    cabecalho, corpo, assinatura = token.split(".")
    dados = json.loads(base64.urlsafe_b64decode(corpo + "=="))
    assert dados == {"role": "app4_limitado", "iat": 1000, "exp": 1000 + 30 * 86400}
    esperada = hmac.new(b"segredo-de-teste", f"{cabecalho}.{corpo}".encode(), hashlib.sha256)
    assert base64.urlsafe_b64decode(assinatura + "==") == esperada.digest()


@pytest.mark.parametrize("dias", [0, 91])
def test_token_recusa_validade_fora_do_limite(dias):
    with pytest.raises(ValueError):
        gerar_token("x", dias)
