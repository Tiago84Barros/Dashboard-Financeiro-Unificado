"""
core/b3_rota_valor.py — a carteira "rota de valor" da Criação B3, sem tela.

A única carteira da aba desde 30/12/2026, por decisão do usuário: a rota de
valor com até 20 empresas (`core/b3_lista_estudo.py` faz o corte). As
estratégias comparadas na §29 do guia (`core/b3_comparacao_estrategias.py`)
saíram da tela e seguem só nas medições. O Streamlit
(`views/portfolio_b3_rota_valor.py`) e a web (`api/empresas_b3_criacao.py`)
leem daqui.

Tudo aqui é puro (sem streamlit, sem banco): a carteira de hoje
(`formar_hoje`), a tabela que a explica, a evidência gravada em
`data/oos_rota_valor_20_b3.json` em cartões e textos, e as frases
da seção. O Streamlit e a web mostram os mesmos textos e os mesmos números.
"""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

import core.b3_comparacao_estrategias as ce
import core.b3_estrategias_fundamentalistas as fe

#: A medição da carteira que a tela mostra: as até 20 empresas, com a régua da
#: §29 (`scripts/medir_rota_valor_20_b3.py`).
CAMINHO_MEDICAO = (Path(__file__).resolve().parents[1] / "data"
                   / "oos_rota_valor_20_b3.json")

#: A comparação das três estratégias da §29, que deu origem à escolha. Só as
#: medições e o veredito a leem; a tela não.
CAMINHO_COMPARACAO = (Path(__file__).resolve().parents[1] / "data"
                      / "oos_comparacao_estrategias_b3.json")

#: Chave do estado da sessão onde o "Rodar" da aba guarda a carteira de hoje.
CHAVE_ESTADO = "pb3_rota_valor"

#: Rótulo do braço da carteira na medição.
BRACO = fe.ROTA_VALOR


def selic_da_safra(selic_macro: dict | None, safra: int, taxa_padrao: float) -> float:
    """Selic do ano N-1 (ou a última antes dele), como na medição.

    Só sem nenhuma observação até N-1 usa ``taxa_padrao`` (a média da aba).
    """
    anos = [int(a) for a in (selic_macro or {}) if int(a) <= int(safra) - 1]
    if not anos:
        return float(taxa_padrao)
    return float(selic_macro[max(anos)] if max(anos) in selic_macro
                 else selic_macro[str(max(anos))])


def formar_hoje(resultados: list[dict], df_decisao: pd.DataFrame | None, *,
                selic: float, perfil: str, hoje=None) -> dict | None:
    """Carteira "rota de valor" da safra corrente, com o universo da aba.

    Universo = todo nome com nota de hoje (``score_proximo``) em qualquer
    segmento processado, aprovado ou não, como o universo da safra na
    medição. Devolve ``None`` sem universo.
    """
    universo: set[str] = set()
    for res in resultados or []:
        universo.update(str(t).upper() for t in (res.get("score_proximo") or {}))
    if not universo:
        return None
    agora = pd.Timestamp.now() if hoje is None else pd.Timestamp(hoje)
    safra = int(agora.year)
    nomes = fe.carteira_rota_valor(df_decisao, universo, selic=selic)

    from core.b3_value_route import rank_value_opportunities
    quadro = fe._do_universo(df_decisao, universo)
    ranked = (rank_value_opportunities(quadro, selic=selic) if not quadro.empty
              else pd.DataFrame(columns=["Ticker", "classificacao"]))
    contagem = (ranked["classificacao"].value_counts().to_dict()
                if "classificacao" in ranked else {})
    return {
        "safra": safra,
        # A safra começa em abril; de janeiro a março a lista é prévia.
        "previa": agora < pd.Timestamp(year=safra, month=4, day=1),
        "perfil": str(perfil),
        "selic": float(selic),
        "n_universo": len(universo),
        "n_com_dado": int(len(quadro)),
        "contagem": {str(k): int(v) for k, v in contagem.items()},
        "pesos": fe.pesos_iguais(nomes),
        "tabela": ranked,
        "versao": fe.VERSAO,
    }


def tabela_para_exibicao(tabela: pd.DataFrame | None) -> pd.DataFrame:
    """As oportunidades, na ordem da rota, com as colunas que explicam a escolha."""
    from core.b3_value_route import OPORTUNIDADE
    if tabela is None or tabela.empty or "classificacao" not in tabela:
        return pd.DataFrame()
    t = tabela[tabela["classificacao"] == OPORTUNIDADE].copy()
    if t.empty:
        return pd.DataFrame()
    t["Ticker"] = t["Ticker"].astype(str)
    t = t.sort_values(["valor_score", "margem_valor", "Ticker"],
                      ascending=[False, False, True], kind="mergesort")
    return pd.DataFrame({
        "Ticker": t["Ticker"],
        "Nota da rota": pd.to_numeric(t["valor_score"], errors="coerce"),
        COL_MARGEM: pd.to_numeric(t["margem_valor"], errors="coerce") * 100,
        "Folga de solvência": pd.to_numeric(t["forca_solvencia"], errors="coerce"),
        "Por quê": t["explicacao"].astype(str),
    }).reset_index(drop=True)


def _pct_ou_none(v):
    return None if v is None else float(v) * 100


def renda_ano_a_ano(dados: dict | None) -> pd.DataFrame:
    """Renda e capital por safra: rota de valor ao lado de pesos iguais.

    O investidor gasta os dividendos; o capital cresce só pelo preço
    (`core.b3_comparacao_estrategias.trajetoria_de_renda`).
    """
    if not dados:
        return pd.DataFrame()
    rota = (((dados.get("estrategias") or {}).get(BRACO) or {}).get("renda") or {})
    ew = ((dados.get("pesos_iguais") or {}).get("renda") or {})
    por_ew = {int(a["safra"]): a for a in ew.get("anos") or []}
    linhas = []
    for a in rota.get("anos") or []:
        s = int(a["safra"])
        b = por_ew.get(s) or {}
        linhas.append({
            "Safra": s,
            "Renda da rota (R$)": a.get("renda"),
            "Renda de pesos iguais (R$)": b.get("renda"),
            # Sem dado fica vazio (None), nunca zero: zero seria renda medida.
            "Dividendos recebidos pela rota (%)": _pct_ou_none(a.get("renda_caixa")),
            "Retorno da rota (%)": _pct_ou_none(a.get("retorno")),
            "Capital da rota no início (R$)": a.get("capital_inicio"),
        })
    return pd.DataFrame(linhas)


def avisos_da_medicao(dados: dict | None, perfil_ativo: str | None,
                      versao_metodologia: str, versao_presets: str) -> list[str]:
    """Ressalvas que a tela tem de dizer sobre a medição gravada."""
    if not dados or BRACO not in (dados.get("estrategias") or {}):
        return ["Ainda não há medição gravada desta carteira."]
    motivos = ce.motivos_vencida(dados, versao_metodologia, versao_presets)
    avisos = []
    if motivos:
        avisos.append("A medição gravada é de uma versão anterior do método ("
                      + "; ".join(motivos) + "). O número abaixo pode não valer "
                      "para a carteira de hoje.")
    perfil_medido = str(dados.get("perfil") or "")
    if perfil_ativo and perfil_medido and str(perfil_ativo) != perfil_medido:
        avisos.append(f"A medição usou o perfil “{perfil_medido}”; a aba rodou "
                      f"com “{perfil_ativo}”. O universo muda com o perfil.")
    return avisos


#: Nome dos testes da §29 em palavras simples, para a ressalva da tela.
_TESTES_EM_PALAVRAS = {
    "r1_retorno": "o de retorno acima de pesos iguais",
    "r2_dividendo_crescente": "o de renda que cresce sem cair mais vezes que pesos iguais",
    "r3_valorizacao": "o de capital final pelo preço acima de pesos iguais",
}


def ressalva_da_regra(dados: dict | None) -> str | None:
    """Os testes da régua da §29 em que a carteira falhou, em palavras.

    Lê ``decisao.falhou`` do arquivo gravado. Sem falha, devolve ``None``. Vai
    para Configurações → Restrições, dentro de `detalhe_medicao`.
    """
    if not dados or BRACO not in (dados.get("estrategias") or {}):
        return None
    rota = dados["estrategias"][BRACO]
    falhou = (rota.get("decisao") or {}).get("falhou") or []
    if not falhou:
        return None
    renda = rota.get("renda") or {}
    renda_ew = ((dados.get("pesos_iguais") or {}).get("renda") or {})
    testes = ", ".join(_TESTES_EM_PALAVRAS.get(t, t) for t in falhou)
    texto = f"Pela régua da medição, a carteira não passa em: {testes}."
    if "r2_dividendo_crescente" in falhou:
        texto += (f" A renda dela caiu em {_fmt_int(renda.get('quedas_de_renda'))} "
                  f"anos, contra {_fmt_int(renda_ew.get('quedas_de_renda'))} de pesos "
                  "iguais.")
    return texto + " Ela é a carteira da aba por escolha do usuário."


def _fmt_pp(v) -> str:
    return "—" if v is None else f"{v * 100:+.1f} pp".replace(".", ",")


def _fmt_pct(v) -> str:
    return "—" if v is None else f"{v * 100:.1f}%".replace(".", ",")


def _fmt_int(v) -> str:
    """Trajetória insuficiente grava None: mostra "—", nunca "None"."""
    return "—" if v is None else str(int(v))


def _fmt_mil(v) -> str:
    if v is None:
        return "—"
    return f"R$ {v / 1000:,.0f} mil".replace(",", ".")


def _ic(resumo: dict) -> tuple[str | None, bool | None]:
    lo, hi = (resumo.get("ic95") or [None, None])
    if lo is None:
        return None, None
    return (f"IC 95% [{_fmt_pp(lo)}; {_fmt_pp(hi)}]",
            True if lo > 0 else False if hi is not None and hi < 0 else None)


#: Margem = valor justo ÷ preço − 1. Passa de 100% quando o preço é menos da
#: metade do valor justo; por isso a coluna não se chama "desconto".
COL_MARGEM = "Valor justo acima do preço (%)"

AJUDA = {
    "Nota da rota": "0 a 100: 60% pela margem de segurança e 40% pela folga "
                    "de solvência. É a ordem da rota; os pesos da carteira "
                    "são iguais.",
    COL_MARGEM: ("Margem de segurança: quanto o valor justo (média de Graham "
                 "e Bazin disponíveis) está acima do preço. Entra a partir de "
                 "20%; 100% quer dizer que o preço é metade do valor justo."),
    "Folga de solvência": "0 a 100: quanto a empresa sobra em dívida/PL e "
                          "liquidez corrente frente aos limites da rota.",
    "Por quê": "O motivo da classificação, com as ressalvas.",
}


#: Título e legenda da seção, iguais no Streamlit e na web.
TITULO = "💎 Carteira de ações: rota de valor"
LEGENDA = (
    "Até **20 empresas**, em partes iguais e com um papel por empresa. Entram as "
    "que estão **baratas frente ao seu valor** (valor justo pelo menos 20% "
    "acima do preço, por Graham e Bazin) **e aguentam as dívidas** (dívida "
    "até 2,5 vezes o patrimônio e liquidez corrente de 1 ou mais). Bancos, "
    "seguradoras e holdings entram com o mesmo desconto, lucro e histórico "
    "de dividendos. A carteira é refeita uma vez por ano, em abril.")
SEM_LISTA = "Clique em **Gerar portfólio B3** para montar a lista de hoje."
SEM_OPORTUNIDADE = "Nenhuma empresa do universo de hoje passou na rota de valor."


def cartoes_evidencia(dados: dict) -> list[dict]:
    """Os seis cartões da evidência gravada, na ordem da tela.

    Cada cartão: ``titulo``, ``valor``, ``delta``, ``positivo`` e ``ajuda``.
    """
    rota = (dados.get("estrategias") or {}).get(BRACO) or {}
    vs = rota.get("vs_equal_weight") or {}
    com_ir = rota.get("com_ir_vs_equal_weight") or {}
    renda = rota.get("renda") or {}
    renda_ew = ((dados.get("pesos_iguais") or {}).get("renda") or {})

    def _cartao(titulo, valor, delta=None, positivo=None, ajuda=""):
        return {"titulo": titulo, "valor": valor, "delta": delta,
                "positivo": positivo, "ajuda": ajuda}

    return [
        _cartao("Retorno a mais que pesos iguais", _fmt_pp(vs.get("media")),
                None, None,
                "Excesso médio por ano, líquido do custo do giro, sobre "
                "dividir igualmente entre todo o universo da safra."),
        _cartao("O mesmo, depois do IR", _fmt_pp(com_ir.get("media")),
                None, None,
                "Com o imposto de 15% sobre o ganho das vendas de "
                "cada abril."),
        _cartao("Renda crescendo por ano", _fmt_pct(renda.get("crescimento_renda_aa")),
                f"pesos iguais {_fmt_pct(renda_ew.get('crescimento_renda_aa'))}", None,
                "Tendência dos dividendos de quem gasta a renda e "
                "deixa o capital crescer só pelo preço."),
        _cartao("Anos com renda menor", _fmt_int(renda.get("quedas_de_renda")),
                f"pesos iguais {_fmt_int(renda_ew.get('quedas_de_renda'))}", None,
                "Quantas vezes a renda do ano caiu frente à do ano anterior."),
        _cartao("R$ 100 mil viraram (só preço)", _fmt_mil(renda.get("capital_final")),
                f"pesos iguais {_fmt_mil(renda_ew.get('capital_final'))}", None,
                "Capital no fim das safras sem contar os dividendos, "
                "que foram gastos."),
        _cartao("Dividendos recebidos no período", _fmt_mil(renda.get("renda_total")),
                f"pesos iguais {_fmt_mil(renda_ew.get('renda_total'))}", None,
                "Soma da renda de todas as safras, a partir de R$ 100 mil."),
    ]


def leitura_evidencia(dados: dict) -> str:
    """O que o intervalo sustenta (vai para Restrições, não para a tela)."""
    import core.b3_oos_carteira as oos
    rota = (dados.get("estrategias") or {}).get(BRACO) or {}
    return oos.leitura_honesta(rota.get("vs_equal_weight") or {})


def rodape_evidencia(dados: dict) -> str:
    """Melhor safra, giro e tamanho da carteira (vai para Restrições)."""
    rota = (dados.get("estrategias") or {}).get(BRACO) or {}
    vs = rota.get("vs_equal_weight") or {}
    nomes = rota.get("nomes_por_safra") or {}
    tam = sorted(int(v) for v in nomes.values()) if nomes else []
    return (
        f"Medido em {len(dados.get('safras') or [])} safras "
        f"({html.escape(str(dados.get('janela') or '—'))}). Ressalvas: boa parte "
        f"da vantagem vem de {vs.get('melhor_safra', '—')}; sem esse ano, ela cai "
        f"para {_fmt_pp(vs.get('media_sem_melhor_safra'))}. A carteira troca cerca "
        f"de {_fmt_pct(rota.get('giro_medio_anual'))} dos nomes por ano"
        + (f" e teve de {tam[0]} a {tam[-1]} empresas" if tam else "")
        + ". Nove safras é pouco: use como ponto de partida, não como promessa.")


def detalhe_medicao(dados: dict) -> str:
    """O texto técnico da medição (vai para Configurações → Restrições).

    Os intervalos e as ressalvas saíram dos cartões em 30/12/2026, a pedido do
    usuário: a tela mostra a carteira, e a incerteza fica registrada aqui.
    """
    rota = (dados.get("estrategias") or {}).get(BRACO) or {}
    ic, _ = _ic(rota.get("vs_equal_weight") or {})
    ic_ir, _ = _ic(rota.get("com_ir_vs_equal_weight") or {})
    return (
        f"Retorno a mais que pesos iguais: {ic or 'sem intervalo'}; depois do IR: "
        f"{ic_ir or 'sem intervalo'}. {leitura_evidencia(dados)} "
        f"{ressalva_da_regra(dados) or ''} {rodape_evidencia(dados)} "
        "Régua da §29 (" + "; ".join(f"{k}: {v}" for k, v in
                                     (dados.get("regra") or {}).items()
                                     if k.startswith("r")) + "). Limites: "
        + "; ".join(dados.get("limites") or []) + f". Medição de "
        f"{str(dados.get('medido_em') or '')[:10]}, régua {dados.get('versao_regua')}, "
        f"perfil “{dados.get('perfil')}”. Escolha do usuário: "
        f"{(dados.get('decisao_do_usuario') or {}).get('padrao', '—')} "
        f"({(dados.get('decisao_do_usuario') or {}).get('motivo', '—')}).")


def texto_previa(estado: dict) -> str | None:
    """De janeiro a março a lista é prévia da safra que começa em abril."""
    if not estado.get("previa"):
        return None
    return (f"Prévia: a safra {estado['safra']} só começa em abril. A lista "
            "usa os dados de hoje e pode mudar até lá.")


def texto_safra(estado: dict, n: int) -> str:
    """Quantas empresas a carteira tem e o peso de cada uma."""
    peso = f"{100 / n:.1f}".replace(".", ",")
    return (f"Safra {estado['safra']}: **{n}** empresas, cada uma com {peso}% "
            "da carteira.")


def texto_cobertura(estado: dict) -> str:
    """A classificação do universo de hoje e o que a lista não passa."""
    cont = estado.get("contagem") or {}
    return (
        f"Classificação do universo de hoje: {cont.get('oportunidade', 0)} "
        f"oportunidade(s), {cont.get('armadilha_potencial', 0)} armadilha(s) "
        f"(barata mas sem solvência), {cont.get('sem_margem', 0)} sem desconto e "
        f"{cont.get('sem_evidencia', 0)} sem dado crítico; "
        f"{estado.get('n_universo', 0) - estado.get('n_com_dado', 0)} nome(s) do "
        f"universo sem múltiplos no quadro de hoje. Selic usada na ressalva de "
        f"ROIC: {_fmt_pct(estado.get('selic'))} (a do ano anterior à safra). A "
        "lista lê o último balanço e o preço de hoje; a medição leu o que se "
        "sabia em cada abril. Não passa pela guarda de entrada, pelo piso de "
        "qualidade, pelo portão de LLM nem pelos tetos de setor -- a medição "
        f"também não passou. Regra {estado.get('versao')}.")
