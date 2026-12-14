"""O Streamlit foi desligado em 14/12/2026: o app4 oficial é a versão web.

Sem ``APP4_STREAMLIT_LEGADO=1``, ``app.py`` mostra só o aviso de onde está o
app e para -- antes da autenticação, do banco e de qualquer view. Com a
variável, o legado roda como antes (é o que os testes de bootstrap medem).
"""
from __future__ import annotations

import runpy
from types import ModuleType

import pytest

from tests.app_bootstrap_stubs import instalar_stubs_de_bootstrap


class _Parou(Exception):
    pass


class _StreamlitDoAviso(ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.infos: list[str] = []
        self.titulos: list[str] = []

    def set_page_config(self, **_kwargs):
        pass

    def title(self, texto, **_kwargs):
        self.titulos.append(texto)

    def info(self, texto, **_kwargs):
        self.infos.append(texto)

    def stop(self):
        raise _Parou

    def __getattr__(self, nome):
        # Qualquer outra chamada antes do st.stop() é um vazamento: o aviso
        # tem de parar antes de tema, autenticação e menu.
        raise AssertionError(f"app.py chamou st.{nome} depois do aviso")


def _executar(monkeypatch, valor: str | None):
    fake = _StreamlitDoAviso()
    autenticou: list[bool] = []
    instalar_stubs_de_bootstrap(monkeypatch, fake)
    import sys
    from types import SimpleNamespace

    monkeypatch.setitem(
        sys.modules,
        "core.auth",
        SimpleNamespace(
            verificar_autenticacao=lambda: autenticou.append(True),
            encerrar_sessao=lambda: None,
        ),
    )
    monkeypatch.delenv("APP_TEST_MODE", raising=False)
    if valor is None:
        monkeypatch.delenv("APP4_STREAMLIT_LEGADO", raising=False)
    else:
        monkeypatch.setenv("APP4_STREAMLIT_LEGADO", valor)
    with pytest.raises(_Parou):
        runpy.run_path("app.py", run_name="app_streamlit_desligado_test")
    return fake, autenticou


@pytest.mark.parametrize("valor", [None, "", "0", "true", "sim"])
def test_sem_a_variavel_o_app_so_mostra_o_aviso_e_para(monkeypatch, valor):
    fake, autenticou = _executar(monkeypatch, valor)
    assert len(fake.infos) == 1
    aviso = fake.infos[0]
    assert "versão web" in aviso
    assert "scripts/abrir_app_web.bat" in aviso
    assert "http://127.0.0.1:5173" in aviso
    assert autenticou == [], "o aviso tem de parar antes da autenticação"


def test_o_lancador_citado_no_aviso_existe():
    from pathlib import Path

    lancador = Path("scripts/abrir_app_web.bat")
    assert lancador.is_file()
    texto = lancador.read_text(encoding="utf-8")
    assert "dev_web.py" in texto
    assert "127.0.0.1:5173" in texto


def test_o_aviso_aponta_o_atalho_do_modo_legado(monkeypatch):
    fake, _ = _executar(monkeypatch, None)
    assert "scripts/abrir_streamlit_legado.bat" in fake.infos[0]


def test_o_atalho_do_modo_legado_liga_a_variavel_antes_do_streamlit():
    from pathlib import Path

    texto = Path("scripts/abrir_streamlit_legado.bat").read_text(encoding="utf-8")
    liga = texto.index("set APP4_STREAMLIT_LEGADO=1")
    roda = texto.index("streamlit run app.py")
    assert liga < roda


def test_o_atalho_do_modo_legado_usa_porta_propria():
    """Um Streamlit comum na 8501 roda sem o modo legado; reaproveitá-lo
    deixaria o usuário no aviso de desligado, e a 8502 é do atalho do armazém,
    que troca o banco (achados do Codex no #936)."""
    from pathlib import Path

    texto = Path("scripts/abrir_streamlit_legado.bat").read_text(encoding="utf-8")
    comandos = "\n".join(
        linha for linha in texto.splitlines() if not linha.lstrip().upper().startswith("REM")
    )
    assert "8501" not in comandos
    assert "8502" not in comandos
    assert "--server.port=8520" in texto
    assert "localhost:8520/_stcore/health" in texto
