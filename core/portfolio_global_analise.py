"""core/portfolio_global_analise.py — correlação, fatores, risco e papéis.

A segunda parte de leitura do 🌐 Portfólio Global, sem Streamlit: a mesma
regra serve à tela do Streamlit (``views/portfolio_global.py``) e à rota GET
da web (``api/portfolio_global_payload.py``). Antes, a montagem dos cartões,
das ajudas e das tabelas morava dentro dos painéis da view; com duas telas,
duas cópias divergiriam em silêncio (regra dos gêmeos do CLAUDE.md).

Nenhuma conta nova entra aqui. Os números vêm de
``core.global_portfolio.correlation``, ``factors``, ``risk`` e ``roles``; este
módulo só escolhe rótulo, cor, ajuda e formato.

Os textos dos estados "indisponível" (``TEXTO_*``) repetem os que a view passa
a ``aviso_lacuna``. A view não pode trocar essas linhas por constante sem
apagar a chamada do log de lacunas (``tests/test_lacunas_guarda.py``), então a
igualdade entre os dois é garantida por teste de equivalência
(``tests/test_portfolio_global_analise.py``), não por import.
"""
from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from core.global_portfolio import correlation, factors, returns, risk, roles
from core.global_portfolio.returns import Cobertura
from core.portfolio_global_tela import (
    MSG_INDISPONIVEL,
    fmt,
    rotulo_maior,
    secoes_por_classe,
    titulo_de_classe,
)

# Ordem deliberada: primeiro o que NÃO pede ação, para o usuário não ler a
# lista inteira como defeito.
ROTULO_MOTIVO = {
    returns.MOTIVO_CLASSE_SEM_PRECO: "sem preço por natureza (caixa, renda fixa)",
    returns.MOTIVO_HISTORICO_INSUFICIENTE: "histórico curto demais",
    returns.MOTIVO_FORA_DA_JANELA: "fora da janela comum",
    returns.MOTIVO_SEM_PRECO: "preço ausente na ingestão",
    returns.MOTIVO_SEM_FX: "câmbio ausente",
    returns.MOTIVO_FX_STALE: "câmbio defasado",
}

# Textos dos estados sem dado — os mesmos de ``aviso_lacuna`` na view.
TEXTO_CORRELACAO_SEM_SERIE = (
    "Menos de dois ativos com série de preços mensal suficiente — "
    "sem base para calcular correlação entre eles."
)
TEXTO_FATORES_SEM_SERIE = "Sem série de preços mensal suficiente para estimar exposição a fatores."
TEXTO_FATORES_SEM_PROXIES = "Sem série dos fatores de referência (proxies via ETF na B3)."
TEXTO_RISCO_SEM_SERIE = "Sem série de preços mensal suficiente para estimar risco."
TEXTO_SEM_POSICAO_PAPEIS = "Sem posições para classificar por papel estratégico."
NOTA_FATORES = (
    "Beta estimado por regressão múltipla contra ETFs-proxy na B3. "
    "⚠️ marca um fator cujo beta não supera ~2 erros-padrão de zero — "
    "não é evidência de exposição real, é ruído de amostra."
)
TEXTO_SEM_PARES = "Nenhum par de ativos acima do limiar de redundância."
AJUDA_SEM_PAPEL = (
    "Ativos para os quais nenhuma regra teve evidência suficiente — "
    "o número acionável deste painel."
)


def texto_fatores_amostra_insuficiente() -> str:
    return ("Amostra insuficiente para estimar exposição a fatores "
            f"(mínimo de {factors.MIN_OBS_REGRESSAO} meses em comum).")


def texto_fatores_excluidos(excluidos) -> str:
    nomes = ", ".join(factors.ROTULOS_FATOR.get(f, f) for f in excluidos)
    return (f"Fora da regressão por falta de dado em comum: {nomes}. "
            "Ausente da tabela não é o mesmo que irrelevante — é a série não "
            "ter sustentado a estimativa.")


def texto_risco_serie_curta() -> str:
    return ("Série mensal curta demais para estimar risco com confiança "
            f"(mínimo de {risk.MIN_OBS} meses).")


def titulo_pares_redundantes() -> str:
    return "Pares redundantes (correlação ≥ {:.2f})".format(correlation.LIMIAR_REDUNDANCIA)


def aviso_de_cobertura(cob: Cobertura) -> str | None:
    """Mensagem que nomeia os ativos sem série de preços mensal e o quanto do
    patrimônio fica de fora dos painéis de correlação, fatores e risco.

    Hoje isso e toda a classe `us` (sem preço no Supabase — ver
    core/global_portfolio/returns.py); mas a função não assume isso, so lê
    `cob`. Os três painéis calculam sobre a fatia coberta apenas — um deles
    falar do "patrimônio" sem dizer que na verdade descreve 62% dele mentiria
    por omissão, o mesmo risco que _setores_sem_mapa e classes_sem_posicao já
    nomeiam nesta tela. `None` quando a cobertura é total (nada a avisar).
    """
    if (cob.peso_coberto >= 1.0
            and not cob.simbolos_sem_fx and not cob.simbolos_fx_stale
            and not cob.meses_removidos_intersecao):
        return None
    pct_coberto = cob.peso_coberto * 100.0
    pct_fora = 100.0 - pct_coberto
    nomes = (
        ", ".join(cob.simbolos_sem_serie)
        if cob.simbolos_sem_serie else "nenhum símbolo identificado"
    )
    # A lista acima nomeia QUEM ficou de fora; esta quebra diz o QUÊ fazer a
    # respeito. Caixa e renda fixa não têm série mensal por natureza (nada a
    # corrigir); um ativo de classe com preço que não veio é falha de ingestão.
    # Sem separar os dois, a mesma frase pedia ação onde não havia nenhuma.
    por_motivo = cob.simbolos_por_motivo()
    quebra = [
        f"{rotulo}: {', '.join(por_motivo[chave])}"
        for chave, rotulo in ROTULO_MOTIVO.items() if por_motivo.get(chave)
    ]
    detalhe_motivos = f" Por motivo — {'; '.join(quebra)}." if quebra else ""
    motivos: list[str] = []
    if cob.simbolos_sem_fx:
        motivos.append("câmbio ausente: " + ", ".join(cob.simbolos_sem_fx))
    if cob.simbolos_fx_stale:
        motivos.append("câmbio defasado: " + ", ".join(cob.simbolos_fx_stale))
    detalhe = f" Motivos cambiais — {'; '.join(motivos)}." if motivos else ""
    # Cobertura e janela sao eixos diferentes: 100% do patrimonio pode estar
    # coberto e ainda assim faltarem meses. Sem esta frase o usuario leria
    # "100%" e suporia serie completa.
    janela = ""
    if cob.periodo_comum:
        janela = f" Janela comum: {cob.periodo_comum[0]} a {cob.periodo_comum[1]}."
    if cob.meses_removidos_intersecao:
        janela += (
            f" {len(cob.meses_removidos_intersecao)} meses removidos por falta de "
            f"preço ou câmbio em algum ativo: "
            f"{', '.join(cob.meses_removidos_intersecao)}."
        )
    return (
        f"Correlação, fatores e risco cobrem {pct_coberto:.0f}% do patrimônio "
        f"({pct_fora:.0f}% de fora, sem série mensal válida): {nomes}."
        f"{detalhe_motivos}{detalhe}{janela}"
    )


def detalhe_fx(cob: Cobertura) -> str | None:
    """Rastreabilidade da conversão usada nos retornos e no risco."""
    if not cob.fx_evidence:
        return None
    partes: list[str] = []
    for evidencia in cob.fx_evidence:
        data = (evidencia.last_observed_at or "não informada")[:10]
        stale = (
            f" · {evidencia.stale_months} mês(es) sem taxa dentro da tolerância"
            if evidencia.stale_months else ""
        )
        partes.append(
            f"{evidencia.currency}→{evidencia.base_currency} · convenção "
            f"{evidencia.convention} · fonte {evidencia.source} · última observação "
            f"{data} · defasagem máxima {evidencia.max_age_days} dias{stale}"
        )
    return "Câmbio point-in-time: " + " | ".join(partes)


def tabela_de_pares_redundantes(pares: list[tuple[str, str, float]]) -> pd.DataFrame:
    """Tabela de exibição dos pares redundantes.

    A ordem já vem pronta de `correlation.pares_redundantes` (mais
    correlacionado primeiro, empate por símbolo) — esta função só formata
    para exibição, não reordena.
    """
    return pd.DataFrame(
        [(a, b, round(c, 2)) for a, b, c in pares],
        columns=["Ativo 1", "Ativo 2", "Correlação"],
    )


def tabela_de_exposicoes(exposicoes: list) -> pd.DataFrame:
    """Tabela de exibição das exposições a fatores, com marca de significância.

    Um fator não significativo continua na tabela — omiti-lo esconderia que
    a estimativa é fraca, o mesmo raciocínio de `fatores_excluidos` em
    core/global_portfolio/factors.py. A marca vai numa coluna de texto
    própria (não só cor) para não depender de CSS nem sumir num leitor de
    tela ou numa exportação da tabela.
    """
    return pd.DataFrame(
        [
            {
                "Fator": factors.ROTULOS_FATOR.get(e.fator, e.fator),
                "Beta": round(e.beta, 3),
                "Erro-padrão": round(e.erro_padrao, 3),
                "R²": round(e.r2, 2),
                "Observações": e.n_obs,
                "Significativo": "✅ Sim" if e.significativo else "⚠️ Não",
            }
            for e in exposicoes
        ]
    )


def cartoes_de_correlacao(ret: pd.DataFrame, pesos: dict) -> list[dict]:
    """Os três cartões do painel de correlação, com o valor bruto (``None``
    quando a conta não fecha). Quem exibe formata com ``fmt(valor, casas=2)``."""
    return [
        {"id": "correlacao_media", "titulo": "Correlação média",
         "valor": correlation.correlacao_media(ret), "cor": "#5B8DEF",
         "ajuda": "Média das correlações par a par entre os ativos com série de preços."},
        {"id": "razao_diversificacao", "titulo": "Razão de diversificação",
         "valor": correlation.razao_diversificacao(ret, pesos), "cor": "#38BDF8",
         "ajuda": "Soma ponderada das volatilidades individuais sobre a volatilidade da "
                  "carteira. 1,0 = nenhuma diversificação real."},
        {"id": "apostas_efetivas", "titulo": "Apostas efetivas",
         "valor": correlation.apostas_efetivas(ret, pesos), "cor": "#34D399",
         "ajuda": "Número efetivo de apostas independentes na carteira (PCA da "
                  "covariância ponderada pelos pesos)."},
    ]


def _plural_cauda(r: risk.Risco) -> str:
    return "meses" if r.n_cauda != 1 else "mês"


def ajudas_de_risco(r: risk.Risco) -> tuple[str, str]:
    """``(ajuda_var, ajuda_cvar)`` dos cartões de risco.

    A cauda e que sustenta VaR e CVaR, nao o total de meses. Com poucos meses
    ela encolhe ate um unico ponto, e ai as duas metricas sao o MESMO numero
    (o pior mes) exibido em dois cartoes. Isso e declarado, nao escondido.
    """
    plural = _plural_cauda(r)
    ajuda_cvar = (
        f"Perda média dos {r.n_cauda} {plural} que ultrapassam o VaR 95% — "
        "a cauda além do corte."
    )
    if r.n_cauda <= 1:
        ajuda_cvar += (
            " Com esta janela a cauda tem uma observação só: este número É o "
            "pior mês da série, não uma média sobre vários."
        )
    ajuda_var = (
        "Perda mensal no percentil histórico de 5%, sem supor distribuição "
        "normal."
    )
    ajuda_var += (
        f" A série tem {r.n_obs} meses: o corte é interpolado entre os piores, "
        "não observado."
    ) if r.n_obs < 20 else " Aproximadamente 1 a cada 20 meses."
    return ajuda_var, ajuda_cvar


def cartoes_de_risco(r: risk.Risco) -> list[dict]:
    """Os quatro cartões do painel de risco, com o valor bruto em fração.
    Quem exibe formata com ``fmt(valor * 100, "%", casas=1)``."""
    ajuda_var, ajuda_cvar = ajudas_de_risco(r)
    return [
        {"id": "vol_anual", "titulo": "Volatilidade anual", "valor": r.vol_anual,
         "cor": "#5B8DEF", "ajuda": "Desvio-padrão dos retornos mensais, anualizado (×√12)."},
        {"id": "var_95", "titulo": "VaR 95%", "valor": r.var_95, "cor": "#F97316",
         "ajuda": ajuda_var},
        {"id": "cvar_95", "titulo": "CVaR 95%", "valor": r.cvar_95, "cor": "#FC5C7D",
         "ajuda": ajuda_cvar},
        {"id": "drawdown_max", "titulo": "Drawdown máximo", "valor": r.drawdown_max,
         "cor": "#A78BFA",
         "ajuda": "Maior queda do pico ao vale na série de retornos acumulados mensais "
                  "— quedas dentro do mês não aparecem."},
    ]


def texto_amostra_risco(r: risk.Risco) -> str:
    plural = _plural_cauda(r)
    return (f"Baseado em {r.n_obs} meses de retornos do patrimônio consolidado; "
            f"VaR e CVaR repousam sobre {r.n_cauda} {plural} de cauda.")


# Rotulos de exibicao dos limiares de roles.LIMIARES: so texto, a mesma
# necessidade que ROTULOS_PAPEL ja atende para as chaves de papel — nao
# reinterpreta nem deriva nada do valor, so nomeia a chave para leitura.
ROTULOS_LIMIAR: dict[str, str] = {
    "payout_instavel": "desvio relativo máximo do payout (renda)",
    "cagr_minimo": "CAGR mínimo de LPA (crescimento)",
    "vol_baixa": "volatilidade anualizada máxima (baixa volatilidade)",
    "correlacao_baixa": "correlação média máxima (diversificação)",
    "papel_dominante": "% mínimo em recebíveis (proteção contra inflação, FII)",
    "tijolo_dominante": "% mínimo em imóveis (reserva de valor, FII)",
}


def texto_de_limiares() -> str:
    """Frase que declara os limiares como escolhas heurísticas e lista os
    valores em uso — para que quem le julgue o corte em vez de tomá-lo como
    fato sobre os ativos (regra do plano de Fase 3a)."""
    partes = [
        f"{ROTULOS_LIMIAR.get(chave, chave)} = {valor:g}"
        for chave, valor in roles.LIMIARES.items()
    ]
    return (
        "Limiares heurísticos, ajustáveis e não fatos sobre os ativos — "
        + "; ".join(partes) + "."
    )


def resumo_de_papeis(entradas: list[roles.PapelDoAtivo]) -> dict:
    """Agregados do painel: quantos ativos cumprem cada papel e quantos não
    cumprem papel algum.

    Todo papel de `roles.PAPEIS` aparece no resultado, mesmo com contagem
    zero, quando ha pelo menos um ativo classificado — um papel que nenhum
    ativo cumpre (ex.: "renda" na carteira real) e informacao, nao ausencia
    de informacao, e sumir do resumo esconderia justamente esse caso. Lista
    vazia devolve resumo vazio: sem ativo classificado nao ha o que contar.
    """
    if not entradas:
        return {"por_papel": {}, "sem_papel": 0}

    contagem = {papel: 0 for papel in roles.PAPEIS}
    sem_papel = 0
    for entrada in entradas:
        if not entrada.papeis:
            sem_papel += 1
        for papel in entrada.papeis:
            contagem[papel] += 1
    return {"por_papel": contagem, "sem_papel": sem_papel}


def texto_sem_papel(simbolos: list[str]) -> str:
    return (f"⚠️ {len(simbolos)} ativo(s) sem nenhum papel identificado: "
            + ", ".join(simbolos))


def procedencia(classe_label: str | None, peso: float | None) -> str:
    """Linha 'de onde vem e quanto pesa', sob o ticker.

    O card dizia só o ticker. Fora da seção da classe, PETR4, MXRF11 e AAPL
    ficam indistinguíveis quanto à origem, e nada na tela diz se o papel
    atribuído vale para 0,4% ou para 12% do patrimônio. Peso ausente não vira
    0,0%: omitir é diferente de afirmar que a posição é irrelevante.
    """
    partes: list[str] = []
    if classe_label:
        partes.append(str(classe_label))
    try:
        if peso is not None and not (isinstance(peso, float) and peso != peso):
            partes.append(f"{fmt(float(peso) * 100, '%', casas=2)} do patrimônio")
    except (TypeError, ValueError):
        pass
    return " · ".join(partes)


def card_papel(entrada: roles.PapelDoAtivo, *,
               classe_label: str | None = None,
               peso: float | None = None) -> dict:
    """Conteúdo do card de um `roles.PapelDoAtivo`, sem HTML.

    Cada papel cumprido ganha sua evidência numérica e os demais são agrupados
    em uma linha só. O que **não** muda é a distinção de três estados:
    "indeterminado" (sem dado para avaliar) nunca se mistura com "não cumpre"
    (regra avaliada e negada) — dizer "não cumpre" onde o certo é "não
    sabemos" afirmaria algo que o dado não sustenta.

    ``tom`` de cada linha: ``positivo`` (cumpre), ``negativo`` (nenhum papel),
    ``alerta`` (indeterminado) e ``neutro`` (não cumpre). O HTML do Streamlit
    (`design.portfolio_global_cards.card_papel_html`) e a tela da web leem
    este mesmo dicionário.
    """
    evidencia_por_papel = {e.papel: e for e in entrada.evidencias}
    cumpridos = [p for p in roles.PAPEIS if p in entrada.papeis]
    indeterminados = [p for p in roles.PAPEIS if p in entrada.indeterminados]
    nao_cumpre = [
        p for p in roles.PAPEIS
        if p not in entrada.papeis and p not in entrada.indeterminados
    ]
    rotulo = (
        f"{len(cumpridos)} papel" if len(cumpridos) == 1
        else f"{len(cumpridos)} papéis" if cumpridos
        else "nenhum papel"
    )
    linhas: list[dict] = []

    def _linha(icone: str, titulo: str, detalhe: str, tom: str) -> None:
        linhas.append({"icone": icone, "titulo": titulo, "detalhe": detalhe, "tom": tom})

    for papel in cumpridos:
        evidencia = evidencia_por_papel.get(papel)
        _linha("✅", roles.ROTULOS_PAPEL[papel], evidencia.texto if evidencia else "", "positivo")
    if not cumpridos:
        _linha("🔴", "Nenhum papel identificado",
               "nenhuma regra teve evidência suficiente para este ativo", "negativo")
    # Indeterminado com causa conhecida ganha linha própria com a causa:
    # "sem dado suficiente" descreve o sintoma e não diz o que falta buscar.
    # Os demais continuam agrupados sob a frase genérica, que ali é honesta —
    # a falta é pontual do ativo, não uma lacuna de fonte.
    motivos = dict(getattr(entrada, "motivos_indeterminado", ()) or ())
    for papel in [p for p in indeterminados if p in motivos]:
        _linha("❔", f"Indeterminado: {roles.ROTULOS_PAPEL[papel]}", motivos[papel], "alerta")
    restantes = [p for p in indeterminados if p not in motivos]
    if restantes:
        _linha("❔", "Indeterminado: " + ", ".join(roles.ROTULOS_PAPEL[p] for p in restantes),
               "sem dado suficiente para avaliar — não é o mesmo que não cumprir", "alerta")
    if nao_cumpre:
        _linha("—", "Não cumpre: " + ", ".join(roles.ROTULOS_PAPEL[p] for p in nao_cumpre),
               "", "neutro")
    return {
        "symbol": entrada.symbol,
        "rotulo": rotulo,
        "cumpre": bool(cumpridos),
        "procedencia": procedencia(classe_label, peso),
        "linhas": linhas,
        "justificativa": entrada.justificativa or "",
    }


# ---------------------------------------------------------------------------
# Montagem para a web (a view do Streamlit usa as peças acima, painel a painel)
# ---------------------------------------------------------------------------

def _cartao(c: dict, valor: str) -> dict:
    return {"id": c["id"], "titulo": c["titulo"], "valor": valor, "cor": c["cor"],
            "ajuda": c["ajuda"]}


def _secao_correlacao(ret: pd.DataFrame, pesos: dict, avisos: list[str]) -> dict:
    out = {"info": None, "cartoes": [], "titulo_pares": titulo_pares_redundantes(),
           "pares": [], "sem_pares": None}
    if ret.empty or ret.shape[1] < 2:
        out["info"] = MSG_INDISPONIVEL
        avisos.append(TEXTO_CORRELACAO_SEM_SERIE)
        return out
    out["cartoes"] = [_cartao(c, fmt(c["valor"], casas=2))
                      for c in cartoes_de_correlacao(ret, pesos)]
    pares = correlation.pares_redundantes(ret)
    if not pares:
        out["sem_pares"] = TEXTO_SEM_PARES
    else:
        out["pares"] = [{"ativo1": a, "ativo2": b, "correlacao": c}
                        for a, b, c in tabela_de_pares_redundantes(pares).itertuples(index=False)]
    return out


def _secao_fatores(ret: pd.DataFrame, pesos: dict, avisos: list[str],
                   serie_fatores: Callable[[], pd.DataFrame]) -> dict:
    out = {"info": None, "linhas": [], "nota": None}
    if ret.empty:
        out["info"] = MSG_INDISPONIVEL
        avisos.append(TEXTO_FATORES_SEM_SERIE)
        return out
    serie = serie_fatores()
    if serie.empty:
        out["info"] = MSG_INDISPONIVEL
        avisos.append(TEXTO_FATORES_SEM_PROXIES)
        return out
    resultado = factors.exposicao_do_portfolio(ret, pesos, serie)
    if not resultado.exposicoes:
        out["info"] = MSG_INDISPONIVEL
        avisos.append(texto_fatores_amostra_insuficiente())
        return out
    tabela = tabela_de_exposicoes(resultado.exposicoes)
    out["linhas"] = [
        {"fator": linha[0], "beta": linha[1], "erro_padrao": linha[2], "r2": linha[3],
         "n_obs": int(linha[4]), "significativo": linha[5]}
        for linha in tabela.itertuples(index=False)
    ]
    out["nota"] = NOTA_FATORES
    if resultado.fatores_excluidos:
        avisos.append(texto_fatores_excluidos(resultado.fatores_excluidos))
    return out


def _secao_risco(ret: pd.DataFrame, pesos: dict, avisos: list[str],
                 detalhes: list[str]) -> dict:
    out = {"info": None, "cartoes": []}
    if ret.empty:
        out["info"] = MSG_INDISPONIVEL
        avisos.append(TEXTO_RISCO_SEM_SERIE)
        return out
    r = risk.metricas_de_risco(ret, pesos)
    if r is None:
        out["info"] = MSG_INDISPONIVEL
        avisos.append(texto_risco_serie_curta())
        return out
    out["cartoes"] = [_cartao(c, fmt(c["valor"] * 100, "%", casas=1))
                      for c in cartoes_de_risco(r)]
    detalhes.append(texto_amostra_risco(r))
    return out


def _secao_papeis(df: pd.DataFrame, ret: pd.DataFrame, detalhes: list[str]) -> dict:
    out = {"info": None, "sem_papel": None, "por_papel": [], "aviso_sem_papel": None,
           "classes": []}
    if df.empty:
        out["info"] = TEXTO_SEM_POSICAO_PAPEIS
        return out
    correlacoes = correlation.correlacao_media_por_ativo(ret)
    entradas = roles.classificar(df, retornos=ret, correlacoes=correlacoes)
    if not entradas:
        out["info"] = TEXTO_SEM_POSICAO_PAPEIS
        return out
    detalhes.append(texto_de_limiares())
    resumo = resumo_de_papeis(entradas)
    n_sem = resumo["sem_papel"]
    out["sem_papel"] = {"id": "sem_papel", "titulo": "Sem papel algum", "valor": str(n_sem),
                        "cor": "#FC5C7D" if n_sem else "#00C896", "ajuda": AJUDA_SEM_PAPEL}
    out["por_papel"] = [
        {"id": papel, "titulo": roles.ROTULOS_PAPEL[papel], "valor": str(contagem),
         "cor": "#5B8DEF"}
        for papel, contagem in resumo["por_papel"].items()
    ]
    sem_papel_symbols = [e.symbol for e in entradas if not e.papeis]
    if sem_papel_symbols:
        out["aviso_sem_papel"] = texto_sem_papel(sem_papel_symbols)
    por_symbol = {e.symbol: e for e in entradas}
    for classe, peso, sub in secoes_por_classe(df):
        cards = [
            card_papel(por_symbol[str(linha["symbol"])],
                       classe_label=rotulo_maior("asset_class", classe),
                       peso=linha.get("weight_global"))
            for linha in sub.to_dict(orient="records")
            if por_symbol.get(str(linha.get("symbol"))) is not None
        ]
        if cards:
            out["classes"].append({"id": classe,
                                   "titulo": titulo_de_classe(classe, peso, len(sub)),
                                   "cards": cards})
    return out


def montar_analise(df: pd.DataFrame, *,
                   serie_fatores: Callable[[], pd.DataFrame] | None = None,
                   retornos: Callable[[pd.DataFrame], tuple] | None = None) -> dict:
    """Correlação, fatores, risco e papéis para a web, na ordem do Streamlit.

    Uma única chamada a ``retornos_mensais``, como em ``render()`` da view.
    Os textos que no Streamlit vão para ``aviso_lacuna`` saem em ``avisos``;
    os de ``detalhe_tecnico``, em ``detalhes``. Nada é gravado: a API não
    escreve no log de lacunas.
    """
    serie_fatores = serie_fatores or factors.series_de_fatores
    retornos = retornos or returns.retornos_mensais
    avisos: list[str] = []
    detalhes: list[str] = []
    ret, cob = retornos(df)
    aviso = aviso_de_cobertura(cob)
    if aviso:
        avisos.append(aviso)
    fx_info = detalhe_fx(cob)
    if fx_info:
        detalhes.append(fx_info)
    pesos = dict(zip(df["symbol"], df["weight_global"]))
    return {
        "correlacao": _secao_correlacao(ret, pesos, avisos),
        "fatores": _secao_fatores(ret, pesos, avisos, serie_fatores),
        "risco": _secao_risco(ret, pesos, avisos, detalhes),
        "papeis": _secao_papeis(df, ret, detalhes),
        "avisos": avisos,
        "detalhes": detalhes,
    }
