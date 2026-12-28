"""Inteligência dos Ativos em dados simples, para a tela da web.

A página resumida do Streamlit (``views/inteligencia_ativos_resumida.py``)
monta HTML. A web recebe o mesmo conteúdo em dicts: os mesmos textos, na
mesma ordem, em "cartões" feitos de blocos tipados (título, parágrafos,
lista, manchetes, métricas...). A tela da web só desenha os blocos.

Tudo aqui é puro e só lê: nada grava, nada chama LLM, nenhuma função de
lacuna é chamada. O que a tela do Streamlit levaria a ``aviso_lacuna`` ou
``detalhe_tecnico`` entra nas listas ``avisos`` e ``detalhes`` do
``Coletor``. Os testes de ouro (``tests/test_inteligencia_ativos_tela_web.py``)
conferem cada texto contra o HTML da tela do Streamlit.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Any

from core import inteligencia_ativos_visual as vis
from core.estrategia import politica as pol
from core.estrategia import portao
from core.inteligencia_ativos import avaliacao as av_
from core.inteligencia_ativos import calculos as calc
from core.inteligencia_ativos import confronto_modelo as conf_
from core.inteligencia_ativos import destaques_relatorios as dr
from core.inteligencia_ativos import linguagem_simples as ls
from core.inteligencia_ativos import modelos as m
from core.inteligencia_ativos import painel as pn
from core.inteligencia_ativos import referencia_modelo as refm
from core.inteligencia_ativos import resumida as rs
from core.utils import fmt_moeda

# -- textos fixos (iguais aos da tela do Streamlit; o teste de ouro confere) --

TITULO_CENARIO = "🌎 Como está a economia agora"
TITULO_INVESTIGAR = "Vale conferir"
TITULO_ALERTAS = "Alertas para investigar (não são ordens de compra ou venda)"
AVISO_AVALIACAO = ("Avaliação por regras sobre os dados do app, não "
                   "recomendação. O momento de preço descreve o passado "
                   "recente e não promete o próximo ano.")
ROTULOS_POSICAO = ("Quanto pesa hoje", "Tamanho ideal", "O que fazer",
                   "Certeza")
ICONE_GRUPO = {rs.RESERVA: "🛟", rs.RENDA_FIXA: "🏦", rs.ACOES: "📈",
               rs.FIIS: "🏢", rs.EXTERIOR: "🌎", rs.OUTROS: "📦"}

SEM_ATIVOS = "Nenhum ativo na carteira para analisar."
ESTRATEGIA_MUDOU = "Sua estratégia mudou de situação. Recarregue a página."
ESTRATEGIA_ILEGIVEL_INFO = ("Não foi possível ler sua estratégia de "
                            "investimentos agora. A análise dos ativos "
                            "depende dela; tente de novo em instantes.")
ESTRATEGIA_ILEGIVEL_AVISO = ("Estratégia de investimentos ilegível (tabela "
                             "da estratégia, migration 076)")

# Leitura da dimensão → tom do valor (o mapa de cores da tela do Streamlit,
# em nomes que a web pinta).
TOM_LEITURA = {
    av_.FORTE: "bom", av_.BARATO: "bom", av_.POSITIVO: "bom",
    av_.ADEQUADA: "normal", av_.JUSTO: "normal", av_.NEUTRO: "normal",
    av_.MISTO: "atencao", av_.CARO: "atencao",
    av_.FRAGIL: "ruim", av_.NEGATIVO: "ruim",
    av_.INSUFICIENTE: "mudo", av_.SEM_LEITURA: "mudo",
}
_TOM_SINAL = {1: "bom", -1: "ruim", 0: "mudo"}
_SIMBOLO_SINAL = {1: "+", -1: "−", 0: "·"}
SETA_TENDENCIA = {"alta": "▲ subindo", "queda": "▼ caindo",
                  "estavel": "● estável", "incerta": "? sem direção clara"}
_ROTULO_PESO = ("A favor", "Contra")
MACRO_DIVERGENTE = ("O dado mais novo difere do registrado no seu cenário; "
                    "vale revisar.")


class Coletor:
    """Avisos e detalhes técnicos da página, sem repetição."""

    def __init__(self) -> None:
        self.avisos: list[str] = []
        self.detalhes: list[str] = []
        # Os textos sem o prefixo do ativo, para o teste de ouro comparar
        # com o que a tela do Streamlit registra.
        self.avisos_crus: list[str] = []
        self.detalhes_crus: list[str] = []

    @staticmethod
    def _com_entidade(texto: str, entidade: str | None) -> str:
        return f"{entidade}: {texto}" if entidade else texto

    def aviso(self, texto: str, entidade: str | None = None) -> None:
        t = self._com_entidade(texto, entidade)
        if t not in self.avisos:
            self.avisos.append(t)
            self.avisos_crus.append(texto)

    def detalhe(self, texto: str, entidade: str | None = None) -> None:
        t = self._com_entidade(texto, entidade)
        if t not in self.detalhes:
            self.detalhes.append(t)
            self.detalhes_crus.append(texto)


# -- formatação (as mesmas regras da tela do Streamlit) -----------------------

def pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.1f}%".replace(".", ",")


def moeda(x: float | None, cod: str = "BRL") -> str:
    if x is None:
        return "—"
    return fmt_moeda(x) if cod == "BRL" else f"{cod} {x:,.2f}"


def url_segura(url: str | None) -> str | None:
    """Só http(s) vira link; o resto sai como texto."""
    if url and url.lower().startswith(("http://", "https://")):
        return url
    return None


# -- blocos e cartões ---------------------------------------------------------

def _titulo(texto: str) -> dict:
    return {"tipo": "titulo", "texto": texto}


def _paragrafos(frases: Iterable[str | None], lead: bool = False) -> dict:
    return {"tipo": "paragrafos", "itens": [f for f in frases if f],
            "lead": lead}


def _lista(itens: Iterable[str | None]) -> dict:
    return {"tipo": "lista", "itens": [x for x in itens if x]}


def _nota(texto: str) -> dict:
    return {"tipo": "nota", "texto": texto}


def _vazio(texto: str) -> dict:
    return {"tipo": "vazio", "texto": texto}


def _cartao(blocos: list[dict], aviso: bool = False) -> dict:
    return {"aviso": aviso, "blocos": blocos}


# -- cabeçalho de grupo e títulos --------------------------------------------

def texto_meta_grupo(b: rs.Bloco, meta_reserva: str | None = None) -> str:
    """A linha de meta do grupo ("sua meta para esta classe: 20,0%")."""
    alvo = ""
    if b.alvo_classe is not None:
        if b.chave == rs.RESERVA:
            alvo = (f"entra na meta da renda fixa (meta "
                    f"{pct(b.alvo_classe)}; hoje {pct(b.peso_classe)})")
        elif b.chave == rs.RENDA_FIXA:
            alvo = (f"meta da renda fixa, com a reserva: "
                    f"{pct(b.alvo_classe)}; hoje {pct(b.peso_classe)}")
        else:
            alvo = f"sua meta para esta classe: {pct(b.alvo_classe)}"
    return " · ".join(x for x in (alvo, meta_reserva or "") if x)


def _parte_do_grupo(valor: float | None, total: float | None) -> float | None:
    if valor is None or not total or total <= 0:
        return None
    return max(0.0, min(100.0, valor / total * 100))


def titulos_do_grupo(b: rs.Bloco) -> list[dict]:
    """Reserva e renda fixa: um item por título. A parte do grupo só sai
    quando todos os títulos têm valor (a mesma regra da tela do Streamlit,
    revisão do #746)."""
    total = (b.valor if all(ln.valor is not None for ln in b.linhas)
             else None)
    saida = []
    for ln in b.linhas:
        parte = _parte_do_grupo(ln.valor, total)
        saida.append({
            "ticker": ln.ticker, "nome": ln.nome or None,
            "peso": pct(ln.peso), "valor": moeda(ln.valor, ln.moeda),
            "parte": None if parte is None else round(parte, 1),
            "parte_texto": None if parte is None else f"{pct(parte)} do grupo",
        })
    return saida


# -- a caixa de cada ativo ----------------------------------------------------

def rotulo_ativo(a: m.AnaliseAtivo, sugerido: rs.AlvoSugerido | None,
                 d: rs.Decisao) -> str:
    alvo = rs.alvo_do_ativo(a, sugerido)
    peso = f"pesa {pct(a.ativo.peso_atual)}"
    if alvo is not None:
        peso += f" (ideal {pct(alvo)})"
    return f"{a.ativo.ticker} · {peso} · {d.rotulo}"


def posicao(a: m.AnaliseAtivo, sugerido: rs.AlvoSugerido | None,
            d: rs.Decisao, cv: ls.Conversa) -> list[dict]:
    devido = rs.peso_devido(a, sugerido)
    hoje, ideal, fazer, certeza = ROTULOS_POSICAO
    return [
        {"rotulo": hoje, "valor": pct(a.ativo.peso_atual),
         "detalhe": moeda(a.ativo.valor_mercado, a.ativo.moeda),
         "acao": False},
        {"rotulo": ideal, "valor": devido.valor, "detalhe": cv.devida_curta,
         "acao": False},
        {"rotulo": fazer, "valor": d.rotulo, "detalhe": cv.acao_curta,
         "acao": True},
        {"rotulo": certeza, "valor": ls.CERTEZA[d.conviccao],
         "detalhe": cv.certeza_curta, "acao": False},
    ]


def _pesos(itens: Iterable[str]) -> dict:
    saida = []
    for x in itens:
        rot, _, resto = x.partition(": ")
        if rot in _ROTULO_PESO and resto:
            saida.append({"rotulo": rot, "texto": resto})
        elif x:
            saida.append({"rotulo": None, "texto": x})
    return {"tipo": "pesos", "itens": saida}


def cartoes_conversa(cv: ls.Conversa) -> list[dict]:
    blocos = [_titulo("Por quê"), _paragrafos(cv.porque, lead=True)]
    if cv.leituras:
        blocos += [_titulo("O que eu vi"), {"tipo": "leituras", "itens": [
            {"rotulo": lt.rotulo, "leitura": lt.leitura.capitalize(),
             "tom": _TOM_SINAL.get(lt.tom, "mudo"),
             "frases": [f for f in lt.frases if f]}
            for lt in cv.leituras]}]
    if cv.pratica:
        blocos += [_titulo("Na prática"), _lista(cv.pratica)]
    if cv.pesos:
        blocos += [_titulo("A favor e contra"), _pesos(cv.pesos)]
    if cv.mudaria:
        blocos += [_titulo("O que mudaria a sugestão"), _lista(cv.mudaria)]
    saida = [_cartao(blocos)]
    if cv.investigar:
        saida.append(_cartao([_titulo(TITULO_INVESTIGAR),
                              _lista(cv.investigar)], aviso=True))
    return saida


def cartao_recomendacao(d: rs.Decisao) -> dict:
    blocos = [_titulo("Justificativa"), _lista(d.justificativas)]
    momento = d.momento.linha() if d.momento is not None else None
    if momento:
        blocos += [_titulo("Momento: o ativo está em queda"),
                   _lista((momento.removeprefix("Momento: "),))]
    if d.proporcao:
        venda = [f"Vender cerca de {d.proporcao * 100:.0f}% da posição."]
        if d.custos is not None:
            venda += list(d.custos.linhas)
        blocos += [_titulo("Proporção e custo estimado da venda"),
                   _lista(venda)]
    if d.substituto is not None:
        blocos += [_titulo("Substituto comparado"),
                   _lista((d.substituto.resumo + ".",))]
    for titulo, itens in (("Condições que mudariam a recomendação",
                           d.condicoes),
                          ("Dados ausentes e limitações", d.limitacoes),
                          ("Contexto: cenário, noticiário e valorização",
                           tuple(x for x in d.contexto if x != momento))):
        if itens:
            blocos += [_titulo(titulo), _lista(itens)]
    return _cartao(blocos)


def _rotulo_alerta(al: av_.Alerta) -> str:
    if not al.critico:
        return "Alerta"
    if al.noticia:
        return "Alerta eliminatório no noticiário (a confirmar)"
    return "Alerta eliminatório"


def cartao_avaliacao(av: av_.Avaliacao, col: Coletor,
                     entidade: str | None = None) -> dict:
    col.detalhe(f"Régua setorial: {av.rotulo_perfil}", entidade)
    col.detalhe(av_.AVISO)
    dimensoes = []
    for dm in av.dimensoes:
        if dm.nota:
            col.detalhe(f"{dm.rotulo}: {dm.nota}", entidade)
        dimensoes.append({
            "rotulo": dm.rotulo, "leitura": dm.rotulo_leitura,
            "tom": TOM_LEITURA.get(dm.leitura, "normal"),
            "contagem": (f"{dm.favoraveis} a favor · {dm.desfavoraveis} contra"
                         if dm.criterios else None),
            "criterios": [{"sinal": _SIMBOLO_SINAL.get(c.sinal, "·"),
                           "tom": _TOM_SINAL.get(c.sinal, "mudo"),
                           "texto": c.texto} for c in dm.criterios],
        })
    blocos = [_titulo("Avaliação do ativo")]
    if av.alertas:
        blocos.append({"tipo": "alertas", "itens": [
            {"rotulo": _rotulo_alerta(al), "texto": al.texto,
             "critico": bool(al.critico)} for al in av.alertas]})
    blocos += [{"tipo": "dimensoes", "itens": dimensoes},
               _nota(AVISO_AVALIACAO)]
    return _cartao(blocos)


def cartoes_tecnicos(d: rs.Decisao, av: av_.Avaliacao, col: Coletor,
                     entidade: str | None = None) -> list[dict]:
    """O que a tela do Streamlit recolhe em "Ver a análise técnica completa"."""
    saida = []
    if d.motivo:
        saida.append(_cartao([_paragrafos((d.motivo,))]))
    if d.alertas:
        saida.append(_cartao([_titulo(TITULO_ALERTAS), _lista(d.alertas)],
                             aviso=True))
    saida.append(cartao_recomendacao(d))
    saida.append(cartao_avaliacao(av, col, entidade))
    return saida


def cartao_substitutos(a: m.AnaliseAtivo, subs) -> dict:
    blocos = [_titulo("Se vender, por qual trocar?")]
    if not subs:
        blocos.append(_vazio(
            "Não achamos outra empresa do mesmo setor, fora da sua "
            "carteira, para comparar. Quando há poucas, a comparação junta "
            "setores diferentes, e trocar de setor não é sugerido."))
    else:
        trocas = []
        for p in subs:
            t = ls.trocar_por(a, p)
            trocas.append({"ticker": t.ticker, "nome": t.nome,
                           "apresentacao": t.apresentacao,
                           "vantagens": list(t.vantagens),
                           "desvantagens": list(t.desvantagens),
                           "conclusao": t.conclusao})
        blocos.append({"tipo": "trocas", "itens": trocas})
    blocos.append(_nota(rs.AVISO_SUBSTITUTO))
    return _cartao(blocos)


def _metrica(mt: rs.MetricaPares, comparar: bool) -> dict:
    return {
        "rotulo": ls.rotulo_metrica(mt.chave, mt.rotulo),
        "o_que_mede": ls.O_QUE_MEDE.get(mt.chave),
        "leitura": mt.leitura,
        "texto_ativo": mt.texto_ativo,
        "posicao": (ls.ROTULO_POSICAO_SIMPLES.get(mt.posicao, "")
                    .replace("do setor", "dos pares") if comparar else ""),
        "referencia": mt.referencia or None,
        "pontos": ([{"ticker": pt.ticker, "texto": pt.texto,
                     "posicao": round(pt.posicao, 1),
                     "eh_ativo": bool(pt.eh_ativo)}
                    for pt in sorted(mt.pontos, key=lambda x: x.eh_ativo)]
                   if comparar else []),
        "mediana_pos": (round(mt.mediana_pos, 1)
                        if comparar and mt.mediana_pos is not None else None),
        "tipico": (f"Típico dos pares: {mt.texto_mediana} (entre "
                   f"{mt.n_pares} {'empresa' if mt.n_pares == 1 else 'empresas'})"
                   if comparar and mt.n_pares else None),
        "pares": " · ".join(f"{pt.ticker} {pt.texto}"
                            for pt in mt.pontos if not pt.eh_ativo) or None,
    }


def cartao_pares(t: rs.TabelaPares, col: Coletor,
                 entidade: str | None = None) -> dict:
    titulo = "Como se compara com empresas parecidas"
    if not t.linhas:
        col.aviso(f"Comparação com o segmento: {t.motivo or 'sem dado'}",
                  entidade)
        return _cartao([_titulo(titulo), _vazio(
            t.motivo or "Comparação indisponível no momento.")])
    tem_pares = t.n_grupo > 0
    if not tem_pares:
        col.aviso(f"Comparação com o segmento: {t.motivo or 'sem dado'}",
                  entidade)
        titulo = "Indicadores do ativo"
    setor = f" · {t.setor}" if t.setor else ""
    if t.ampliado:
        setor += " · grupo ampliado"
    blocos = [_titulo(f"{titulo}{setor}"), {
        "tipo": "legenda",
        "itens": [{"ticker": tk, "nome": nome, "ativo": i == 0}
                  for i, (tk, nome) in enumerate(t.nomes)],
        "tipico": ls.TIPICO if tem_pares else None,
    }]
    if t.referencia:
        blocos.append(_nota(t.referencia))
    if not tem_pares and t.motivo:
        blocos.append(_nota(t.motivo))
    blocos.append({"tipo": "metricas", "comparar": tem_pares,
                   "itens": [_metrica(mt, tem_pares) for mt in t.metricas]})
    return _cartao(blocos)


def cartao_papel(a: m.AnaliseAtivo) -> dict:
    papel = a.papel_principal.rotulo if a.papel_principal else "—"
    outros = [p.rotulo for p in a.papeis
              if a.papel_principal is None
              or p.codigo != a.papel_principal.codigo]
    itens = [{"rotulo": "Função na carteira:", "texto": papel,
              "extra": f"(também: {', '.join(outros)})" if outros else None}]
    tese = a.tese
    if tese.por_que_esta_na_carteira:
        itens.append({"rotulo": "O motivo:",
                      "texto": tese.por_que_esta_na_carteira, "extra": None})
    if tese.alinhamento:
        itens.append({"rotulo": "Combina com a sua estratégia?",
                      "texto": tese.alinhamento, "extra": None})
    return _cartao([_titulo("Por que você tem este ativo"),
                    {"tipo": "rotulados", "itens": itens}])


def _manchete(i) -> dict:
    origem = f"{i.ticker} · " if getattr(i, "ticker", None) else ""
    return {"meta": f"{origem}{rs.inf._data_br(i.date)} · {i.source or '—'}",
            "titulo": i.headline, "url": url_segura(i.url)}


def _manchete_cenario(i: rs.ItemCenario) -> dict:
    pais = f" · {i.pais}" if i.pais else ""
    return {"meta": (f"{i.tema.capitalize()}{pais} · {i.data} · "
                     f"{i.veiculo or '—'}"),
            "titulo": i.titulo, "url": url_segura(i.url)}


def cartao_noticias(a: m.AnaliseAtivo, col: Coletor,
                    gerais: tuple[list[dict], str] | None = None) -> dict:
    tk = str(a.ativo.ticker)
    itens, motivo = rs.noticias(a)
    blocos = [_titulo("Notícias")]
    if itens:
        blocos.append({"tipo": "manchetes",
                       "itens": [_manchete(i) for i in itens]})
    else:
        col.aviso(f"Notícias do ativo: {motivo or 'sem notícias'}", tk)
        blocos.append(_vazio("Nenhuma notícia disponível para este ativo."))
    setor, rotulo = rs.noticias_setor(a)
    if setor:
        from core.inteligencia_ativos.secoes import ROTULO_POSICOES_ETF
        blocos += [
            _titulo("Como está o setor" + (f" · {rotulo}" if rotulo else "")),
            {"tipo": "manchetes", "itens": [_manchete(i) for i in setor]},
            _nota("Notícias das maiores posições do fundo, não do fundo."
                  if str(rotulo or "").startswith(ROTULO_POSICOES_ETF) else
                  "Notícias de outras empresas do mesmo setor, não desta."),
        ]
    if gerais is not None and rs.precisa_noticiario_geral(a):
        brutos, origem = gerais
        falta = max(rs.N_NOTICIAS - len(itens) - len(setor), 1)
        cenario = rs.noticias_cenario(a, brutos, falta)
        temas = rs.temas_do_ativo(a.ativo.classe_politica)
        blocos.append(_titulo("Economia e política"))
        if cenario:
            blocos.append({"tipo": "manchetes",
                           "itens": [_manchete_cenario(i) for i in cenario]})
        else:
            blocos.append(_vazio("Nenhuma manchete de juros, inflação, "
                                 "câmbio, fiscal ou política no período."))
        col.detalhe("Notícias do cenário"
                    + (f" escolhidas por {temas}" if temas else "")
                    + (f"; fonte: {origem}" if origem else ""), tk)
        blocos.append(_nota("Fatos do país que mexem com este ativo."))
    elif not itens and not setor:
        col.aviso("Cenário econômico e político indisponível", tk)
    return _cartao(blocos)


def cartao_relatorios(a: m.AnaliseAtivo, col: Coletor,
                      destaques: tuple[dr.Destaque, ...] = ()) -> dict:
    tk = str(a.ativo.ticker)
    docs, motivo = rs.relatorios(a)
    blocos = [_titulo("O que a empresa divulgou")]
    if destaques:
        blocos.append({"tipo": "documentos", "itens": [
            {"meta": f"{rs.inf._data_br(d.data)} · {d.tipo}",
             "titulo": d.titulo, "frases": [f for f in d.frases if f]}
            for d in destaques]})
    restantes = [d for d in docs
                 if not any(dr.mesmo_documento(d.titulo, d.reference_date, x)
                            for x in destaques)]
    if restantes:
        blocos += [
            _titulo("Outros documentos recentes" if destaques
                    else "Documentos recentes"),
            {"tipo": "documentos", "itens": [
                {"meta": (f"{rs.inf._data_br(d.reference_date)} · "
                          f"{d.rotulo or ''}"),
                 "titulo": d.titulo or "", "frases": []}
                for d in restantes]},
        ]
        col.aviso("Relatórios: documentos recentes ainda sem texto extraído "
                  "no acervo", tk)
    if not destaques and not restantes:
        col.aviso(f"Relatórios: {motivo or rs.inf.NAO_DISPONIVEL}", tk)
        blocos.append(_vazio("Nenhum relatório disponível para este ativo."))
    blocos.append(_nota(
        "Trechos copiados dos documentos oficiais da empresa. O que isso "
        "muda na sua decisão está na análise completa." if destaques else
        "Os pontos principais aparecem aqui quando o texto dos documentos "
        "estiver disponível."))
    return _cartao(blocos)


def cartao_macro(mc: rs.Macro, col: Coletor,
                 entidade: str | None = None) -> dict:
    nomes = [ls.ROTULO_CENARIO.get(k, k) for k in mc.chaves] or list(mc.canais)
    blocos = [_titulo("O que da economia mexe com este ativo"),
              {"tipo": "rotulados", "itens": [{
                  "rotulo": "O que mais mexe com este tipo de investimento:",
                  "texto": ", ".join(nomes) or "—", "extra": None}]}]
    if mc.sem_cenario:
        col.aviso("Macro: as séries do banco não puderam ser lidas", entidade)
        blocos.append(_vazio("Os dados da economia estão indisponíveis no "
                             "momento."))
    elif mc.itens:
        blocos.append({"tipo": "macro", "itens": [
            {"rotulo": ls.ROTULO_CENARIO.get(k, k),
             "tendencia": ls.TENDENCIA_SIMPLES.get(direcao or "") or None,
             "valor": ls.valor_simples(v),
             "destaque": vis.destaque_cenario(k, v),
             "porque": (f"Por que importa: {ls.por_que_pesa(mc.classe, k)}"
                        if ls.por_que_pesa(mc.classe, k) else None),
             "divergente": (MACRO_DIVERGENTE if k in mc.sinais_chaves
                            else None)}
            for k, v, direcao in mc.itens]})
    elif mc.premissas:
        blocos.append(_lista(mc.premissas))
    else:
        col.aviso("Macro: sem dado para as variáveis desta classe", entidade)
        blocos.append(_vazio("Os dados da economia estão indisponíveis no "
                             "momento."))
    com_item = {k for k, _, _ in mc.itens}
    soltos = [s for i, s in enumerate(mc.sinais)
              if i >= len(mc.sinais_chaves)
              or mc.sinais_chaves[i] not in com_item]
    if soltos:
        blocos.append({"tipo": "alertas", "itens": [
            {"rotulo": None, "texto": s, "critico": False} for s in soltos]})
    # A web não roda o Portfolio Fit (LLM): o impacto fica sempre de fora.
    blocos.append(_nota("O efeito disso neste ativo em particular é lido na "
                        "análise completa."))
    return _cartao(blocos)


def cartao_cenario(linhas: tuple[rs.LinhaCenario, ...], col: Coletor) -> dict:
    if not linhas or not any(ln.valor for ln in linhas):
        col.aviso("Cenário econômico: as séries macro do banco não puderam "
                  "ser lidas")
        return _cartao([_titulo(TITULO_CENARIO), _vazio(
            "Os dados da economia estão indisponíveis no momento.")])
    col.detalhe("Cenário lido pelo programa das séries do banco (Selic, "
                "IPCA, curva do Tesouro, dólar, juros e crédito nos EUA). "
                "Commodities e risco geopolítico não têm série: as LLMs os "
                "leem nas notícias.")
    itens = []
    for ln in linhas:
        rot = ls.ROTULO_CENARIO.get(ln.chave, ln.rotulo)
        if ln.valor:
            tend = ln.tendencia if ln.tendencia in SETA_TENDENCIA else "incerta"
            col.detalhe(f"{ln.rotulo}: {ln.fonte}"
                        + (f" · {ln.referencia}" if ln.referencia else ""),
                        ln.rotulo)
            itens.append({"rotulo": rot,
                          "o_que_e": ls.O_QUE_E.get(ln.chave, "") or None,
                          "valor": ls.valor_simples(ln.valor),
                          "destaque": vis.destaque_cenario(ln.chave, ln.valor),
                          "tendencia": tend,
                          "seta": SETA_TENDENCIA[tend]})
        else:
            col.aviso(f"Cenário econômico — {ln.rotulo}: sem dado "
                      f"({ln.fonte or 'ausente'})", ln.rotulo)
            itens.append({"rotulo": rot, "o_que_e": None, "valor": None,
                          "destaque": None,
                          "tendencia": None, "seta": None})
    return _cartao([_titulo(TITULO_CENARIO), {"tipo": "cenario",
                                              "itens": itens},
                    _nota("A direção (subindo, caindo) é calculada pelos "
                          "números, não é opinião de ninguém.")])


def ativo(a: m.AnaliseAtivo, sugerido: rs.AlvoSugerido | None,
          na_carteira: frozenset[str], ctx: m.ContextoInvestidor,
          col: Coletor, *,
          gerais: Callable[[], tuple[list[dict], str]] | None = None,
          destaques: Callable[[str], tuple[dr.Destaque, ...]] | None = None
          ) -> dict:
    """Um ativo inteiro. Os textos são os da tela do Streamlit; ``visual``
    leva os números para os gráficos da web, e o ``id`` de cada cartão diz a
    ela qual painel é qual. O motivo e a prática saem do primeiro cartão
    porque a web os mostra fora dele (``visual``)."""
    tk = str(a.ativo.ticker)
    av = av_.avaliar(a)
    d = rs.decisao(a, sugerido, av, na_carteira=na_carteira, ctx=ctx)
    cv = ls.conversar(a, d, sugerido)
    conversa, *investigar = cartoes_conversa(replace(cv, pratica=()))
    conversa["blocos"] = conversa["blocos"][2:]   # sem o título e o "Por quê"
    cartoes = [{**conversa, "id": "explicacao"}] if conversa["blocos"] else []
    cartoes += [{**c, "id": "conferir"} for c in investigar]

    def junta(id_: str, c: dict) -> None:
        cartoes.append({**c, "id": id_})
    if d.codigo in (rs.VENDER, rs.SUBSTITUIR):
        junta("trocas", cartao_substitutos(a, rs.substitutos(a, na_carteira)))
    junta("pares", cartao_pares(rs.tabela_pares(a), col, tk))
    junta("papel", cartao_papel(a))
    g = (gerais() if gerais is not None and rs.precisa_noticiario_geral(a)
         else None)
    junta("noticias", cartao_noticias(a, col, g))
    junta("relatorios", cartao_relatorios(
        a, col, destaques(tk) if destaques is not None else ()))
    junta("macro", cartao_macro(rs.macro(a, ctx), col, tk))
    return {
        "ticker": tk,
        "nome": a.ativo.nome or None,
        "rotulo": rotulo_ativo(a, sugerido, d),
        "decisao": d.codigo,
        "decisao_rotulo": d.rotulo,
        "posicao": posicao(a, sugerido, d, cv),
        "visual": vis.ativo(a, sugerido, d, av, cv),
        "cartoes": cartoes,
        "tecnico": cartoes_tecnicos(d, av, col, tk),
    }


def resumida(analises, ctx: m.ContextoInvestidor, politica: dict | None,
             col: Coletor, *,
             gerais: Callable[[], tuple[list[dict], str]] | None = None,
             destaques: Callable[[str], tuple[dr.Destaque, ...]] | None = None
             ) -> dict:
    """A página resumida: o cenário e os grupos com os ativos."""
    na_carteira = frozenset(a.ativo.ticker for a in analises)
    cache_gerais: list = []

    def _gerais():
        if not cache_gerais:
            cache_gerais.append(gerais())
        return cache_gerais[0]

    grupos = []
    blocos = rs.blocos(analises, ctx)
    for b in blocos:
        meta = rs.meta_reserva(politica) if b.chave == rs.RESERVA else None
        em_lista = b.chave in rs.GRUPOS_EM_LISTA
        grupos.append({
            "chave": b.chave, "rotulo": b.rotulo,
            "icone": ICONE_GRUPO.get(b.chave, ""),
            "valor": moeda(b.valor), "peso": pct(b.peso),
            "meta": texto_meta_grupo(b, meta) or None,
            "lista": em_lista,
            "titulos": titulos_do_grupo(b) if em_lista else [],
            "vazio": ("Nenhum título neste grupo."
                      if em_lista and not b.linhas else None),
            "ativos": ([] if em_lista else [
                ativo(a, b.alvos.get(a.ativo.ticker), na_carteira, ctx, col,
                      gerais=_gerais if gerais is not None else None,
                      destaques=destaques)
                for a in b.analises]),
        })
    return {"cenario": cartao_cenario(rs.cenario_atual(ctx.cenario), col),
            "panorama": [{**ln, "peso_texto": pct(ln["peso"]),
                          "reserva_texto": (None if ln["reserva"] is None
                                            else pct(ln["reserva"])),
                          "alvo_texto": (None if ln["alvo"] is None
                                         else pct(ln["alvo"]))}
                         for ln in vis.panorama(blocos)],
            "grupos": grupos}


# -- confronto com o Portfólio Global (etapa 4g2) ----------------------------
# Mesmos textos de ``views.inteligencia_ativos.cartao_confronto``,
# ``cartao_divergencias``, ``cartao_candidatos`` e ``cartao_substituicoes``.

CONFRONTO_TITULO_SECAO = "🌐 Sua carteira × Portfólio Global"
CONFRONTO_TITULO = "Sua carteira × carteira recomendada do Portfólio Global"
CONFRONTO_NOTA_QUALIDADE = (
    "Qualidade de 1 (frágil) a 3 (forte), média ponderada pelo peso, "
    "medida com a mesma régua da Inteligência nos dois lados; a "
    "cobertura é a parte do peso que tem essa leitura. Aderência é a "
    "parte da base que já está em ativos do modelo, até o peso do modelo.")
CONFRONTO_NOTA_TROCA = (
    "Troca só dentro do mesmo segmento, pela régua do \"Se vender, por "
    "qual trocar?\": melhor na qualidade e, somando os indicadores de "
    "cada grupo, não pior no preço nem no risco. O substituto vem do "
    "Portfólio Global ou, sem equivalente lá, dos pares do ativo fora da "
    "carteira (esses, só pelas métricas publicadas). A troca só vende "
    "quando a Inteligência já indica vender, substituir ou reduzir.")
_TOM_CONCLUSAO = {
    conf_.MUDAR: "atencao", conf_.PERMANECER: "info", conf_.INCLUIR: "bom",
    conf_.NAO_INCLUIR: "mudo", conf_.SEM_AVALIACAO: "mudo",
}
_TOM_SUBSTITUICAO = {conf_.TROCA: "atencao", conf_.TROCA_GRADUAL: "info"}


def pp(x: float | None) -> str:
    """Diferença em pontos percentuais, com sinal (regra da tela)."""
    return "—" if x is None else f"{x:+.1f} pp".replace(".", ",")


def tom_nota(nota: float | None) -> str:
    """Mesmas faixas de ``conf_.rotulo_nota``: forte, adequada, frágil."""
    if nota is None:
        return "mudo"
    if nota >= 2.5:
        return "bom"
    if nota >= 1.5:
        return "info"
    return "atencao"


def _qualidade(q: conf_.QualidadeLado) -> dict:
    if q.nota is None:
        return {"rotulo": "sem leitura", "nota": None, "tom": "mudo"}
    return {"rotulo": q.rotulo, "nota": f"{q.nota:.1f}".replace(".", ","),
            "tom": tom_nota(q.nota)}


def _chip(conclusao: str) -> dict:
    return {"rotulo": conf_.ROTULO_CONCLUSAO[conclusao],
            "tom": _TOM_CONCLUSAO[conclusao]}


def _item_divergencia(d: conf_.Divergencia, pesos: str) -> dict:
    return {"ticker": d.ticker, "entra": None, "nome": d.nome,
            "chip": _chip(d.conclusao), "pesos": pesos, "texto": d.texto,
            "motivos": list(d.motivos or ())}


def _item_substituicao(x: conf_.Substituicao) -> dict:
    entra = (f"{pct(x.peso_modelo_entra)} no modelo"
             if x.origem == conf_.MODELO else "par do segmento, fora do modelo")
    return {"ticker": x.sai, "entra": x.entra, "nome": x.nome_entra,
            "chip": {"rotulo": x.rotulo_modo,
                     "tom": _TOM_SUBSTITUICAO[x.modo]},
            "pesos": (f"Sai {x.sai}: {pct(x.peso_real_sai)} da base · entra "
                      f"{x.entra}: {entra} · mesmo segmento"),
            "texto": x.texto, "motivos": list(x.motivos or ())}


def _item_sem_substituto(x: conf_.SemSubstituto) -> dict:
    return {"ticker": x.sai, "entra": None, "nome": x.nome_sai,
            "chip": _chip(conf_.SEM_AVALIACAO), "pesos": None,
            "texto": x.texto, "motivos": list(x.alternativas or ())}


def divergencias_confronto(c: conf_.Confronto) -> dict:
    n = len(c.divergencias)
    return {
        "titulo": f"⚖️ Divergências de peso e o porquê ({n})",
        "aberta": False,
        "vazio": (None if c.divergencias else
                  "Nenhum ativo da sua carteira diverge do modelo em "
                  f"{conf_.LIMIAR_ATIVO_PP:.0f} pp ou mais."),
        "itens": [_item_divergencia(
            d, f"Real {pct(d.peso_real)} · modelo {pct(d.peso_modelo)} · "
               f"real − modelo {pp(d.diferenca)}") for d in c.divergencias],
        "subtitulo": None, "itens_extra": [], "notas": [],
    }


def substituicoes_confronto(c: conf_.Confronto) -> dict:
    n = len(c.substituicoes)
    vazio = not c.substituicoes and not c.sem_substituto
    return {
        "titulo": f"🔁 Substituições sugeridas no mesmo segmento ({n})",
        "aberta": bool(n),
        "vazio": ("Nenhum ativo do mesmo segmento supera os da sua "
                  "carteira: nenhuma troca sugerida." if vazio else None),
        "itens": [_item_substituicao(x) for x in c.substituicoes],
        "subtitulo": ("Sem substituto claramente superior no segmento"
                      if c.sem_substituto else None),
        "itens_extra": [_item_sem_substituto(x) for x in c.sem_substituto],
        "notas": [] if vazio else [CONFRONTO_NOTA_TROCA],
    }


def candidatos_confronto(c: conf_.Confronto) -> dict:
    n = len(c.por_conclusao(conf_.INCLUIR))
    vazio = not c.candidatos and not c.nao_avaliados
    notas = []
    if c.nao_avaliados:
        notas.append(f"Outros {c.nao_avaliados} ativos do modelo, de peso "
                     "menor, não foram avaliados nesta tela (só os "
                     f"{conf_.MAX_AVALIADOS_MODELO} maiores).")
    return {
        "titulo": ("➕ Ativos do modelo fora da sua carteira "
                   f"({n} candidato{'s' if n != 1 else ''})"),
        "aberta": False,
        "vazio": "Você já tem todos os ativos do modelo." if vazio else None,
        "itens": [_item_divergencia(
            d, f"Peso no modelo {pct(d.peso_modelo)}"
               + (f" · qualidade {d.qualidade.lower()}" if d.qualidade else ""))
            for d in c.candidatos],
        "subtitulo": None, "itens_extra": [], "notas": notas,
    }


def confronto(c: conf_.Confronto, col: Coletor) -> dict:
    """Sua carteira × carteira recomendada do Portfólio Global: qualidade,
    aderência, classes e, em seções próprias, as divergências por ativo,
    as substituições e os candidatos a inclusão. Puro."""
    out: dict[str, Any] = {"titulo_secao": CONFRONTO_TITULO_SECAO,
                           "titulo": CONFRONTO_TITULO,
                           "disponivel": bool(c.disponivel)}
    col.detalhe(refm.AVISO)
    if not c.disponivel:
        col.aviso(f"Confronto com o modelo: {c.motivo or 'Não disponível.'}")
        return {**out, "texto": "Não disponível."}
    col.detalhe(conf_.AVISO)
    alerta = c.carteira.peso_com_alerta
    out["kpis"] = [
        {"rotulo": "Qualidade média · sua carteira",
         "qualidade": _qualidade(c.carteira), "valor": None,
         "sub": f"Cobertura: {pct(c.carteira.cobertura)} do peso",
         "tom": tom_nota(c.carteira.nota)},
        {"rotulo": "Qualidade média · modelo",
         "qualidade": _qualidade(c.modelo), "valor": None,
         "sub": f"Cobertura: {pct(c.modelo.cobertura)} do peso",
         "tom": tom_nota(c.modelo.nota)},
        {"rotulo": "Peso com alerta eliminatório", "qualidade": None,
         "valor": pct(alerta),
         "sub": f"No modelo: {pct(c.modelo.peso_com_alerta)}",
         "tom": "atencao" if (alerta or 0) > 0 else "bom"},
        {"rotulo": "Aderência ao modelo", "qualidade": None,
         "valor": pct(c.aderencia), "sub": "da base já em ativos do modelo",
         "tom": "info"},
    ]
    out["nota_qualidade"] = CONFRONTO_NOTA_QUALIDADE
    out["qualidade_por_classe"] = [
        {"rotulo": q.rotulo, "carteira": _qualidade(q.carteira),
         "modelo": _qualidade(q.modelo)} for q in c.por_classe]
    out["distribuicao"] = [
        {"rotulo": k.rotulo,
         "valores": {"real": k.real, "modelo": k.alvo_modelo,
                     "estrategia": k.alvo_estrategia},
         "real": pct(k.real),
         "modelo": pct(k.alvo_modelo), "estrategia": pct(k.alvo_estrategia),
         "diferenca": pp(k.diferenca), "acentuada": bool(k.acentuada)}
        for k in c.classes]
    out["leituras"] = [{"rotulo": k.rotulo, "chip": _chip(k.conclusao), "texto": k.texto}
                       for k in c.classes_acentuadas]
    out["avisos"] = list(c.avisos or ())
    out["nota_base"] = (
        f"Base dos pesos: {refm.ROTULO_BASE[c.base]}. Divergência acentuada: "
        f"{conf_.LIMIAR_CLASSE_PP:.0f} pp ou mais na classe, "
        f"{conf_.LIMIAR_ATIVO_PP:.0f} pp ou mais no ativo.")
    out["secoes"] = [divergencias_confronto(c), substituicoes_confronto(c),
                     candidatos_confronto(c)]
    return out


# -- visão geral da carteira (etapa 4g2) --------------------------------------
# Mesmos textos de ``views.inteligencia_ativos_painel.cartao_resumo``,
# ``views.inteligencia_ativos.cartao_premissa``, ``cartao_calculos`` e
# ``_tabela_carteira``. A web não grava o histórico: a comparação "Desde a
# última análise" vem pronta de quem chama, lida sem escrita.

VISAO_GERAL_TITULO = "📊 Visão geral da carteira"
RESUMO_TITULO = "Resumo da carteira"
PREMISSA_TITULO = "Premissa de toda análise"
CALCULOS_TITULO = "Cálculos da carteira · feitos pelo sistema, não pela IA"
SEM_ALERTA = "Nenhum limite ou faixa da sua estratégia foi ultrapassado."
_TOM_STATUS = {calc.ACIMA: "ruim", calc.ABAIXO: "atencao", calc.DENTRO: "bom",
               calc.SEM_REFERENCIA: "mudo"}
_TOM_SEVERIDADE = {calc.ALTA: "ruim", calc.MEDIA: "atencao", calc.INFO: "info"}
_TOM_ACAO = {
    m.REAVALIAR_TESE: "ruim", m.REDUZIR_CONCENTRACAO: "atencao",
    m.COMPARAR_ALTERNATIVAS: "atencao", m.REAVALIAR_APORTES: "atencao",
    m.APORTE_COMPATIVEL: "bom", m.EXPOSICAO_ADEQUADA: "bom", m.MANTER: "info",
}
_ROTULO_STATUS = {calc.ACIMA: "acima", calc.ABAIXO: "abaixo",
                  calc.DENTRO: "na faixa", calc.SEM_REFERENCIA: "sem alvo"}


def pct0(x: float | None) -> str:
    """Percentual sem casa decimal (alvos e limites da estratégia)."""
    return "—" if x is None else f"{x:.0f}%"


def data_br(iso: str | None) -> str:
    try:
        return dt.date.fromisoformat((iso or "")[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return iso or "—"


def resumo_carteira(r: pn.ResumoCarteira, col: Coletor,
                    comparacao: list[str] | None = None) -> dict:
    """O "Resumo da carteira": KPIs e os blocos do painel. Puro."""
    if r.rentabilidade_pct is None:
        col.aviso("Rentabilidade da carteira sem cotação suficiente")
    if r.renda_total is None:
        col.aviso("Renda gerada pela carteira sem proventos disponíveis")
    col.detalhe(f"Estratégia versão {r.versao_politica}")
    kpis = [
        {"rotulo": "Patrimônio total", "valor": moeda(r.patrimonio),
         "detalhe": (f"investido {moeda(r.total_investido)}"
                     if r.total_investido else "")},
        {"rotulo": "Rentabilidade", "valor": pct(r.rentabilidade_pct),
         "detalhe": (f"resultado {moeda(r.resultado)}"
                     if r.resultado is not None else "")},
        {"rotulo": "Renda gerada (12 meses)", "valor": moeda(r.renda_12m),
         "detalhe": (f"desde o início {moeda(r.renda_total)}"
                     if r.renda_total is not None else "")},
        {"rotulo": "Ativos que merecem revisão", "valor": str(len(r.revisao)),
         "detalhe": ""},
    ]
    return {
        "titulo": RESUMO_TITULO,
        "kpis": kpis,
        "alocacao": {
            "linhas": [{"rotulo": ln.rotulo, "atual": pct(ln.atual),
                        "alvo": pct0(ln.alvo), "desvio": pp(ln.desvio),
                        "tom": _TOM_STATUS[ln.status]} for ln in r.alocacao],
            "fora": (f"Fora das classes da estratégia: {pct(r.fora_da_politica)}"
                     if r.fora_da_politica else None),
            "vazio": None if r.alocacao else "Sem alocação-alvo.",
        },
        "concentracoes": [{"dimensao": c.dimensao, "chave": c.chave,
                           "peso": pct(c.peso), "base": c.base}
                          for c in r.concentracoes],
        "concentracoes_vazio": (None if r.concentracoes
                                else "Sem concentração identificada."),
        "objetivo": r.objetivo, "estrategia": r.estrategia,
        "horizonte": r.horizonte, "perfil": r.perfil,
        "cenario": {"texto": r.cenario,
                    "tom": "atencao" if r.cenario_revisao else "normal",
                    "revisao": ("Existem mudanças relevantes que podem "
                                "justificar revisão do cenário."
                                if r.cenario_revisao else None)},
        "alertas": [{"tom": _TOM_SEVERIDADE[a.severidade], "texto": a.mensagem}
                    for a in r.alertas],
        "alertas_vazio": None if r.alertas else SEM_ALERTA,
        "eventos": [{"data": data_br(e.data), "ticker": e.ticker,
                     "rotulo": e.rotulo} for e in r.eventos],
        "eventos_vazio": (None if r.eventos
                          else "Nenhum evento com data conhecida à frente."),
        "revisao": [{"ticker": a.ticker, "rotulo": a.rotulo,
                     "tom": _TOM_ACAO.get(a.acao, "normal"), "motivo": a.motivo or None}
                    for a in r.revisao],
        "revisao_vazio": (None if r.revisao
                          else "Nenhum ativo pede revisão agora."),
        "comparacao": list(comparacao or []),
    }


def premissa(ctx: m.ContextoInvestidor, col: Coletor) -> dict:
    """A estratégia que orienta todas as análises. Puro."""
    col.detalhe(f"Estratégia versão {ctx.versao_politica}")

    def _rot(chave: str, valor) -> str:
        return pol.formatar(chave, valor) if valor is not None else "—"
    return {
        "titulo": PREMISSA_TITULO,
        "grade": [
            {"rotulo": "Objetivo", "valor": _rot("objective", ctx.objetivo)},
            {"rotulo": "Horizonte", "valor": _rot("time_horizon", ctx.horizonte)},
            {"rotulo": "Perfil de risco",
             "valor": _rot("risk_profile", ctx.perfil_risco)},
            {"rotulo": "Estratégia",
             "valor": _rot("predominant_strategy", ctx.estrategia)},
            {"rotulo": "Limite por ativo", "valor": pct0(ctx.limite_por_ativo)},
            {"rotulo": "Limite por setor", "valor": pct0(ctx.limite_por_setor)},
        ],
        "classes": [{"rotulo": rot, "atual": pct(ctx.peso_por_classe.get(c)),
                     "alvo": f"alvo {pct0(ctx.alocacao_alvo.get(c))}"}
                    for c, rot in pol.CLASSES],
        "fora": (f"Fora das classes da política: {pct(ctx.peso_fora_da_politica)}"
                 if ctx.peso_fora_da_politica else None),
    }


def _faixa_txt(f: calc.Faixa) -> str:
    return "—" if f.vazia else f"{pct(f.piso)} a {pct(f.teto)}"


def calculos(c: calc.Calculos | None, col: Coletor) -> dict | None:
    """Alocação vs alvo, concentração e alertas: só números do código. Puro."""
    if c is None:
        return None
    alocacao = [
        {"rotulo": a.rotulo, "atual": pct(a.atual), "alvo": pct0(a.faixa.alvo),
         "faixa": _faixa_txt(a.faixa), "diferenca": pp(a.diferenca_para_alvo),
         "overweight": pp(a.overweight), "underweight": pp(a.underweight),
         "status": _ROTULO_STATUS[a.status], "tom": _TOM_STATUS[a.status]}
        for a in c.alocacao[calc.DIM_CLASSE]]
    concentracao = []
    for dim in calc.DIMENSOES_CONCENTRACAO:
        k = c.concentracao[dim]
        if k.peso_da_base <= 0:
            valor, detalhe = "—", f"sem posições em {k.base}"
        else:
            maior = k.maior
            valor = (f"{maior.chave} {pct(maior.peso)}" if maior
                     else "não identificado")
            hhi = ("HHI —" if k.hhi is None else
                   f"HHI {k.hhi:.2f} · ≈ {k.numero_efetivo:.1f} iguais"
                   .replace(".", ","))
            detalhe = f"{hhi} · base {k.base}"
            if k.cobertura < 99.95:
                col.aviso(f"Concentração por {calc.ROTULO_DIMENSAO[dim]}: só "
                          f"{pct(k.cobertura)} da base identificado",
                          entidade=str(dim))
        concentracao.append({"rotulo": calc.ROTULO_DIMENSAO[dim],
                             "valor": valor, "detalhe": detalhe})
    return {
        "titulo": CALCULOS_TITULO,
        "alertas": [{"tom": _TOM_SEVERIDADE[a.severidade], "texto": a.mensagem}
                    for a in c.alertas],
        "alertas_vazio": None if c.alertas else SEM_ALERTA,
        "alocacao": alocacao,
        "concentracao": concentracao,
    }


def tabela_carteira(analises: Iterable[m.AnaliseAtivo]) -> list[dict]:
    """A tabela do fim da visão geral, uma linha por ativo. Puro."""
    return [{"ativo": a.ativo.ticker,
             "papel": a.papel_principal.rotulo if a.papel_principal else "—",
             "peso": pct(a.ativo.peso_atual),
             "classe_vs_alvo": pp(a.faixa.desvio_classe),
             "acao": a.acao.rotulo, "tom": _TOM_ACAO.get(a.acao.estado, "normal")}
            for a in analises]


def visao_geral(r: pn.ResumoCarteira, ctx: m.ContextoInvestidor, analises,
                col: Coletor, comparacao: list[str] | None = None) -> dict:
    """O expander "📊 Visão geral da carteira", na ordem do Streamlit."""
    return {"titulo": VISAO_GERAL_TITULO,
            "resumo": resumo_carteira(r, col, comparacao),
            "premissa": premissa(ctx, col),
            "calculos": calculos(ctx.calculos, col),
            "tabela": tabela_carteira(analises)}


# -- portão fechado: o onboarding ---------------------------------------------

ONBOARDING_KICKER = "Falta uma etapa para personalizar suas análises"
# O mesmo "Onde resolver" do cartão do Streamlit (``cartao_onboarding``):
# a web também configura a estratégia logo abaixo do cartão.
ONBOARDING_ONDE = ("📍 Onde resolver: aqui mesmo, na configuração logo abaixo. "
                   "Nada muda de página.")
ONBOARDING_PARA_LIBERAR = "Para liberar a análise:"
ONBOARDING_LIBERADO = ("O que será liberado: a leitura de cada ativo da "
                       "carteira à luz do seu objetivo, horizonte, risco e "
                       "alocação desejada.")


def titulo_e_paragrafos(liberacao: portao.Liberacao) -> tuple[str, list[str]]:
    if liberacao.motivo == portao.REVISAO_NECESSARIA:
        return ("Revise sua estratégia para liberar esta análise",
                ["Sua estratégia de investimentos precisa de uma revisão "
                 "antes de voltar a orientar a análise dos ativos. Confirme "
                 "ou ajuste as respostas e conclua de novo."])
    return ("Configure sua estratégia para liberar esta análise",
            ["Antes de analisar individualmente os ativos da sua carteira, "
             "precisamos entender o que você pretende construir com seus "
             "investimentos.",
             "Essas informações permitem que a inteligência do sistema "
             "avalie cada ativo dentro do contexto da sua carteira, dos seus "
             "objetivos e do seu horizonte de investimento."])


def onboarding(liberacao: portao.Liberacao, col: Coletor) -> dict[str, Any]:
    """O cartão do portão fechado. Estratégia ilegível vira aviso e info."""
    if liberacao.motivo == portao.ESTRATEGIA_INDISPONIVEL:
        col.aviso(ESTRATEGIA_ILEGIVEL_AVISO)
        return {"info": ESTRATEGIA_ILEGIVEL_INFO, "cartao": None}
    titulo, paragrafos = titulo_e_paragrafos(liberacao)
    faltantes = set(liberacao.faltantes)
    return {"info": None, "cartao": {
        "kicker": ONBOARDING_KICKER, "titulo": titulo,
        "paragrafos": paragrafos, "onde": ONBOARDING_ONDE,
        "para_liberar": ONBOARDING_PARA_LIBERAR,
        "checklist": [{"rotulo": pol.POR_CHAVE[c].rotulo,
                       "feito": c not in faltantes}
                      for c in pol.OBRIGATORIOS],
        "liberado": ONBOARDING_LIBERADO,
        "pct": round(float(liberacao.pct), 1),
        "progresso": (f"Configuração da estratégia: {liberacao.pct:.0f}% "
                      "concluída"),
    }}
