"""Perfis pré-configurados da Criação de Portfólio B3.

Por que existem. A aba tem ~20 parâmetros e alguns deles, mal calibrados,
degradam a carteira sem que isso apareça — a varredura automatizada de
29/07/2026 mediu o custo de cada um sobre o universo real. Um usuário que
mexa no controle errado obtém uma carteira pior sem qualquer sinal de que
foi a configuração, não o mercado.

Estes perfis NÃO são "carteira ótima" — isso não existe de forma verificável
fora da amostra, e persegui-lo seria sobreajuste. São **combinações medidas**:
cada valor tem uma evidência associada, e o perfil recomendado é o único que a
varredura verificou como livre de conflito entre restrições.

Evidências que fundamentam o perfil recomendado (universo real, 29/07/2026):

* **Critério "Econômico (Brasil)"** — os dois modos estatísticos aprovam
  **zero segmentos**. Não é preferência: com mediana de 3 empresas por
  segmento, o efeito mínimo detectável é 0,533, inalcançável por sinal real.
* **Resiliência desligada** — exigir ROIC acima da Selic por 5 p.p. corta a
  carteira de 10 para **6 ativos** e penaliza utilities (20% passam) mais que
  cíclicas (27%), porque concessão limita retorno contábil por desenho.
* **Teto setorial 30% + teto cíclico 60%** — a combinação verificada sem
  conflito entre restrições; produziu 10 ativos (60% cíclico, 20%
  defensivo, 7 setores) com os dois limites ativos, e resultado idêntico
  em sementes de hash distintas após o conserto de determinismo.
* **Margem de 15% vs Selic** — 25% derruba para 7 ativos; 5% não muda o
  resultado (10). O piso intermediário mantém exigência sem estrangular.
* **Liquidez de R$ 500 mil/dia** — mantém 222 empresas em 10 setores e não tira
  nada da carteira atual. O padrão do controle (R$ 1 mi) cai para 203 e elimina
  a EUCA4, que tem saúde limpa e classificação de oportunidade. Piso de liquidez
  é escolha sobre TAMANHO DE POSIÇÃO, não sobre qualidade da empresa: com aporte
  de R$ 1.000/mês, um papel que gira R$ 700 mil por dia é comprável sem mover
  preço. Exigir mais liquidez do que o aporte precisa custa empresa boa sem
  reduzir risco nenhum.

Puro (sem Streamlit, sem banco). Coberto por tests/test_b3_portfolio_presets.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field

VERSION = "b3-presets-1.0.0"

# "Padrão", não "recomendado": a medição fora da amostra
# (`views/portfolio_b3_oos_carteira.py`, fora da tela desde 30/10/2026 por
# pedido do dono do projeto) não mostra este perfil batendo a carteira de
# pesos iguais. Ele é o ponto de partida sem conflito entre restrições; chamá-lo
# de recomendado prometia uma vantagem que a evidência não sustenta (N-B3-01).
RECOMENDADO = "Equilibrado (padrão)"
# Nomes antigos que ainda aparecem em medições já publicadas.
NOMES_ANTIGOS = {"Equilibrado (recomendado)": RECOMENDADO}
CONSERVADOR = "Conservador (mais defensivo)"
AMPLO = "Amplo (diagnóstico, não para decidir)"
PERSONALIZADO = "Personalizado"


@dataclass(frozen=True)
class Preset:
    """Uma combinação de parâmetros com a evidência que a sustenta."""
    nome: str
    resumo: str
    valores: dict = field(default_factory=dict)
    evidencias: tuple[str, ...] = ()
    ressalva: str = ""


PRESETS: dict[str, Preset] = {
    RECOMENDADO: Preset(
        nome=RECOMENDADO,
        resumo="Empresas de R$ 1 bilhão ou mais, com ações fáceis de comprar e "
               "vender. É a configuração usada na medição da carteira.",
        valores={
            "pb3_criterio_aprov2": "Econômico (Brasil)",
            "pb3_thr_selic_hist": 15.0,
            "pb3_teto_setor": 30,
            "pb3_teto_ciclico": 60,
            "pb3_resiliencia": False,
            "pb3_min_empresas": 5,
            "pb3_cheapness": 0,
            "pb3_piso_qualidade": True,
            "pb3_min_mcap": "≥ R$ 1 bi",
            "pb3_min_adtv": "≥ R$ 500 mil",
        },
        evidencias=(
            "Modos estatísticos aprovam 0 segmentos no universo real.",
            "Tetos 30%/60% produziram 10 ativos sem conflito entre si.",
            "Margem de 15%: 25% cai para 7 ativos; 5% não muda (10).",
            "Resiliência a 5 p.p. cortaria de 10 para 6 ativos.",
            "Piso de qualidade ligado: sem ele, o líder do segmento entra "
            "mesmo no pior decil de endividamento da bolsa (UNIP6, 30/07/2026).",
            "Liquidez de R$ 500 mil/dia deixa 222 empresas em 10 setores e não "
            "remove nenhuma da carteira atual; R$ 1 mi cai para 203 e elimina a "
            "EUCA4, que tem saúde limpa e classificação de oportunidade.",
        ),
        ressalva="Fora da amostra, este perfil não "
                 "superou a carteira de pesos iguais com significância.",
    ),
    CONSERVADOR: Preset(
        nome=CONSERVADOR,
        resumo="Só empresas maiores (R$ 2 bilhões ou mais) e muito negociadas. "
               "A lista de candidatas fica menor.",
        valores={
            "pb3_criterio_aprov2": "Econômico (Brasil)",
            "pb3_thr_selic_hist": 20.0,
            "pb3_teto_setor": 25,
            "pb3_teto_ciclico": 50,
            "pb3_resiliencia": True,
            "pb3_roic_spread": 0.0,
            "pb3_min_empresas": 5,
            "pb3_cheapness": 0,
            "pb3_piso_qualidade": True,
            "pb3_min_mcap": "≥ R$ 2 bi",
            "pb3_min_adtv": "≥ R$ 5 mi",
        },
        evidencias=(
            "Resiliência a 0 p.p. custa 1 ativo (10 → 9); a 5 p.p. custaria 4.",
            "Tetos mais apertados podem conflitar — o app declara se ocorrer.",
            "Liquidez de R$ 5 mi/dia deixa 159 empresas e 43 defensivas — "
            "sair da posição fica fácil, ao custo de EUCA4 e SHUL4.",
        ),
        ressalva="Menos ativos significa mais risco específico por nome. "
                 "Confira se a carteira final ainda tem 5+ ativos.",
    ),
    AMPLO: Preset(
        nome=AMPLO,
        resumo="Sem filtro de tamanho nem de negociação. Serve para explorar, "
               "não para decidir a compra.",
        valores={
            "pb3_criterio_aprov2": "Econômico (Brasil)",
            "pb3_thr_selic_hist": 10.0,
            "pb3_teto_setor": 100,
            "pb3_teto_ciclico": 100,
            "pb3_resiliencia": False,
            "pb3_min_empresas": 1,
            "pb3_cheapness": 30,
            # Desligado DE PROPÓSITO: este perfil existe para ver o universo
            # inteiro que o motor enxerga, inclusive o que o piso barraria.
            "pb3_piso_qualidade": False,
            "pb3_min_mcap": "Sem filtro",
            "pb3_min_adtv": "Sem filtro",
        },
        evidencias=(
            "Grupo mínimo 1 chega a 13 ativos; barganha 30% chega a 12.",
            "Sem tetos, nada impede concentração de setor ou de fator.",
            "Piso de qualidade DESLIGADO: empresa com FCO negativo ou "
            "patrimônio negativo pode entrar (103 no universo têm o sinal).",
            "Sem piso de liquidez: 442 empresas, das quais 220 giram menos de "
            "R$ 500 mil/dia — visíveis para diagnóstico, impossíveis de montar.",
        ),
        ressalva="Perfil de diagnóstico: sem proteção de concentração. A "
                 "carteira daqui pode ficar dominada por um único fator.",
    ),
}


# Desvios cujo CUSTO foi medido. Cada entrada devolve um alerta quando a
# configuração atual cai no caso — para o usuário saber que foi a calibragem,
# não o mercado, que mudou o resultado.
def avaliar_configuracao(valores: dict) -> list[str]:
    """Alertas sobre configurações com custo conhecido. Nunca bloqueia.

    Só os controles que mudam a carteira da aba, que é a rota de valor. Os
    alertas do motor por segmento (critério, tetos, resiliência, piso) saíram
    em 30/12/2026 com os controles deles.
    """
    alertas: list[str] = []
    # Negociabilidade: o piso é uma escolha sobre TAMANHO DE POSIÇÃO, não sobre
    # qualidade da empresa, e o padrão do controle está calibrado para bolso
    # institucional. Com aporte de R$ 1.000/mês, um papel que gira R$ 700 mil
    # por dia é comprável sem mover preço.
    adtv = str(valores.get("pb3_min_adtv") or "")
    if adtv in ("≥ R$ 1 mi", "≥ R$ 5 mi", "≥ R$ 20 mi"):
        _custo = {
            "≥ R$ 1 mi": ("203 empresas", "elimina a EUCA4, que tem saúde "
                          "limpa e classificação de oportunidade"),
            "≥ R$ 5 mi": ("159 empresas e 43 defensivas", "elimina EUCA4 e SHUL4"),
            "≥ R$ 20 mi": ("113 empresas e 33 defensivas", "elimina EUCA4, "
                           "SHUL4 e LEVE3"),
        }[adtv]
        alertas.append(
            f"Piso de liquidez em {adtv} deixa {_custo[0]} no universo e "
            f"{_custo[1]}. Contra R$ 500 mil/dia, que mantém 222 empresas e não "
            "remove nada da carteira. Exigir mais liquidez do que o seu aporte "
            "precisa custa empresa boa sem reduzir risco.")
    elif adtv in ("", "Sem filtro"):
        alertas.append(
            "Sem piso de liquidez: 220 das 442 empresas giram menos de R$ 500 "
            "mil por dia. Elas aparecem no diagnóstico, mas montar e desmontar "
            "posição nelas move o preço contra você.")

    if str(valores.get("pb3_min_mcap") or "") in ("", "Sem filtro"):
        alertas.append(
            "Sem piso de tamanho: entram micro-caps e nomes sem valor de "
            "mercado, que costumam ser deslistados ou de dado velho.")

    if int(valores.get("pb3_min_empresas") or 5) <= 2:
        alertas.append(
            "Grupo mínimo baixo compara cada empresa com só uma ou duas do "
            "mesmo segmento. A comparação fica fraca.")
    return alertas


def identificar_perfil(valores: dict) -> str:
    """Nome do perfil que corresponde exatamente aos valores, ou Personalizado."""
    for nome, preset in PRESETS.items():
        if all(valores.get(chave) == esperado
               for chave, esperado in preset.valores.items()):
            return nome
    return PERSONALIZADO
