"""Investimentos › Análise › 🌪️ Stress: textos e dados da tela, sem Streamlit.

A view (``views.investimentos._analise_stress``) e a API da web usam as
mesmas funções: o Streamlit segue dono do HTML, do Plotly, de ``aviso_lacuna``
e de ``detalhe_tecnico``; a web recebe números crus e textos prontos.

O núcleo não importa ``core.stress_tests``: recebe ``resultados``
(``aplicar_todos_cenarios``) e ``pior`` (``cenario_pior_caso``) já calculados.
O import segue protegido na view e na leitura da API.

``perda_pct`` do core é NEGATIVO (variação do valor). A tela fala em "perda",
então usa o módulo: exibir "-31%" ao lado de uma perda em reais POSITIVA
obrigava o leitor a reconciliar dois sinais para a mesma informação.
"""
from __future__ import annotations

from core.utils import fmt_moeda

TITULO = "Stress Tests Históricos"
SUBTITULO = (
    "Quanto a carteira de hoje perderia se cada crise passada se "
    "repetisse agora — choques calibrados em dados B3/BCB. Evento "
    "ainda em curso entra com o choque observado até agora."
)
TEXTO_INDISPONIVEL = "Esta análise não está disponível no momento."
TEXTO_SEM_POSICOES = "Sem posições na carteira para simular cenários."
ROTULO_BANNER = "Cenário mais severo para esta carteira"
TITULO_GRAFICO = "📉 Queda estimada por crise"
TITULO_EIXO = "Queda do valor de mercado da carteira atual"
LEGENDA_CLASSES = (
    "**Queda** é o tombo da própria classe. **Contribuição** é "
    "quanto dessa classe representa da perda total da carteira "
    "— é ela que responde “o que reduzir para amortecer o "
    "próximo choque”."
)
AJUDA_QUEDA_CLASSE = "Queda percentual da própria classe."
AJUDA_CONTRIBUICAO = "Participação da classe na perda total da carteira."
AJUDA_RECUPERACAO = "Vazio = evento em curso, recuperação não medida."
TITULO_CENARIOS = "📋 Todos os cenários em números"
TITULO_COMO = "ℹ️ Como estes números são calculados"
# Itens da lista "Como estes números são calculados", sem o "- " inicial e sem
# o ``<br/>``: a view monta ``"- " + "<br/>- ".join(COMO_CALCULA)``.
COMO_CALCULA: tuple[str, ...] = (
    "Cada crise vira um **choque por classe de ativo** medido "
    "no evento real (Ações BR, FII, ETF, Tesouro, Renda Fixa). "
    "O choque é aplicado à carteira de **hoje**.",
    "Posições em dólar recebem também o efeito do câmbio do "
    "período, que costuma amortecer parte da queda.",
    "**Recuperação** é a mediana histórica de tempo até o "
    "portfólio voltar ao valor pré-choque (Ibovespa como proxy).",
    "Um evento **em curso** entra com o choque observado até "
    "agora e sem recuperação: ela ainda não aconteceu. A classe "
    "cujo choque ninguém mediu recebe o de um evento análogo, "
    "e a tela diz qual.",
    "É exercício de ordem de grandeza, não previsão: o modelo "
    "aplica choque uniforme por classe e não modela correlações "
    "de cauda entre ativos.",
)
DETALHE_PREMISSAS_RF = (
    "Tesouro Selic recebe o choque de pós-fixado; IPCA+ e prefixado, o "
    "choque de juros longos escalado pela duration (prazo residual; "
    "referência de 5 anos). CDB, LCI e LCA se carregam na curva, sem "
    "marcação a mercado: choque zero (o risco deles é de crédito, "
    "fora deste modelo). Fundos de renda fixa e FIPs seguem o choque "
    "da própria classe."
)


def aviso_modulo_indisponivel(exc: BaseException) -> str:
    """Cópia presa do ``aviso_lacuna`` da view (o literal fica lá também)."""
    return f"Módulo de stress tests indisponível ({type(exc).__name__})."


def numeros_pior(pior: dict) -> dict:
    """Queda, perda, valores antes/depois e recuperação do pior cenário."""
    perda_pct = abs(float(pior.get("perda_pct", 0.0))) * 100
    perda_abs = abs(float(pior.get("perda_absoluta", 0.0)))
    valor_pre = float(pior.get("total_pre", 0.0))
    valor_pos = float(pior.get("total_pos", 0.0))
    # Recuperação ``None`` = não medida (evento em curso). Virar 0
    # afirmaria "recupera em 0 meses" sobre algo que nem acabou.
    _rec_bruto = pior.get("tempo_recuperacao_meses")
    rec_m = int(_rec_bruto) if _rec_bruto is not None else None
    return {"perda_pct": perda_pct, "perda_abs": perda_abs,
            "valor_pre": valor_pre, "valor_pos": valor_pos, "rec_m": rec_m}


def _parte(texto: str, forte: bool = False, tom: str | None = None) -> dict:
    return {"texto": texto, "forte": forte, "tom": tom}


def partes_banner(pior: dict) -> list[dict]:
    """A frase do cenário mais severo, em partes (texto, negrito, tom).

    Frase primeiro, números depois: a pergunta que a aba responde é "quanto
    eu perderia e em quanto tempo volto", e a tabela sozinha não respondia
    isso sem o leitor montar a conta.
    """
    n = numeros_pior(pior)
    partes = [
        _parte("Se "),
        _parte(str(pior.get("cenario", "—")), forte=True),
        _parte(f" ({pior.get('data_ref', '')}) acontecesse hoje, a carteira cairia "),
        _parte(f"{n['perda_pct']:.1f}%", forte=True, tom="negativo"),
        _parte(f" — de {fmt_moeda(n['valor_pre'])} para "),
        _parte(fmt_moeda(n["valor_pos"]), forte=True),
        _parte(", uma perda de "),
        _parte(fmt_moeda(n["perda_abs"]), forte=True, tom="negativo"),
        _parte(". "),
    ]
    rec_m = n["rec_m"]
    if rec_m is not None:
        partes += [
            _parte("Historicamente, um evento desse porte levou cerca de "),
            _parte(f"{rec_m} meses", forte=True, tom="alerta"),
            _parte(" para ser recuperado."),
        ]
    else:
        partes += [
            _parte("O evento "),
            _parte("ainda está em curso", forte=True),
            _parte(": o choque é o observado até agora e o tempo de "
                   "recuperação não foi medido."),
        ]
    return partes


def kpis(pior: dict) -> list[dict]:
    """Os três cartões abaixo da frase."""
    n = numeros_pior(pior)
    rec_m = n["rec_m"]
    return [
        {"id": "queda", "titulo": "Queda no pior cenário",
         "valor": f"-{n['perda_pct']:.1f}%",
         "detalhe": f"{fmt_moeda(n['perda_abs'])} a menos", "tom": "negativo"},
        {"id": "restante", "titulo": "Valor restante",
         "valor": fmt_moeda(n["valor_pos"]),
         "detalhe": "Quanto sobraria da carteira", "tom": "info"},
        {"id": "recuperacao", "titulo": "Tempo de recuperação",
         "valor": f"{rec_m} meses" if rec_m is not None else "Em curso",
         "detalhe": "Mediana histórica do evento" if rec_m is not None
         else "Ainda não medido: o evento não terminou",
         "tom": "alerta"},
    ]


def ordenar(resultados: list[dict]) -> list[dict]:
    """Do pior para o menor (``perda_pct`` é negativo)."""
    ordenados = sorted(resultados, key=lambda r: r["perda_pct"])
    return ordenados


def tom_queda(q: float) -> str:
    """Tom da barra pela queda em pontos percentuais."""
    if q >= 25:
        return "negativo"
    if q >= 12:
        return "alerta"
    return "info"


def barras(ordenados: list[dict]) -> list[dict]:
    """Uma barra por cenário, na ordem recebida."""
    out = []
    for r in ordenados:
        valor = abs(float(r["perda_pct"])) * 100
        out.append({
            "nome": r["cenario"],
            "valor": valor,
            "tom": tom_queda(valor),
            "texto": f"-{valor:.1f}%",
            "periodo": r["data_ref"],
            "perda": abs(float(r["perda_absoluta"])),
            "recuperacao": (f'{r["tempo_recuperacao_meses"]} meses'
                            if r["tempo_recuperacao_meses"] is not None
                            else "evento em curso, não medida"),
            "descricao": r.get("descricao", ""),
        })
    return out


def detalhes_barra(b: dict) -> list[str]:
    """As linhas da dica de uma barra (só a web; o Plotly tem a sua)."""
    linhas = [b["descricao"]] if b.get("descricao") else []
    return linhas + [
        f"Período: {b['periodo']}",
        f"Queda: {b['valor']:.1f}%",
        f"Perda: {fmt_moeda(b['perda'], casas=0)}",
        f"Recuperação: {b['recuperacao']}",
    ]


def notas_em_curso(ordenados: list[dict]) -> list[str]:
    """Evento em curso: dizer na tela o que é provisório.

    O choque de uma classe que ninguém mediu é proxy, e o leitor precisa
    saber se a carteira dele passou por esse proxy.
    """
    notas = []
    for r in ordenados:
        if not r.get("em_curso"):
            continue
        _nm = r.get("choque_nao_medido") or {}
        _txt = (f"⏳ **{r['cenario']}** está em curso: choques "
                "observados até agora, sujeitos a revisão, e sem "
                "tempo de recuperação.")
        if _nm:
            _txt += (" Choque **não medido** (proxy de um evento "
                     "análogo) em: " + ", ".join(
                         f"{k} ({fmt_moeda(v)})" for k, v in _nm.items())
                     + ".")
        notas.append(_txt)
    return notas


def titulo_indexador(pior: dict) -> str:
    """Título da tabela de renda fixa (sem escape; a view escapa)."""
    return "🏦 Renda fixa por indexador — " + str(pior.get("cenario", ""))


def linhas_indexador(pior: dict) -> list[dict]:
    """Renda fixa por indexador e duration (INV-A3); vazia sem indexador."""
    por_idx = pior.get("por_indexador") or {}
    return [{
        "Indexador": k,
        "Valor hoje": v["pre"],
        "Valor pós-choque": v["pos"],
        "Queda": abs(float(v["perda_pct"])) * 100,
        "Duration (anos)": v["duration_anos"],
    } for k, v in por_idx.items()]


def sem_vencimento(pior: dict) -> list:
    """Ativos de renda fixa sem vencimento legível (choque sem escala)."""
    return pior.get("renda_fixa_sem_duration") or []


def aviso_sem_vencimento(tk) -> str:
    """Cópia presa do ``aviso_lacuna`` da view (o literal fica lá também)."""
    return f"{tk}: sem vencimento legível, choque sem escala."


def titulo_classes(pior: dict) -> str:
    """Título da tabela por classe (sem escape; a view escapa)."""
    return "🎯 Onde a perda se concentra — " + str(pior.get("cenario", ""))


def linhas_classes(pior: dict, perda_abs: float) -> list[dict]:
    """Onde dói: perda por classe no pior cenário, da maior para a menor.

    O core já devolvia por_classe e a tela ignorava. É o dado que transforma
    "perco 31%" em "o que eu reduzo para perder menos".
    """
    por_classe_stress = pior.get("por_classe") or {}
    linhas_cls = []
    for classe, agg in por_classe_stress.items():
        pre = float(agg.get("pre", 0.0))
        pos = float(agg.get("pos", 0.0))
        perda_cls = pre - pos
        linhas_cls.append({
            "Classe": classe,
            "Valor hoje": pre,
            "Valor pós-choque": pos,
            "Queda": abs(float(agg.get("perda_pct", 0.0))) * 100,
            "Perda": perda_cls,
            "Contribuição": (perda_cls / perda_abs * 100) if perda_abs else 0.0,
        })
    linhas_cls.sort(key=lambda r: -r["Perda"])
    return linhas_cls


def linhas_cenarios(ordenados: list[dict]) -> list[dict]:
    """Detalhe numérico de todos os cenários (a tabela do expansor)."""
    return [{
        "Cenário":          r["cenario"],
        "Período":          r["data_ref"],
        "Valor hoje":       r["total_pre"],
        "Valor pós-choque": r["total_pos"],
        "Queda":            abs(float(r["perda_pct"])) * 100,
        "Perda":            abs(float(r["perda_absoluta"])),
        "Recuperação":      r["tempo_recuperacao_meses"],
    } for r in ordenados]
