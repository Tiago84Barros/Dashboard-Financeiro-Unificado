"""A API serve a própria tela: uma porta, uma origem (etapa B da publicação).

Em produção, o uvicorn da 127.0.0.1:8000 entrega o ``web/dist`` (gerado por
``npm run build``) e o túnel do dono leva o nome público até ele. Em
desenvolvimento nada muda: o Vite da 5173 serve a tela e repassa ``/api``.

- ``/assets/*``: arquivos com hash no nome, guardados por um ano.
- arquivo da raiz do ``dist`` (ícone etc.): entregue como está, sem cache.
  O nome não muda quando o conteúdo muda; sem o cabeçalho, a Cloudflare
  guardava o ícone velho por 4 h depois de cada publicação.
- qualquer outro caminho fora de ``/api``: ``index.html``, sem cache; a tela
  decide o que mostrar (e mostra a entrada para quem não entrou).
- caminho desconhecido de ``/api``: 404 em JSON, como antes.

Os cabeçalhos de segurança valem para toda resposta, API inclusa. A resposta
da API sai com ``Cache-Control: no-store``: ela leva dado do dono e passa
pela Cloudflare. Desenho em
``docs/superpowers/specs/2026-12-19-app4-web-publicacao-design.md``.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.staticfiles import StaticFiles

PASTA_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
SEM_BUILD = "A tela ainda não foi gerada. Rode `npm run build` na pasta web/."

# style-src aceita 'unsafe-inline': a Documentação mostra o HTML do Streamlit
# num iframe srcdoc (sem script, sandbox="") que traz <style> próprio, e há
# bibliotecas que gravam o atributo style. Script só sai do próprio endereço.
#
# Imagem: além do próprio endereço, só os dois provedores de logotipo que o
# ``core/`` já usa (ícones da B3 no GitHub e logotipos dos EUA). Provedor novo
# entra aqui; ``tests/test_api_estaticos.py`` confere cada função de logotipo.
HOSTS_DE_LOGOTIPO = ("https://raw.githubusercontent.com", "https://companiesmarketcap.com")
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: " + " ".join(HOSTS_DE_LOGOTIPO),
    "font-src 'self' data:",
    "connect-src 'self'",
    "frame-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
CABECALHOS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
HSTS = "max-age=31536000"
CACHE_ASSETS = "public, max-age=31536000, immutable"


def _e_api(caminho: str) -> bool:
    return caminho == "/api" or caminho.startswith("/api/")


async def _cabecalhos(request: Request, call_next: RequestResponseEndpoint) -> Response:
    resposta = await call_next(request)
    for nome, valor in CABECALHOS.items():
        resposta.headers.setdefault(nome, valor)
    if request.url.scheme == "https":
        resposta.headers.setdefault("Strict-Transport-Security", HSTS)
    if _e_api(request.url.path):
        resposta.headers["Cache-Control"] = "no-store"
    return resposta


def registrar_cabecalhos(app: FastAPI) -> None:
    """Cabeçalhos de segurança em toda resposta. Chame depois da captura de erros."""
    app.add_middleware(BaseHTTPMiddleware, dispatch=_cabecalhos)


class _Assets(StaticFiles):
    """``/assets`` que aceita a pasta ausente: 404 até ela existir.

    O build corre em paralelo com a subida da API e esvazia o ``dist``. Ligar a
    rota só com a pasta presente deixaria a API sem ``/assets`` até reiniciar.
    """

    def __init__(self, pasta: Path) -> None:
        super().__init__(directory=pasta, check_dir=False)

    async def check_config(self) -> None:
        """Sem a conferência do Starlette, que responde 500 com a pasta ausente."""

    async def get_response(self, path: str, scope) -> Response:  # type: ignore[override]
        resposta = await super().get_response(path, scope)
        if resposta.status_code == 200:
            resposta.headers["Cache-Control"] = CACHE_ASSETS
        return resposta


def _arquivo_da_raiz(pasta: Path, caminho: str) -> Path | None:
    """Arquivo direto da raiz do ``dist`` (sem subpasta), se existir."""
    nome = caminho.strip("/")
    if not nome or "/" in nome or "\\" in nome or nome.startswith("."):
        return None
    alvo = (pasta / nome).resolve()
    if alvo.parent != pasta.resolve() or not alvo.is_file():
        return None
    return alvo


def montar_tela(app: FastAPI, pasta: Path = PASTA_DIST) -> None:
    """Liga a tela gerada. Registre por último: a rota coringa fica atrás das da API."""
    app.mount("/assets", _Assets(pasta / "assets"), name="assets")

    @app.get("/{caminho:path}", include_in_schema=False)
    def tela(caminho: str) -> Response:
        url = "/" + caminho
        if _e_api(url):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        indice = pasta / "index.html"
        if not indice.is_file():
            return PlainTextResponse(SEM_BUILD, status_code=503)
        arquivo = _arquivo_da_raiz(pasta, caminho)
        if arquivo is not None and arquivo.name != "index.html":
            return FileResponse(arquivo, headers={"Cache-Control": "no-cache"})
        return FileResponse(indice, headers={"Cache-Control": "no-cache"})
