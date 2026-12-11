"""Regras de apresentação da tabela "Posições por tipo de ativo", sem Streamlit.

A tela Streamlit (``design.tabela_posicoes``) e a API web usam estas funções;
o HTML do Streamlit fica igual byte a byte (golden em
``tests/fixtures/tabela_posicoes_golden.html``).
"""
from __future__ import annotations

from datetime import date
from typing import Any

from core.carteira_tabela import (
    ABERTURA,
    GRUPO_ACOES,
    GRUPO_AMERICANAS,
    GRUPO_FII,
    GRUPO_RENDA_FIXA,
    INICIO_EXTRATO_B3,
)

TITULO = "Posições por tipo de ativo"

COR_GRUPO = {
    GRUPO_ACOES: "#4C9BE8",
    GRUPO_FII: "#E84C9B",
    GRUPO_AMERICANAS: "#22B8A6",
    GRUPO_RENDA_FIXA: "#A855F7",
}
COR_OUTROS = "#F5A623"
ICONE_GRUPO = {GRUPO_ACOES: "📈", GRUPO_FII: "🏢", GRUPO_AMERICANAS: "🌎", GRUPO_RENDA_FIXA: "🏦"}
ICONE_OUTROS = "◆"

# (rótulo, alinhamento l/r/c, dica)
COLUNAS: list[tuple[str, str, str]] = [
    ("Ativo", "l", ""),
    ("Valor investido", "r", "Custo de aquisição em R$"),
    ("Quantidade", "r", "Ações ou cotas em custódia"),
    ("Dividendos 12M", "r", "Dividendos, JCP e rendimentos recebidos nos últimos 12 meses"),
    ("Preço médio", "r", "Custo médio por ação/cota"),
    ("Valor de mercado", "r", "Quantidade × última cotação, em R$"),
    ("% patrimônio", "r", "Peso no valor de mercado total da carteira"),
    ("% do setor", "r", "Peso do ativo dentro das posições do mesmo setor"),
    ("1º aporte", "c", "Evidência de posse mais antiga nos extratos importados"),
    ("Corretora", "l", "Onde o ativo está custodiado"),
]

# Rodapé: (trecho em negrito, texto que segue). Texto literal, sem escape.
RODAPE: list[tuple[str, str]] = [
    ("Valores em R$", "; ativo em dólar convertido pelo câmbio da carteira. "),
    ("% do setor", ": peso do ativo entre as posições do mesmo setor. "),
    ("1º aporte", ": compra mais antiga no extrato de Negociação da B3 (começa em "
                  f"{INICIO_EXTRATO_B3}) ou nas notas da Nomad, ou o crédito mais antigo na Movimentação; "
                  '"até" marca ativo que só aparece em foto de posição — a data é a da primeira foto, não a do aporte. '),
    ("Corretora", ": instituição do crédito mais recente na Movimentação da B3; fora da B3, "
                  "a da foto da corretora."),
]


def num_br(v: float, casas: int) -> str:
    return f"{v:_.{casas}f}".replace(".", ",").replace("_", ".")


def fmt_quantidade(q: float) -> str:
    """Inteiro sem casas; fracionário com até 4 casas, sem zeros à direita."""
    if abs(q - round(q)) < 1e-9:
        return num_br(round(q), 0)
    return num_br(q, 4).rstrip("0").rstrip(",")


def aporte(iso: str | None, fonte: str | None, hoje: date | None = None) -> dict[str, str | None]:
    """Data do 1º aporte e a nota (tempo de carteira ou a razão de não ter data)."""
    if fonte == ABERTURA:
        return {"texto": f"antes de {INICIO_EXTRATO_B3}", "nota": "posição de abertura"}
    if not iso:
        return {"texto": None, "nota": None}
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return {"texto": None, "nota": None}
    hoje = hoje or date.today()
    meses = (hoje.year - d.year) * 12 + (hoje.month - d.month) - (hoje.day < d.day)
    if meses >= 12:
        anos = meses // 12
        tempo = f"há {anos} ano{'s' if anos > 1 else ''}"
    elif meses >= 1:
        tempo = f"há {meses} {'mês' if meses == 1 else 'meses'}"
    else:
        tempo = "este mês"
    prefixo = "até " if fonte == "foto" else ""
    nota = "1ª foto de posição" if fonte == "foto" else tempo
    return {"texto": f"{prefixo}{d.strftime('%d/%m/%Y')}", "nota": nota}


def cor_grupo(nome: str) -> str:
    return COR_GRUPO.get(nome, COR_OUTROS)


def icone_grupo(nome: str) -> str:
    return ICONE_GRUPO.get(nome, ICONE_OUTROS)


def rotulo_ativos(n: int) -> str:
    return f"{n} {'ativo' if n == 1 else 'ativos'}"


def tag_ativo(ln: dict, grupo: str) -> str | None:
    """Classe do título de renda fixa; senão a moeda quando não é real."""
    if ln.get("classe") and grupo == GRUPO_RENDA_FIXA:
        return ln["classe"]
    if ln.get("moeda") and ln["moeda"] != "BRL":
        return ln["moeda"]
    return None


def nome_visivel(ln: dict) -> str | None:
    nome = ln.get("nome") or ""
    return nome if nome and nome.upper() != str(ln["ticker"]).upper() else None


def largura_peso(v: float, escala: float) -> float:
    """Largura (%) da barra de peso, relativa ao maior peso; mínimo 2 quando há peso."""
    return max(2.0, min(100.0, v / escala * 100)) if escala > 0 and v > 0 else 0


def maior_peso(tabela: dict) -> float:
    return max((ln["pct_patrimonio"] for g in tabela.get("grupos") or [] for ln in g["linhas"]),
               default=0.0)


def rotulo_tipos(n: int) -> str:
    return "tipo" if n == 1 else "tipos"


def valor_ou_none(v: float | None) -> float | None:
    """Valor zerado ou ausente vira None (a tela mostra "—")."""
    return v or None


def preco_medio_usd(ln: dict) -> float | None:
    """Preço médio na moeda original, só para ativo em USD com preço médio."""
    pm_orig = ln.get("preco_medio_moeda_original")
    if pm_orig and ln.get("moeda") == "USD" and ln.get("preco_medio"):
        return float(pm_orig)
    return None


def setor_visivel(ln: dict) -> str:
    return ln.get("setor") or "—"


def aviso_ausentes(ausentes: list[str] | None) -> str | None:
    nomes = [a for a in (ausentes or []) if a]
    return ", ".join(nomes) if nomes else None


AVISO_NEGRITO = "Indisponível agora:"
AVISO_RESTO = ' — as células que dependem disso ficam "—".'


def aviso_ausentes_texto(ausentes: list[str] | None) -> tuple[str, str] | None:
    """Frase do rodapé quando falta fonte: (trecho em negrito, texto que segue)."""
    nomes = aviso_ausentes(ausentes)
    return (AVISO_NEGRITO, f" {nomes}{AVISO_RESTO}") if nomes else None


def rotulo_total(n: int) -> str:
    return f"Total · {n} ativos"


def rentab_celula(r: float | None) -> dict[str, str | None]:
    """Seta, texto e tom da rentabilidade sob o valor de mercado; tudo None sem rentabilidade."""
    if r is None:
        return {"seta": None, "texto": None, "tom": None}
    positivo = r >= 0
    return {"seta": "▲" if positivo else "▼", "texto": f"{num_br(abs(r), 1)}%",
            "tom": "positivo" if positivo else "negativo"}


def _linha(ln: dict, grupo: str, escala: float, hoje: date | None) -> dict[str, Any]:
    ap = aporte(ln.get("primeiro_aporte"), ln.get("aporte_fonte"), hoje)
    rc = rentab_celula(ln.get("rentab_pct"))
    return {
        "ticker": ln["ticker"],
        "tag": tag_ativo(ln, grupo),
        "nome": nome_visivel(ln),
        "total_investido": ln["total_investido"],
        "quantidade_texto": fmt_quantidade(ln["quantidade"]),
        "dividendos_12m": valor_ou_none(ln["dividendos_12m"]),
        "preco_medio": valor_ou_none(ln.get("preco_medio")),
        "preco_medio_usd": preco_medio_usd(ln),
        "valor_mercado": ln["valor_mercado"],
        "rentab_pct": ln.get("rentab_pct"),
        "rentab_seta": rc["seta"],
        "rentab_texto": rc["texto"],
        "rentab_tom": rc["tom"],
        "pct_patrimonio": ln["pct_patrimonio"],
        "largura_peso": largura_peso(ln["pct_patrimonio"], escala),
        "pct_setor": ln.get("pct_setor"),
        "setor": setor_visivel(ln),
        "aporte_texto": ap["texto"],
        "aporte_nota": ap["nota"],
        "corretoras": list(ln.get("corretoras") or []),
    }


def montar_tela_tabela(tabela: dict, fontes_ausentes: list[str] | None,
                       hoje: date | None = None) -> dict[str, Any] | None:
    """Payload da tabela para a web; None quando não há grupos."""
    grupos = tabela.get("grupos") or []
    if not grupos:
        return None
    tot = tabela.get("total") or {}
    escala = maior_peso(tabela)
    n_cls = len(grupos)
    return {
        "titulo": TITULO,
        "n_ativos": tot.get("n", 0),
        "n_tipos": n_cls,
        "rotulo_tipos": rotulo_tipos(n_cls),
        "colunas": [{"rotulo": r, "alinhamento": a, "dica": d} for r, a, d in COLUNAS],
        "grupos": [{
            "grupo": g["grupo"],
            "cor": cor_grupo(g["grupo"]),
            "icone": icone_grupo(g["grupo"]),
            "rotulo_n": rotulo_ativos(g["n"]),
            "total_investido": g["total_investido"],
            "dividendos_12m": valor_ou_none(g["dividendos_12m"]),
            "valor_mercado": g["valor_mercado"],
            "pct_patrimonio": g["pct_patrimonio"],
            "linhas": [_linha(ln, g["grupo"], escala, hoje) for ln in g["linhas"]],
        } for g in grupos],
        "total": {
            "n": tot.get("n", 0),
            "rotulo": rotulo_total(tot.get("n", 0)),
            "total_investido": tot.get("total_investido"),
            "dividendos_12m": valor_ou_none(tot.get("dividendos_12m")),
            "valor_mercado": tot.get("valor_mercado"),
            "pct_patrimonio": tot.get("pct_patrimonio"),
        },
        "rodape": [list(p) for p in RODAPE],
        "aviso_ausentes": aviso_ausentes(fontes_ausentes),
        "aviso_ausentes_texto": aviso_ausentes_texto(fontes_ausentes),
    }
