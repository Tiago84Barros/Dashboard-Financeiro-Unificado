"""Cliente só leitura da API da Pluggy para o plano pessoal (Meu Pluggy).

Fluxo do plano pessoal:

1. O dono conecta os bancos em meu.pluggy.ai (consentimento Open Finance).
2. No dashboard da Pluggy, cria uma aplicação (client id e secret) e conecta o
   conector "MeuPluggy" na página Demo. Isso gera um *item* — o ``itemId``.
3. O ``itemId`` é copiado à mão: ``GET /v2/items`` não existe para contas
   Meu Pluggy, então o app não consegue descobrir os itens sozinho.

Endpoints usados (docs.pluggy.ai):

- ``POST /auth`` → ``apiKey`` (vale 2 h). Fica só em memória.
- ``GET /items/{id}`` → estado da conexão e validade do consentimento.
- ``GET /accounts?itemId=`` → contas (``BANK``) e cartões (``CREDIT``),
  paginação por página (``page``/``totalPages``).
- ``GET /v2/transactions?accountId=&dateFrom=&dateTo=`` → paginação por cursor
  (``next`` é a query string pronta da próxima página). O ``GET /transactions``
  antigo devolve 410 para aplicações criadas depois de 02/06/2026.

Segurança: o secret e a apiKey nunca entram em ``repr``, mensagem de erro ou
log. Erro da API carrega só o status HTTP e o ``codeDescription``.
"""
from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://api.pluggy.ai"
ENV_CLIENT_ID = "PLUGGY_CLIENT_ID"
ENV_CLIENT_SECRET = "PLUGGY_CLIENT_SECRET"
ENV_ITEM_IDS = "PLUGGY_ITEM_IDS"

# Teto de páginas por listagem: 500 transações por página dão 100 mil por
# conta, muito acima de um ano de gasto pessoal. Passar disso é laço.
MAX_PAGINAS = 200
STATUS_REPETIVEIS = frozenset({429, 500, 502, 503, 504})
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class PluggyError(Exception):
    """Falha ao falar com a Pluggy. A mensagem nunca carrega segredo nem dado."""

    def __init__(self, message: str, *, status: int | None = None, codigo: str | None = None):
        super().__init__(message)
        self.status = status
        self.codigo = codigo


class PluggyAuthError(PluggyError):
    """Credencial recusada (401/403), mesmo depois de renovar a apiKey."""


class PluggyConfigError(PluggyError):
    """Falta configuração no ambiente (credenciais ou itemId)."""


@dataclass(frozen=True)
class Credenciais:
    client_id: str
    client_secret: str = field(repr=False)

    def __repr__(self) -> str:  # o secret nunca aparece
        return f"Credenciais(client_id={self.client_id!r}, client_secret=***)"


def credenciais_do_ambiente(env: Mapping[str, str] | None = None) -> Credenciais:
    env = os.environ if env is None else env
    client_id = (env.get(ENV_CLIENT_ID) or "").strip()
    client_secret = (env.get(ENV_CLIENT_SECRET) or "").strip()
    faltam = [nome for nome, valor in ((ENV_CLIENT_ID, client_id), (ENV_CLIENT_SECRET, client_secret)) if not valor]
    if faltam:
        raise PluggyConfigError(f"Falta no .env: {', '.join(faltam)}")
    return Credenciais(client_id=client_id, client_secret=client_secret)


def item_ids_do_ambiente(env: Mapping[str, str] | None = None) -> list[str]:
    """Lê ``PLUGGY_ITEM_IDS`` (separados por vírgula), sem repetição e na ordem."""
    env = os.environ if env is None else env
    brutos = [p.strip() for p in (env.get(ENV_ITEM_IDS) or "").split(",")]
    ids: list[str] = []
    for valor in brutos:
        if not valor:
            continue
        if not _UUID.match(valor):
            raise PluggyConfigError(f"{ENV_ITEM_IDS} tem um valor que não é um itemId (UUID)")
        if valor.lower() not in (i.lower() for i in ids):
            ids.append(valor)
    if not ids:
        raise PluggyConfigError(f"Falta no .env: {ENV_ITEM_IDS}")
    return ids


def _codigo_do_erro(resp: requests.Response) -> str | None:
    try:
        corpo = resp.json()
    except ValueError:
        return None
    if isinstance(corpo, dict):
        codigo = corpo.get("codeDescription") or corpo.get("code")
        return str(codigo) if codigo is not None else None
    return None


def _espera_sugerida(resp: requests.Response, tentativa: int) -> float:
    valor = resp.headers.get("Retry-After") if resp is not None else None
    if valor:
        try:
            return min(max(float(valor), 0.0), 60.0)
        except ValueError:
            pass
    return min(2.0 ** tentativa, 30.0)


class PluggyClient:
    """Cliente só leitura. Uma instância por sincronização."""

    def __init__(
        self,
        credenciais: Credenciais,
        *,
        session: requests.Session | None = None,
        base_url: str = API_BASE,
        timeout: float = 30.0,
        max_tentativas: int = 4,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._credenciais = credenciais
        self._session = session or requests.Session()
        self._base = base_url.rstrip("/")
        self._timeout = timeout
        self._max_tentativas = max(1, int(max_tentativas))
        self._dormir = dormir
        self._api_key: str | None = None

    def __repr__(self) -> str:
        return f"PluggyClient(base_url={self._base!r}, client_id={self._credenciais.client_id!r})"

    # ── autenticação ────────────────────────────────────────────────────
    def _autenticar(self) -> None:
        """Pede a apiKey, repetindo falha passageira como o ``_get``.

        A Pluggy limita a taxa de ``/auth`` também: rede, 429 e 5xx repetem com
        espera; client id/secret recusado (401/403) falha na hora.
        """
        corpo = {"clientId": self._credenciais.client_id, "clientSecret": self._credenciais.client_secret}
        tentativa = 0
        while True:
            tentativa += 1
            try:
                resp = self._session.post(f"{self._base}/auth", json=corpo, timeout=self._timeout)
            except requests.RequestException as exc:
                if tentativa >= self._max_tentativas:
                    raise PluggyError(
                        f"Falha de rede ao autenticar na Pluggy ({type(exc).__name__})"
                    ) from None
                self._dormir(min(2.0 ** tentativa, 30.0))
                continue
            if resp.status_code in (401, 403):
                raise PluggyAuthError(
                    "Pluggy recusou o client id/secret", status=resp.status_code, codigo=_codigo_do_erro(resp)
                )
            if resp.status_code in STATUS_REPETIVEIS and tentativa < self._max_tentativas:
                self._dormir(_espera_sugerida(resp, tentativa))
                continue
            if resp.status_code >= 400:
                raise PluggyError(
                    f"Pluggy respondeu {resp.status_code} ao autenticar",
                    status=resp.status_code,
                    codigo=_codigo_do_erro(resp),
                )
            api_key = (resp.json() or {}).get("apiKey")
            if not api_key:
                raise PluggyAuthError("Pluggy não devolveu apiKey")
            self._api_key = str(api_key)
            return

    # ── requisição com repetição ────────────────────────────────────────
    def _get(self, caminho: str, params: Mapping[str, Any] | None = None) -> Any:
        if self._api_key is None:
            self._autenticar()
        renovou = False
        tentativa = 0
        while True:
            tentativa += 1
            try:
                resp = self._session.get(
                    f"{self._base}{caminho}",
                    params=dict(params) if params else None,
                    headers={"X-API-KEY": self._api_key or ""},
                    timeout=self._timeout,
                )
            except requests.RequestException as exc:
                if tentativa >= self._max_tentativas:
                    raise PluggyError(f"Falha de rede na Pluggy ({type(exc).__name__})") from None
                self._dormir(min(2.0 ** tentativa, 30.0))
                continue

            if resp.status_code in (401, 403):
                # apiKey vence em 2 h: renova uma vez antes de desistir.
                if renovou:
                    raise PluggyAuthError(
                        f"Pluggy recusou o acesso ({resp.status_code})",
                        status=resp.status_code,
                        codigo=_codigo_do_erro(resp),
                    )
                renovou = True
                self._autenticar()
                continue
            if resp.status_code in STATUS_REPETIVEIS and tentativa < self._max_tentativas:
                self._dormir(_espera_sugerida(resp, tentativa))
                continue
            if resp.status_code >= 400:
                raise PluggyError(
                    f"Pluggy respondeu {resp.status_code}",
                    status=resp.status_code,
                    codigo=_codigo_do_erro(resp),
                )
            return resp.json()

    # ── leitura ─────────────────────────────────────────────────────────
    def item(self, item_id: str) -> dict[str, Any]:
        return self._get(f"/items/{item_id}")

    def contas(self, item_id: str) -> list[dict[str, Any]]:
        contas: list[dict[str, Any]] = []
        pagina = 1
        while True:
            corpo = self._get("/accounts", {"itemId": item_id, "page": pagina})
            contas.extend(corpo.get("results") or [])
            total_paginas = int(corpo.get("totalPages") or 1)
            if pagina >= total_paginas:
                return contas
            pagina += 1
            if pagina > MAX_PAGINAS:
                raise PluggyError("Pluggy devolveu páginas demais de contas")

    def transacoes(
        self, account_id: str, *, desde: date | None = None, ate: date | None = None
    ) -> Iterator[dict[str, Any]]:
        """Itera as transações da conta seguindo o cursor ``next`` até o fim."""
        params: dict[str, Any] = {"accountId": account_id}
        if desde is not None:
            params["dateFrom"] = desde.isoformat()
        if ate is not None:
            params["dateTo"] = ate.isoformat()
        caminho = "/v2/transactions"
        vistos: set[str] = set()
        for _ in range(MAX_PAGINAS):
            corpo = self._get(caminho, params)
            yield from corpo.get("results") or []
            proximo = corpo.get("next")
            if not proximo:
                return
            if proximo in vistos:
                raise PluggyError("Pluggy repetiu o cursor de paginação")
            vistos.add(proximo)
            # ``next`` já é a query string completa da próxima página.
            caminho = "/v2/transactions" + (proximo if proximo.startswith("?") else f"?{proximo}")
            params = {}
        raise PluggyError("Pluggy devolveu páginas demais de transações")
