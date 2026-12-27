"""
core/b3_nota_fatores_tela.py — a seção "Carteira nota + fatores", sem tela.

Estratégia padrão da Criação B3 de 20/11/2026 a 26/11/2026; desde então é a
segunda opção do seletor, depois da rota de valor. A regra mora em
`core/b3_nota_fatores.py` (a mesma da medição); a evidência vem gravada em
`data/oos_nota_fatores_b3.json` por `scripts/medir_nota_fatores_b3.py`.

Aqui fica o que o Streamlit (`views/portfolio_b3_nota_fatores.py`) e a API da
web (`api/empresas_b3_criacao.py`) dividem: a carteira de hoje
(`formar_hoje`), a tabela que a explica, a evidência gravada em cartões e
textos, e as frases da seção. Tudo puro (sem streamlit, sem banco), para os
dois lados mostrarem os mesmos textos e os mesmos números.
"""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

import core.b3_nota_fatores as nf

CAMINHO_MEDICAO = Path(__file__).resolve().parents[1] / "data" / "oos_nota_fatores_b3.json"

#: Estratégia da aba. Decisão do usuário de 26/11/2026: a rota de valor
#: inteira é a padrão, por passar as três regras da comparação da §29
#: (retorno sobre pesos iguais com IC acima de zero, renda crescendo sem mais
#: quedas, capital pelo preço acima de pesos iguais). A nota + fatores (padrão
#: de 20/11 a 26/11) e a líder de cada segmento seguem como opção. Só a líder
#: tem o portão e a guarda; as três podem ser salvas como carteira-modelo.
ESTRATEGIA_ROTA_VALOR = "rota_valor"
ESTRATEGIA_NOTA_FATORES = "nota_fatores"
ESTRATEGIA_LIDER = "lider"
ESTRATEGIAS = {
    ESTRATEGIA_ROTA_VALOR: "💎 Rota de valor (padrão)",
    ESTRATEGIA_NOTA_FATORES: "🧺 Nota + fatores",
    ESTRATEGIA_LIDER: "🏆 Líder de cada segmento",
}
AJUDA_ESTRATEGIA = (
    "Rota de valor é a padrão: compra em partes iguais quem está barato frente "
    "ao valor e aguenta as dívidas. Nota + fatores tira os 30% piores do "
    "universo e divide igual entre o resto. Líder de cada segmento escolhe uma "
    "ou poucas empresas por segmento aprovado. As três podem ser salvas como "
    "carteira-modelo.")

#: Título e legenda da seção, iguais no Streamlit e na web.
TITULO = "🧺 Carteira nota + fatores"
LEGENDA = (
    "Foi a estratégia padrão desta aba até 26/11/2026. Em vez de escolher o líder de cada "
    "segmento, a carteira **tira os 30% piores** do universo e divide "
    "igualmente entre o resto. O sinal junta a nota do motor com três "
    "fatores de mercado: momento, baixa volatilidade e ROE. A carteira é "
    "refeita uma vez por ano, em abril. A rota de valor (padrão) e a líder "
    "de cada segmento continuam no seletor acima.")
SEM_LISTA = "Clique em **Gerar portfólio B3** para montar a lista de hoje."
SEM_UNIVERSO = "Nenhum nome com nota para montar a carteira ampla."

AJUDA = {
    "Sinal": "Média do percentil da nota e do percentil dos fatores (0 a 100). "
             "Saem da carteira os 30% de menor sinal.",
    "Nota (percentil)": "Posição da nota do motor no universo inteiro de hoje "
                        "(100 = a maior). Vazio: o nome não tem nota.",
    "Fatores (percentil)": "Média das posições em momento, baixa volatilidade "
                           "e ROE. Sem nenhum desses dados, fica em 50.",
    "Momento 12-1 (%)": "Retorno do mês t-12 ao t-1 antes da formação (o "
                        "último mês fica de fora).",
    "Volatilidade mensal (%)": "Desvio-padrão dos retornos mensais em até 36 "
                               "meses (pede 24). Menor é melhor.",
    "ROE (%)": "Último ROE publicado antes da formação.",
}

AJUDA_ACUMULADO = ("Quanto R$ 1 vira reaplicado a cada abril pelas safras "
                   "medidas, e a taxa composta ao ano.")
BASE_ACUMULADO = "as carteiras já líquidas do custo do giro, sem IR; pesos iguais bruto"
ROTULOS_ACUMULADO = (("nota_fatores", "R$ 1 em nota + fatores"),
                     ("so_nota", "R$ 1 só na nota, tirando 30%"),
                     ("equal_weight", "R$ 1 em pesos iguais"))


def formar_hoje(resultados: list[dict], precos: pd.DataFrame,
                hist_batch: dict | None, *, perfil: str, hoje=None) -> dict | None:
    """Carteira "nota + fatores" da safra corrente, com o universo da aba.

    Universo = todo nome com nota de hoje (``score_proximo``) em qualquer
    segmento processado -- aprovado ou não, como na medição, que usa o
    universo inteiro da safra. Devolve ``None`` sem universo.
    """
    scores: dict[str, float] = {}
    for res in resultados or []:
        for tk, sc in (res.get("score_proximo") or {}).items():
            scores[str(tk)] = sc
    if not scores:
        return None
    agora = pd.Timestamp.now() if hoje is None else pd.Timestamp(hoje)
    # A safra leva o ano corrente, como o ``score_proximo`` da aba; entre
    # janeiro e março ela ainda não começou e a lista sai como prévia.
    safra = int(agora.year)
    inicio = nf.inicio_da_formacao(safra, agora)
    out = nf.carteira_nota_fatores(sorted(scores), scores, precos, hist_batch, inicio)
    out["safra"] = safra
    out["previa"] = inicio != pd.Timestamp(nf.janela_de_vigencia(safra)[0])
    out["perfil"] = str(perfil)
    return out


def tabela_para_exibicao(tabela: pd.DataFrame) -> pd.DataFrame:
    """Quem fica, em ordem de sinal, com as partes em escala legível (0–100)."""
    if tabela is None or tabela.empty:
        return pd.DataFrame()
    t = tabela[tabela["fica"]].copy()
    t = t.reset_index().rename(columns={"index": "ticker"})
    t = t.sort_values(["sinal", "ticker"], ascending=[False, True], kind="mergesort")
    out = pd.DataFrame({
        "Ticker": t["ticker"].astype(str),
        "Sinal": t["sinal"] * 100,
        "Nota (percentil)": t["nota_pct"] * 100,
        "Fatores (percentil)": t["fatores"] * 100,
        "Momento 12-1 (%)": t["mom"] * 100,
        "Volatilidade mensal (%)": -t["lowvol"] * 100,
        "ROE (%)": t["roe"] * 100,
    })
    return out.reset_index(drop=True)


def series_do_acumulado(dados: dict | None) -> dict:
    """Séries por safra, em fração, para `core.b3_safras.acumulado_das_safras`.

    As duas carteiras saem LÍQUIDAS do custo do giro (sem IR), como o cartão
    de excesso ao lado; pesos iguais é bruto e vem das safras da principal.
    """
    if not dados:
        return {}
    principal = (dados.get("nota_fatores") or {}).get("safras") or []
    so_nota = (((dados.get("comparacoes") or {}).get("tirar_30_pela_nota") or {})
               .get("safras") or [])

    def _col(linhas, campo):
        return {int(t["safra"]): t.get(campo) for t in linhas if "safra" in t}

    series = {}
    if principal:
        series["nota_fatores"] = _col(principal, "liquido")
        series["equal_weight"] = _col(principal, "equal_weight")
    if so_nota:
        series["so_nota"] = _col(so_nota, "liquido")
    return series


def avisos_da_medicao(dados: dict | None, motivos_vencida: list[str],
                      perfil_ativo: str | None) -> list[str]:
    """Ressalvas que a tela tem de dizer sobre a medição gravada."""
    if not dados:
        return ["Ainda não há medição gravada desta carteira."]
    avisos = []
    if motivos_vencida:
        avisos.append("A medição gravada é de uma versão anterior do método ("
                      + "; ".join(motivos_vencida) + "). O número abaixo pode "
                      "não valer para a carteira de hoje.")
    perfil_medido = dados.get("perfil")
    if perfil_ativo and perfil_medido and perfil_ativo != perfil_medido:
        avisos.append(f"A medição usou o perfil “{perfil_medido}”; a aba rodou "
                      f"com “{perfil_ativo}”. A nota muda com o perfil.")
    return avisos


def fmt_pp(v) -> str:
    """``0.0123`` -> ``"+1,2 pp"``; ``None`` -> ``"—"``."""
    return "—" if v is None else f"{v * 100:+.1f} pp".replace(".", ",")


def cartoes_evidencia(dados: dict) -> list[dict]:
    """Os três cartões da evidência gravada, na ordem da tela.

    Cada cartão: ``titulo``, ``valor``, ``delta``, ``positivo`` e ``ajuda``.
    """
    principal = dados.get("nota_fatores") or {}
    resumo = principal.get("vs_equal_weight") or {}
    comp = dados.get("comparacoes") or {}
    so_nota = (comp.get("tirar_30_pela_nota") or {}).get("vs_equal_weight") or {}
    concentrada = (comp.get("concentrada_sem_portao") or {}).get("vs_equal_weight") or {}
    lo, hi = (resumo.get("ic95") or [None, None])
    return [
        {"titulo": "Nota + fatores vs. pesos iguais", "valor": fmt_pp(resumo.get("media")),
         "delta": (f"IC 95% [{fmt_pp(lo)}; {fmt_pp(hi)}]" if lo is not None else None),
         "positivo": (True if lo is not None and lo > 0
                      else False if hi is not None and hi < 0 else None),
         "ajuda": "Excesso médio por ano, líquido do custo do giro de abril, "
                  "sobre dividir igualmente entre todo o universo da safra."},
        {"titulo": "Só a nota, tirando 30%", "valor": fmt_pp(so_nota.get("media")),
         "delta": None, "positivo": None,
         "ajuda": "Mesma régua, com o sinal só da nota do motor."},
        {"titulo": "Líder de cada segmento", "valor": fmt_pp(concentrada.get("media")),
         "delta": None, "positivo": None,
         "ajuda": "A outra estratégia da aba, sem o portão de "
                  "LLM, na mesma rodada e na mesma régua."},
    ]


def leitura_evidencia(dados: dict) -> str:
    """A frase que não promete mais do que o intervalo sustenta."""
    import core.b3_oos_carteira as oos
    return oos.leitura_honesta((dados.get("nota_fatores") or {}).get("vs_equal_weight") or {})


def acumulado(dados: dict) -> dict:
    """R$ 1 encadeado pelas safras medidas, em cartões e legenda.

    Devolve ``{"cartoes": [...], "legenda": str | None}``; sem safra
    encadeável, ``cartoes`` vazio e ``legenda`` ``None``.
    """
    from core.b3_safras import (
        acumulado_das_safras,
        fmt_ao_ano,
        fmt_reais,
        legenda_acumulado,
    )
    acum = acumulado_das_safras(series_do_acumulado(dados))
    if not acum["n"]:
        return {"cartoes": [], "legenda": None}
    cartoes = [{"titulo": rotulo, "valor": fmt_reais(acum["series"][chave]["valor_final"]),
                "delta": fmt_ao_ano(acum["series"][chave]["anual"]), "positivo": None,
                "ajuda": AJUDA_ACUMULADO}
               for chave, rotulo in ROTULOS_ACUMULADO if chave in acum["series"]]
    return {"cartoes": cartoes, "legenda": legenda_acumulado(acum, base=BASE_ACUMULADO)}


def rodape_evidencia(dados: dict) -> str:
    """Quantas safras a medição cobre e o que isso permite dizer."""
    return (
        f"Medido em {len(dados.get('safras') or [])} safras "
        f"({html.escape(str(dados.get('janela') or '—'))}). É pouco ano e o "
        "efeito é pequeno: um ano ruim pode apagar a vantagem. Use como "
        "ponto de partida, não como promessa.")


def detalhe_medicao(dados: dict) -> str:
    """O texto técnico da medição (vai para Configurações → Restrições)."""
    return (
        "Fora da regra medida: " + "; ".join(dados.get("fora_da_regra") or [])
        + ". Custos: " + str((dados.get("custos") or {}).get("cobrado") or "—")
        + f". Medição {dados.get('versao_medicao')} de "
        f"{str(dados.get('medido_em') or '')[:10]}, perfil "
        f"“{dados.get('perfil')}”.")


def texto_previa(estado: dict) -> str | None:
    """De janeiro a março a lista é prévia da safra que começa em abril."""
    if not estado.get("previa"):
        return None
    return (f"Prévia: a safra {estado['safra']} só começa em abril. A lista "
            "usa os dados de hoje e pode mudar até lá.")


def texto_safra(estado: dict, n: int) -> str:
    """Safra, data de formação, quantos ficam e o peso de cada um."""
    cob = estado.get("cobertura") or {}
    inicio = pd.Timestamp(estado["inicio"])
    peso = f"{100 / n:.1f}".replace(".", ",")
    return (f"Safra {estado['safra']}, formada em {inicio:%d/%m/%Y} com preços até "
            f"{estado['mes_fatores']}. Ficam **{n}** de {cob.get('n', 0)} nomes, "
            f"cada um com {peso}% da carteira.")


def texto_cobertura(estado: dict) -> str:
    """Quantos nomes têm cada dado e o que a lista não passa."""
    cob = estado.get("cobertura") or {}
    return (
        f"Cobertura dos dados: nota em {cob.get('nota', 0)}, momento em "
        f"{cob.get('mom', 0)}, volatilidade em {cob.get('lowvol', 0)} e ROE em "
        f"{cob.get('roe', 0)} de {cob.get('n', 0)} nomes. Falta de fator "
        "não exclui o nome: ele fica no meio (50) naquela parte. Esta lista não "
        "passa pela guarda de entrada, pelo piso de qualidade nem pelos tetos de "
        "setor do perfil -- a medição também não passou.")


# ── Filtro nota + fatores na rota líder (22/11/2026) ─────────────────────────
# Caixa desligada por padrão até a medição de
# `scripts/medir_lider_filtro_nota_fatores_b3.py` mostrar ganho (regra de
# decisão no próprio JSON). O Streamlit e a web usam os mesmos textos daqui.

CAMINHO_MEDICAO_FILTRO = (Path(__file__).resolve().parents[1] / "data"
                          / "oos_lider_filtro_nota_fatores_b3.json")
ROTULO_FILTRO_LIDER = "🧪 Filtro nota + fatores (em teste)"
AJUDA_FILTRO_LIDER = (
    "Tira da carteira da líder quem está entre os 30% piores do sinal "
    "nota + fatores do universo. Quem sai é trocado pelo próximo do "
    "ranking do mesmo segmento que passe na guarda de entrada e no "
    "piso de qualidade. Sem substituto, o segmento perde a vaga.")
AVISO_FILTRO_SEM_CARTEIRA = (
    "O filtro nota + fatores está ligado, mas a carteira nota + fatores "
    "de hoje não se formou nesta rodada. A carteira abaixo saiu SEM o "
    "filtro. Rode a análise de novo para tentar formar.")


def piores_de_hoje(estado: dict | None) -> frozenset[str] | None:
    """Os piores 30% da carteira nota + fatores formada no Rodar.

    ``None`` quando a carteira de hoje não se formou: o filtro não tem com o
    que filtrar e a tela tem de dizer isso, nunca filtrar com lista vazia.
    """
    tabela = (estado or {}).get("tabela")
    if tabela is None or len(tabela) == 0:
        return None
    return frozenset(nf.piores_da_tabela(tabela))


def texto_medicao_filtro(dados: dict | None, motivos_vencida: list[str],
                         perfil_ativo: str | None = None) -> str:
    """Uma frase sobre o que a medição do filtro mostrou, ou que falta medir.

    A medição é de um perfil só; com ``perfil_ativo`` diferente, o texto diz
    que o número não é do perfil da tela.
    """
    if not dados:
        return ("Ainda não medido fora da amostra. Fica desligado até a medição "
                "mostrar ganho sobre a líder sem o filtro.")
    dif = ((dados.get("diferenca_pareada") or {}).get("liquido") or {})
    media, ic = dif.get("media"), dif.get("ic95") or [None, None]
    if media is None:
        return "A medição gravada não tem safras comparáveis."
    texto = (f"Medido em {dados.get('medido_em', '?')[:10]}: com o filtro, a carteira "
             f"rendeu {media * 100:+.1f} pp por ano a mais que sem ele (líquido de "
             f"custos), em {dif.get('n_safras', 0)} safras.")
    if ic[0] is not None and ic[1] is not None:
        texto += f" IC 95%: {ic[0] * 100:+.1f} a {ic[1] * 100:+.1f} pp."
    texto += f" Decisão pela regra registrada antes: {dados.get('decisao', '?')}."
    perfil_medido = dados.get("perfil")
    if perfil_ativo and perfil_medido and perfil_ativo != perfil_medido:
        texto += (f" Atenção: a medição usou o perfil “{perfil_medido}”; a aba "
                  f"rodou com “{perfil_ativo}”. O número não vale para este perfil.")
    if motivos_vencida:
        texto += (" A medição é de uma versão anterior ("
                  + "; ".join(motivos_vencida) + ").")
    return texto


def medicao_filtro(perfil_ativo: str | None = None,
                   caminho: Path | None = None) -> str:
    """A frase da medição gravada do filtro, conferida contra as versões de hoje."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    dados = oos.carregar(caminho or CAMINHO_MEDICAO_FILTRO)
    motivos = (oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                           versao_medicao=nf.VERSAO_FILTRO_LIDER) if dados else [])
    return texto_medicao_filtro(dados, motivos, perfil_ativo=perfil_ativo)


def texto_sem_trocas(n_piores: int) -> str:
    """O filtro rodou e não tirou ninguém."""
    return (f"Filtro nota + fatores: nenhuma líder estava entre os "
            f"{n_piores} piores do universo.")


def titulo_trocas(trocas: list[dict]) -> str:
    """Quantas trocas o filtro fez e quantas vagas ficaram sem substituto."""
    perdidas = [t for t in trocas if not t.get("entra")]
    return (f"🧪 Filtro nota + fatores: {len(trocas)} troca(s)"
            + (f", {len(perdidas)} vaga(s) perdida(s)" if perdidas else ""))


def aviso_vaga_perdida(troca: dict) -> str:
    """O segmento que perdeu a vaga porque ninguém do mesmo segmento passou."""
    return (f"Segmento {troca['segmento']} ficou sem representante: "
            f"{troca['sai']} está entre os piores do filtro nota + fatores e "
            "nenhum candidato do mesmo segmento passou.")
