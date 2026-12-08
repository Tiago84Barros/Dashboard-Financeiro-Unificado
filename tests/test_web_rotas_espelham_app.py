"""O menu do app web tem de ser o do Streamlit: mesmos ids, rótulos e ordem.

Quem muda `app.py::_ROTAS` e esquece `web/src/telas/registro.ts` (ou o contrário)
quebra aqui, no CI.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _rotas_do_app() -> list[tuple[str, str]]:
    arvore = ast.parse((RAIZ / "app.py").read_text(encoding="utf-8"))
    for no in arvore.body:
        if isinstance(no, ast.AnnAssign) and getattr(no.target, "id", "") == "_ROTAS":
            return [(rotulo, modulo) for rotulo, modulo in ast.literal_eval(no.value).items()]
    raise AssertionError("_ROTAS não encontrado em app.py")


def _rotas_do_web() -> list[tuple[str, str]]:
    texto = (RAIZ / "web" / "src" / "telas" / "registro.ts").read_text(encoding="utf-8")
    achados = re.findall(r'id:\s*"([a-z0-9_]+)",\s*rotulo:\s*"([^"]+)"', texto)
    return [(rotulo, id_) for id_, rotulo in achados]


def test_menu_do_web_espelha_o_menu_do_streamlit():
    assert _rotas_do_web() == _rotas_do_app()
