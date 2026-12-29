"""Análise detalhada de um ativo (13 etapas) em dados simples, para a web.

A tela do Streamlit (``views/inteligencia_ativos.py``) monta um cartão HTML
por etapa: ``cartoes_analise``, ``cartao_questoes`` e
``cartao_referencia_ativo``. A web recebe o mesmo conteúdo em dicts, com os
mesmos textos e na mesma ordem, em blocos tipados (grade, tabela, gatilhos,
citações...). A tela da web só desenha os blocos.

Tudo aqui é puro e só lê: nada grava, nada chama LLM, nenhuma função de
lacuna é chamada.

O resumo dos relatórios por IA (etapa 4g5) chega à web sob demanda: o
payload diz se o botão aparece (``relatorios_ia``) e a rota de escrita
(``api/inteligencia_relatorios_ia.py``) chama ``leitura_relatorios.gerar``
e devolve o cartão em ``resumo_relatorios``, os mesmos textos de
``views/inteligencia_ativos_relatorios.cartao``.

O Portfolio Fit pelas regras da política entra (etapa 4g4): é o mesmo
``portfolio_fit.fit_por_regras`` que a tela do Streamlit desenha sempre,
puro e sem LLM, com o aviso de revisão do cenário que o acompanha
(``aviso_cenario``, pelos sinais lidos dos dados).

A leitura de Portfolio Fit por LLM (etapa 4g6) também chega sob demanda: o
payload diz se o botão aparece (``fit_ia``), a rota de escrita
(``api/inteligencia_fit_ia.py``) chama ``leitura_llm.gerar`` e devolve os
cartões em ``leitura_fit``, os mesmos textos de
``views/inteligencia_ativos_fit``. Diferente do Streamlit, a web não grava
a foto da leitura no histórico da Inteligência dos Ativos.

O que a tela do Streamlit levaria a ``aviso_lacuna`` ou ``detalhe_tecnico``
entra no ``Coletor`` de cada ativo. O teste de ouro
(``tests/test_inteligencia_ativos_detalhe_web.py``) confere cada texto contra
o HTML da tela do Streamlit.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable

from core import inteligencia_ativos_tela as web
from core.estrategia import politica as pol
from core.inteligencia_ativos import confronto_modelo as conf_
from core.inteligencia_ativos import destaques_relatorios as dr
from core.inteligencia_ativos import fundamentos as fund
from core.inteligencia_ativos import informacoes as inf
from core.inteligencia_ativos import leitura_relatorios as lr
from core.inteligencia_ativos import modelos as m
from core.inteligencia_ativos import papeis
from core.inteligencia_ativos import pares as prs
from core.inteligencia_ativos import portfolio_fit as pf
from core.inteligencia_ativos import referencia_modelo as refm
from core.inteligencia_ativos import valuation as val
from core.utils import fmt_moeda

TITULO_REFERENCIA = "Referência · carteira recomendada do Portfólio Global"
TITULO_RELATORIOS_IA = "10 · O que os relatórios mostram (IA)"
BOTAO_RELATORIOS_IA = "Resumir os relatórios com IA"
BOTAO_DE_NOVO_RELATORIOS_IA = "Tentar de novo"
ESPERA_RELATORIOS_IA = "Lendo os relatórios…"
INDISPONIVEL_RELATORIOS_IA = ("O resumo dos relatórios por IA não está "
                              "disponível no momento.")
AVISO_SEM_PROVEDOR = ("Resumo dos relatórios por IA indisponível: nenhum "
                      "provedor configurado")
RODAPE_RELATORIOS_IA = ("Leitura da IA sobre os trechos acima e o contexto "
                        "de mercado.")
# As cores de ``views/inteligencia_ativos_relatorios._COR_STATUS``.
_TOM_RESUMO = {lr.APROVADA: "info", lr.COM_RESSALVAS: "atencao",
               lr.REJEITADA: "ruim"}
TITULO_FIT_IA = "Leitura de Portfolio Fit por LLM"
BOTAO_FIT_IA = "Gerar leitura de Portfolio Fit"
BOTAO_DE_NOVO_FIT_IA = "Gerar de novo"
ESPERA_FIT_IA = "Lendo o ativo dentro da sua carteira…"
INDISPONIVEL_FIT_IA = "A leitura por LLM não está disponível no momento."
AVISO_SEM_PROVEDOR_FIT = ("Leitura de Portfolio Fit por LLM indisponível: "
                          "nenhum provedor configurado")
FRASE_CENARIO_LLM = ("A leitura por LLM apontou fatos que contradizem o "
                     "cenário lido dos dados.")
TITULO_NUMEROS_SEM_ANCORA = ("Números que não estão no contexto (possível "
                             "invenção; confira antes de usar)")
# Os títulos e a ordem de ``views/inteligencia_ativos_fit.cartao_detalhes``.
TEXTOS_FIT_IA = (
    ("portfolio_impact", "Impacto na carteira"),
    ("scenario_impact", "Impacto do cenário"),
    ("fundamental_analysis", "Fundamentos"),
    ("valuation_analysis", "Valuation"),
    ("peer_analysis", "Comparação com pares"),
    ("market_behavior", "Liquidez, retorno e volatilidade"),
    ("reasoning_summary", "Resumo do raciocínio"))
LISTAS_FIT_IA = (("risks", "Riscos", "atencao"),
                 ("opportunities", "Oportunidades", "bom"),
                 ("events_to_watch", "Eventos a acompanhar", "normal"))
# As cores e rótulos de ``views/inteligencia_ativos_fit._COR_STATUS`` e
# ``_ROTULO_STATUS``.
_TOM_STATUS_FIT = {pf.APROVADA: "bom", pf.COM_RESSALVAS: "atencao",
                   pf.REJEITADA: "ruim"}
_ROTULO_STATUS_FIT = {pf.APROVADA: "Resposta validada",
                      pf.COM_RESSALVAS: "Resposta validada com ressalvas",
                      pf.REJEITADA: "Resposta rejeitada"}
TITULO_FIT = "Portfolio Fit pelas regras da sua política"
SUB_FIT = ("Leitura determinística: limites, alvo da classe e papel do ativo. "
           "Não olha fundamentos nem preço.")
NOTA_CENARIO = ("O cenário é lido dos dados e se atualiza sozinho quando as "
                "séries mudam; nada foi alterado.")

# As cores de ``views/inteligencia_ativos_fit._COR_NIVEL`` no tom da web.
_TOM_FIT = {
    "forte": "bom", "atrativo": "bom", "alto": "bom",
    "adequada": "info", "neutro": "info", "medio": "info",
    "fraca": "ruim", "esticado": "atencao", "baixo": "ruim",
    pf.INSUFICIENTE: "mudo",
}

_ROTULO_CLASSE = dict(pol.CLASSES)
_TOM_NIVEL = {inf.HIGH: "ruim", inf.MEDIUM: "atencao", inf.LOW: "mudo"}

_VALIDADE = {
    True: "Sim.",
    False: "Há sinal de que não: veja os gatilhos abaixo.",
    None: "Ainda sem veredito: depende das etapas de fundamentos e "
          "relatórios.",
}


# -- formatação (a mesma da tela do Streamlit) --------------------------------

def _pct(x: float | None, casas: int = 1) -> str:
    return "—" if x is None else f"{x:.{casas}f}%".replace(".", ",")


def _moeda(x: float | None, moeda: str = "BRL") -> str:
    if x is None:
        return "—"
    return fmt_moeda(x, "US$" if moeda == "USD" else "R$")


# -- blocos -------------------------------------------------------------------

def _grade(pares: Iterable[tuple[str, str]]) -> dict:
    return {"tipo": "grade",
            "itens": [{"rotulo": r, "valor": v} for r, v in pares]}


def _subtitulo(texto: str) -> dict:
    return {"tipo": "subtitulo", "texto": texto}


def _frases(itens: Iterable[str]) -> dict:
    """Frases em destaque (negrito), uma por linha."""
    return {"tipo": "frases", "itens": [x for x in itens if x]}


def _cel(texto: str, *, tom: str = "normal", forte: bool = False,
         url: str | None = None, sub: str | None = None,
         sub_url: str | None = None, span: int = 1) -> dict:
    return {"texto": texto, "tom": tom, "forte": forte,
            "url": web.url_segura(url), "sub": sub or None,
            "sub_url": web.url_segura(sub_url), "span": span}


def _tabela(cabecalho: list[str], linhas: list[list[dict]]) -> dict:
    return {"tipo": "tabela", "cabecalho": cabecalho, "linhas": linhas}


def _indisponivel(secao: str, motivo: str | None, padrao: str,
                  col: web.Coletor) -> list[dict]:
    """Registra a falta de dado e devolve a mensagem a exibir."""
    col.aviso(f"{secao}: {motivo or padrao}", secao)
    return [web._vazio(padrao)]


def _data(iso: str | None) -> str:
    return inf._data_br(iso)


# -- as seções externas (etapas 5 a 11) ---------------------------------------

def blocos_fundamentos(f: fund.Fundamentos, col: web.Coletor) -> list[dict]:
    """DADO (tabela do sistema) separado de INTERPRETAÇÃO (da LLM)."""
    if f.tipo is None:
        return _indisponivel("Fundamentos", f.motivo, fund.NAO_DISPONIVEL,
                             col)
    linhas = []
    for i in f.indicadores:
        origem = " · ".join(x for x in (i.referencia, i.nota) if x)
        if origem:
            col.detalhe(f"{i.rotulo}: {origem}")
        linhas.append([
            _cel(i.rotulo, tom="mudo"),
            _cel(i.texto(f.moeda), tom="normal" if i.disponivel else "mudo",
                 forte=True)])
    col.detalhe("Fontes: " + ("; ".join(f.fontes)
                              or "nenhuma fonte com dado para este ativo"))
    return [
        web._paragrafos([
            f"{fund.ROTULO_TIPO[f.tipo]}: indicadores próprios da classe "
            f"({len(f.disponiveis)} de {len(f.indicadores)} com dado)."]),
        _subtitulo("Dado · fornecido pelo sistema"),
        _tabela([], linhas),
        _subtitulo("Interpretação"),
        web._nota("Cabe à análise por LLM, usando só o bloco de dados acima; "
                  f'o que estiver como "{fund.NAO_DISPONIVEL}" não é '
                  "estimado."),
    ]


def blocos_valuation(v: val.Valuation, col: web.Coletor) -> list[dict]:
    """Valor atual, histórico, pares, faixas e premissas (DADO) separados das
    frases de comparação (INTERPRETAÇÃO). Nunca "barato"/"caro"."""
    if v.tipo is None or not v.linhas:
        return _indisponivel("Valuation", v.motivo, fund.NAO_DISPONIVEL, col)

    def fmt(x, ln):
        return fund.formatar(x, ln.unidade, v.moeda)

    linhas: list[list[dict]] = []
    faixas: list[str] = []
    leituras: list[str] = []
    for ln in v.linhas:
        if not ln.aplicavel:
            linhas.append([_cel(ln.rotulo, tom="mudo"),
                           _cel("Não se aplica a esta classe.", tom="mudo",
                                span=3)])
            col.detalhe(f"{ln.rotulo}: não se aplica ({ln.motivo or ''})")
            continue
        h, p = ln.historico, ln.pares
        hist = (f"{fmt(h.media, ln)} / {fmt(h.mediana, ln)}"
                if h else fund.NAO_DISPONIVEL)
        par = fmt(p.mediana, ln) if p else fund.NAO_DISPONIVEL
        if h:
            col.detalhe(f"{ln.rotulo}: histórico com {h.n} obs., "
                        f"{h.inicio}–{h.fim}")
        if p:
            col.detalhe(f"{ln.rotulo}: mediana dos pares com n={p.n}")
        origem = " · ".join(x for x in (ln.referencia, ln.fonte) if x)
        if origem:
            col.detalhe(f"{ln.rotulo}: {origem}")
        linhas.append([
            _cel(ln.rotulo, tom="mudo"),
            _cel(ln.texto_atual(v.moeda),
                 tom="normal" if ln.atual is not None else "mudo",
                 forte=True),
            _cel(hist), _cel(par)])
        for fx in ln.faixas:
            faixas.append(f"{ln.rotulo} — {fx.rotulo}: "
                          f"{fmt(fx.minimo, ln)} a {fmt(fx.maximo, ln)}")
        if ln.atual is not None:
            leituras += [ln.comparacao_historica, ln.comparacao_pares]
    for x in v.premissas:
        col.detalhe(f"Premissa de valuation: {x}")
    blocos = [
        web._paragrafos([
            f"{fund.ROTULO_TIPO[v.tipo]}: métricas de valuation que fazem "
            f"sentido para a classe ({len(v.com_dado)} de {len(v.linhas)} "
            "com dado)."]),
        _subtitulo("Dado · fornecido pelo sistema"),
        _tabela(["Métrica", "Atual", "Histórico: média / mediana",
                 "Mediana dos pares"], linhas),
    ]
    if faixas:
        blocos += [_subtitulo("Faixas de referência (observadas, não alvo)"),
                   web._lista(faixas)]
    blocos.append(_subtitulo("Interpretação · comparação, não veredito"))
    blocos.append(web._lista(leituras) if leituras
                  else web._nota("Sem valor atual para comparar."))
    blocos.append(web._nota(val.AVISO))
    return blocos


def blocos_pares(c: prs.ComparacaoPares, col: web.Coletor) -> list[dict]:
    """Grupo escolhido por regra e a tabela Ativo | Métrica | Valor | Mediana
    dos pares | Diferença | Interpretação."""
    g = c.grupo
    if not g.pares:
        motivo = c.motivo or g.motivo
        mensagem = fund.NAO_DISPONIVEL
        if c.tipo == fund.ACAO and c.moeda == "BRL" and motivo:
            mensagem = motivo
        return _indisponivel("Pares", motivo, mensagem, col)
    linhas = []
    for ln in c.linhas:
        referencia = (ln.referencia if ln.chave == "retorno_12m"
                      and ln.referencia else None)
        mediana = ln.texto_mediana(c.moeda)
        if ln.n_pares:
            mediana += f" ({ln.n_pares})"
        linhas.append([
            _cel(c.ativo, tom="mudo"), _cel(ln.metrica, tom="mudo"),
            _cel(ln.texto_valor(c.moeda),
                 tom="normal" if ln.valor is not None else "mudo",
                 forte=True, sub=referencia),
            _cel(mediana), _cel(ln.texto_diferenca(c.moeda)),
            _cel(ln.interpretacao, tom="mudo")])
    for x in g.criterios + g.relaxamentos:
        col.detalhe(f"Critério do grupo de pares: {x}")
    return [
        web._paragrafos([f"{g.descricao or ''}."]),
        _subtitulo("Pares"),
        {"tipo": "pares", "itens": [
            {"ticker": p.ticker, "nome": p.nome or None, "motivo": p.motivo}
            for p in g.pares]},
        _subtitulo("Dado · comparação"),
        _tabela(["Ativo", "Métrica", "Valor", "Mediana dos pares (n)",
                 "Diferença", "Interpretação"], linhas),
        web._nota(prs.RODAPE),
    ]


def _nivel(nivel: str) -> dict:
    return _cel(inf.ROTULO_NIVEL.get(nivel, nivel),
                tom=_TOM_NIVEL.get(nivel, "mudo"), forte=True)


def blocos_noticias(n: inf.Noticias, col: web.Coletor) -> list[dict]:
    """Tabela Data | Impacto | Dimensões | Manchete | Fonte."""
    if not n.itens:
        return _indisponivel("Notícias", n.motivo, inf.NAO_DISPONIVEL, col)
    linhas = []
    for i in n.itens:
        dims = ", ".join(inf.ROTULO_DIMENSAO.get(d, d)
                         for d in i.affected_dimension)
        if i.motivo:
            col.detalhe(f"Notícia classificada: {i.motivo}")
        linhas.append([
            _cel(_data(i.date), tom="mudo"), _nivel(i.impact_level),
            _cel(dims, tom="mudo"),
            _cel(i.headline, url=i.url, sub=i.summary),
            _cel(i.source or "—", tom="mudo")])
    for k, v in n.descartadas.items():
        col.detalhe(f"Filtro de relevância descartou {v}: {k}")
    col.detalhe(f"Acervo até {_data(n.base_ate)}; janela de "
                f"{n.janela_dias} dias; fonte: {n.fonte or '—'}")
    return [
        web._paragrafos([inf.resumo_noticias(n)]),
        _subtitulo("Dado · manchetes da fonte"),
        _tabela(["Data", "Impacto", "Dimensões", "Manchete", "Fonte"],
                linhas),
        web._nota("Impacto e dimensões saem de regras sobre a manchete, não "
                  "da leitura da matéria."),
    ]


def blocos_relatorios(r: inf.Relatorios, col: web.Coletor) -> list[dict]:
    """Frases literais dos documentos oficiais, por tema do investidor."""
    if not r.trechos:
        if not r.documentos:
            return _indisponivel("Relatórios", r.motivo, inf.NAO_DISPONIVEL,
                                 col)
        col.aviso("Relatórios: o texto dos documentos ainda não está no "
                  f"acervo (base até {_data(r.base_ate)})")
        return [web._paragrafos([inf.resumo_relatorios(r)]),
                web._nota("Os fatos principais aparecem aqui, por tema, "
                          "quando o texto dos documentos estiver "
                          "disponível.")]
    blocos = [web._paragrafos([inf.resumo_relatorios(r)])]
    atual, itens = None, None
    for t in r.trechos:
        if t.tema != atual:
            atual = t.tema
            itens = []
            blocos += [_subtitulo(dr.ROTULO_TEMA[t.tema]),
                       {"tipo": "citacoes", "itens": itens}]
        itens.append({"texto": t.frase, "fonte": (
            f"{_data(t.data)} · {dr.titulo_curto(t.titulo, t.tipo)}")})
    col.detalhe("Frases literais dos documentos oficiais (CVM), escolhidas "
                "por regra e agrupadas por tema; base até "
                f"{_data(r.base_ate)}")
    blocos.append(web._nota("Frases literais dos documentos oficiais (CVM). "
                            "O que isso muda na tese fica para a análise."))
    return blocos


def blocos_eventos(e: inf.Eventos, col: web.Coletor) -> list[dict]:
    """Linha do tempo Evento | Data | Relevância | Possível impacto."""
    sem = ", ".join(inf.TIPOS_EVENTO[t][0] for t in e.sem_dado)
    if sem:
        col.aviso(f"Eventos sem fonte de data: {sem}")
    if not e.itens:
        return _indisponivel("Eventos", e.motivo, inf.NAO_DISPONIVEL, col)
    linhas = [[
        _cel(x.rotulo, forte=True, sub=x.descricao),
        _cel(_data(x.data), tom="mudo", sub=x.natureza),
        _nivel(x.relevancia),
        _cel(x.impacto, tom="mudo", sub=x.source or "—",
             sub_url=x.source_url),
    ] for x in e.itens]
    return [web._paragrafos([inf.resumo_eventos(e)]),
            _tabela(["Evento", "Data", "Relevância", "Possível impacto"],
                    linhas)]


_SECAO = {
    "fundamentos": (fund.Fundamentos, blocos_fundamentos),
    "valuation": (val.Valuation, blocos_valuation),
    "pares": (prs.ComparacaoPares, blocos_pares),
    "noticias": (inf.Noticias, blocos_noticias),
    "relatorios": (inf.Relatorios, blocos_relatorios),
    "eventos": (inf.Eventos, blocos_eventos),
}


# -- as 13 etapas -------------------------------------------------------------

def _etapa(numero: int, titulo: str, blocos: list[dict], *,
           pendente: bool = False, tom: str | None = None) -> dict:
    return {"numero": numero, "titulo": titulo, "pendente": pendente,
            "tom": tom, "blocos": blocos}


def _gatilhos(tese: m.Tese) -> dict:
    itens = []
    for g in tese.gatilhos:
        if g.disparado:
            marca, tom = "⚠", "ruim"
        elif g.disparado is None:
            marca, tom = "○", "mudo"
        else:
            marca, tom = "✓", "bom"
        itens.append({"marca": marca, "tom": tom,
                      "texto": f"{g.descricao} — {g.detalhe}"})
    return {"tipo": "gatilhos", "itens": itens}


def etapas(a: m.AnaliseAtivo, col: web.Coletor) -> list[dict]:
    """Uma etapa por cartão, na ordem ATIVO → ... → AÇÃO."""
    i, fx = a.ativo, a.faixa
    saida = [_etapa(1, "Ativo", [_grade([
        ("Nome", i.nome), ("Ticker", i.ticker), ("Classe", i.classe),
        ("Subclasse", i.subclasse or "—"), ("Setor", i.setor or "—"),
        ("Valor investido", _moeda(i.valor_investido, i.moeda)),
        ("Valor de mercado", _moeda(i.valor_mercado, i.moeda)),
    ])])]

    if a.papeis:
        col.detalhe("Como o papel foi identificado: "
                    + "; ".join(p.motivo for p in a.papeis), i.ticker)
    saida.append(_etapa(2, "Papel na carteira", [
        _frases(papeis.em_linguagem_natural(a.papeis)),
        _subtitulo("Tese do ativo"),
        web._paragrafos([
            f"Por que está na carteira? {a.tese.por_que_esta_na_carteira}",
            a.tese.alinhamento,
            f"O motivo continua válido? {_VALIDADE[a.tese.valida]}"]),
        _gatilhos(a.tese),
    ]))

    peso_itens = [
        ("Na carteira", _pct(i.peso_atual)),
        ("Da classe na carteira", _pct(fx.peso_classe)),
        ("Do setor na carteira", _pct(fx.peso_setor)),
        ("Emissor", fx.emissor or "—"),
    ]
    if fx.indexador is not None:
        peso_itens.append(("Indexador", fx.indexador))
    saida.append(_etapa(3, "Peso atual", [_grade(peso_itens)]))

    classe = (_ROTULO_CLASSE.get(i.classe_politica, "—")
              if i.classe_politica else "fora da política")
    faixa_itens = [
        (f"Alvo da classe ({classe})", _pct(fx.alvo_classe, 0)),
        ("Diferença da classe para o alvo", web.pp(fx.desvio_classe)),
        ("Limite por ativo", _pct(fx.teto_ativo, 0)),
        ("Folga até o limite", web.pp(fx.folga_ativo)),
    ]
    if fx.piso_ativo is not None or fx.alvo_ativo is not None:
        faixa_itens += [
            ("Faixa do ativo",
             f"{_pct(fx.piso_ativo)} a {_pct(fx.teto_ativo)}"),
            ("Overweight", web.pp(fx.overweight_ativo)),
            ("Underweight", web.pp(fx.underweight_ativo)),
        ]
        nota = "Faixa do ativo definida por você."
    else:
        nota = ("Sua estratégia define alvo por classe, não por ativo. A "
                "% sugerida para o ativo (alvo da classe dividido pelo "
                "risco) está no resumo, em \"% devida\".")
    saida.append(_etapa(4, "Peso desejado / faixa desejada",
                        [_grade(faixa_itens), web._nota(nota)]))

    for n, s in enumerate(a.secoes_externas, start=5):
        tipo = _SECAO.get(s.chave)
        if tipo is not None and s.dados:
            classe_dado, montar = tipo
            blocos = montar(classe_dado.de_dict(s.dados), col)
        else:
            blocos = [web._paragrafos([s.resumo])]
        saida.append(_etapa(n, s.titulo, blocos,
                            pendente=s.estado == m.PENDENTE))

    saida.append(_etapa(12, "Impacto na carteira",
                        [web._lista(a.impacto.observacoes)]))
    tom = web._TOM_ACAO[a.acao.estado]
    saida.append(_etapa(13, "Ação a considerar", [
        {"tipo": "destaque", "texto": a.acao.rotulo, "tom": tom},
        web._lista(a.acao.justificativas),
    ], tom=tom))
    return saida


def corte(a: m.AnaliseAtivo, n_etapas: int) -> int:
    """Quantas etapas vêm antes do lugar do resumo dos relatórios por IA:
    logo depois da etapa de relatórios; sem ela, depois de todas."""
    chaves = [s.chave for s in a.secoes_externas]
    if "relatorios" not in chaves:
        return n_etapas
    # Depois das seções externas vêm só as etapas 12 e 13.
    return n_etapas - 2 - len(chaves) + chaves.index("relatorios") + 1


def questoes(a: m.AnaliseAtivo) -> list[dict]:
    """As quatro perguntas, cada uma com a sua resposta."""
    return [{"pergunta": r.pergunta, "resposta": r.resposta,
             "disponivel": r.estado == m.DISPONIVEL}
            for r in a.questoes.values()]


def referencia(ref: refm.ReferenciaModelo, ticker: str,
               col: web.Coletor) -> dict:
    """O ativo contra a carteira recomendada do Portfólio Global. Fora das
    13 etapas: é comparação, não etapa da decisão."""
    col.detalhe(refm.AVISO)
    if not ref.disponivel:
        return {"titulo": TITULO_REFERENCIA, "blocos": _indisponivel(
            "Referência do modelo", ref.motivo, "Não disponível.", col)}
    linha = ref.linha(ticker)
    if linha is None:
        return {"titulo": TITULO_REFERENCIA, "blocos": [web._paragrafos([
            f"{ticker} não foi identificado na carteira nem no modelo."])]}
    col.detalhe(f"Base dos pesos: {refm.ROTULO_BASE[ref.base]}")
    return {"titulo": TITULO_REFERENCIA, "blocos": [
        _frases([f"{linha.ticker} {refm.ROTULO_SITUACAO[linha.situacao]}."]),
        _grade([("Peso no modelo", _pct(linha.peso_modelo)),
                ("Peso real", _pct(linha.peso_real)),
                ("Real − modelo", web.pp(linha.diferenca))]),
    ]}


def _confronto_do_ativo(c: conf_.Confronto | None, ticker: str,
                        col: web.Coletor) -> tuple[dict | None, dict | None]:
    if c is None:
        return None, None
    divergencia = substituicao = None
    d = c.da_carteira(ticker)
    if d is not None:
        col.detalhe(refm.AVISO)
        divergencia = {
            "titulo": "Confronto com o modelo · " + d.ticker,
            "item": web._item_divergencia(
                d, f"Real {_pct(d.peso_real)} · modelo "
                   f"{_pct(d.peso_modelo)}")}
    x = c.substituicao_de(ticker)
    if x is not None:
        col.detalhe(refm.AVISO)
        substituicao = {"titulo": "Substituição sugerida · " + x.sai,
                        "item": web._item_substituicao(x)}
    return divergencia, substituicao


def fit_regras(a: m.AnaliseAtivo, ctx: m.ContextoInvestidor) -> dict:
    """O cartão "Portfolio Fit pelas regras da sua política"
    (``cartao_fit_regras``): nível, limites violados, a favor e contra."""
    fit = pf.fit_por_regras(a, ctx)
    return {"titulo": TITULO_FIT, "sub": SUB_FIT,
            "rotulo": pf.ROTULO_NIVEL[fit.nivel],
            "tom": _TOM_FIT.get(fit.nivel, "normal"),
            "bloqueios": list(fit.bloqueios),
            "a_favor": list(fit.a_favor), "contra": list(fit.contra),
            "vazio": pf.NAO_DISPONIVEL}


def aviso_cenario(ctx: m.ContextoInvestidor | None,
                  leitura: pf.Leitura | None = None) -> dict | None:
    """O ``aviso_cenario`` da tela: os sinais que os dados publicados
    levantaram contra o cenário e, com a leitura por LLM, a contradição que
    ela apontou. Só avisa."""
    from core.cenario.modelo import FRASE_REVISAO

    motivos = [s.texto for s in ctx.sinais_cenario] if ctx is not None else []
    if leitura is not None and leitura.revisao_cenario:
        motivos.append(FRASE_CENARIO_LLM)
    if not motivos:
        return None
    return {"frase": FRASE_REVISAO, "motivos": motivos, "nota": NOTA_CENARIO}


def _fit_do_ativo(a: m.AnaliseAtivo, ctx: m.ContextoInvestidor | None,
                  col: web.Coletor) -> dict | None:
    if ctx is None:
        return None
    try:
        return fit_regras(a, ctx)
    except Exception as exc:  # noqa: BLE001 - o fit não derruba a análise
        col.aviso(f"Portfolio Fit pelas regras: leitura falhou "
                  f"({type(exc).__name__})")
        return None


def resumo_relatorios(resumo: lr.Resumo) -> dict:
    """O cartão "10 · O que os relatórios mostram (IA)" em dados
    (``views/inteligencia_ativos_relatorios.cartao``). Puro: o que a tela
    leva a ``detalhe_tecnico`` vai em ``detalhes``."""
    tom = _TOM_RESUMO.get(resumo.status, "normal")
    out = {"titulo": TITULO_RELATORIOS_IA, "tom": tom,
           "rejeitado": resumo.status == lr.REJEITADA, "sintese": None,
           "grupos": [], "atencao": [], "lacunas": [], "validacao": None,
           "rodape": None, "detalhes": []}
    if out["rejeitado"]:
        out["sintese"] = "Resumo não gerado"
        out["detalhes"] = [f"Resumo dos relatórios rejeitado: {x}"
                           for x in resumo.problemas]
        return out
    out["sintese"] = resumo.sintese
    for p in resumo.pontos:
        if not out["grupos"] or out["grupos"][-1]["tema"] != p.tema:
            out["grupos"].append({"tema": p.tema, "rotulo": p.rotulo,
                                  "itens": []})
        out["grupos"][-1]["itens"].append(p.texto)
    out["atencao"] = list(resumo.atencao)
    out["lacunas"] = list(resumo.lacunas)
    validacao = ("Números conferidos com os trechos e o contexto enviado."
                 if resumo.status == lr.APROVADA else "Aceito com ressalvas.")
    if resumo.numeros_sem_ancora:
        validacao += (" Números que não estão no contexto: "
                      + ", ".join(resumo.numeros_sem_ancora) + ".")
    out["validacao"] = validacao
    out["rodape"] = RODAPE_RELATORIOS_IA
    out["detalhes"] = [f"Problema no resumo dos relatórios: {x}"
                       for x in resumo.problemas]
    if resumo.modelo:
        out["detalhes"].append(
            f"Modelo do resumo dos relatórios: {resumo.modelo}")
    return out


def _texto_fit(texto: str) -> dict:
    return {"texto": texto,
            "mudo": texto in (pf.NAO_DISPONIVEL, pf.NAO_CONCLUSIVO)}


def leitura_fit(leitura: pf.Leitura,
                ctx: m.ContextoInvestidor | None = None) -> dict:
    """Os cartões da leitura de Portfolio Fit por LLM em dados
    (``views/inteligencia_ativos_fit``: ``cartao_dimensoes``,
    ``cartao_conclusoes``, ``cartao_detalhes`` e ``cartao_validacao``), com o
    ``aviso_cenario`` que a leitura atualiza. Puro: o que a tela leva a
    ``detalhe_tecnico`` vai em ``detalhes``; as lacunas que a tela leva a
    ``aviso_lacuna`` vão em ``lacunas``, para a tela mostrar."""
    rejeitado = leitura.status == pf.REJEITADA
    tom = _TOM_STATUS_FIT.get(leitura.status, "normal")
    out: dict = {
        "titulo": TITULO_FIT_IA, "rejeitado": rejeitado,
        "dimensoes": None, "conclusoes": None, "leitura": None,
        "aviso_cenario": aviso_cenario(ctx, leitura),
        "detalhes": [],
    }
    if not rejeitado:
        out["dimensoes"] = {
            "titulo": "Três dimensões independentes",
            "sub": ("Não existe nota geral nem ranking: fundamentos, "
                    "valuation e adequação à carteira podem apontar para "
                    "lados diferentes."),
            "itens": [{"rotulo": d.rotulo, "nivel": d.rotulo_nivel,
                       "tom": _TOM_FIT.get(d.nivel, "normal"),
                       "fato": d.fato, "interpretacao": d.interpretacao}
                      for d in leitura.dimensoes]}
        out["conclusoes"] = {
            "titulo": "Conclusões",
            "sub": ("Cada linha separa o dado, a leitura dele, o que muda "
                    "para a sua carteira e o que considerar."),
            "colunas": ["Fato", "Interpretação", "Impacto na carteira",
                        "Ação a considerar"],
            "linhas": [[c.fato, c.interpretacao, c.impacto, c.acao]
                       for c in leitura.conclusoes],
            "vazio": pf.NAO_CONCLUSIVO}
        out["leitura"] = {
            "titulo": "Leitura completa",
            "tese": pf.TESE.get(leitura.tese, leitura.tese),
            "acao": leitura.rotulo_acao,
            "papeis": [m.PAPEIS.get(p, p) for p in leitura.papeis],
            "textos": [{"titulo": t, **_texto_fit(
                leitura.textos.get(c, pf.NAO_DISPONIVEL))}
                for c, t in TEXTOS_FIT_IA],
            "listas": [{"titulo": t, "tom": tl,
                        "itens": list(leitura.listas.get(c, ()))}
                       for c, t, tl in LISTAS_FIT_IA],
            "lacunas_dados": list(leitura.listas.get("data_gaps", ())),
            "vazio": pf.NAO_DISPONIVEL}
    out["validacao"] = {
        "titulo": "Validação da resposta",
        "rotulo": _ROTULO_STATUS_FIT.get(leitura.status, leitura.status),
        "tom": tom, "destaque": leitura.status != pf.APROVADA,
        "divergencia": ({"titulo": "Divergência com as regras",
                         **_texto_fit(leitura.divergencia_regras)}
                        if leitura.divergencia_regras else None),
        "numeros_sem_ancora": ({"titulo": TITULO_NUMEROS_SEM_ANCORA,
                                "itens": list(leitura.numeros_sem_ancora)}
                               if leitura.numeros_sem_ancora else None)}
    out["detalhes"] = (
        [f"Corrigido pelo validador: {x}" for x in leitura.correcoes]
        + [f"Problema na resposta da LLM: {x}" for x in leitura.problemas])
    if leitura.modelo:
        out["detalhes"].append(
            f"Modelo da leitura de Portfolio Fit: {leitura.modelo}")
    return out


def referencia_fit(ref: refm.ReferenciaModelo,
                   confronto: conf_.Confronto | None, ticker: str) -> dict:
    """O ``app_model_reference`` que a tela do Streamlit passa à leitura de
    Portfolio Fit: a referência do modelo e o confronto do ativo."""
    saida = dict(ref.para_llm(ticker))
    if confronto is not None:
        saida["confronto"] = confronto.para_llm(ticker)
    return saida


def versao_fit(a: m.AnaliseAtivo, ctx: m.ContextoInvestidor,
               referencia_modelo: dict) -> str:
    """A versão do contexto que a leitura de Portfolio Fit leria: o mesmo
    hash que a chave de sessão do Streamlit usa. A rota confere que a tela
    pediu a leitura do contexto que ainda vale."""
    texto = pf.contexto_json(
        pf.contexto(a, ctx, referencia_modelo=referencia_modelo))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _versao_fit_do_ativo(a: m.AnaliseAtivo, ref: refm.ReferenciaModelo,
                         confronto: conf_.Confronto | None,
                         ctx: m.ContextoInvestidor | None,
                         col: web.Coletor) -> str | None:
    """``versao_fit`` do ativo; sem contexto do investidor, ``None`` (a
    leitura por LLM não roda sem ele). Falha vira ``None`` e aviso: o botão
    some, a análise segue."""
    if ctx is None:
        return None
    try:
        return versao_fit(a, ctx,
                          referencia_fit(ref, confronto, a.ativo.ticker))
    except Exception as exc:  # noqa: BLE001 - a versão não derruba a análise
        col.aviso(f"Leitura de Portfolio Fit por LLM: contexto indisponível "
                  f"({type(exc).__name__})")
        return None


def ativo(a: m.AnaliseAtivo, ref: refm.ReferenciaModelo,
          confronto: conf_.Confronto | None,
          ctx: m.ContextoInvestidor | None = None, *,
          llm: bool = False) -> dict:
    """Tudo o que a análise detalhada mostra de um ativo, com os avisos e
    detalhes que a tela do Streamlit registraria ao escolhê-lo. ``llm`` diz
    se há provedor de LLM: sem ele, os botões do resumo dos relatórios e da
    leitura de Portfolio Fit somem e os avisos da tela entram na lista do
    ativo."""
    col = web.Coletor()
    t = a.ativo.ticker
    lista = etapas(a, col)
    rel = lr.relatorios_da_analise(a)
    tem_trechos = bool(rel is not None and rel.trechos)
    if tem_trechos and not llm:
        col.aviso(AVISO_SEM_PROVEDOR)
    if ctx is not None and not llm:
        col.aviso(AVISO_SEM_PROVEDOR_FIT)
    ref_ = referencia(ref, t, col)
    divergencia, substituicao = _confronto_do_ativo(confronto, t, col)
    return {
        "ticker": t,
        "rotulo": f"{t} · {a.ativo.nome}",
        "questoes": questoes(a),
        "etapas": lista,
        "corte": corte(a, len(lista)),
        "relatorios_ia": tem_trechos,
        "relatorios_versao": lr.versao(rel) if tem_trechos else None,
        "referencia": ref_,
        "divergencia": divergencia,
        "substituicao": substituicao,
        "fit_regras": _fit_do_ativo(a, ctx, col),
        "fit_versao": _versao_fit_do_ativo(a, ref, confronto, ctx, col),
        "avisos": list(col.avisos),
        "detalhes": list(col.detalhes),
        "_col": col,
    }


def analise_detalhada(analises: Iterable[m.AnaliseAtivo],
                      ref: refm.ReferenciaModelo,
                      confronto: conf_.Confronto | None,
                      ctx: m.ContextoInvestidor | None = None, *,
                      llm: bool = False,
                      aviso_ia: str | None = None) -> dict | None:
    """A análise detalhada de cada ativo da carteira, na ordem da tela.

    ``aviso_ia`` acompanha o botão do Portfolio Fit, a única leitura daqui que
    manda dado da carteira à IA."""
    ativos = []
    for a in analises:
        x = ativo(a, ref, confronto, ctx, llm=llm)
        x.pop("_col")
        ativos.append(x)
    if not ativos:
        return None
    return {"titulo": "🔎 Análise detalhada (13 etapas e Portfolio Fit)",
            "relatorios_ia": {
                "titulo": TITULO_RELATORIOS_IA, "botao": BOTAO_RELATORIOS_IA,
                "botao_de_novo": BOTAO_DE_NOVO_RELATORIOS_IA,
                "espera": ESPERA_RELATORIOS_IA, "disponivel": bool(llm),
                "indisponivel": INDISPONIVEL_RELATORIOS_IA},
            "fit_ia": {
                "titulo": TITULO_FIT_IA, "botao": BOTAO_FIT_IA,
                "botao_de_novo": BOTAO_DE_NOVO_FIT_IA,
                "espera": ESPERA_FIT_IA,
                "disponivel": bool(llm) and ctx is not None,
                "aviso_ia": aviso_ia if llm and ctx is not None else None,
                "indisponivel": INDISPONIVEL_FIT_IA},
            "aviso_cenario": aviso_cenario(ctx),
            "ativos": ativos}
