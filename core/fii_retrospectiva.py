"""Leituras da aba "📈 Retrospectiva" da Seleção de FIIs.

Ponto único das regras de exibição que a tela Streamlit (``views/fiis.py``,
``_tab_backtest``) e a API web (``api/fiis_retrospectiva.py``) compartilham:
os cards da validação point-in-time, o bloco bruto × líquido, as coortes por
padrão e por publicação, o alerta sobre o que os gates não perguntam e os KPIs
da retrospectiva buy-and-hold da seleção atual. Antes moravam dentro de
``views/fiis.py``; a web teria de copiar cada texto, e duas cópias de uma regra
são o gêmeo que fica para trás.

Nada aqui lê banco, escreve ou desenha tela. Os cards seguem o formato de
``core.fii_carteira_integrada._card`` (os campos de ``views.fiis._kpi_html``);
cada detalhe técnico sai com o seu código, para a tela registrá-lo e a web só
mostrá-lo.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from core.fii_carteira_integrada import _card
from core.fii_validation import leitura_do_excesso, veredito_do_excesso

# Nome da série de comparação. A brapi não tem histórico do IFIX puro; o
# XFIX11 (ETF) o replica.
BENCH_NOME = "IFIX (XFIX11)"
BENCH_TICKER = "XFIX11"

_SUB = "#4A5568"
_VERDE = "#00C896"
_AMARELO = "#F6C90E"
_AZUL = "#4A9EFF"
_ROXO = "#B084F6"
_CINZA = "#9CA3AF"
_VERMELHO = "#FC5C7D"

TITULO_VALIDACAO = "Validação point-in-time da metodologia"
TITULO_LIQUIDO = "Excesso sobre o IFIX: bruto × líquido"
LEGENDA_LIQUIDO = "Excesso médio por período."
TITULO_RETROSPECTIVA = "Retrospectiva da seleção atual"
SEM_CARTEIRA = "Monte a carteira na aba **Carteira-modelo** primeiro."
LEGENDA_RETROSPECTIVA = "Retrospectiva buy-and-hold das posições e pesos atuais."
VIES_RETROSPECTIVA = ("Retrospectiva buy-and-hold: há viés de sobrevivência e de "
                      "seleção; não é um backtest point-in-time nem uma "
                      "validação fora da amostra.")
CODIGO_VIES = "fii.retrospectiva_vies_sobrevivencia"
SEM_SERIE = "Esta análise não está disponível no momento."
LACUNA_SEM_SERIE = "Sem série histórica suficiente para o backtest da seleção atual."
LEGENDA_GRAFICO = ("Índice base 100 na mesma janela efetivamente disponível para "
                   "carteira e XFIX11. O resultado mostra como a carteira atual "
                   "teria se comportado; não reproduz decisões históricas.")
RETORNO_TOTAL = "Retorno total ajustado, sem custos ou impostos."
CODIGO_RETORNO_TOTAL = "fii.retrospectiva_retorno_total"
SEM_PERIODO_NA_COORTE = "nenhum período nesta coorte."
VALIDACAO_BLOQUEADA = "Validação ainda bloqueada."
GATES_ATENDIDOS = ("Backtest PIT, cobertura, estabilidade, regimes e custos "
                   "atenderam aos gates.")
TEXTO_COORTES_NAO_CONTIGUAS = (
    "Os períodos de cada coorte não são contíguos: a curva compõe "
    "meses salteados e responde como se comportaram estas carteiras, "
    "não quanto se teria ganho. O mês que ficou de fora não vira caixa "
    "nem índice. Por isso a queda máxima aparece como concatenada, e a "
    "validação da metodologia continua sendo julgada pela curva completa.")
TEXTO_PRE_LIQUIDO = (
    "Este certificado é anterior ao retorno líquido: o excesso e o "
    "intervalo já descontam custo de giro (15 + 10 bps), mas não os 20% "
    "de IR sobre o ganho de capital do giro. Passa a ser líquido no "
    "próximo processamento da validação PIT.")
CODIGO_PRE_LIQUIDO = "fii.backtest_certificado_pre_liquido"
CODIGO_PREMISSAS = "fii.backtest_premissas_liquido"
CODIGO_SAIDA_DE_CAMPO = "fii.backtest_saida_de_campo"
CODIGO_BLOQUEIOS = "fii.backtest_validacao_bloqueios"
CODIGO_SENSIBILIDADE = "fii.backtest_sensibilidade_rascunho"

_ROTULO_STATUS = {"passed": "Aprovada", "blocked": "Bloqueada", "failed": "Falhou"}


def _vazio(valor: Any) -> bool:
    if valor is None:
        return True
    try:
        return math.isnan(float(valor))
    except (TypeError, ValueError):
        return False


def _pct_sinal(valor: Any) -> str:
    return "—" if _vazio(valor) else f"{float(valor):+.2%}"


def rotulo_status(status: Any) -> str:
    """Rótulo do status da validação PIT ("Não executada" se não houver)."""
    return _ROTULO_STATUS.get(str(status or "unvalidated"), "Não executada")


def ler_validacao(validation: Mapping) -> dict:
    """Status, métricas do backtest PIT e leitura do excesso de uma validação."""
    metrics = validation.get("metrics") or {}
    pit = metrics.get("backtest") or {}
    return {"status": str(validation.get("status") or "unvalidated"),
            "pit": pit, "excesso": leitura_do_excesso(pit),
            "bloqueios": [str(item) for item in (validation.get("blockers") or [])]}


def cards_da_validacao(status: str, pit: Mapping, excesso: Mapping) -> list[dict]:
    """Os cinco cards do topo: status, períodos, snapshots, cobertura e IC."""
    ci_text = (f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%}"
               if excesso["disponivel"] else "—")
    sub_ic = (("95%, líquido de custos e IR" if pit.get("ir_calculado")
               else "95%, após custos, sem IR")
              + (f" · {veredito_do_excesso(excesso)}"
                 if excesso["disponivel"] and not excesso["significativo"] else ""))
    return [
        _card("Validação PIT", rotulo_status(status),
              accent=_VERDE if status == "passed" else _AMARELO),
        _card("Períodos", int(pit.get("periods") or 0),
              sub="mínimo metodológico: 36", sub_color=_SUB, accent=_AZUL),
        _card("Snapshots verificados",
              f"{float(pit.get('verified_snapshot_fraction') or 0):.0%}",
              sub="data de disponibilidade comprovada", sub_color=_SUB, accent=_ROXO),
        _card("Cobertura de retornos",
              f"{float(pit.get('return_observation_coverage') or 0):.0%}",
              accent=_AZUL),
        _card("IC bootstrap do excesso", ci_text, sub=sub_ic, sub_color=_SUB,
              accent=(_VERDE if excesso["significativo"]
                      else _VERMELHO if excesso["perde_significativo"]
                      else _AMARELO)),
    ]


def texto_saida_de_campo(pit: Mapping) -> str | None:
    """A-118: quanto da carteira saiu de campo em vez de ter retorno observado.

    A versão anterior redistribuía essa fatia entre os sobreviventes, então o
    número nem existia. ``None`` quando nada saiu de campo."""
    saida = pit.get("saida_de_campo") or {}
    if not float(saida.get("peso_ausente_medio") or 0) > 0:
        return None
    return (
        f"Em {saida.get('periodos_com_ausencia')} dos "
        f"{saida.get('periodos')} períodos, parte da carteira ficou sem "
        f"retorno observado — {float(saida['peso_ausente_medio']):.1%} do "
        f"peso em média, até {float(saida.get('peso_ausente_maximo') or 0):.1%} "
        "no pior período. Essa fatia rende zero no cálculo: não "
        "inventamos a perda, que pode ser buraco de dado, mas ela também "
        "não rende o que os fundos sobreviventes renderam.")


def texto_premissas_liquido(premissas: Mapping) -> str:
    """Premissas do líquido como frase: a alíquota que só existe no cálculo
    ninguém contesta."""
    return (
        f"Premissas do líquido: custo de giro de "
        f"{float(premissas.get('custo_transacao_bps') or 0):.0f} bps + slippage de "
        f"{float(premissas.get('slippage_bps') or 0):.0f} bps por unidade de "
        f"turnover; IR de {float(premissas.get('ir_ganho_capital') or 0):.0%} sobre "
        "o ganho de capital realizado no rebalanceamento, com compensação de "
        "prejuízo; rendimento distribuído isento (PF); sem IR na liquidação "
        "final, porque o IFIX de comparação também não paga. O IFIX segue "
        "bruto: é o índice, não um investidor."
    )


def bloco_liquido(pit: Mapping) -> dict | None:
    """Bruto, após custos e líquido de IR lado a lado (auditoria app4, FII-10).

    ``None`` sem backtest calculado. Certificado anterior ao líquido não tem as
    chaves; nele o excesso exibido é após custos e sem IR, e o bloco devolve só
    ``pre_liquido`` dizendo isso, em vez de rotulá-lo líquido."""
    if not pit or pit.get("status") != "calculated":
        return None
    if "mean_excess_bruto" not in pit:
        return {"pre_liquido": TEXTO_PRE_LIQUIDO}
    if pit.get("ir_calculado"):
        liquido_sub, liquido_val = "custos e IR — padrão", _pct_sinal(pit.get("mean_excess"))
    else:
        liquido_sub, liquido_val = "IR não calculado: retornos sem preço", "—"
    return {
        "pre_liquido": None,
        "titulo": TITULO_LIQUIDO,
        "cards": [
            _card("Bruto", _pct_sinal(pit.get("mean_excess_bruto")),
                  sub="sem custo nem IR", sub_color=_SUB, accent=_CINZA),
            _card("Após custos", _pct_sinal(pit.get("mean_excess_apos_custos")),
                  sub="giro descontado", sub_color=_SUB, accent=_AZUL),
            _card("Líquido", liquido_val, sub=liquido_sub, sub_color=_SUB,
                  accent=_VERDE),
            _card("IR médio", f"{float(pit.get('mean_ir_periodo') or 0):.2%}",
                  sub="por período, sobre o giro", sub_color=_SUB, accent=_AMARELO),
        ],
        "legenda": LEGENDA_LIQUIDO,
        "premissas": texto_premissas_liquido(pit.get("premissas_liquido") or {}),
    }


def _coortes(cabecalho: str, coortes: tuple, *, codigo: str) -> dict | None:
    """Uma linha de cartões por coorte de períodos do backtest PIT.

    ``None`` quando nenhuma coorte tem período. Coorte vazia sai com
    ``cards`` vazio: a tela diz "nenhum período nesta coorte"."""
    if not any(int(dados.get("periods") or 0) for _, _, dados, _ in coortes):
        return None
    linhas = []
    for titulo, cor, dados, nota in coortes:
        periodos = int(dados.get("periods") or 0)
        if not periodos:
            linhas.append({"titulo": titulo, "cards": [], "vazio": SEM_PERIODO_NA_COORTE})
            continue
        linhas.append({"titulo": titulo, "vazio": None, "cards": [
            _card(titulo, f"{periodos} períodos", sub=nota, sub_color=_SUB, accent=cor),
            _card("Retorno médio", f"{float(dados.get('mean_return') or 0):+.2%}",
                  sub="por período", sub_color=_SUB, accent=cor),
            _card("Excesso sobre o IFIX", _pct_sinal(dados.get("mean_excess")),
                  sub="por período", sub_color=_SUB, accent=cor),
            _card("Pior queda",
                  f"{float(dados.get('max_drawdown_concatenado') or 0):.1%}",
                  sub="curva concatenada", sub_color=_SUB, accent=cor),
        ]})
    return {"cabecalho": cabecalho, "coortes": linhas,
            "detalhe": TEXTO_COORTES_NAO_CONTIGUAS, "codigo": codigo,
            "sensibilidade": None}


def coortes_por_padrao(curvas: Mapping) -> dict | None:
    """Separa o desempenho das carteiras sob o padrão da casa e das de exceção.

    A curva de manchete inclui as duas — elas foram entregues, e omitir a de
    exceção mediria uma estratégia que ninguém correu. Mas se o excesso vier
    da concentração das carteiras de exceção, a manchete credita à
    metodologia um prêmio que é de risco cedido. Só a separação mostra isso.
    """
    return _coortes("Padrão da casa × carteiras de exceção", (
        ("Sob o padrão da casa", _VERDE, curvas.get("padrao_da_casa") or {},
         "limites de forma íntegros ou cedidos levemente"),
        ("Carteiras de exceção", _AMARELO, curvas.get("excecao") or {},
         "maior posição acima de 2× o teto, ou menos de 5 ativos"),
    ), codigo="fii.backtest_coortes_nao_contiguas")


def coortes_por_publicacao(curvas: Mapping,
                           sensibilidade: Mapping | None = None) -> dict | None:
    """Separa a carteira publicável dos meses em caixa a Selic.

    Mês sem carteira publicável -- o portão de transparência recusou o
    rascunho, ou o otimizador não montou carteira -- conta na manchete como
    caixa a Selic da decisão: a tela mostra o rascunho, mas não deixa
    publicá-lo, e ninguém o recebeu como carteira-modelo. Mesma regra da
    medição fora da amostra da Empresas B3. O rascunho medido com os próprios
    pesos sai só como sensibilidade. Só aparece quando houve mês em caixa ou
    rascunho medido.

    Aceita ainda métricas gravadas antes da unificação (chave
    ``publicacao_recusada``), quando o rascunho entrava na manchete.
    """
    if "caixa" not in curvas and int(
            (curvas.get("publicacao_recusada") or {}).get("periods") or 0):
        return _coortes("Carteira publicável × rascunho não publicável", (
            ("Carteira publicável", _VERDE, curvas.get("publicavel") or {},
             "passou pelo portão de transparência"),
            ("Rascunho não publicável", _AMARELO,
             curvas.get("publicacao_recusada") or {},
             "medição anterior: rascunho medido com os próprios pesos"),
        ), codigo="fii.backtest_coortes_publicacao")
    if not int((curvas.get("caixa") or {}).get("periods") or 0):
        return None
    bloco = _coortes("Carteira publicável × caixa a Selic", (
        ("Carteira publicável", _VERDE, curvas.get("publicavel") or {},
         "passou pelo portão de transparência"),
        ("Caixa a Selic", _AMARELO, curvas.get("caixa") or {},
         "sem carteira publicável: rascunho recusado ou nenhuma carteira"),
    ), codigo="fii.backtest_coortes_publicacao")
    sens = sensibilidade or {}
    if bloco is not None and int(sens.get("periods") or 0):
        datas = sens.get("periodos_com_rascunho") or []
        bloco["sensibilidade"] = (
            "Sensibilidade, não manchete: medindo o rascunho recusado com os "
            f"próprios pesos em {len(datas)} mês(es), em vez de caixa, o "
            f"retorno médio seria {float(sens.get('mean_return') or 0):+.2%} "
            f"por período e o excesso sobre o IFIX {_pct_sinal(sens.get('mean_excess'))}. "
            "Ninguém recebeu essa carteira como carteira-modelo; o número só "
            "mostra quanto o portão de transparência custou ou poupou.")
    return bloco


def texto_bloqueios(bloqueios: list) -> str:
    return "Motivos da validação bloqueada: " + " · ".join(str(item) for item in bloqueios)


def alerta_dos_gates(excesso: Mapping) -> dict | None:
    """O que os gates NÃO perguntam, com a validação já aprovada.

    Sem isto, "atenderam aos gates" é lido como "a estratégia funciona":
    nenhum dos critérios exige que o excesso sobre o índice seja distinguível
    de zero. O piso é ``PISO_IC_EXCESSO``, o mesmo do card da carteira.
    Devolve ``{"tipo": "error" | "warning", "texto"}`` ou ``None``.
    """
    abre = ("Os gates (testes de aprovação) medem se o **método foi "
            "seguido direito**, não se ele dá vantagem. ")
    if excesso["perde_significativo"]:
        # D12: perder do índice com o intervalo inteiro abaixo de zero não é
        # "não significativo" -- é uma perda que a amostra distingue de acaso,
        # e a tela diz isso com todas as letras.
        return {"tipo": "error", "texto": (
            f"{abre}O excesso médio sobre o IFIX tem intervalo de 95% de "
            f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%} por "
            f"período. O intervalo inteiro fica abaixo de zero: "
            f"**a carteira perde do IFIX** nesta amostra, e acaso não "
            f"explica a perda. O selo \"Aprovado\" atesta o método, não o "
            f"desempenho.")}
    if excesso["disponivel"] and excesso["negativo"] and not excesso["significativo"]:
        return {"tipo": "warning", "texto": (
            f"{abre}O excesso médio sobre o IFIX é **negativo** "
            f"({excesso['media']:+.2%} por período): na média a carteira "
            f"rendeu menos que o índice. O intervalo de 95% vai de "
            f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%}, então "
            f"o acaso pode explicar a diferença. Mesmo assim, não há "
            f"evidência de que a carteira supere o IFIX, e a média aponta "
            f"para o outro lado.")}
    if excesso["disponivel"] and not excesso["significativo"]:
        return {"tipo": "warning", "texto": (
            f"{abre}O excesso médio sobre o IFIX tem intervalo de 95% de "
            f"{excesso['inferior']:+.2%} a {excesso['superior']:+.2%} por "
            f"período: **excesso não significativo**. O intervalo não fica "
            f"acima do piso de {excesso['piso']:+.2%}, então o acaso pode "
            f"explicar a vantagem observada nesta amostra. A carteira se "
            f"apoia na diversificação e na qualidade do ativo, não em "
            f"evidência de que supera o índice.")}
    return None


def kpis_da_retrospectiva(met: Mapping) -> list[dict]:
    """Carteira, IFIX, alfa e período da retrospectiva buy-and-hold."""
    ret = met.get("retorno_total")
    cagr = met.get("cagr")
    bret = met.get("bench_retorno")
    alpha = (ret - bret) if (ret is not None and bret is not None) else None
    return [
        _card("Carteira (total)", f"{ret*100:.1f}%" if ret is not None else "—",
              sub=f"CAGR {cagr*100:.1f}%" if cagr is not None else None,
              accent=_VERDE),
        _card("IFIX (benchmark)", f"{bret*100:.1f}%" if bret is not None else "—",
              accent=_CINZA),
        _card("Alfa vs IFIX", f"{alpha*100:+.1f} p.p." if alpha is not None else "—",
              accent=_VERDE if (alpha or 0) >= 0 else _VERMELHO),
        _card("Período", f"{met.get('anos')} anos · {met.get('n_ativos')} ativos",
              accent=_AZUL),
    ]
