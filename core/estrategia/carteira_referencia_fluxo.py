"""O que as telas mostram sobre a divisão de referência: web e Streamlit iguais.

A comparação padrão é com a estratégia salva da pessoa; a dos estudos fica ao
lado, e vira o padrão só quando não há estratégia. Nada aqui grava: ``adotar`` é
a proposta que a tela leva para a revisão da estratégia, no clique da pessoa.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from core.estrategia import aporte_tempo_fluxo as aporte
from core.estrategia import carteira_referencia as cr
from core.estrategia import encaixe_fluxo, encaixe_llm
from core.estrategia import politica as pol
from core.estrategia.encaixe_queda import numero
from core.utils import fmt_moeda

ESTRATEGIA, ESTUDO = "estrategia", "estudo"
ROTULOS = {ESTRATEGIA: "Minha estratégia", ESTUDO: "Divisão dos estudos"}
SEM_CARTEIRA = ("Não foi possível ler sua carteira agora. Sem ela, não dá para comparar com a "
                "divisão alvo.")
VAZIO = "Ainda não há investimentos com valor para comparar."
SEM_DIVISAO = "Você ainda não concluiu uma estratégia com a divisão entre as classes."
NAO_LIDA = "Não foi possível ler sua estratégia agora."
EM_REVISAO = "Sua estratégia precisa de uma revisão antes de valer como alvo."
COM_O_ESTUDO = "Por enquanto, a comparação é com a divisão dos estudos."
_MOTIVOS = {encaixe_llm.ESTRATEGIA_NAO_LIDA: NAO_LIDA, encaixe_llm.ESTRATEGIA_EM_REVISAO: EM_REVISAO}

ORIGEM = ("Foi escolhida por equilibrar crescimento acima da renda fixa, dividendos e menos "
          "oscilação nas simulações do app, com entradas de 2013 a 2022.")
LIMITES = (
    "A divisão dos estudos é aceitável, não provada: foi escolhida depois de olhar esse passado.",
    f"Ela pede cerca de {cr.PRAZO_MINIMO_ANOS} anos ou mais e aguentar quedas perto de 20% "
    "no caminho.",
    "Na parte internacional, o estudo usou fundos de índice (ETFs), não empresas "
    "americanas escolhidas uma a uma.",
    "A conta do que falta supõe preços parados e só aportes novos. Ela não pede venda.",
)

_NOME_ATIVO = {"b3": "empresa", "fii": "fundo", "us": "ativo"}


def divisao_salva(politica: dict | None) -> dict[str, float] | None:
    """A divisão da estratégia, se passa na validação de hoje."""
    p = politica or {}
    if not pol.preenchido(p, encaixe_fluxo.CHAVE_DIVISAO):
        return None
    alvo = pol.valor(p, encaixe_fluxo.CHAVE_DIVISAO)
    return {c: float(alvo.get(c) or 0.0) for c, _ in pol.CLASSES}


def _igual_ao_estudo(divisao: dict[str, float] | None) -> bool:
    return divisao is not None and all(
        abs(divisao[c] - v) < 0.05 for c, v in cr.DIVISAO.items())


def texto_da_divisao(divisao: dict[str, float]) -> str:
    return ", ".join(f"{numero(divisao[c])}% em {rotulo}" for c, rotulo in pol.CLASSES
                     if divisao.get(c))


def _resumo(p: cr.Progresso, mensal: float | None) -> list[str]:
    linhas = [f"{numero(round(p.no_lugar_pct))}% do patrimônio já está na classe do alvo."]
    if p.falta_aportar == 0:
        return [*linhas, "A carteira já está na divisão do alvo."]
    if p.falta_aportar is None:
        return [*linhas, "Só com aportes não dá para chegar exatamente no alvo: há dinheiro em "
                         "classe que o alvo deixa em 0%. Aportes ainda diminuem a diferença."]
    linhas.append(f"Para chegar no alvo sem vender nada, faltam {fmt_moeda(p.falta_aportar, casas=0)} "
                  "em aportes.")
    if p.meses:
        tempo = "1 mês" if p.meses == 1 else f"{p.meses} meses"
        linhas.append(f"No ritmo do seu aporte, isso leva cerca de {tempo}.")
    elif mensal is None:
        linhas.append("Informe o seu aporte mensal na estratégia para ver em quanto tempo.")
    else:
        linhas.append("Sua estratégia diz que você não aporta hoje, então não há prazo a mostrar.")
    return linhas


def _referencia(chave: str, divisao: dict[str, float], posicoes: list[dict],
                mensal: float | None) -> dict[str, Any] | None:
    p = cr.progresso(posicoes, divisao, mensal or 0.0)
    if p is None:
        return None
    return {
        "chave": chave, "rotulo": ROTULOS[chave], "divisao": texto_da_divisao(divisao),
        "no_lugar_pct": p.no_lugar_pct, "falta_aportar": p.falta_aportar, "meses": p.meses,
        "resumo": _resumo(p, mensal),
        "linhas": [{"classe": x.classe, "rotulo": x.rotulo, "valor": x.valor,
                    "atual_pct": x.atual_pct, "alvo_pct": x.alvo_pct,
                    "diferenca_pp": x.diferenca_pp, "aportar": x.aportar, "falta": x.falta}
                   for x in p.linhas],
    }


def _por_dentro(posicoes: list[dict]) -> list[str]:
    d = cr.por_dentro(posicoes)
    linhas = [f"Empresas da B3: você tem {d.empresas_b3}; o estudo usou até {cr.EMPRESAS_B3_MAX}.",
              f"Fundos imobiliários: você tem {d.fundos}; o estudo usou {cr.FUNDOS}."]
    if d.fora_dos_etfs_pct is None:
        linhas.append("Internacional: você ainda não tem posição.")
    else:
        partes = ", ".join(f"{t} {numero(round(atual or 0.0, 1))}% (estudo {numero(estudo)}%)"
                           for t, atual, estudo in d.etfs)
        linhas.append(f"Dentro da parte internacional: {partes}. "
                      f"Fora desses três ETFs: {numero(round(d.fora_dos_etfs_pct, 1))}%.")
    return linhas


def sem_divisao(motivo: str = "") -> str:
    """Por que o alvo da pessoa não entrou. ``motivo`` vem de ``estrategia_vigente``."""
    return f"{_MOTIVOS.get(motivo, SEM_DIVISAO)} {COM_O_ESTUDO}"


def painel(politica: dict | None, carteira: Any, motivo: str = "") -> dict[str, Any]:
    """Carteira real contra a estratégia e contra o estudo."""
    politica = politica or {}
    lida = encaixe_fluxo.carteira_lida(carteira)
    salva = divisao_salva(politica)
    igual = _igual_ao_estudo(salva)
    mensal = aporte.aporte_respondido(politica)
    posicoes = list((lida or {}).get("posicoes") or [])

    candidatas = [(ESTRATEGIA, salva)] if salva else []
    if not igual:
        candidatas.append((ESTUDO, dict(cr.DIVISAO)))
    referencias = [r for chave, d in candidatas
                   if lida is not None and (r := _referencia(chave, d, posicoes, mensal))]
    return {
        "avisos": ([SEM_CARTEIRA] if lida is None
                   else encaixe_fluxo.avisos_da_carteira(lida)),
        "vazio": VAZIO if lida is not None and not referencias else None,
        "sem_divisao": None if salva else sem_divisao(motivo),
        "aporte": mensal,
        "padrao": ESTRATEGIA if salva else ESTUDO,
        "referencias": referencias,
        "por_dentro": _por_dentro(posicoes) if referencias else [],
        "estudo": texto_da_divisao(cr.DIVISAO),
        "origem": ORIGEM,
        "limites": list(LIMITES),
        "adotar": None if igual else {encaixe_fluxo.CHAVE_DIVISAO: dict(cr.DIVISAO)},
    }


def pesos_no_total(itens: Iterable[tuple[str, float]], classe_pct: float
                   ) -> list[tuple[str, float]]:
    """% do patrimônio todo de cada ativo de um portfólio de uma classe só."""
    lista = [(t, float(p)) for t, p in itens if p and float(p) > 0]
    soma = sum(p for _, p in lista)
    return [(t, p / soma * classe_pct) for t, p in lista] if soma else []


def _sem_percentual(carteira: dict) -> bool:
    """A carteira não sustenta um "hoje": é a de demonstração, ou tem posição
    fora da conta (sem câmbio), que incharia o peso das outras."""
    return carteira.get("data_source") == "mock" or bool(carteira.get("posicoes_excluidas"))


def _hoje(carteira: Any, divisao: dict[str, float], classe: str, rotulo: str) -> str | None:
    """Quanto do patrimônio está na classe; None sem carteira que sustente a conta."""
    lida = encaixe_fluxo.carteira_lida(carteira) or {}
    if _sem_percentual(lida):
        return None
    p = cr.progresso(list(lida.get("posicoes") or []), divisao)
    if p is None:
        return None
    atual = next((x.atual_pct for x in p.linhas if x.classe == classe), 0.0)
    return f"Hoje: {numero(round(atual))}% do patrimônio está em {rotulo}."


def nota_de_criacao(mercado: str, politica: dict | None, motivo: str = "",
                    carteira: Any = None) -> dict[str, Any]:
    """Onde o portfólio criado nesta tela entra no patrimônio todo.

    ``detalhes`` é o que não vai no quadro: a Streamlit registra em Restrições e a
    web deixa recolhido."""
    if mercado not in cr.CLASSE_DO_MERCADO:
        raise ValueError(f"mercado desconhecido: {mercado}")
    classe = cr.CLASSE_DO_MERCADO[mercado]
    salva = divisao_salva(politica)
    origem = ESTRATEGIA if salva else ESTUDO
    pct = (salva or cr.DIVISAO)[classe]
    rotulo = dict(pol.CLASSES)[classe]
    lida = encaixe_fluxo.carteira_lida(carteira) or {}
    fora = encaixe_fluxo.avisos_da_carteira(lida) if _sem_percentual(lida) else []
    dono = "A sua estratégia" if salva else "A divisão sugerida pelo app"
    if pct <= 0:
        texto = f"{dono} não reserva nada para {rotulo}."
    else:
        texto = (f"{dono} reserva {numero(pct)}% do patrimônio para {rotulo}. "
                 "O portfólio criado aqui divide essa parte, não o patrimônio todo.")
    return {
        "mercado": mercado, "classe": classe, "rotulo": rotulo, "classe_pct": pct,
        "origem": origem, "nome_ativo": _NOME_ATIVO[mercado], "texto": texto,
        "hoje": _hoje(carteira, salva or cr.DIVISAO, classe, rotulo),
        "etfs": [{"ticker": t, "nome": cr.NOME_ETF[t], "pct_total": v}
                 for t, v in cr.etfs_no_total(pct)] if mercado == "us" and pct > 0 else [],
        "aviso": None if salva else _MOTIVOS.get(motivo),
        "detalhes": [LIMITES[0], *([LIMITES[2]] if mercado == "us" else []), *fora],
    }
