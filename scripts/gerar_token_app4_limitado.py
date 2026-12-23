# -*- coding: utf-8 -*-
"""Gera um JWT com role=app4_limitado. Roda SÓ no computador do dono.

O segredo é digitado sem aparecer na tela e não é gravado em lugar nenhum.
Só biblioteca padrão. Roteiro: docs/seguranca/token-papel-limitado.md

    python scripts/gerar_token_app4_limitado.py --dias 30
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import time

PAPEL = "app4_limitado"
MAX_DIAS = 90


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def gerar_token(segredo: str, dias: int, agora: int | None = None) -> str:
    if not segredo:
        raise ValueError("segredo vazio")
    if not 1 <= dias <= MAX_DIAS:
        raise ValueError(f"validade deve ser de 1 a {MAX_DIAS} dias")
    agora = int(time.time()) if agora is None else agora
    partes = [{"alg": "HS256", "typ": "JWT"},
              {"role": PAPEL, "iat": agora, "exp": agora + dias * 86400}]
    corpo = ".".join(_b64(json.dumps(p, separators=(",", ":")).encode()) for p in partes)
    assinatura = hmac.new(segredo.encode(), corpo.encode(), hashlib.sha256).digest()
    return f"{corpo}.{_b64(assinatura)}"


def main() -> int:
    p = argparse.ArgumentParser(description="Gera um JWT do papel app4_limitado.")
    p.add_argument("--dias", type=int, default=30, help=f"validade (1 a {MAX_DIAS})")
    args = p.parse_args()
    token = gerar_token(getpass.getpass("JWT secret (não aparece): ").strip(), args.dias)
    print("\nCopie para o gerenciador de senhas e limpe a tela:\n")
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
