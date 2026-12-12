"""Regras da aba 📒 Carteira 20 (Empresas B3), sem Streamlit.

A tela do Streamlit (``views.carteira20_b3``) e a API web
(``api.empresas_b3_carteira20``) chamam estas mesmas funções: a validade do
desempenho e da medição contra o registro, a próxima revisão, os fechamentos
devidos, os valores dos cards, as tabelas e os textos.

Nada aqui treina, calcula carteira ou grava: só lê o registro append-only
``data/public/carteira20_registro.jsonl`` e os artefatos publicados
``carteira20_desempenho.json`` e ``carteira20_medicao.json``.

Os textos saem com ``R$`` puro. O Streamlit troca ``$`` por ``\\$`` na hora de
escrever, porque dois cifrões no mesmo markdown viram fórmula LaTeX.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

import core.carteira20 as c20
import core.carteira20_desempenho as cd
from core.glossario import RANK_IC_CURTO, RANK_IC_ESCALA

DESEMPENHO = c20.REGISTRO.parent / "carteira20_desempenho.json"
MEDICAO = c20.REGISTRO.parent / "carteira20_medicao.json"
LOGOS = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones"
# O publicador roda à noite sobre o pregão do dia; com fim de semana e feriado,
# 5 dias corridos sem pregão novo ainda é série em dia.
FOLGA_DIAS = 5

TITULO = ("Carteira 20", "📒",
          "20 ações da B3, revisão semestral, previsões gravadas antes dos retornos")
TITULO_CARTEIRA = ("Carteira vigente", "📒",
                   "Registrada antes da abertura do pregão em que passa a valer")
TITULO_DESEMPENHO = ("Desempenho", "📈",
                     "Desde o fechamento da execução, contra BOVA11, CDI e pesos iguais do "
                     "universo")
TITULO_MEDICAO = "Medição mensal do protocolo"
TITULO_EXPECTATIVA = ("O que a pesquisa espera", "🧪",
                      "Promissor no laboratório, não comprovado: é para isso que existe o "
                      "registro")
TITULO_HISTORICO = ("Histórico do registro", "🔗",
                    "Cada registro carrega o hash do anterior; nada é editado depois")

TEXTO_SEM_REGISTRO = "A Carteira 20 ainda não tem registro publicado."
TEXTO_SEM_REVISAO = "Nenhuma revisão registrada ainda."
TEXTO_PERIODO_CURTO = ("Período curto demais para concluir qualquer coisa: o protocolo só lê o "
                       "resultado com 12 meses e só dá veredito com 24")
TEXTO_HISTORICO = (
    "O hash é o SHA-256 da forma canônica do registro. Mudar um byte de um registro "
    "antigo quebra o hash dele e o elo do seguinte, e o teste do repositório fixa os "
    "hashes já publicados. Uma correção é um registro novo que cita o corrigido.")
TEXTO_AJUDA_CURVA = ("Por aportes: R$ 1.000 na execução e R$ 500 em cada fechamento. "
                     "Teórica: os R$ 1.000 sem aporte, como a curva diária.")
TEXTO_IPCA_PENDENTE = ("Mês com IPCA ainda não divulgado (o IBGE publica por volta do dia 10 "
                       "do mês seguinte) aparece com —.")
CURVAS_MEDICAO = (("aportes", "Por aportes"), ("teorica", "Teórica"))

LACUNA_REGISTRO = "tela.b3.carteira20.registro_ausente"
LACUNA_DESEMPENHO_PARADO = "tela.b3.carteira20.desempenho_parado"
LACUNA_DESEMPENHO_AUSENTE = "tela.b3.carteira20.desempenho_ausente"
LACUNA_MEDICAO_PENDENTE = "tela.b3.carteira20.medicao_pendente"
LACUNA_MEDICAO_ATRASADA = "tela.b3.carteira20.medicao_atrasada"

COLUNAS_HISTORICO = ("Seq", "Tipo", "Registrado em", "Resumo", "Hash", "Hash anterior")
COLUNAS_EXPECTATIVA = ("Período", "Rank-IC", "Excesso a.a. sobre pesos iguais", "t",
                       "Leitura")
CARTEIRAS_MEDICAO = (("carteira20", "Carteira 20"), ("pesos_iguais", "Pesos iguais"),
                     ("bova11", "BOVA11"), ("cdi", "CDI"))
COLUNAS_MEDICAO = ("Fechamento", "Aportado", *(r for _, r in CARTEIRAS_MEDICAO))
COLUNAS_POSICOES = ("Ação", "Quantidade", "Valor")

_COMPARACOES = (("etf", "Contra o ETF"), ("cdi", "Contra o CDI"),
                ("pesos_iguais", "Contra pesos iguais"))

SERIES = (("carteira20", "Carteira 20", "#00C896", 2.8, "solid"),
          ("carteira20_fracoes", "Carteira 20 em frações", "#00C896", 1.4, "dot"),
          ("pesos_iguais", "Pesos iguais do universo", "#F6C90E", 1.8, "solid"),
          ("bova11", "BOVA11", "#4A9EFF", 1.8, "solid"),
          ("cdi", "CDI", "#9CA3AF", 1.6, "dash"))


# -- Leitura ------------------------------------------------------------------

def _ler_json(caminho: str, mtime: float) -> dict:
    del mtime
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def _ler_registro(caminho: str, mtime: float) -> list[dict]:
    del mtime
    return c20.ler(caminho)


def ler_arquivo(caminho: Path | str, ler: Callable[[str, float], Any] = _ler_json) -> Any:
    """Conteúdo do arquivo, ou None se ele não existe ou não se lê.

    ``ler`` recebe o caminho e o mtime: quem guarda em cache usa o mtime para só
    ler de novo quando o arquivo muda.
    """
    p = Path(caminho)
    if not p.exists():
        return None
    try:
        return ler(str(p), p.stat().st_mtime)
    except (OSError, ValueError):
        return None


def ler_registro(caminho: Path | str = c20.REGISTRO,
                 ler: Callable[[str, float], list[dict]] = _ler_registro) -> list[dict] | None:
    """Registros da cadeia, ou None se o arquivo não existe ou não se lê."""
    return ler_arquivo(caminho, ler)


# -- Formatação ---------------------------------------------------------------

def pct(v: float | None, sinal: bool = False) -> str:
    if v is None:
        return "—"
    return f"{v * 100:{'+' if sinal else ''}.1f}%".replace(".", ",")


def reais(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:  # registro adulterado: a cadeia já acusa, a tela não cai
        return f"inválida ({iso})"


def momento(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        return datetime.fromisoformat(str(iso)).astimezone(c20.FUSO_B3).strftime(
            "%d/%m/%Y %H:%M")
    except ValueError:
        return f"inválido ({iso})"


def curto(h: str | None) -> str:
    return f"{h[:12]}…" if h else "—"


def frase(texto: str) -> str:
    """Texto do protocolo terminado em um ponto só."""
    return texto.rstrip(". ") + "."


def texto_aviso(aviso: str) -> str:
    """Aviso do publicador como a tela mostra."""
    return f"⚠️ {frase(aviso[:1].upper() + aviso[1:])}"


def _decimal(v: Any, casas: int) -> str:
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return f"{v:.{casas}f}".replace(".", ",")
    return str(v)


def _ticker(t: object) -> str:
    return str(t or "").strip().upper().replace(".SA", "")


# -- Validade dos artefatos ---------------------------------------------------

def medicao_do_registro(registros: list[dict], medicao: dict | None) -> dict | None:
    """A medição só vale para o registro de que ela fala: o mesmo protocolo e as
    mesmas revisões, cada uma com o corpo vigente de hoje.

    Revisão registrada depois da rodada não invalida o que foi medido antes
    dela; a tela só diz que a medição está atrasada.
    """
    if not (registros and medicao and medicao.get("meses")):
        return None
    if (medicao.get("protocolo") or {}).get("hash") != registros[0].get("hash"):
        return None
    vigentes = {r["registro"]["seq"]: r for r in c20.revisoes(registros)}
    for rv in medicao.get("revisoes") or []:
        atual = vigentes.get(rv.get("seq"))
        if (atual is None or rv.get("hash") != atual["registro"].get("hash")
                or rv.get("corpo_sha256") != cd.impressao_corpo(atual["corpo"])):
            return None
    return medicao


def desempenho_da_vigente(registros: list[dict], desempenho: dict | None) -> dict | None:
    """O artefato só vale para a revisão de que ele fala: mesmo hash e mesmo corpo vigente.

    O corpo conta à parte porque uma correção o substitui sem mudar o hash da
    revisão original.
    """
    atual = c20.vigente(registros)
    if not (atual and desempenho and desempenho.get("pregoes")):
        return None
    rev = desempenho.get("revisao") or {}
    if rev.get("hash") != atual["registro"].get("hash"):
        return None
    if rev.get("corpo_sha256") != cd.impressao_corpo(atual["corpo"]):
        return None
    return desempenho


def em_lotes(desempenho: dict | None) -> bool:
    """Artefato com a curva em ações inteiras; o ``schema`` 1 só tinha frações."""
    return bool(desempenho) and (desempenho.get("schema") or 1) >= 2


# -- Calendário ---------------------------------------------------------------

def proxima_revisao(registros: list[dict], hoje: date) -> dict | None:
    """Primeira formação do calendário ainda sem revisão.

    Fica visível até o prazo (abertura do pregão de execução) e, passado ele sem
    registro, continua visível marcada ``atrasada`` -- nunca é pulada em silêncio.
    """
    proto = c20.protocolo(registros) or {}
    feitas = {r["corpo"].get("data_formacao") for r in c20.revisoes(registros)}
    for c in (proto.get("calendario") or {}).get("planejado") or []:
        if c["data_formacao"] not in feitas:
            return {**c, "atrasada": hoje > date.fromisoformat(c["pregao_execucao"])}
    return None


def primeiro_fechamento(registros: list[dict]) -> date | None:
    """Último pregão do mês seguinte à execução da primeira revisão."""
    rv = c20.revisoes(registros)
    if not rv:
        return None
    try:
        execucao = date.fromisoformat(rv[0]["corpo"]["pregao_execucao"])
    except (KeyError, TypeError, ValueError):
        return None
    ano, mes = (execucao.year + 1, 1) if execucao.month == 12 else (execucao.year,
                                                                   execucao.month + 1)
    return c20.ultimo_pregao_do_mes(ano, mes)


def ultimo_fechamento(registros: list[dict], hoje: date) -> date | None:
    """O fechamento de mês mais recente até ``hoje``, desde o primeiro do protocolo."""
    fecha = primeiro_fechamento(registros)
    if fecha is None or hoje < fecha:
        return None
    ano, mes = hoje.year, hoje.month
    dia = c20.ultimo_pregao_do_mes(ano, mes)
    if dia > hoje:
        ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
        dia = c20.ultimo_pregao_do_mes(ano, mes)
    return dia if dia >= fecha else None


def _execucao_vigente(registros: list[dict]) -> str | None:
    return ((c20.vigente(registros) or {}).get("corpo") or {}).get("pregao_execucao")


def _execucao_primeira(registros: list[dict]) -> str | None:
    return ((c20.revisoes(registros) or [{}])[0].get("corpo") or {}).get("pregao_execucao")


# -- Cadeia e cards do topo ---------------------------------------------------

def cadeia(status: c20.StatusCadeia) -> dict[str, Any]:
    """Selo da cadeia de hashes: íntegra, ou quebrada com cada problema."""
    if status.integra:
        return {"integra": True, "erros": [],
                "texto": f"Cadeia íntegra: {status.n} registros, último hash "
                         f"{curto(status.ultimo_hash)}"}
    return {"integra": False, "erros": list(status.erros),
            "texto": f"Cadeia QUEBRADA: {len(status.erros)} problema(s)"}


def cards_topo(registros: list[dict], hoje: date) -> list[dict[str, Any]]:
    """Revisão vigente, próxima revisão e quantas revisões já foram registradas."""
    atual = c20.vigente(registros)
    prox = proxima_revisao(registros, hoje)
    if atual:
        corpo = atual["corpo"]
        vigente = {"rotulo": "Revisão vigente",
                   "valor": f"Formação {data_br(corpo.get('data_formacao'))}",
                   "delta": (f"Execução no fechamento de {data_br(corpo.get('pregao_execucao'))}"
                             + (" · ATRASADA" if corpo.get("atrasada") else "")),
                   "ajuda": "As 20 maiores pontuações do universo, a 5% cada."}
    else:
        vigente = {"rotulo": "Revisão vigente", "valor": "Nenhuma", "delta": None,
                   "ajuda": None}
    if not prox:
        delta = None
    elif prox["atrasada"]:
        delta = f"ATRASADA: o prazo era a abertura de {data_br(prox['pregao_execucao'])}"
    else:
        delta = f"Registro antes da abertura de {data_br(prox['pregao_execucao'])}"
    proxima = {"rotulo": "Próxima revisão",
               "valor": f"Formação {data_br(prox['data_formacao'])}" if prox else "—",
               "delta": delta,
               "ajuda": "Último pregão de abril e de outubro; o calendário está no protocolo."}
    contagem = {"rotulo": "Revisões registradas", "valor": str(len(c20.revisoes(registros))),
                "delta": "Conclusão só com 12 meses; veredito com 24",
                "ajuda": "Critério fixado no protocolo antes da primeira revisão."}
    return [vigente, proxima, contagem]


# -- Carteira vigente ---------------------------------------------------------

def cadastro_por_ticker(linhas: Iterable[Mapping[str, Any]]) -> dict[str, dict]:
    """Nome e setor por ticker, das linhas do cadastro de setores da B3."""
    saida = {}
    for linha in linhas:
        partes = [str(linha.get(c) or "").strip() for c in ("SETOR", "SUBSETOR")]
        saida[_ticker(linha.get("ticker"))] = {
            "nome": str(linha.get("nome_empresa") or "").strip(),
            "setor": " · ".join(p for p in partes if p and p.lower() != "nan")}
    return saida


def _metrica(rotulo: str, valor: str, tom: str = "") -> dict[str, str]:
    """``tom``: "pos", "neg", "nd" (não disponível) ou "" (neutro)."""
    return {"rotulo": rotulo, "valor": valor, "tom": tom}


def cards_ativos(corpo: dict, cadastro: Mapping[str, dict],
                 desempenho: dict | None) -> list[dict[str, Any]]:
    """Um card por ação da carteira vigente, na ordem da pontuação."""
    por_id = {a["id"]: a for a in (desempenho or {}).get("ativos") or []}
    ate = data_br(desempenho["dados_ate"])[:5] if desempenho else ""
    cards = []
    for i, c in enumerate(corpo.get("carteira") or [], start=1):
        tk = _ticker(c.get("ticker"))
        info = cadastro.get(tk) or {}
        ativo = por_id.get(c.get("id"))
        pontuacao = c.get("pontuacao")
        metricas = [_metrica("Pontuação", "—" if pontuacao is None
                             else f"{pontuacao:.3f}".replace(".", ",")),
                    _metrica("Peso-alvo", pct(c.get("peso_alvo")))]
        if ativo:
            ret = ativo.get("retorno") or 0.0
            metricas += [_metrica(f"Peso em {ate}", pct(ativo.get("peso_atual"))),
                         _metrica("Desde a execução", pct(ret, sinal=True),
                                  "pos" if ret > 0 else "neg" if ret < 0 else "")]
            if ativo.get("quantidade") is not None:
                q = int(ativo["quantidade"])
                metricas += [_metrica("Ações compradas", f"{q} {'ação' if q == 1 else 'ações'}",
                                      "" if q else "nd"),
                             _metrica("Preço na compra", reais(ativo.get("preco_compra") or 0))]
        else:
            metricas += [_metrica("Peso atual", "aguardando", "nd"),
                         _metrica("Desde a execução", "1º pregão", "nd")]
        cards.append({"ticker": tk, "nome": info.get("nome") or "—",
                      "setor": info.get("setor") or "Setor não cadastrado",
                      "rank": i, "logo": f"{LOGOS}/{tk}.png", "metricas": metricas})
    return cards


def legenda_carteira(corpo: dict, desempenho: dict | None) -> str:
    universo = (corpo.get("universo") or {}).get("n")
    return (
        f"Ordem e pontuação da formação de {data_br(corpo.get('data_formacao'))}: média dos "
        f"postos dos 4 modelos e do momento 12-2, entre {universo or '—'} ações líquidas. "
        "O retorno da ação é total (proventos reinvestidos), sem custos. "
        + ("Ações compradas é quantas ações inteiras cabem no alvo de 5% por ação, pelo "
           "fechamento da execução mais spread e corretagem; o peso atual é quanto essa "
           "posição representa hoje. " if em_lotes(desempenho) else
           "O peso atual é quanto a posição comprada a 5% representa hoje. ")
        + "Entre revisões, os aportes vão para as ações "
        "mais abaixo do peso-alvo, sem venda. Acompanhamento de pesquisa, não recomendação de "
        "compra ou venda.")


def nota_correcoes(atual: dict) -> str | None:
    if not atual.get("correcoes"):
        return None
    return (f"Esta revisão tem {len(atual['correcoes'])} correção(ões) registrada(s); "
            "os cards mostram o corpo corrigido.")


# -- Desempenho ---------------------------------------------------------------

def series(desempenho: dict) -> tuple:
    """No ``schema`` 1 a curva "carteira20" era a em frações: o rótulo diz isso."""
    if em_lotes(desempenho):
        return SERIES
    return tuple(("carteira20", "Carteira 20 em frações", *s[2:]) if s[0] == "carteira20"
                 else s for s in SERIES if s[0] != "carteira20_fracoes")


def grafico(desempenho: dict) -> dict[str, Any]:
    """Retorno líquido acumulado de cada curva: diário no 1º ano, mensal depois."""
    datas = desempenho["datas"]
    idx = cd.amostrar(datas)
    saida = []
    for chave, rotulo, cor, largura, traco in series(desempenho):
        valores = (desempenho.get("curvas") or {}).get(chave)
        if not valores:
            continue
        saida.append({"chave": chave, "rotulo": rotulo, "cor": cor, "largura": largura,
                      "traco": traco,
                      "valores": cd.retorno_acumulado([valores[i] for i in idx])})
    return {"datas": [datas[i] for i in idx], "marcadores": len(idx) <= 40, "series": saida}


def cards_desempenho(desempenho: dict) -> list[dict[str, Any]]:
    """Retorno líquido de cada curva e a diferença da Carteira 20 para ela."""
    finais = {k: v[-1] for k, v in (desempenho.get("curvas") or {}).items() if v}
    base = finais.get("carteira20")
    caixa = desempenho.get("caixa") or {}
    extra = {"carteira20": f" Inclui {reais(caixa['carteira20'])} de troco em caixa, que não "
                           "rende." if caixa.get("carteira20") is not None else "",
             "carteira20_fracoes": " Comprando frações de ação, sem spread e sem troco.",
             "bova11": f" {desempenho['cotas_bova11']} cotas inteiras e "
                       f"{reais(caixa['bova11'])} de troco em caixa."
                       if desempenho.get("cotas_bova11") is not None
                       and caixa.get("bova11") is not None else ""}
    cards = []
    for chave, rotulo, _cor, _l, _t in series(desempenho):
        v = finais.get(chave)
        if v is None:
            cards.append({"chave": chave, "rotulo": rotulo, "valor": "—", "delta": None,
                          "positivo": None, "ajuda": None})
            continue
        if chave == "carteira20" or base is None:
            delta, positivo = None, None
        else:
            dif = pct((base - v) / cd.CAPITAL, sinal=True).replace("%", " p.p.")
            delta, positivo = f"Carteira 20 {dif}", base >= v
        cards.append({"chave": chave, "rotulo": rotulo,
                      "valor": pct(v / cd.CAPITAL - 1, sinal=True), "delta": delta,
                      "positivo": positivo,
                      "ajuda": f"{reais(v)} líquidos de custo e IR, vendendo no último "
                               "fechamento." + extra.get(chave, "")})
    return cards


def legenda_desempenho(desempenho: dict, execucao: str | None) -> str:
    base = (desempenho.get("revisao") or {}).get("pregao_execucao") or execucao
    dados_ate = date.fromisoformat(desempenho["dados_ate"])
    return (
        f"{desempenho['pregoes']} pregão(ões) desde o fechamento de {data_br(base)}, "
        f"dados até {dados_ate:%d/%m/%Y}. Cada curva é R$ 1.000 aplicados no fechamento "
        "da execução e o que sobraria vendendo tudo no fechamento do dia: ações e BOVA11 "
        "pagam 0,30% na compra e na venda; BOVA11 e CDI pagam 15% de IR sobre o ganho; a "
        "venda de até R$ 20 mil de ações no mês é isenta. "
        + ("A Carteira 20 compra ações inteiras pelo fracionário, paga o spread medido no "
           "livro da B3 e guarda o troco em caixa, sem render; o BOVA11, cotas inteiras com "
           "o mesmo tratamento. A Carteira 20 em frações e os pesos iguais compram frações, "
           "sem spread: comparar as duas mede a escolha das ações; comparar a Carteira 20 "
           "com BOVA11 e CDI mede o que dá para obter de verdade. "
           if em_lotes(desempenho) else
           "Publicado antes da compra em ações inteiras: todas as curvas compram frações, "
           "sem spread e sem troco em caixa, e por isso não medem o que R$ 1.000 "
           "obteriam de verdade. ")
        + "Sem aporte nem rebalanceamento até a próxima revisão; os proventos são "
        "reinvestidos na própria ação.")


def estado_desempenho(registros: list[dict], hoje: date,
                      desempenho: dict | None) -> dict[str, Any]:
    """O que a seção Desempenho mostra: o artefato, ou por que ele não está lá.

    ``estado``: "publicado", "antes_da_execucao", "ausente" ou "sem_revisao".
    ``lacuna`` é o que vai para a aba Restrições: ``{"codigo", "texto"}``.
    """
    execucao = _execucao_vigente(registros)
    out: dict[str, Any] = {"estado": "sem_revisao", "alerta": None, "lacuna": None,
                           "vazio": None}
    if desempenho:
        out["estado"] = "publicado"
        dados_ate = date.fromisoformat(desempenho["dados_ate"])
        if (hoje - dados_ate).days > FOLGA_DIAS:
            out["alerta"] = (f"Dados até {dados_ate:%d/%m/%Y}: o desempenho diário não é "
                             "publicado desde então")
            out["lacuna"] = {"codigo": LACUNA_DESEMPENHO_PARADO,
                             "texto": "Carteira 20: desempenho diário parado em "
                                      f"{dados_ate:%d/%m/%Y}."}
    elif execucao and hoje <= date.fromisoformat(execucao):
        out["estado"] = "antes_da_execucao"
        out["vazio"] = (f"A carteira passa a valer no fechamento de {data_br(execucao)}; o "
                        "gráfico começa no primeiro pregão seguinte.")
    elif execucao:
        out["estado"] = "ausente"
        out["vazio"] = "O desempenho diário desde a execução ainda não foi publicado."
        out["lacuna"] = {"codigo": LACUNA_DESEMPENHO_AUSENTE,
                         "texto": "Carteira 20: desempenho diário não publicado "
                                  f"({DESEMPENHO.name}); rode scripts/carteira20_desempenho.py."}
    return out


# -- Medição mensal -----------------------------------------------------------

def linhas_medicao(medicao: dict, curva: str, real: bool) -> list[dict[str, str]]:
    """Um fechamento por linha: o aportado e o valor líquido de cada carteira.

    Em reais do início, cada valor é dividido pelo fator do IPCA do mês; mês
    sem IPCA divulgado fica com "—", nunca com o nominal no lugar.
    """
    linhas = []
    for m in medicao.get("meses") or []:
        bloco = m.get(curva) or {}
        fator = m.get("ipca_fator")

        def valor(v, fator=fator):
            if v is None or (real and fator is None):
                return "—"
            return reais(v / fator if real else v)

        aportado = bloco.get("aportado_real") if real else bloco.get("aportado")
        linha = {"Fechamento": data_br(m.get("fechamento")),
                 "Aportado": "—" if aportado is None else reais(aportado)}
        for chave, rotulo in CARTEIRAS_MEDICAO:
            linha[rotulo] = valor((bloco.get(chave) or {}).get("liquido"))
        linhas.append(linha)
    return linhas


def legenda_medicao(medicao: dict, curva: str) -> str:
    meses = medicao["meses"]
    c = (meses[-1].get(curva) or {}).get("carteira20") or {}
    return (
        "Cada valor é o que sobraria vendendo tudo no fechamento, antes do aporte do dia: "
        "spread de venda, 0,30% de corretagem e o IR que a venda geraria. "
        + ("Os R$ 500 entram em cada fechamento depois da medição e vão para as ações mais "
           "abaixo do peso, sem venda; os proventos caem em caixa e entram no aporte seguinte. "
           if curva == "aportes" else "Sem aporte; os proventos voltam para a própria ação. ")
        + f"Em {data_br(meses[-1]['fechamento'])}, a Carteira 20 tinha "
        f"{reais(c.get('caixa', 0.0))} em caixa, que não rende, e já tinha pagado "
        f"{reais(c.get('ir_pago', 0.0))} de IR e {reais(c.get('custos', 0.0))} de "
        "custos.")


def ipca_pendente(medicao: dict) -> bool:
    return any(m.get("ipca_fator") is None for m in medicao.get("meses") or [])


def rotulo_reais_do_inicio(registros: list[dict]) -> str:
    return f"Em reais de {data_br(_execucao_primeira(registros))} (IPCA)"


def posicoes_aportes(medicao: dict) -> dict[str, Any] | None:
    """Ações da curva por aportes depois do último aporte, ou None sem posição."""
    posicoes = medicao.get("posicoes_aportes") or []
    if not posicoes:
        return None
    return {"titulo": "Ações da curva por aportes depois do aporte de "
                      f"{data_br(medicao['meses'][-1]['fechamento'])}",
            "linhas": [{"Ação": p["ticker"], "Quantidade": p["quantidade"],
                        "Valor": reais(p["valor"])} for p in posicoes]}


def estado_medicao(registros: list[dict], hoje: date,
                   medicao: dict | None) -> dict[str, Any]:
    """O que a seção Medição mostra antes da tabela.

    ``estado``: "vazio" (nenhum mês fechou), "pendente" (fechou e não foi
    publicada) ou "publicada" (com ``alerta`` e ``lacuna`` se um fechamento
    devido ainda não foi medido).
    """
    fecha = primeiro_fechamento(registros)
    meses = (medicao or {}).get("meses") or []
    out: dict[str, Any] = {"estado": "publicada", "vazio": None, "alerta": None,
                           "lacuna": None}
    if not meses and (fecha is None or hoje <= fecha):
        out["estado"] = "vazio"
        out["vazio"] = ("Nenhum mês fechado ainda"
                        + (f": o primeiro fecha em {fecha.strftime('%d/%m/%Y')}."
                           if fecha else "."))
    elif not meses:
        out["estado"] = "pendente"
        out["alerta"] = (f"O primeiro mês fechou em {fecha.strftime('%d/%m/%Y')} e a medição "
                         "ainda não foi publicada")
        out["lacuna"] = {"codigo": LACUNA_MEDICAO_PENDENTE,
                         "texto": "Carteira 20: mês fechado sem medição publicada."}
    else:
        ultimo = date.fromisoformat(meses[-1]["fechamento"])
        devido = ultimo_fechamento(registros, hoje)
        if devido and devido > ultimo and (hoje - devido).days > FOLGA_DIAS:
            out["alerta"] = (f"O fechamento de {devido:%d/%m/%Y} ainda não foi medido; a "
                             f"medição publicada vai até {ultimo:%d/%m/%Y}")
            out["lacuna"] = {"codigo": LACUNA_MEDICAO_ATRASADA,
                             "texto": f"Carteira 20: fechamento de {devido:%d/%m/%Y} sem "
                                      "medição publicada."}
    return out


def regras_medicao(registros: list[dict]) -> list[str]:
    """Comparações e imposto do protocolo, uma frase cada."""
    regras = (c20.protocolo(registros) or {}).get("medicao") or {}
    comp = regras.get("comparacoes") or {}
    saida = [f"{rotulo}: {frase(comp[chave])}" for chave, rotulo in _COMPARACOES
             if comp.get(chave)]
    if regras.get("ir"):
        saida.append(f"Imposto: {frase(regras['ir'])}")
    return saida


# -- Expectativa e histórico --------------------------------------------------

NOTA_RANK_IC = ("Rank-IC: correlação, de −1 a +1, entre a ordem que o score "
                "deu às empresas e a ordem dos retornos que elas tiveram "
                "depois. " + RANK_IC_ESCALA.split(": ", 1)[1])
AJUDA_RANK_IC = RANK_IC_CURTO


def linhas_expectativa(registros: list[dict]) -> list[dict[str, Any]]:
    """Resultados fora da amostra do protocolo, com os valores crus."""
    exp = (c20.protocolo(registros) or {}).get("expectativa") or {}
    return [{"Período": f.get("periodo"), "Rank-IC": f.get("ic"),
             "Excesso a.a. sobre pesos iguais": f.get("excesso_aa"), "t": f.get("t"),
             "Leitura": f.get("leitura") or f.get("pior_ano") or "—"}
            for f in exp.get("fora_da_amostra") or []]


def expectativa(registros: list[dict]) -> dict[str, Any] | None:
    """O que a pesquisa espera e o critério de conclusão, ou None sem expectativa.

    As linhas saem formatadas em texto, como a tela web mostra; o Streamlit usa
    ``linhas_expectativa`` com os valores crus e formata na coluna.
    """
    proto = c20.protocolo(registros) or {}
    exp, crit = proto.get("expectativa") or {}, proto.get("criterio") or {}
    if not exp:
        return None
    linhas = []
    for linha in linhas_expectativa(registros):
        excesso = linha["Excesso a.a. sobre pesos iguais"]
        linhas.append({
            "Período": linha["Período"] if linha["Período"] is not None else "—",
            "Rank-IC": _decimal(linha["Rank-IC"], 3),
            "Excesso a.a. sobre pesos iguais": (
                f"{excesso * 100:.2f}%".replace(".", ",")
                if isinstance(excesso, (int, float)) else _decimal(excesso, 2)),
            "t": _decimal(linha["t"], 2),
            "Leitura": linha["Leitura"]})
    criterio = [f"{rotulo}: {frase(crit[chave])}"
                for chave, rotulo in (("minimo", "Mínimo"), ("veredito", "Veredito"),
                                      ("mudanca", "Mudanças")) if crit.get(chave)]
    return {"resumo": f"Expectativa: {frase(exp.get('resumo') or '—')}",
            "linhas": linhas, "nota_rank_ic": NOTA_RANK_IC if linhas else None,
            "contra_o_indice": (f"Contra o índice: {frase(exp['contra_o_indice'])}"
                                if exp.get("contra_o_indice") else None),
            "criterio": criterio}


def linhas_historico(registros: list[dict]) -> list[dict[str, Any]]:
    linhas = []
    for r in registros:
        corpo = r.get("corpo") or {}
        if r.get("tipo") == "protocolo":
            resumo = f"Receita {corpo.get('versao_receita') or '—'} congelada"
        elif r.get("tipo") == "revisao":
            resumo = (f"Formação {data_br(corpo.get('data_formacao'))} · execução "
                      f"{data_br(corpo.get('pregao_execucao'))}"
                      + (" · atrasada" if corpo.get("atrasada") else ""))
        else:
            ref = corpo.get("referencia") or {}
            resumo = f"Corrige o registro {ref.get('seq')}: {corpo.get('motivo') or '—'}"
        linhas.append({"Seq": r.get("seq"), "Tipo": r.get("tipo"), "Registrado em":
                       momento(r.get("registrado_em")), "Resumo": resumo,
                       "Hash": r.get("hash"), "Hash anterior": r.get("hash_anterior") or "—"})
    return linhas


# -- A aba inteira ------------------------------------------------------------

def _tabela(colunas: Iterable[str], linhas: list[dict[str, Any]]) -> dict[str, Any]:
    colunas = list(colunas)
    return {"colunas": colunas, "linhas": [[ln.get(c) for c in colunas] for ln in linhas]}


def _medicao_curva(medicao: dict, curva: str) -> dict[str, Any]:
    return {"nominal": _tabela(COLUNAS_MEDICAO, linhas_medicao(medicao, curva, False)),
            "real": _tabela(COLUNAS_MEDICAO, linhas_medicao(medicao, curva, True)),
            "legenda": legenda_medicao(medicao, curva)}


def montar(registros: list[dict] | None, desempenho_bruto: dict | None,
           medicao_bruta: dict | None, hoje: date,
           cadastro: Mapping[str, dict]) -> dict[str, Any]:
    """Tudo o que a aba mostra, em dados prontos para a tela.

    ``lacunas`` lista ``{"codigo", "texto"}`` na ordem em que o Streamlit as
    registra. A API as devolve em ``avisos``; o Streamlit as manda para a aba
    Restrições.
    """
    titulos = {"carteira": TITULO_CARTEIRA, "desempenho": TITULO_DESEMPENHO,
               "medicao": TITULO_MEDICAO, "expectativa": TITULO_EXPECTATIVA,
               "historico": TITULO_HISTORICO}
    if not registros:
        return {"estado": "sem_registro", "titulo": TITULO, "titulos": titulos,
                "mensagem": TEXTO_SEM_REGISTRO,
                "lacunas": [{"codigo": LACUNA_REGISTRO,
                             "texto": "Registro da Carteira 20 ausente ou ilegível "
                                      f"({c20.REGISTRO.name}); rode "
                                      "scripts/carteira20_revisao.py."}]}
    lacunas: list[dict[str, str]] = []
    atual = c20.vigente(registros)
    desempenho = desempenho_da_vigente(registros, desempenho_bruto)
    medicao = medicao_do_registro(registros, medicao_bruta)

    carteira = None
    if atual:
        carteira = {"cards": cards_ativos(atual["corpo"], cadastro, desempenho),
                    "legenda": legenda_carteira(atual["corpo"], desempenho),
                    "correcoes": nota_correcoes(atual)}

    est_des = estado_desempenho(registros, hoje, desempenho)
    if est_des["lacuna"]:
        lacunas.append(est_des["lacuna"])
    bloco_des: dict[str, Any] = {"periodo_curto": TEXTO_PERIODO_CURTO, **est_des,
                                 "cards": [], "grafico": None, "legenda": None, "avisos": []}
    if desempenho:
        bloco_des.update(cards=cards_desempenho(desempenho), grafico=grafico(desempenho),
                         legenda=legenda_desempenho(desempenho, _execucao_vigente(registros)),
                         avisos=[texto_aviso(a) for a in desempenho.get("avisos") or []])

    est_med = estado_medicao(registros, hoje, medicao)
    if est_med["lacuna"]:
        lacunas.append(est_med["lacuna"])
    bloco_med: dict[str, Any] = {**est_med, "regras": regras_medicao(registros),
                                 "curvas": None, "ajuda_curva": TEXTO_AJUDA_CURVA,
                                 "rotulo_real": rotulo_reais_do_inicio(registros),
                                 "ipca_pendente": None, "posicoes": None, "avisos": []}
    if medicao:
        posicoes = posicoes_aportes(medicao)
        bloco_med.update(
            curvas=[{"chave": chave, "rotulo": rotulo, **_medicao_curva(medicao, chave)}
                    for chave, rotulo in CURVAS_MEDICAO],
            ipca_pendente=TEXTO_IPCA_PENDENTE if ipca_pendente(medicao) else None,
            posicoes=None if posicoes is None else {
                "titulo": posicoes["titulo"],
                **_tabela(COLUNAS_POSICOES, posicoes["linhas"])},
            avisos=[texto_aviso(a) for a in medicao.get("avisos") or []])

    exp = expectativa(registros)
    if exp:
        linhas = exp.pop("linhas")
        exp = {**exp, "tabela": _tabela(COLUNAS_EXPECTATIVA, linhas),
               "ajuda_rank_ic": AJUDA_RANK_IC}
    return {"estado": "ok", "titulo": TITULO, "titulos": titulos, "mensagem": None,
            "cadeia": cadeia(c20.verificar_cadeia(registros)),
            "cards": cards_topo(registros, hoje),
            "carteira": carteira, "sem_revisao": TEXTO_SEM_REVISAO,
            "desempenho": bloco_des, "medicao": bloco_med, "expectativa": exp,
            "historico": {**_tabela(COLUNAS_HISTORICO, linhas_historico(registros)),
                          "legenda": TEXTO_HISTORICO},
            "lacunas": lacunas}
