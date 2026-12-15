"""Validação histórica da Criação de Portfólio dos EUA: o que a tela mostra.

O teste em si é ``core.us_data.backtest`` (walk-forward PIT em
``core.us_backtest``). Este módulo só transforma o resultado em cartões, textos
e linhas de gráfico -- e é a casa única dessa transformação: a tela do
Streamlit (``views.empresas_americanas._tab_backtests``) e a API web
(``api.empresas_americanas_criacao``) chamam as mesmas funções, e os testes de
equivalência comparam as duas saídas.

Nada aqui lê banco: quem precisa de medição (cobertura de procedência, frases
de sobrevivência) recebe o valor pronto. Os cartões saem como dicionários
``{"rotulo", "valor", "ajuda", "delta"}``, já formatados.
"""
from __future__ import annotations

from typing import Any

from core.glossario import (
    RANK_IC_CURTO,
    RANK_IC_ESCALA,
    ajuda_rank_ic,
    faixa_rank_ic,
    leitura_rank_ic,
)

TOP_N_MIN, TOP_N_MAX, TOP_N_PADRAO = 5, 40, 20
# O primeiro item é o padrão da tela e da API. Pesos iguais vêm primeiro desde
# 14/12/2026: no painel PIT 2010–2025 (BRL, líquido, excesso sobre o CDI), o
# top 20 pesado pela nota teve Sortino 0,48 (percentil 8,5 de carteiras
# sorteadas e peso máximo de 23%, acima da política de 10%), contra 0,98 do
# mesmo top 20 com pesos iguais (IC90 da diferença +0,22 a +2,14). Carteiras
# de 25 sorteadas entre as 80% de melhor nota superaram o top 20 pesado pela
# nota em 99% dos sorteios. A nota segue disponível como opção.
PONDERACOES = ("equal", "score")

TITULO = "Teste histórico com janela móvel — ponto no tempo"
LEGENDA = ("Pontuações recalculadas em cada data usando apenas informações já "
           "disponíveis, evitando antecipação indevida.")
DETALHE_REQUER_PIT = ("Requer histórico PIT: python run_us_ingest.py score-history "
                      "--warehouse.")
INDISPONIVEL = "Esta análise não está disponível no momento."
MOTIVO_PADRAO = "teste histórico indisponível"


def _pct(x: Any) -> str:
    return "—" if x is None else f"{x * 100:.2f}%"


def _dec(x: Any, casas: int) -> str:
    return "—" if x is None else f"{x:.{casas}f}"


def cartao(rotulo: str, valor: str, ajuda: str | None = None,
           delta: str | None = None) -> dict:
    return {"rotulo": rotulo, "valor": valor, "ajuda": ajuda, "delta": delta}


# ── Viés de sobrevivência e regra PIT ────────────────────────────────────────
def frase_regra_pit(cobertura: dict | None) -> str:
    """Qual regra de visibilidade produziu a safra, pela contagem no banco.

    ``cobertura`` é a saída de ``core.us_pit.cobertura_procedencia``; ``None``
    (consulta falhou) e base vazia não afirmam regra nenhuma.
    """
    c = cobertura or {}
    if not c or c.get("regra") == "indisponivel" or not c.get("linhas"):
        return ""
    if c["regra"] == "campo":
        return ("A visibilidade point-in-time e por campo: cada dado entra na "
                "safra a partir do proprio arquivamento na SEC.")
    if c["regra"] == "mista":
        return (f"A visibilidade point-in-time e por campo em "
                f"{c['fracao']:.0%} das linhas anuais; o restante ainda usa a "
                "regra por linha, que espera o campo mais tardio e por isso "
                "esconde exercicios de quem tem historico mais longo.")
    return ("A visibilidade point-in-time ainda e por linha: o exercicio so "
            "entra na safra quando o ultimo de seus campos foi arquivado, o "
            "que subestima o dado disponivel de quem seguiu arquivando.")


def aviso_sobrevivencia(regra_pit: str) -> str:
    """O aviso com o tamanho do viés medido, quando há medição.

    As frases vêm de ``core.us_survivorship``, que lê as medições gravadas e
    volta ao aviso qualitativo quando não há número apurado.
    """
    from core.us_survivorship import (
        frase_mortalidade,
        frase_score_vs_morte,
        frase_turnover,
        frase_universo,
    )

    partes = [frase_universo(), frase_turnover(), frase_mortalidade(),
              frase_score_vs_morte(), regra_pit]
    return " ".join(p for p in partes if p)


# ── Rank-IC ──────────────────────────────────────────────────────────────────
def bloco_rank_ic(res: dict) -> dict:
    ic = res.get("rank_ic") or {}
    media = ic.get("mean")
    faixa = faixa_rank_ic(media)
    return {
        "titulo": ("Correlação entre classificação e retorno "
                   f"({res.get('n_periods')} períodos)"),
        "legenda": ("Em cada safra, as empresas são ordenadas pela nota e pelo "
                    "retorno que tiveram no período seguinte; a **correlação "
                    "média (Rank-IC)** mede se as duas ordens coincidem — de −1 "
                    "a +1, com 0 = ordem aleatória."),
        "cartoes": [
            cartao("Correlação média (Rank-IC)", _dec(media, 3),
                   ajuda=ajuda_rank_ic(media),
                   delta=f"ordenação {faixa[0]}" if faixa else None),
            cartao("Estatística t", _dec(ic.get("t_stat"), 2),
                   ajuda="Quantos erros-padrão a correlação média está acima "
                         "de zero. Acima de 2 costuma indicar que não é acaso."),
            cartao("p-valor", _dec(ic.get("p_value"), 3),
                   ajuda="Chance de uma correlação média deste tamanho surgir "
                         "por acaso se a nota não tivesse poder nenhum."),
            cartao("Taxa de acerto", _pct(ic.get("hit_rate")),
                   ajuda="Fração das safras em que o Rank-IC foi positivo, "
                         "isto é, em que a nota ordenou mais certo que errado."),
        ],
        # Mesma legenda curta de design.componentes.explicar_rank_ic dentro de
        # expander: a explicação visível, onde o número aparece.
        "leitura": f"ℹ️ {RANK_IC_CURTO} {leitura_rank_ic(media)}".strip(),
        "escala": RANK_IC_ESCALA,
    }


# ── Líquido em reais (auditoria app4, EUA-J) ─────────────────────────────────
def texto_premissas_liquido(premissas: dict) -> str:
    """Premissas do retorno líquido em reais, na tela (auditoria app4, EUA-J)."""
    def _pp(chave: str, casas: int = 0) -> str:
        return f"{float(premissas.get(chave) or 0) * 100:.{casas}f}%".replace(".", ",")
    dividendo = ("o dividendo observado de cada ação"
                 if premissas.get("dividendo") == "observado no painel" else
                 f"um dividend yield declarado de {_pp('dividend_yield_premissa', 1)} "
                 "a.a. (o painel não separa preço de provento)")
    return (
        "Líquido em reais: custo de giro de "
        f"{float(premissas.get('custo_transacao_bps') or 0):.0f} bps + slippage de "
        f"{float(premissas.get('slippage_bps') or 0):.0f} bps por unidade de "
        f"turnover; retenção de {_pp('retencao_dividendos')} na fonte sobre "
        f"{dividendo}; conversão pelo USDBRL de fim de mês; IR de "
        f"{_pp('ir_ganho_capital')} sobre o ganho realizado em reais no "
        "rebalanceamento (Lei 14.754, com compensação de prejuízo); IOF de "
        f"{_pp('iof_remessa', 1)} na remessa e {_pp('iof_ingresso', 2)} no "
        "ingresso. Sem IR na liquidação final. Os pesos iguais de comparação "
        "saem em reais, brutos: são o universo, não um investidor."
    )


def bloco_liquido(res: dict) -> dict:
    """Líquido em reais como padrão, bruto ao lado.

    Sem câmbio (``ok`` falso) devolve só o aviso: os números da tela ficam os
    brutos em dólar, e isso precisa ser dito.
    """
    liquido = res.get("liquido") or {}
    if not liquido.get("ok"):
        return {"ok": False,
                "aviso": ("Retorno líquido em reais indisponível ("
                          + str(liquido.get("motivo") or "sem série de USDBRL")
                          + "). Os números abaixo são brutos, em dólar, sem "
                            "custo nem imposto."),
                "titulo": None, "cartoes": [], "cartoes_indice": [],
                "legenda": None}
    cartoes = [
        cartao("Retorno anual líquido (R$)",
               _pct(liquido["portfolio_brl_liquido"].get("ann_return")),
               ajuda="Depois de custo, retenção, IR e IOF."),
        cartao("Retorno anual bruto (R$)",
               _pct(liquido["portfolio_brl_bruto"].get("ann_return")),
               ajuda="Só a conversão cambial, sem custo nem imposto."),
        cartao("Excesso líquido sobre pesos iguais",
               _pct(liquido.get("excess_ann_vs_ew_liquido"))),
        cartao("Excesso bruto sobre pesos iguais",
               _pct(liquido.get("excess_ann_vs_ew_brl_bruto")),
               ajuda="Em reais, sem custo nem imposto. Em dólar, o excesso "
                     "bruto está na seção seguinte."),
    ]
    cartoes_indice: list[dict] = []
    bm_liq = res.get("benchmark_liquido") or {}
    estado_bm = res.get("benchmark") or {}
    if bm_liq.get("ok") and estado_bm.get("ok"):
        from core.us_backtest import _nome_indice
        nome = _nome_indice(estado_bm)
        cartoes_indice = [
            cartao(f"{nome} líquido (R$)",
                   _pct(bm_liq["portfolio_brl_liquido"].get("ann_return")),
                   ajuda="Retorno anual do índice comprado e mantido, pela "
                         "mesma conta da estratégia: custo, retenção, câmbio, "
                         "IR e IOF."),
            cartao(f"{nome} bruto (R$)",
                   _pct(bm_liq["portfolio_brl_bruto"].get("ann_return")),
                   ajuda="Só a conversão cambial do retorno total em dólar."),
            cartao(f"Excesso líquido sobre o {nome}",
                   _pct(res.get("excess_ann_liquido_vs_benchmark")),
                   ajuda="Retorno anual líquido da estratégia menos o do "
                         "índice, os dois em reais, nas datas que o índice "
                         "cobre. É a pergunta do bolso: valeu escolher ações "
                         "em vez de comprar o índice?"),
        ]
    legenda = (
        f"Por período, em média: custo de giro {_pct(liquido.get('custo_medio'))}, "
        f"retenção {_pct(liquido.get('retencao_media'))}, IR "
        f"{_pct(liquido.get('ir_medio'))}; IOF de ida e volta "
        f"{_pct(liquido.get('iof_total'))} no total. "
        + texto_premissas_liquido(liquido.get("premissas") or {}))
    return {"ok": True, "aviso": None,
            "titulo": "Retorno líquido em reais (padrão)",
            "cartoes": cartoes, "cartoes_indice": cartoes_indice,
            "legenda": legenda}


# ── Bruto em dólar ───────────────────────────────────────────────────────────
def bloco_bruto(res: dict) -> dict:
    p = res.get("portfolio") or {}
    return {
        "titulo": "Desempenho bruto em dólar versus pesos iguais",
        "legenda": ("Retorno total em USD, sem custo, imposto nem câmbio. É a "
                    "régua da ordenação (Rank-IC, a correlação de ranking acima, "
                    "e o excesso guardado na medição fora da amostra). Não é o "
                    "que sobra no bolso."),
        "cartoes": [
            cartao("Retorno anual.", _pct(p.get("ann_return"))),
            cartao("Excesso sobre pesos iguais", _pct(res.get("excess_ann_vs_ew"))),
            # `performance_stats` é chamada sem `rf`: retorno sobre
            # volatilidade, não excesso sobre volatilidade. O rótulo diz isso.
            cartao("Sharpe (rf = 0)", _dec(p.get("sharpe"), 2),
                   ajuda="Retorno anualizado dividido pela volatilidade "
                         "anualizada. A taxa livre de risco não entra: sem "
                         "série de Treasury no pipeline, descontá-la seria "
                         "inventar o número. Um Sharpe com rf > 0 seria menor "
                         "que este."),
            cartao("Queda máxima", _pct(p.get("max_drawdown"))),
            cartao("Sortino", _dec(p.get("sortino"), 2)),
            cartao("Calmar", _dec(p.get("calmar"), 2)),
            cartao("Volatilidade", _pct(p.get("volatility"))),
            cartao("Giro médio da carteira", _pct(res.get("avg_turnover"))),
        ],
    }


# ── Índice de mercado ────────────────────────────────────────────────────────
def bloco_benchmark(res: dict) -> dict:
    """Comparação contra o índice escolhido, ou por que ela não saiu.

    ``modo``: "indice" (cartão + detalhe), "erro" (aviso), "sem_indice"
    (legenda) ou ``None`` (nada a mostrar).
    """
    estado = res.get("benchmark") or {}
    vazio = {"modo": None, "titulo": None, "cartoes": [], "detalhe": None,
             "aviso": None, "legenda": None}
    if estado.get("modo") == "indice" and estado.get("ok"):
        return vazio | {
            "modo": "indice",
            "titulo": f"Comparação contra {estado['simbolo']}",
            "cartoes": [cartao("Excesso anualizado",
                               _pct(res.get("excess_ann_vs_benchmark")))],
            "detalhe": (f"Retorno total em USD, nas mesmas janelas de "
                        f"{estado.get('horizonte_meses')} meses do painel PIT."),
        }
    if estado and not estado.get("ok"):
        return vazio | {
            "modo": "erro",
            "aviso": estado.get("mensagem", "Benchmark indisponível; o excesso "
                                "contra índice não foi calculado."),
        }
    if estado.get("modo") == "sem_indice":
        return vazio | {
            "modo": "sem_indice",
            "legenda": ("Comparação contra índice desativada explicitamente; "
                        "pesos iguais do universo continuam como baseline "
                        "interno."),
        }
    return vazio


# ── Censura (A-116, A-161) e concentração ───────────────────────────────────
def textos_censura(res: dict, aviso_sobrev: str) -> list[dict]:
    """Detalhes técnicos sobre ações que saíram do painel: ``{codigo, texto}``."""
    censura = res.get("censura") or {}
    saida: list[dict] = []
    if censura.get("sem_saida"):
        # A-161: o silêncio de antes era lido como "não houve deslistagem".
        saida.append({
            "codigo": "eua.backtests_censura_sem_saida",
            "texto": (
                f"Nenhuma das {censura.get('n_observacoes', 0)} observações, ao "
                f"longo de {censura.get('anos', 0)} anos, é de ação que parou de "
                "negociar. Isso não é ausência de deslistagem no mercado: é "
                "ausência dela neste painel, cujo universo é montado a partir "
                "de quem sobreviveu até hoje. O resultado é o de uma "
                "carteira que nunca teve uma posição quebrar. "
                + aviso_sobrev)})
    if censura.get("n_censurado"):
        # Frase derivada do estado do dado: com a convenção de saída ligada,
        # parte das linhas não entra mais pela última cotação.
        convencionado = int(censura.get("n_convencionado") or 0)
        texto = (
            f"{censura['n_censurado']} de {censura['n_observacoes']} observações "
            f"({censura.get('fracao_censurada', 0.0):.1%}) são de ações que "
            "pararam de negociar antes do fim do horizonte. ")
        if convencionado:
            from core.us_convencao_saida import frase_convencao
            texto += (
                f"Destas, {convencionado} receberam retorno por convenção "
                "declarada em vez da última cotação, porque a causa da saída "
                f"é conhecida. {frase_convencao()} As demais entram pela última "
                "cotação, que para uma falência ainda tende a ficar otimista.")
        else:
            texto += (
                "Elas entram pela última cotação, como se a posição tivesse "
                "sido vendida ali. Deslistagem real costuma liquidar mais perto "
                "de zero, então o retorno destas ainda tende a ficar otimista.")
            if not censura.get("n_desfechos"):
                texto += (
                    " A causa de cada saída ainda não foi publicada na vitrine "
                    "(`scripts/classificar_saidas_us.py` e republicação), então "
                    "a convenção por desfecho não está valendo aqui.")
        saida.append({"codigo": "eua.backtests_censura_deslistagem", "texto": texto})
    if censura.get("n_inobservavel"):
        saida.append({
            "codigo": "eua.backtests_censura_inobservavel",
            "texto": (f"{censura['n_inobservavel']} pares (data, ação) ficaram "
                      "de fora por não haver preço no horizonte nem cotação de "
                      "saída — retorno inobservável, não retorno zero.")})
    return saida


def alerta_concentracao(res: dict) -> str | None:
    concentration = res.get("concentration") or {}
    if not concentration or concentration.get("eligible_for_conclusion", True):
        return None
    return ("Resultado teórico sem teto de posição: o maior peso observado "
            f"({concentration.get('max_weight', 0.0):.1%}) excede a política "
            f"de {concentration.get('policy_max_weight', 0.0):.1%} "
            f"(HHI máximo {concentration.get('max_hhi', 0.0):.3f}). "
            "Não use este backtest para concluir sobre uma carteira investível.")


# ── Curva de capital ─────────────────────────────────────────────────────────
# Cor por ATIVO e traço por TRATAMENTO: a estratégia é azul e o índice é
# vermelho; tracejado é bruto, cheio é líquido. Cada par que se compara (bruto
# com bruto, líquido com líquido) fica com o mesmo traço, em cores diferentes.
COR_ESTRATEGIA = "#4C78A8"
COR_BENCHMARK = "#E45756"
COR_PESOS_IGUAIS = "#9CA3AF"


def estilo_curva(coluna: str, indices: list[str]) -> dict:
    if coluna.startswith("Pesos iguais"):
        return dict(color=COR_PESOS_IGUAIS, width=2, dash="dot")
    cor = COR_BENCHMARK if coluna in indices else COR_ESTRATEGIA
    bruto = " bruta " in f" {coluna} " or " bruto " in f" {coluna} "
    return dict(color=cor, width=2 if bruto else 3, dash="dash" if bruto else "solid")


def legenda_curva(info: dict, estado: dict) -> str:
    """Diz em que moeda estão as linhas, o que cada par compara e, quando o
    índice escolhido faltou, por quê.

    O aviso de benchmark indisponível vai só para o log de lacunas; sem dizê-lo
    aqui, a curva sem o S&P 500 parecia um seletor esquecido.
    """
    em_reais = info.get("moeda") == "BRL"
    referencia = info.get("benchmark")
    if em_reais:
        texto = ("Todas as linhas estão em reais. Bruto (tracejado) é só a "
                 "conversão cambial do retorno total em dólar; líquido (cheio) "
                 "desconta custo de giro, retenção de 30% sobre dividendos, IR de "
                 "15% sobre o ganho realizado e IOF de ida e volta.")
        if referencia:
            texto += (" O índice passa pela mesma conta, comprado na primeira data e "
                      "mantido: como não há venda, não paga IR no caminho. Compare "
                      "bruto com bruto e líquido com líquido. A linha de pesos iguais "
                      "aparece ao clicar na legenda.")
    elif referencia:
        texto = (f"Linhas em dólar, em retorno total e antes de custo e imposto: o "
                 f"câmbio não estava disponível para converter. Referências: "
                 f"{referencia} e pesos iguais do universo.")
    else:
        texto = ("Linhas em dólar, em retorno total e antes de custo e imposto: o "
                 "câmbio não estava disponível para converter.")
    if referencia and info.get("janela_recortada"):
        texto += (f" O índice não cobre todo o teste, então todas as linhas foram "
                  f"recompostas de {info['inicio']} a {info['fim']} "
                  f"({info['n_periodos']} períodos), a mesma janela do excesso "
                  "anualizado.")
    if not referencia:
        if estado.get("modo") == "erro":
            rotulo = estado.get("rotulo") or estado.get("simbolo") or "O índice escolhido"
            texto += (f" {rotulo} ficou fora do gráfico: não há série mensal "
                      "publicada para ele no período do teste. A referência é a "
                      "carteira de pesos iguais do universo, bruta.")
        else:
            texto += (" A referência é a carteira de pesos iguais do universo, "
                      "bruta. Escolha um índice no seletor “Benchmark de mercado” "
                      "para incluí-lo.")
    return texto


def detalhe_janela_curva(info: dict) -> str | None:
    if not info.get("janela_recortada"):
        return None
    return (f"O índice não cobre todas as datas do teste, então todas as "
            f"curvas foram recompostas a partir de {info['inicio']} "
            f"({info['n_periodos']} períodos), a mesma janela do "
            "excesso anualizado. Partir cada linha de uma data diferente "
            "faria a mais curta parecer pior só por ter composto menos anos.")


def curva_capital(res: dict) -> dict | None:
    """Linhas do gráfico de capital, prontas para desenhar.

    ``None`` quando o teste não tem curva. ``series`` diz nome, cor, traço,
    largura e se a linha começa visível (com o índice no gráfico, pesos iguais
    começa oculta: cinco linhas no mesmo eixo escondem o par que importa);
    ``pontos`` trazem o capital de cada linha por data, com 2 casas -- as
    mesmas do eixo e do tooltip.
    """
    if not res.get("equity_curve"):
        return None
    from core.us_backtest import curvas_capital

    quadro, info = curvas_capital(res)
    if quadro.empty:
        return None
    indices = list(info.get("benchmark_colunas") or [])
    ocultar_pesos_iguais = bool(info.get("benchmark"))
    series = []
    for coluna in quadro.columns:
        estilo = estilo_curva(coluna, indices)
        series.append({
            "nome": coluna, "cor": estilo["color"], "traco": estilo["dash"],
            "largura": estilo["width"],
            "visivel": not (ocultar_pesos_iguais and coluna.startswith("Pesos iguais")),
        })
    arredondado = quadro.round(2)
    pontos = []
    for data, linha in arredondado.iterrows():
        pontos.append({"data": str(data), "valores": {
            c: (None if linha[c] != linha[c] else float(linha[c]))
            for c in quadro.columns}})
    return {"series": series, "pontos": pontos, "info": info,
            "legenda": legenda_curva(info, res.get("benchmark") or {}),
            "detalhe": detalhe_janela_curva(info)}
