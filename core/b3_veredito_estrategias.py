"""
core/b3_veredito_estrategias.py — as três estratégias da Criação B3 lado a lado.

Critério do usuário de 27/12/2026: com nove safras não há como provar
estatisticamente uma estratégia de seleção. A régua que resta é dupla: a regra
foi bem no nosso teste (retorno, dividendo que cresce sem mais quedas e capital,
os três testes da §29) E coincide com a regra declarada de um grande investidor.
Quem cumpre as duas é "aceitável", nunca "provada".

O que esta régua não resolve, e por isso fica escrito aqui: os grandes
investidores são escolhidos depois do resultado; muitos seguiram as mesmas regras
e ficaram pelo caminho. E parte das nossas regras foi escrita lendo esses mesmos
autores, então a coincidência apoia, mas não é evidência independente.

Puro (sem streamlit, sem banco). O Streamlit e a web mostram o mesmo quadro.
"""
from __future__ import annotations

import core.b3_comparacao_estrategias as ce
import core.b3_estrategias_fundamentalistas as fe
import core.b3_nota_fatores_tela as nft
import core.b3_rota_valor as rv

#: Estratégia do seletor → rótulo dela na medição da §29.
BRACOS = {
    nft.ESTRATEGIA_ROTA_VALOR: fe.ROTA_VALOR,
    nft.ESTRATEGIA_NOTA_FATORES: "nota_fatores",
    nft.ESTRATEGIA_LIDER: "lider_segmento",
}
NOMES = {
    nft.ESTRATEGIA_ROTA_VALOR: "Rota de valor",
    nft.ESTRATEGIA_NOTA_FATORES: "Nota + fatores",
    nft.ESTRATEGIA_LIDER: "Líder de cada segmento",
}
PARTES_IGUAIS = "Partes iguais"

#: De quem é a regra. ``None`` = de nenhum grande investidor conhecido.
#: Fontes no vault: ``veredito_2026-12-27_testes_x_grandes_investidores.md``.
REGRA_DE_QUEM: dict[str, str | None] = {
    nft.ESTRATEGIA_ROTA_VALOR: "Graham, Bazin e Barsi: comprar barato, com pouca dívida",
    nft.ESTRATEGIA_NOTA_FATORES: "Em parte, Graham (muitas empresas) e Buffett (qualidade)",
    nft.ESTRATEGIA_LIDER: "Em parte, Buffett (poucas empresas boas)",
}

COL_ESTRATEGIA = "Estratégia"
COL_RETORNO = "Retorno a mais por ano"
COL_SEM_MELHOR = "Sem o melhor ano"
COL_DIVIDENDOS = "Dividendos recebidos"
COL_CRESCIMENTO = "Dividendos crescendo por ano"
COL_QUEDAS = "Anos com dividendo menor"
COL_CAPITAL = "R$ 100 mil viraram"
COL_QUEM = "Regra de quem"
COL_SITUACAO = "Situação"
COLUNAS = (COL_ESTRATEGIA, COL_SITUACAO, COL_QUEM, COL_RETORNO, COL_SEM_MELHOR,
           COL_DIVIDENDOS, COL_CRESCIMENTO, COL_QUEDAS, COL_CAPITAL)

AJUDA = {
    COL_SITUACAO: ("Aceitável: passou nos três testes (retorno, dividendo que cresce "
                   "e capital) e segue a regra de um grande investidor."),
    COL_RETORNO: "Quanto rendeu a mais que dividir igual entre todas as empresas.",
    COL_SEM_MELHOR: "O mesmo ganho, tirando o melhor ano da estratégia.",
    COL_DIVIDENDOS: "Soma dos dividendos de R$ 100 mil aplicados no início.",
    COL_QUEDAS: "Em quantos anos a renda de dividendos caiu.",
    COL_CAPITAL: "Só pelo preço, com os dividendos gastos.",
}

ACEITAVEL = "Aceitável, não provada"
REPROVADA = "Não passou no teste"
SO_TESTE = "Bom teste, sem regra que apoie"
VENCIDA = "Medição de versão anterior"
SEM_MEDICAO = "Sem medição"
REFERENCIA = "Referência"

TITULO = "As três estratégias lado a lado"
NOTA = ("Medido em {n} safras, de {janela}. São poucos anos: isto não prova ganho "
        "futuro.")


def _situacao(estrategia: str, braco: dict | None, vencida: bool) -> str:
    if not braco:
        return SEM_MEDICAO
    if vencida:
        return VENCIDA
    if not (braco.get("decisao") or {}).get("candidata"):
        return REPROVADA
    return ACEITAVEL if REGRA_DE_QUEM.get(estrategia) else SO_TESTE


def _linha(nome: str, situacao: str, vs: dict, renda: dict, quem: str | None) -> dict:
    return {
        COL_ESTRATEGIA: nome,
        COL_SITUACAO: situacao,
        COL_QUEM: quem or "—",
        COL_RETORNO: rv._fmt_pp(vs.get("media")),
        COL_SEM_MELHOR: rv._fmt_pp(vs.get("media_sem_melhor_safra")),
        COL_DIVIDENDOS: rv._fmt_mil(renda.get("renda_total")),
        COL_CRESCIMENTO: rv._fmt_pct(renda.get("crescimento_renda_aa")),
        COL_QUEDAS: rv._fmt_int(renda.get("quedas_de_renda")),
        COL_CAPITAL: rv._fmt_mil(renda.get("capital_final")),
    }


def _primeira_renda(renda: dict) -> float | None:
    anos = renda.get("anos") or []
    return anos[0].get("renda") if anos else None


def quadro(dados: dict | None, versao_metodologia: str,
           versao_presets: str) -> dict | None:
    """``{"titulo", "nota", "colunas", "linhas"}`` ou ``None`` sem medição."""
    medidas = (dados or {}).get("estrategias") or {}
    if not medidas:
        return None
    vencida = bool(ce.motivos_vencida(dados, versao_metodologia, versao_presets))
    renda_ew = (dados.get("pesos_iguais") or {}).get("renda") or {}
    base_ew = _primeira_renda(renda_ew)

    linhas, base_baixa = [], []
    for estrategia, rotulo in BRACOS.items():
        braco = medidas.get(rotulo) or {}
        renda = braco.get("renda") or {}
        linhas.append(_linha(NOMES[estrategia], _situacao(estrategia, braco, vencida),
                             braco.get("vs_equal_weight") or {}, renda,
                             REGRA_DE_QUEM.get(estrategia)))
        base = _primeira_renda(renda)
        if base is not None and base_ew and base < base_ew / 2:
            base_baixa.append(NOMES[estrategia])
    linhas.append(_linha(PARTES_IGUAIS, REFERENCIA, {}, renda_ew, None))

    nota = NOTA.format(n=len(dados.get("safras") or []), janela=dados.get("janela") or "—")
    if base_baixa:
        nota += (f" Em {' e '.join(base_baixa)}, o dividendo cresce mais porque o "
                 "primeiro ano foi muito baixo.")
    return {
        "titulo": TITULO, "nota": nota,
        "colunas": [{"chave": c, "rotulo": c, "casas": None, "ajuda": AJUDA.get(c)}
                    for c in COLUNAS],
        "linhas": linhas,
    }


def carregar_quadro() -> dict | None:
    """O quadro da medição gravada, na versão atual do método."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    return quadro(oos.carregar(rv.CAMINHO_MEDICAO), SCORE_VERSION, PRESETS_VERSION)
