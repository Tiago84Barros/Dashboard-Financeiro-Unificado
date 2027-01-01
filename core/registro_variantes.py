"""Registro de variantes testadas, por classe de ativo e janela de dados.

Toda variante medida num mesmo dado -- inclusive a que não passou -- gasta
um pouco da significância dele: a melhor de N variantes sem efeito nenhum
rende acima de zero só por sorte. A régua (``core.regua_portfolio``) usa a
contagem daqui no Sharpe deflacionado e na barra do acaso.

O arquivo ``data/registro_variantes.json`` só guarda contagem e descrição.
O número medido fica no cofre, porque o repositório é público. Contagem é
somada por entradas (um evento por ciclo); nunca se edita uma entrada antiga
para baixo -- variante gasta não volta.

Classe ou janela sem registro devolve ``None`` ("não contado"), e quem mede
diz isso no resultado em vez de fingir N = 1.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

CAMINHO = Path(__file__).resolve().parents[1] / "data" / "registro_variantes.json"

CLASSES = ("b3_acoes", "fii", "eua", "global")


def carregar(caminho: Path | None = None) -> dict:
    p = Path(caminho or CAMINHO)
    if not p.exists():
        return {"versao": 1, "entradas": []}
    return json.loads(p.read_text(encoding="utf-8"))


def contagem(classe: str, janela: str, *, caminho: Path | None = None) -> int | None:
    """Variantes já testadas na classe e janela; ``None`` se nunca contado."""
    entradas = [e for e in carregar(caminho).get("entradas", [])
                if e.get("classe") == classe and e.get("janela") == janela]
    if not entradas:
        return None
    return int(sum(int(e.get("variantes") or 0) for e in entradas))


def janelas(classe: str | None = None, *, caminho: Path | None = None) -> dict[tuple[str, str], int]:
    """Total por (classe, janela)."""
    out: dict[tuple[str, str], int] = {}
    for e in carregar(caminho).get("entradas", []):
        if classe and e.get("classe") != classe:
            continue
        k = (e["classe"], e["janela"])
        out[k] = out.get(k, 0) + int(e.get("variantes") or 0)
    return out


def registrar(classe: str, janela: str, variantes: int, descricao: str, *,
              fonte: str = "", data: str | None = None,
              caminho: Path | None = None) -> int:
    """Soma variantes novas e devolve o total da janela.

    Só acrescenta: zero ou negativo é recusado, porque variante gasta não
    volta (refazer a mesma regra num dado corrigido conta 0 e não entra).
    """
    if classe not in CLASSES:
        raise ValueError(f"classe desconhecida: {classe!r} (use uma de {CLASSES})")
    if int(variantes) <= 0:
        raise ValueError("variantes deve ser positivo: o registro só soma")
    if not janela or not descricao:
        raise ValueError("janela e descricao são obrigatórias")
    p = Path(caminho or CAMINHO)
    doc = carregar(p)
    doc.setdefault("entradas", []).append({
        "classe": classe, "janela": janela, "variantes": int(variantes),
        "data": data or date.today().isoformat(), "descricao": descricao,
        "fonte": fonte,
    })
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return contagem(classe, janela, caminho=p) or 0
