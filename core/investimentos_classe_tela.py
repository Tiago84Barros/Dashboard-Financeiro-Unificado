"""Médias da classe e confronto com o universo, sem Streamlit.

A regra (textos, condições, códigos de lacuna e ordem) mora aqui; o desenho
fica em ``design.portfolio_valuations`` e ``design.portfolio_db_analysis``,
que repassam as lacunas devolvidas. A lacuna precisa ser registrada de dentro
do módulo de design, porque ``design.lacunas`` guarda o módulo de quem chama.
"""
from __future__ import annotations

from core.portfolio_valuations import (
    CLASS_LABELS,
    METRICS,
    METRICS_BY_CLASS,
    aggregate_valuations,
    custo_desconhecido,
    metric_spec,
)

TOM_DO_BADGE: dict[str, str] = {
    "sucesso": "positivo",
    "info": "info",
    "neutro": "neutro",
    "alerta": "alerta",
    "erro": "negativo",
}

_STATUS_FII = {
    "validated": ("Validado", "sucesso"),
    "diligence_only": ("Só diligência", "alerta"),
}

_LEGENDA_MEDIAS = (
    'Média aritmética ponderada dos ativos COM dado válido nesta classe: a '
    'primeira grade pesa cada ativo pelo valor de mercado de hoje; a segunda, '
    'pelo custo de aquisição (o total investido nele). Ativo que se valorizou '
    'pesa mais na primeira; o que caiu, na segunda. Os indicadores são os de '
    'hoje nas duas grades: só o peso muda. '
    'Múltiplo nulo ou negativo é excluído (indefinido, não barato); '
    'margem e crescimento negativos entram, porque são observação legítima. '
    'Não é múltiplo contábil consolidado nem previsão de retorno.'
)


_SEM_ENTIDADE = object()


def lacuna(tipo: str, texto: str, codigo: str, entidade=_SEM_ENTIDADE) -> dict:
    """Lacuna a registrar: ``aviso`` (aviso_lacuna) ou ``detalhe`` (detalhe_tecnico).

    A chave ``entidade`` só existe quando foi dada (mesmo que seja None): quem
    repassa a lacuna passa ``entidade=`` se e somente se a chave está presente.
    """
    saida = {"tipo": tipo, "texto": texto, "codigo": codigo}
    if entidade is not _SEM_ENTIDADE:
        saida["entidade"] = entidade
    return saida


# ── Médias da classe ─────────────────────────────────────────────────────────

def lacuna_cobertura(rotulo: str, item: dict, denominador: str,
                     base: str = 'valor') -> dict:
    """Contagem de ativos e cobertura da média vão para o log, não para o card.

    Única regra para os painéis por classe (``denominador='classe'``) e para o
    resumo da carteira inteira (``'carteira'``).
    """
    texto = (f"{rotulo}: {item['assets']} ativo(s) · {item['coverage']:.1%} "
             f"do {base} da {denominador}")
    if item['value'] is None:
        return lacuna("aviso", texto, 'tela.carteira.valuation_sem_media', rotulo)
    return lacuna("detalhe", texto, 'carteira.valuation_cobertura', rotulo)


def _grade(titulo: str, sub: str, resultado: dict, metricas, base: str,
           sufixo: str, lacunas: list) -> dict:
    cards = []
    for chave in metricas:
        item = resultado[chave]
        spec = metric_spec(chave)
        valor = item['value']
        cards.append({"chave": chave, "rotulo": spec.label,
                      "valor": '—' if valor is None else f'{valor:.2f}{spec.unit}'})
        lacunas.append(lacuna_cobertura(spec.label + sufixo, item, 'classe', base))
    return {"titulo": titulo, "sub": sub, "cards": cards, "info": None}


def nota_vacancia(positions, fundamentals, resultado) -> dict | None:
    """De onde e de quando veio a vacância financeira que entrou na média.

    O Fundamentus não a publica; ``core.fundamentus.batch_fiis`` a completa
    com a vitrine da Seleção de FIIs e carrega a procedência em
    ``vacancia_financ_fonte`` / ``vacancia_financ_ref``. Relatório gerencial
    tem data própria por fundo, e a mais antiga é a que limita a leitura.
    """
    if resultado.get('vacancia_financ', {}).get('value') is None:
        return None
    tickers = {str(p.get('ticker') or '').upper() for p in positions}
    refs, fontes = [], set()
    for t, fd in (fundamentals or {}).items():
        if str(t).upper() not in tickers or not isinstance(fd, dict):
            continue
        if fd.get('vacancia_financ') is None or not fd.get('vacancia_financ_fonte'):
            continue
        fontes.add(str(fd['vacancia_financ_fonte']))
        if fd.get('vacancia_financ_ref'):
            refs.append(str(fd['vacancia_financ_ref'])[:10])
    if not fontes:
        return None
    quando = (f'referência de {min(refs)} a {max(refs)}' if refs
              else 'sem data de referência publicada')
    return lacuna(
        "detalhe",
        'Vacância financeira: o Fundamentus não a publica; veio da vitrine da Seleção '
        f'de FIIs ({", ".join(sorted(fontes))}), {quando}, por fundo. Relatório gerencial '
        'antigo entra na média com a data que tem — confira a referência antes de '
        'comparar com a vacância física, que é a do Fundamentus de hoje.',
        'carteira.valuation_vacancia_financeira_fonte')


def montar_valuations_classe(classe: str, positions: list[dict], fundamentals: dict,
                             *, colunas: int = 4) -> dict:
    """Médias da classe pelo valor de mercado e pelo custo de aquisição."""
    metricas = METRICS_BY_CLASS.get(classe, tuple(METRICS))
    resultado = aggregate_valuations(positions, fundamentals, metricas)
    pelo_custo = aggregate_valuations(positions, fundamentals, metricas,
                                      peso='total_investido')
    saida = {
        "titulo": f'📐 Médias de {CLASS_LABELS.get(classe, classe)} na carteira',
        "disponivel": True, "info": None, "grades": [], "legenda": None,
        "colunas": colunas, "lacunas": [],
        "resultado": resultado, "pelo_custo": pelo_custo,
    }
    lacunas: list[dict] = saida["lacunas"]
    if not [k for k in metricas if resultado[k]['value'] is not None]:
        saida["disponivel"] = False
        saida["info"] = 'Esta análise não está disponível no momento.'
        lacunas.append(lacuna(
            "aviso",
            'Nenhum indicador desta classe pôde ser agregado com os dados '
            'carregados agora. Ausência de dado não é zero — a média não '
            'existe, e não vale a pena exibir um número que não descreve '
            'ativo nenhum.',
            'tela.carteira.valuation_classe_sem_media', str(classe)))
        return saida

    mercado = _grade('Pelo valor de mercado', 'média ponderada pelo valor de mercado',
                     resultado, metricas, 'valor', '', lacunas)
    sem_custo = custo_desconhecido(positions)
    if sem_custo:
        # Custo imputado pelo valor de mercado, ou em dólar pelo câmbio de hoje,
        # não é custo de aquisição: o ativo fica fora desta grade, e quem olha
        # precisa saber quem faltou.
        lacunas.append(lacuna(
            "aviso",
            'Fora da média pelo custo, sem custo de aquisição conhecido: '
            + ', '.join(sem_custo) + '. O custo não existe na fonte, '
            'ou está em dólar sem o câmbio da compra; não é zero nem o '
            'valor de hoje.',
            'tela.carteira.valuation_classe_custo_desconhecido', str(classe)))
    if any(pelo_custo[k]['value'] is not None for k in metricas):
        custo = _grade('Pelo custo de aquisição', 'média ponderada pelo custo',
                       pelo_custo, metricas, 'custo', ' (pelo custo)', lacunas)
    else:
        custo = {"titulo": 'Pelo custo de aquisição', "sub": 'média ponderada pelo custo',
                 "cards": [],
                 "info": 'Sem custo de aquisição conhecido para os ativos com '
                         'indicador — a média pelo custo não existe.'}
        lacunas.append(lacuna(
            "aviso",
            'Nenhuma posição desta classe com indicador válido tem custo '
            'de aquisição positivo; a média pelo custo não foi apurada.',
            'tela.carteira.valuation_classe_sem_custo', str(classe)))
    saida["grades"] = [mercado, custo]
    saida["legenda"] = _LEGENDA_MEDIAS
    nota = nota_vacancia(positions, fundamentals, resultado)
    if nota:
        lacunas.append(nota)
    return saida


# ── Confronto com o universo do banco ────────────────────────────────────────

def _pct(value, casas: int = 0) -> str:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "—"
    if value != value:
        return "—"
    return f"{value:.{casas}%}"


def _cobertura_txt(value) -> str:
    """Cobertura chega em pontos (B3/EUA) ou em fração (FII)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "—"
    if value != value:
        return "—"
    return f"{value:.0f}%" if value > 1 else f"{value:.0%}"


_TITULOS = {
    "acoes": "🏦 Estas ações contra o universo da B3",
    "fiis": "🏢 Estes FIIs contra os pares do mesmo tipo",
    "exterior": "🌎 Estas posições contra o universo de ações dos EUA",
}

_EXPLICACAO_AUSENTES = {
    "acoes": "O ticker não tem linha em public.multiplos — sem corte "
             "transversal não há nota, e ausência de nota não é nota média.",
    "fiis": "O fundo não está no snapshot de seleção de FIIs.",
    "exterior": "O módulo americano cobre AÇÕES: ETF, BDR e fundo de índice "
                "não têm demonstração de companhia e por isso não são "
                "pontuados. Não é falha de ingestão, é o escopo do módulo.",
}


def montar_confronto_universo(classe: str, dados: dict | None) -> dict | None:
    """Confronto dos ativos da classe com o universo do banco; None sem dados."""
    if not dados:
        return None
    saida = {
        "titulo": _TITULOS.get(classe, "📊 Comparação com o universo do banco"),
        "estado": "ok", "mensagem": None, "linhas": [], "rodape": None, "lacunas": [],
    }
    lacunas: list[dict] = saida["lacunas"]

    if dados.get("erro"):
        saida["estado"] = "erro"
        saida["mensagem"] = ("A comparação com os pares não está disponível no "
                             "momento. Os cards acima continuam válidos.")
        lacunas.append(lacuna(
            "aviso",
            str(dados["erro"]) + " Os cards acima continuam válidos; o que "
            "falta é a comparação com os pares.",
            "tela.carteira.db_comparacao_indisponivel", classe))
        return saida

    linhas = dados.get("linhas") or []
    if not linhas and not dados.get("ausentes"):
        saida["estado"] = "vazio"
        saida["mensagem"] = "Nenhum ativo desta classe para comparar."
        return saida

    for linha in linhas:
        extras: list[str] = []
        if linha.get("classificacao"):
            extras.append(str(linha["classificacao"]))
        if linha.get("percentil") is not None:
            extras.append(f"acima de {_pct(linha['percentil'])} do universo")
        ticker = str(linha.get("ticker") or "") or None
        if linha.get("cobertura") is not None:
            lacunas.append(lacuna(
                "detalhe", f"cobertura {_cobertura_txt(linha['cobertura'])}",
                "carteira.db_cobertura", ticker))
        if linha.get("confianca") is not None:
            lacunas.append(lacuna(
                "detalhe", f"confiança {_pct(linha['confianca'])}",
                "carteira.db_confianca", ticker))
        if linha.get("pares_tipo"):
            lacunas.append(lacuna(
                "detalhe",
                f"{linha['pares_tipo']} pares do tipo {linha.get('tipo') or '—'}",
                "carteira.db_pares_do_tipo", ticker))
        status = linha.get("status_publicacao")
        if status:
            rotulo, _badge = _STATUS_FII.get(status, (status, "neutro"))
            extras.append(rotulo)
        if linha.get("faltantes"):
            lacunas.append(lacuna(
                "aviso", "faltam críticas: " + ", ".join(linha["faltantes"][:4]),
                "tela.carteira.db_faltam_criticas", ticker))
        score = linha.get("score")
        badge = linha.get("badge", "neutro")
        saida["linhas"].append({
            "ticker": str(linha.get("ticker", "")),
            "subtitulo": str(linha.get("nome") or linha.get("setor") or
                             linha.get("tipo") or ""),
            "nota": "—" if score is None else f"{float(score):.1f}",
            "badge": badge,
            "tom": TOM_DO_BADGE.get(badge, "neutro"),
            "extras": extras,
        })

    ausentes = dados.get("ausentes")
    if ausentes:
        explicacao = _EXPLICACAO_AUSENTES.get(
            classe, "O ativo não está no universo consultado.")
        saida["rodape"] = "Sem nota apurada: " + ", ".join(ausentes) + "."
        lacunas.append(lacuna(
            "aviso", "Sem nota apurada: " + ", ".join(ausentes) + ". " + explicacao,
            "tela.carteira.db_sem_nota", classe or None))

    if classe == "acoes" and not dados.get("crescimento_apurado", True):
        lacunas.append(lacuna(
            "aviso",
            "O histórico não veio nesta sessão: a trilha de crescimento ficou "
            "sem cobertura e a nota encolheu para o neutro — é perda de "
            "convicção, não penalidade.",
            "tela.carteira.db_sem_historico_crescimento"))
    elif classe == "fiis" and not dados.get("validacao_aplicavel", False):
        lacunas.append(lacuna(
            "detalhe",
            "A metodologia de FIIs está sem validação point-in-time "
            "aprovada nesta sessão: as notas servem para diligência, "
            "não como recomendação publicada.",
            "carteira.db_fii_sem_validacao_pit"))
    return saida
