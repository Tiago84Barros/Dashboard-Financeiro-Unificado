# -*- coding: utf-8 -*-
"""Chave própria (ES256) e token do papel app4_limitado. Roda SÓ no PC do dono.

    python scripts/gerar_token_app4_limitado.py chave
    python scripts/gerar_token_app4_limitado.py token --dias 30 --usuario <id do seu perfil>

``chave`` cria o par e mostra o JWK uma vez. ``token`` pede o JWK sem mostrá-lo.
Nada é gravado em disco e não há acesso à rede.
Roteiro: docs/seguranca/token-papel-limitado.md
"""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import time
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

PAPEL = "app4_limitado"
MAX_DIAS = 90


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _int(texto: str) -> int:
    return int.from_bytes(base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4)), "big")


def gerar_chave() -> dict:
    numeros = ec.generate_private_key(ec.SECP256R1()).private_numbers()
    publicos = numeros.public_numbers
    return {
        "kty": "EC", "crv": "P-256", "kid": str(uuid.uuid4()),
        "d": _b64(numeros.private_value.to_bytes(32, "big")),
        "x": _b64(publicos.x.to_bytes(32, "big")),
        "y": _b64(publicos.y.to_bytes(32, "big")),
    }


def gerar_token(jwk: dict, dias: int, usuario: str, agora: int | None = None) -> str:
    if not 1 <= dias <= MAX_DIAS:
        raise ValueError(f"validade deve ser de 1 a {MAX_DIAS} dias")
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256" or not jwk.get("kid") or not jwk.get("d"):
        raise ValueError("esperado o JWK privado ES256, com kid")
    agora = int(time.time()) if agora is None else agora
    dados = {"role": PAPEL, "sub": str(uuid.UUID(usuario)),
             "iat": agora, "exp": agora + dias * 86400}
    partes = [{"alg": "ES256", "kid": jwk["kid"], "typ": "JWT"}, dados]
    corpo = ".".join(_b64(json.dumps(p, separators=(",", ":")).encode()) for p in partes)
    publicos = ec.EllipticCurvePublicNumbers(_int(jwk["x"]), _int(jwk["y"]), ec.SECP256R1())
    chave = ec.EllipticCurvePrivateNumbers(_int(jwk["d"]), publicos).private_key()
    r, s = decode_dss_signature(chave.sign(corpo.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{corpo}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


def main() -> int:
    p = argparse.ArgumentParser(description="Chave e token do papel app4_limitado.")
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("chave", help="cria uma chave de assinatura nova")
    t = sub.add_parser("token", help="assina um token com a chave")
    t.add_argument("--dias", type=int, default=30, help=f"validade (1 a {MAX_DIAS})")
    t.add_argument("--usuario", required=True, help="id do seu perfil (claim sub)")
    args = p.parse_args()
    if args.comando == "chave":
        print("\nCHAVE PRIVADA. Guarde no gerenciador de senhas e limpe a tela:\n")
        print(json.dumps(gerar_chave(), separators=(",", ":")))
        return 0
    jwk = json.loads(getpass.getpass("Cole o JWK (não aparece): ").strip())
    print("\n" + gerar_token(jwk, args.dias, args.usuario))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
