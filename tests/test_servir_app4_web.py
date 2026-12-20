"""Supervisor do app4 web (scripts/servir_app4_web.py): build só quando preciso, API só local."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import servir_app4_web as srv  # noqa: E402


def _front(tmp_path: Path, *, com_build: bool, com_modulos: bool = True) -> Path:
    web = tmp_path / "web"
    (web / "src").mkdir(parents=True)
    (web / "src" / "main.tsx").write_text("x", encoding="utf-8")
    (web / "package.json").write_text("{}", encoding="utf-8")
    (web / "package-lock.json").write_text("{}", encoding="utf-8")
    if com_modulos:
        (web / "node_modules").mkdir()
        srv._marcar_dependencias(web)
    if com_build:
        (web / "dist").mkdir()
        indice = web / "dist" / "index.html"
        indice.write_text("<html></html>", encoding="utf-8")
        futuro = (web / "src" / "main.tsx").stat().st_mtime + 60
        os.utime(indice, (futuro, futuro))
    return web


def _tocar_depois_do_build(arquivo: Path, web: Path) -> None:
    depois = (web / "dist" / "index.html").stat().st_mtime + 60
    os.utime(arquivo, (depois, depois))


def test_sem_build_precisa_gerar(tmp_path):
    assert srv.precisa_build(_front(tmp_path, com_build=False))


def test_build_em_dia_nao_gera_de_novo(tmp_path):
    assert not srv.precisa_build(_front(tmp_path, com_build=True))


def test_fonte_mais_nova_que_o_build_gera_de_novo(tmp_path):
    web = _front(tmp_path, com_build=True)
    _tocar_depois_do_build(web / "src" / "main.tsx", web)
    assert srv.precisa_build(web)


def test_arquivo_fora_das_fontes_nao_dispara_build(tmp_path):
    web = _front(tmp_path, com_build=True)
    leia = web / "LEIAME.md"
    leia.write_text("x", encoding="utf-8")
    _tocar_depois_do_build(leia, web)
    assert not srv.precisa_build(web)


def _rodar_que_registra(codigos: dict[str, int] | None = None):
    chamadas: list[list[str]] = []

    def rodar(comando, pasta, log):
        chamadas.append(comando[1:])
        return (codigos or {}).get(" ".join(comando[1:]), 0)
    return rodar, chamadas


def test_build_em_dia_nao_roda_npm(tmp_path):
    web = _front(tmp_path, com_build=True)
    rodar, chamadas = _rodar_que_registra()
    assert srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar) == "tela já gerada e em dia"
    assert chamadas == []


def test_sem_dependencias_instala_com_ci_e_gera(tmp_path):
    web = _front(tmp_path, com_build=False, com_modulos=False)
    rodar, chamadas = _rodar_que_registra()
    assert srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar) == "tela gerada de novo"
    assert chamadas == [["ci"], ["run", "build"]]


def test_lockfile_novo_reinstala_antes_do_build(tmp_path):
    # Atualização trouxe pacote novo: node_modules existe, mas é do lockfile antigo.
    web = _front(tmp_path, com_build=True)
    (web / "package-lock.json").write_text('{"novo": 1}', encoding="utf-8")
    _tocar_depois_do_build(web / "package-lock.json", web)
    assert not srv.dependencias_em_dia(web)
    rodar, chamadas = _rodar_que_registra()
    assert srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar) == "tela gerada de novo"
    assert chamadas == [["ci"], ["run", "build"]]
    assert srv.dependencias_em_dia(web)  # a marca acompanha o lockfile novo


def test_node_modules_sem_marca_reinstala(tmp_path):
    web = _front(tmp_path, com_build=False)
    (web / "node_modules" / srv.MARCA_DEPENDENCIAS).unlink()
    rodar, chamadas = _rodar_que_registra()
    srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar)
    assert chamadas[0] == ["ci"]


def test_ci_que_falha_nao_marca_dependencias(tmp_path):
    web = _front(tmp_path, com_build=True)
    (web / "package-lock.json").write_text('{"novo": 1}', encoding="utf-8")
    _tocar_depois_do_build(web / "package-lock.json", web)
    rodar, chamadas = _rodar_que_registra({"ci": 1})
    frase = srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar)
    assert "npm ci falhou" in frase and chamadas == [["ci"]]
    assert not srv.dependencias_em_dia(web)  # tenta de novo na próxima partida


def test_build_que_falha_mantem_a_tela_antiga(tmp_path):
    web = _front(tmp_path, com_build=True)
    _tocar_depois_do_build(web / "src" / "main.tsx", web)
    rodar, _ = _rodar_que_registra({"run build": 1})
    frase = srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar)
    assert "falhou" in frase and "tela gerada antes" in frase


def test_build_que_falha_sem_tela_avisa_o_503(tmp_path):
    web = _front(tmp_path, com_build=False)
    rodar, _ = _rodar_que_registra({"run build": 1})
    assert "503" in srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar)


def test_npm_ausente_nao_derruba_o_supervisor(tmp_path):
    web = _front(tmp_path, com_build=False)

    def rodar(comando, pasta, log):
        raise FileNotFoundError("npm")
    assert "FileNotFoundError" in srv.gerar_tela(tmp_path / "log", web=web, rodar=rodar)


def test_api_escuta_so_local_e_confia_so_no_tunel_local():
    cmd = srv.comando_api(8000, python="py")
    assert cmd[cmd.index("--host") + 1] == "127.0.0.1"
    assert cmd[cmd.index("--port") + 1] == "8000"
    assert "--proxy-headers" in cmd
    assert cmd[cmd.index("--forwarded-allow-ips") + 1] == "127.0.0.1"
    assert "api.main:app" in cmd


def test_sem_env_para_com_codigo_de_configuracao(tmp_path):
    codigo = srv.main(["--env", str(tmp_path / "nao-existe.env"), "--log", str(tmp_path / "x.log")])
    assert codigo == srv.base.SAIDA_CONFIGURACAO
    assert "não encontrado" in (tmp_path / "x.log").read_text(encoding="utf-8")
