"""Os números da Inteligência dos Ativos, prontos para virar gráfico na web.

Pedido do usuário de 24/12/2026: a aba estava carregada de texto; o que dá
para mostrar em gráfico ou estatística sai da frase. Este módulo só entrega
como número o que a análise já calculou e a tela contava por escrito: peso e
ideal, leituras das três dimensões, preço contra o histórico e os pares,
fundamentos, retorno contra os pares e o tom das notícias.

Nenhuma regra mora aqui: decisão, leitura e medianas vêm prontas de
``resumida``, ``avaliacao``, ``valuation`` e ``pares``. Dado ausente fica
ausente (``None`` ou lista sem o item), nunca zero. Puro: sem banco, sem LLM.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable

from core.inteligencia_ativos import avaliacao as av_
from core.inteligencia_ativos import fundamentos as fnd
from core.inteligencia_ativos import linguagem_simples as ls
from core.inteligencia_ativos import modelos as m
from core.inteligencia_ativos import pares as prs
from core.inteligencia_ativos import recomendacao as rec
from core.inteligencia_ativos import resumida as rs
from core.inteligencia_ativos import valuation as val

NIVEL_CERTEZA = {rec.BAIXA: 1, rec.MODERADA: 2, rec.ALTA: 3}
_TOM = {1: "bom", -1: "ruim", 0: "mudo"}

ROTULO_PRECO = {
    "p_l": "Preço ÷ lucro (P/L)",
    "p_vp": "Preço ÷ patrimônio (P/VP)",
    "ev_ebit": "Preço ÷ lucro operacional (EV/EBIT)",
    "dividend_yield": "Dividendos ao ano",
    "cap_rate": "Aluguel ao ano (cap rate)",
}
# Só percentuais: todos cabem na mesma régua, com o zero no lugar.
SAUDE = (
    ("crescimento_lucro", "Lucro: variação"),
    ("crescimento_receita", "Vendas: variação"),
    ("roe", "Retorno dos sócios (ROE)"),
    ("roic", "Retorno do negócio (ROIC)"),
    ("margem_liquida", "Sobra de cada venda (margem)"),
    ("ocupacao", "Imóveis ocupados"),
    ("vacancia_fisica", "Imóveis vagos"),
    ("inadimplencia", "Aluguéis em atraso"),
    ("alavancagem", "Dívida do fundo"),
)
MERCADO = (("retorno_12m", "Rendeu em 12 meses"),
           ("volatilidade", "Oscilação ao ano"),
           ("max_drawdown", "Maior queda"))


def _num(x) -> float | None:
    if x is None or isinstance(x, (bool, str)):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _medida(x, unidade: str) -> dict | None:
    v = _num(x)
    if v is None:
        return None
    return {"valor": round(v, 4), "texto": fnd.formatar(v, unidade, "BRL")}


def _dados(sec: m.Secao | None) -> dict:
    d = sec.dados if sec is not None else None
    return d if isinstance(d, dict) else {}


def preco(a: m.AnaliseAtivo) -> list[dict]:
    """Cada múltiplo hoje, no normal do próprio histórico e nos pares."""
    saida = []
    for ln in val.Valuation.de_dict(_dados(a.valuation)).com_dado:
        hoje = _medida(ln.atual, ln.unidade)
        hist = _medida(ln.historico.mediana, ln.unidade) if ln.historico else None
        pares = _medida(ln.pares.mediana, ln.unidade) if ln.pares else None
        if hoje is None or (hist is None and pares is None):
            continue
        saida.append({"chave": ln.chave,
                      "rotulo": ROTULO_PRECO.get(ln.chave, ln.rotulo),
                      "ativo": hoje, "historico": hist, "pares": pares})
    return saida


def saude(a: m.AnaliseAtivo) -> list[dict]:
    """Os fundamentos em percentual, com o período de cada um."""
    f = fnd.Fundamentos.de_dict(_dados(a.fundamentos))
    saida = []
    for chave, rotulo in SAUDE:
        i = f.indicador(chave)
        if i is None or i.unidade != fnd.PCT:
            continue
        medida = _medida(i.valor, i.unidade)
        if medida is not None:
            saida.append({"chave": chave, "rotulo": rotulo, **medida,
                          "referencia": i.referencia or None})
    return saida


def mercado(a: m.AnaliseAtivo) -> list[dict]:
    """Retorno e risco do ativo ao lado da mediana dos pares."""
    d = _dados(a.pares)
    if not d:
        return []
    c = prs.ComparacaoPares.de_dict(d)
    saida = []
    for chave, rotulo in MERCADO:
        ln = c.linha(chave)
        hoje = _medida(ln.valor, ln.unidade) if ln is not None else None
        if hoje is not None:
            saida.append({"chave": chave, "rotulo": rotulo, "ativo": hoje,
                          "historico": None,
                          "pares": _medida(ln.mediana_pares, ln.unidade)})
    return saida


def noticias(av: av_.Avaliacao) -> dict | None:
    """Quantas notícias próprias com tom medido, por lado."""
    tons = next((c.tons for c in av.dimensao(av_.MERCADO).criterios
                 if c.tons is not None), None)
    if tons is None:
        return None
    pos, neu, neg = tons
    return {"positivas": pos, "neutras": neu, "negativas": neg}


def ativo(a: m.AnaliseAtivo, sugerido: rs.AlvoSugerido | None, d: rs.Decisao,
          av: av_.Avaliacao, cv: ls.Conversa) -> dict:
    """Tudo que a caixa do ativo desenha."""
    alvo = rs.alvo_do_ativo(a, sugerido)
    dimensoes = []
    for dim, lt in zip(av.dimensoes, cv.leituras, strict=True):
        dimensoes.append({
            "chave": dim.chave, "rotulo": lt.rotulo,
            "leitura": lt.leitura.capitalize(), "tom": _TOM.get(lt.tom, "mudo"),
            "sem_dado": dim.leitura in (av_.INSUFICIENTE, av_.SEM_LEITURA),
            "favor": dim.favoraveis, "contra": dim.desfavoraveis,
        })
    return {
        "peso": _num(a.ativo.peso_atual), "ideal": _num(alvo),
        "limite": _num(a.faixa.teto_ativo),
        "certeza": NIVEL_CERTEZA.get(d.conviccao),
        "porque": [x for x in cv.porque if x],
        "pratica": [x for x in cv.pratica if x],
        "dimensoes": dimensoes, "saude": saude(a), "preco": preco(a),
        "mercado": mercado(a), "noticias": noticias(av),
    }


def panorama(blocos: Iterable[rs.Bloco]) -> list[dict]:
    """Uma linha por classe: quanto pesa e a meta. A reserva conta na meta
    da renda fixa, então as duas viram uma linha, com a parte da reserva."""
    linhas: dict[str, dict] = {}
    for b in blocos:
        fixa = b.chave in (rs.RESERVA, rs.RENDA_FIXA)
        chave = rs.RENDA_FIXA if fixa else b.chave
        ln = linhas.setdefault(chave, {
            "chave": chave,
            "rotulo": "Renda fixa" if fixa else b.rotulo,
            "peso": 0.0, "reserva": None, "alvo": _num(b.alvo_classe)})
        ln["peso"] += b.peso
        if b.chave == rs.RESERVA:
            ln["reserva"] = b.peso
    return list(linhas.values())


# -- o número principal de cada variável da economia --------------------------------

_N = r"([+-]?\d[\d.]*(?:,\d+)?)"
# chave → (padrão do número, antes, depois, padrão da comparação[, prazo do
# título]). Taxa é sempre ao ano: o prazo do título vai à parte, senão "4,20% em
# 10 anos" se lê como o retorno somado do período. O texto é
# o de ``core/cenario/automatico.py``; o que não casa fica só com a frase.
_DESTAQUE: dict[str, tuple[tuple[str | None, ...], ...]] = {
    "interest_rate": ((rf"^Selic {_N}% a\.a\.", "", "% ao ano",
                       rf"\({_N}% em (\d{{4}})\)"),),
    "interest_rate_outlook": ((rf"prefixado de ~1 ano {_N}% a\.a\.", "",
                               "% ao ano", None, "título de ~1 ano"),),
    "inflation": (
        (rf"^IPCA acumulado em \d{{4}} até o último mês divulgado: {_N}%", "",
         "% no ano", None),
        (rf"^IPCA \d{{4}}: {_N}%", "", "% no ano", None)),
    "inflation_outlook": ((rf"inflação implícita de ~2 anos {_N}% a\.a\.", "",
                           "% ao ano", None),),
    "economic_activity": ((rf"PIB \d{{4}} {_N}%", "PIB ", "%", None),),
    "fx": ((rf"US\$ 1 = R\$ {_N}", "R$ ", "", None),),
    "fiscal_policy": ((rf"dívida do governo central {_N}% do PIB", "",
                       "% do PIB", rf"\({_N}% em (\d{{4}})\)"),),
    "credit": ((rf"juro real de mercado \(IPCA\+ ~3 anos\) {_N}% a\.a\.", "",
                "% ao ano + inflação", None),),
    "global_economy": (
        (rf"juro do Fed {_N}%", "", "% ao ano",
         rf"{_N}% em (\d{{2}}/\d{{2}}/\d{{4}})\)"),
        (rf"Treasury 10 anos {_N}%", "", "% ao ano", None,
         "título dos EUA de 10 anos")),
    "capital_markets": ((rf"spread high yield EUA {_N} pp", "", " pontos",
                         rf"\({_N} pp em (\d{{2}}/\d{{2}}/\d{{4}})\)"),),
}
_VARIACAO_CAMBIO = re.compile(rf"\({_N}% desde (\S+)\)")


def destaque_cenario(chave: str, texto: str | None) -> dict | None:
    """O número principal da variável e com o que ele se compara. Lê do
    próprio texto do cenário: nenhum número novo, e sem casar volta None."""
    for padrao, antes, depois, anterior, *prazo in _DESTAQUE.get(chave, ()):
        achado = re.search(padrao, texto or "")
        if achado is None:
            continue
        numero = achado.group(1)
        if chave == "fx":
            v = float(numero.replace(".", "").replace(",", "."))
            numero = f"{v:.2f}".replace(".", ",")
            var = _VARIACAO_CAMBIO.search(texto)
            compara = f"{var.group(1)}% desde {var.group(2)}" if var else None
        else:
            era = re.search(anterior, texto) if anterior else None
            sufixo = " pontos" if chave == "capital_markets" else "%"
            compara = (f"era {era.group(1)}{sufixo} em {era.group(2)}"
                       if era else prazo[0] if prazo else None)
        return {"valor": f"{antes}{numero}{depois}", "compara": compara}
    return None
