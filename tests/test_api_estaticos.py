"""A API serve a tela gerada (etapa B da publicação): ``api/estaticos.py``."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from api import estaticos
from api.main import app

INDICE = "<!doctype html><title>TELA TESTE</title>"


def _dist(tmp_path):
    (tmp_path / "assets").mkdir(parents=True)
    (tmp_path / "index.html").write_text(INDICE, encoding="utf-8")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / ".env").write_text("SEGREDO=1", encoding="utf-8")
    return tmp_path


def _app(pasta):
    a = FastAPI()
    estaticos.registrar_cabecalhos(a)

    @a.get("/api/ping")
    def ping() -> dict:
        return {"ok": True}

    estaticos.montar_tela(a, pasta)
    return a


def test_raiz_e_caminhos_da_tela_devolvem_o_indice_sem_cache(tmp_path):
    c = TestClient(_app(_dist(tmp_path)))
    for caminho in ("/", "/investimentos", "/configuracoes/mapa"):
        r = c.get(caminho)
        assert r.status_code == 200, caminho
        assert "TELA TESTE" in r.text
        assert r.headers["cache-control"] == "no-cache"


def test_assets_com_hash_ficam_guardados_por_um_ano(tmp_path):
    c = TestClient(_app(_dist(tmp_path)))
    r = c.get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert r.headers["cache-control"] == estaticos.CACHE_ASSETS
    assert c.get("/assets/nao-existe.js").status_code == 404


def test_arquivo_da_raiz_sai_como_esta_e_oculto_nao(tmp_path):
    c = TestClient(_app(_dist(tmp_path)))
    assert c.get("/favicon.svg").text == "<svg/>"
    # Nome fixo, conteúdo que muda: sem cache, senão a Cloudflare guarda o ícone velho.
    assert c.get("/favicon.svg").headers["cache-control"] == "no-cache"
    oculto = c.get("/.env")
    assert "SEGREDO" not in oculto.text
    assert "TELA TESTE" in oculto.text


def test_caminho_que_sobe_de_pasta_nao_sai_do_dist(tmp_path):
    dist = _dist(tmp_path / "dist")
    (tmp_path / "fora.txt").write_text("FORA", encoding="utf-8")
    c = TestClient(_app(dist))
    for caminho in ("/../fora.txt", "/%2e%2e/fora.txt", "/assets/../../fora.txt", "/..%5cfora.txt"):
        assert "FORA" not in c.get(caminho).text, caminho


def test_api_desconhecida_continua_404_em_json(tmp_path):
    c = TestClient(_app(_dist(tmp_path)))
    for caminho in ("/api", "/api/nao-existe", "/api/a/b"):
        r = c.get(caminho)
        assert r.status_code == 404, caminho
        assert r.json() == {"detail": "Not Found"}
    assert c.get("/api/ping").json() == {"ok": True}


def test_sem_build_avisa_em_vez_de_quebrar(tmp_path):
    c = TestClient(_app(tmp_path))
    r = c.get("/")
    assert r.status_code == 503
    assert "npm run build" in r.text
    assert c.get("/api/ping").status_code == 200


def test_api_que_sobe_com_o_dist_esvaziado_serve_os_assets_depois(tmp_path):
    # O build em paralelo esvazia o dist; a API pode subir bem nessa hora.
    c = TestClient(_app(tmp_path / "dist"))
    assert c.get("/assets/index-abc123.js").status_code == 404
    _dist(tmp_path / "dist")
    r = c.get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert r.text == "console.log(1)"
    assert r.headers["cache-control"] == estaticos.CACHE_ASSETS


def test_assets_que_somem_no_build_dao_404_e_voltam(tmp_path):
    c = TestClient(_app(_dist(tmp_path)))
    (tmp_path / "assets").rename(tmp_path / "fora")
    assert c.get("/assets/index-abc123.js").status_code == 404
    (tmp_path / "fora").rename(tmp_path / "assets")
    assert c.get("/assets/index-abc123.js").status_code == 200


def test_cabecalhos_de_seguranca_em_toda_resposta(tmp_path):
    c = TestClient(_app(_dist(tmp_path)))
    for caminho in ("/", "/assets/index-abc123.js", "/api/ping", "/api/nao-existe"):
        r = c.get(caminho)
        for nome, valor in estaticos.CABECALHOS.items():
            assert r.headers[nome] == valor, (caminho, nome)
        assert "strict-transport-security" not in r.headers  # http local
    csp = estaticos.CSP
    assert "script-src 'self'" in csp and "unsafe-eval" not in csp
    assert "frame-ancestors 'none'" in csp


def test_api_sai_sem_cache_e_https_ganha_hsts(tmp_path):
    c = TestClient(_app(_dist(tmp_path)), base_url="https://testserver")
    r = c.get("/api/ping")
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["strict-transport-security"] == estaticos.HSTS
    assert c.get("/").headers["cache-control"] == "no-cache"


def test_app_real_tem_a_rota_da_tela_por_ultimo_e_cabecalhos():
    caminhos = [r.path for r in iter_route_contexts(app.routes) if getattr(r, "path", None)]
    assert caminhos[-1] == "/{caminho:path}"
    c = TestClient(app, base_url="http://127.0.0.1")
    r = c.get("/api/saude")
    assert r.json() == {"ok": True}
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    nada = c.get("/api/rota-que-nao-existe")
    assert nada.status_code in (401, 404)
    assert nada.headers["content-type"].startswith("application/json")


def test_csp_libera_cada_provedor_de_logotipo_que_o_core_usa():
    # A tela publicada mostra logotipos de fora; CSP que os barra deixa só a inicial.
    from urllib.parse import urlsplit

    from core import carteira20_tela, investimentos_cards_tela
    from core.empresas_b3_setores import logo_url
    from core.fii_tela import fii_logo_url
    from core.market_companies import us_logo_url
    from core.portfolio_global_tela import logo_url_ativo

    urls = [
        logo_url("AAAA3"), fii_logo_url("CCCC11"), us_logo_url("USAA"),
        logo_url_ativo("us", "USBB"), logo_url_ativo("stock", "BBBB4"),
        f"{carteira20_tela.LOGOS}/AAAA3.png", f"{investimentos_cards_tela.ICONES_B3_CDN}/DDDD11.png",
    ]
    diretiva = next(d for d in estaticos.CSP.split("; ") if d.startswith("img-src"))
    for url in urls:
        partes = urlsplit(url)
        assert f"{partes.scheme}://{partes.netloc}" in diretiva.split(), url
