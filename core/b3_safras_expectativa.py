"""Bloco 3 da seção safra a safra: "🎯 O que esperar da safra vigente".

Saiu de `views/portfolio_b3_safras.py` quando a seção foi para a web: a tela
legada (Streamlit) e a rota `api/empresas_b3_safras.py` leem daqui a mesma
medição (`_expectativa`) e os mesmos cartões e textos (`expectativa_para_tela`).

Puro: sem streamlit e sem banco. As leituras gravadas chegam prontas em
``fontes`` (`core.b3_safras_tela.fontes_medidas_da_expectativa`).

Três perguntas distintas, e é de propósito que elas não virem um número só:
**ordenar não é superar**. Um Rank-IC positivo diz que o score discriminou
retornos; ele não diz que a carteira bateu a Selic.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.b3_evidence import evidence_label
from core.b3_pooled_evidence import MIN_ATIVOS_ANO
from core.b3_safras import MIN_SAFRAS_LOO
from core.b3_safras_tela import _EXCESSO_EW, _EXCESSO_SELIC, _coluna_excesso
from core.glossario import explicacao_rank_ic, leitura_rank_ic

TITULO_EXPECTATIVA = "🎯 O que esperar da safra vigente"

LEGENDA_ORDENA_SUPERA = (
    "**Ordena?** responde se o score coloca as empresas na mesma ordem em "
    "que os retornos delas vieram no ano seguinte (Rank-IC). **Supera?** "
    "responde outra pergunta: se isso virou dinheiro a mais. Ordenar não é "
    "superar.")

PERIODO_RANK_IC = "no ano seguinte"


def _ics_por_ano(resultados: list[dict],
                 pares: list[tuple] | None = None) -> dict[int, float]:
    """Um Rank-IC por ANO sobre o universo agrupado (rodada 2, A-1).

    Usa `pooled_yearly_ics`, a MESMA redução que `_render_evidencia_universo`
    aplica no bloco logo acima desta tela. Ler `rank_ic_values` (a lista
    anual DE UM SEGMENTO) e concatenar entre segmentos faria `n` valer
    `segmentos × anos`, e o teste t trataria a mesma ordenação de mercado,
    recontada uma vez por segmento, como observações independentes.

    Sem `ic_pairs` devolve vazio: o bloco diz que não pôde medir. Cair no
    `rank_ic_values` concatenado seria trocar "não medi" por um número
    inflado.
    """
    from core.b3_pooled_evidence import pooled_yearly_ics

    # `pares` entra pronto quando quem chama ja os tem: a lista e a mais
    # larga do bloco (todos os ativos x todos os anos x todos os
    # segmentos) e `_expectativa` precisava dela para a limitacao, entao
    # percorre-la duas vezes era trabalho duplicado, nao seguranca.
    if pares is None:
        pares = _pares_de_ic(resultados)
    return pooled_yearly_ics(pares) if pares else {}


def _pares_de_ic(resultados: list[dict]) -> list[tuple]:
    """Observações (ano, score, retorno) de TODOS os segmentos, sem reduzir.

    Existe separada porque a mensagem de limitação precisa distinguir duas
    ausências opostas que `ics_por_ano == {}` confunde: *não chegaram
    pares* e *chegaram pares, mas nenhum ano juntou ativos suficientes*.
    Discriminar por `rank_ic_values` respondia a outra pergunta — a lista
    por segmento pode existir com zero pares, e a tela culpava a ausência
    errada.
    """
    pares: list[tuple] = []
    for res in (resultados or []):
        pares.extend(res.get("ic_pairs") or [])
    return pares


def _observacoes_por_ano(pares: list[tuple]) -> dict[int, int]:
    """Quantas observacoes finitas cada ano trouxe — o mesmo filtro que
    `pooled_yearly_ics` aplica antes de exigir `MIN_ATIVOS_ANO`.

    Existe para a mensagem de limitacao DERIVAR a causa em vez de assumir
    uma delas: o ano tambem e descartado quando os postos sao degenerados
    (score ou retorno identico no ano inteiro), e a frase que culpava
    sempre o minimo de ativos se contradizia — com 6 pares num unico ano
    ela imprimia "6 observacao(oes) chegaram, mas nenhum ano juntou os 5
    ativos minimos".
    """
    contagem: dict[int, int] = {}
    for item in pares or []:
        try:
            ano, score, retorno = int(item[0]), float(item[1]), float(item[2])
        except (TypeError, ValueError, IndexError):
            continue
        if not (np.isfinite(score) and np.isfinite(retorno)):
            continue
        contagem[ano] = contagem.get(ano, 0) + 1
    return contagem


def _fmt_p(valor: float) -> str:
    """p-valor em formato que preserva a ORDEM DE GRANDEZA.

    Com `.3f` fixo, 2.255 dos 13.040 casos robustos de uma amostragem de
    20.000 (17,3% dos selos verdes) imprimiam "entre 0.000 e 0.000": as
    bandas reais desses casos estao na casa de 1e-7, e o "por quanto
    passou" — que saiu do tooltip justamente para ser lido — virava zero
    visual. Abaixo de 0,001 a notacao cientifica diz o que o `.3f` apaga.
    """
    return f"{valor:.1e}" if abs(valor) < 0.001 else f"{valor:.3f}"


def _texto_banda_p(loo: dict) -> str:
    """Margem medida do leave-one-out: a banda de p-valores das
    subamostras contra `alpha`. Contagem diz quantos viram; só a banda diz
    por quanto. Vazio quando não há banda calculável."""
    baixo, alto = loo.get("p_banda", (None, None))
    if baixo is None or alto is None:
        return ""
    return (f"Tirando um ano de cada vez, o p-valor fica entre "
            f"{_fmt_p(baixo)} e {_fmt_p(alto)} (α = {loo['alpha']:.2f}).")


def _ajuda_ordena(veredito) -> str:
    """Ajuda do card mais forte: amplitude e efeito mínimo detectável.

    A premissa de independência NÃO fica aqui — ela qualifica o selo mais
    forte da tela e saiu para `_nota_independencia`, que a view publica em
    texto visível. `ajuda` vira o atributo `title=` do card
    (`design/componentes.py`), isto é, tooltip de hover: invisível no
    toque e invisível para quem não passa o mouse. Ressalva que só aparece
    no hover é ressalva que não foi publicada.
    """
    partes = [f"{veredito.anos_medidos} ano(s) de Rank-IC (correlação, de −1 "
              "a +1, entre a ordem do score e a ordem dos retornos do ano "
              "seguinte)"]
    mde = veredito.efeito_minimo_detectavel
    if mde is not None:
        partes.append(f"Efeito mínimo detectável: {mde:.3f}")
    return ". ".join(partes)


def _nota_independencia(anos: list[int]) -> str:
    """Premissa que o teste t assume e os dados não garantem — visível.

    Derivada da medição, nunca fixa (este projeto já publicou texto de
    limitação que envelheceu invertido e continuou soando como rigor):
    cita quantos anos entraram, quais, e o maior bloco consecutivo, que é
    a sobreposição de regime que o teste ignora.
    """
    if not anos:
        return ""
    corrida = maior = 1
    for anterior, atual in zip(anos, anos[1:]):
        corrida = corrida + 1 if atual == anterior + 1 else 1
        maior = max(maior, corrida)
    return (f"O teste trata os {len(anos)} anos ({anos[0]}–{anos[-1]}, até "
            f"{maior} consecutivos) como independentes. Anos vizinhos "
            "compartilham universo e regime de mercado, então o p-valor é "
            "otimista.")


def _frase(*partes: str) -> str:
    """Junta pedaços de texto já pontuados, sem deixar espaço órfão quando
    um deles é vazio (a banda não é calculável em toda amostra)."""
    return " ".join(p.strip() for p in partes if p and p.strip())


def _expectativa(resultados: list[dict], tabela: pd.DataFrame,
                 fontes: dict | None = None) -> dict:
    """Tudo que o Bloco 3 publica, derivado das leituras — sem streamlit.

    ``fontes`` (de `fontes_medidas_da_expectativa`) troca a reconstrução com
    os segmentos de hoje pelas medições gravadas, peça a peça: as bandas
    leem as safras escolhidas em cada abril, e Ordena?/Fragilidade leem o
    Rank-IC de cada ano sobre o universo sem portão. O que faltar na
    medição segue na reconstrução, e ``fonte`` diz qual entrou onde.

    Três perguntas distintas, e é de propósito que elas não virem um
    número só: **ordenar não é superar**. Um Rank-IC positivo diz que o
    score discriminou retornos; ele não diz que a carteira bateu a Selic.
    Fundir os dois num "retorno esperado" leria como previsão um resultado
    que a amostra não sustenta.

    Regras fechadas nesta task:

    - a população da banda é `attrs["safras_completas"]`, nunca
      `tabela["Completa"]` — mesma população das médias do Bloco 1. Uma
      safra de janela fechada e zero pregão observado não é evidência;
    - a fragilidade NÃO é medida re-semeando o bootstrap (trocar a semente
      só troca ruído de Monte Carlo) e sim por leave-one-out sobre as
      safras. O veredito da B3 já passou a APROVADO por 0,004 e reprovava
      de novo ao tirar uma safra — quem enxerga isso é o LOO;
    - o veredito do card "Ordena?" sai de `veredito_do_rank_ic`, o MESMO
      critério que o leave-one-out aplica (rodada de correção 1, F-1).
      Dois critérios homônimos publicavam vereditos opostos lado a lado;
    - abaixo de `MIN_SAFRAS_LOO` o card de fragilidade sai "—" e sem cor
      (F-2): "0 safra(s)" em verde tem duas causas opostas, e só uma delas
      é robustez;
    - todo texto de limitação sai da medição. `limitacao_banda` cita a
      contagem observada de safras mensuráveis, para não virar uma frase
      fixa que envelhece invertida e continua soando como rigor;
    - a população do veredito é **um Rank-IC por ano** (rodada 2, A-1).
      Antes, `ic_values` concatenava `rank_ic_values` de todos os
      segmentos, então `n` era *segmento × ano* e o teste t tratava a
      mesma ordenação de mercado, recontada uma vez por segmento, como
      observações independentes. Medido: os MESMOS 8 ICs anuais
      replicados por 20 segmentos (zero informação nova) moviam a tela de
      "Inconclusivo / fragilidade 2 sem cor" para "Evidência a favor /
      fragilidade 0 em VERDE", com a ajuda dizendo "160 ano(s)" para 8
      anos de dado. A redução vem de `pooled_yearly_ics`, a MESMA função
      que o bloco "Evidência no universo" usa logo acima — dois critérios
      homônimos sobre o mesmo dado, com populações diferentes, é o defeito
      que o F-1 fechou um bloco abaixo;
    - o verde da fragilidade exige veredito CONCLUSIVO (rodada 2, A-2).
      "0 safra(s)" ao lado de "Inconclusivo" afirma robustez da
      *ignorância*, e isso acontecia em 50,8% dos casos inconclusivos.
    """
    from core.b3_safras import (
        bootstrap_excesso,
        fragilidade_leave_one_out,
        veredito_do_rank_ic,
    )

    fontes = fontes or {}
    ic_medido = fontes.get("ics_por_ano") is not None
    banda_medida = bool(fontes.get("excessos_medidos"))

    if ic_medido:
        # O Rank-IC gravado já é um por ano (universo inteiro, sem portão):
        # os pares dos segmentos aprovados hoje não entram.
        pares: list[tuple] = []
        ics_por_ano = dict(fontes["ics_por_ano"])
    else:
        pares = _pares_de_ic(resultados)
        ics_por_ano = _ics_por_ano(resultados, pares)
    anos = sorted(ics_por_ano)
    ic_values = [ics_por_ano[ano] for ano in anos]

    medidas = set(tabela.attrs.get("safras_completas", []))
    completas = (tabela[tabela["Safra"].isin(medidas)]
                 if not tabela.empty else tabela)
    # B3-08: as bandas leem o excesso LÍQUIDO de custo de giro e IR quando a
    # tabela o traz -- é o que o investidor leva; o bruto vira referência
    # no texto de ajuda do card.
    col_selic, liquido = _coluna_excesso(tabela, _EXCESSO_SELIC)
    col_ew, _ = _coluna_excesso(tabela, _EXCESSO_EW)

    def _excessos(coluna: str) -> list[float]:
        if banda_medida:
            # As safras medidas já chegam em fração e só com o que foi
            # gravado; a coluna da reconstrução nomeia qual lista ler.
            chave = {col_selic: "selic", col_ew: "ew",
                     "Excesso s/ Selic (pp)": "selic_bruto",
                     "Excesso s/ EW (pp)": "ew_bruto"}[coluna]
            return list(fontes["excessos"].get(chave) or [])
        if completas.empty or coluna not in completas.columns:
            return []
        return [float(v) / 100.0 for v in completas[coluna] if pd.notna(v)]

    if banda_medida:
        # A medição grava o líquido e o bruto de toda safra.
        col_selic, col_ew, liquido = ("Excesso líquido s/ Selic (pp)",
                                      "Excesso líquido s/ EW (pp)", True)
    excessos = _excessos(col_selic)

    # F-1: o MESMO criterio que o leave-one-out usa. Antes o card chamava
    # `classify_evidence` sem p-valor e o LOO chamava com: a tela imprimia
    # "Inconclusivo" enquanto o motor interno concluia `evidencia_a_favor`,
    # e o card de fragilidade dava selo verde a um veredito que a tela nao
    # mostrava e que contradizia o card ao lado.
    veredito = veredito_do_rank_ic(ic_values)
    baixo, alto = bootstrap_excesso(excessos)
    # B3-01: o excesso sobre o equal-weight (o teste que importa: a Selic é
    # piso, o EW é o mercado) ganha o MESMO intervalo, sobre retornos já
    # saneados de saltos e winsorizados em `core.b3_safras`.
    excessos_ew = _excessos(col_ew)
    baixo_ew, alto_ew = bootstrap_excesso(excessos_ew)
    if liquido:
        bb, ba = bootstrap_excesso(_excessos("Excesso s/ Selic (pp)"))
        bb_ew, ba_ew = bootstrap_excesso(_excessos("Excesso s/ EW (pp)"))
    else:
        bb, ba, bb_ew, ba_ew = baixo, alto, baixo_ew, alto_ew
    loo = fragilidade_leave_one_out(ic_values)

    avisos: list[str] = []
    if baixo is not None and baixo <= 0 <= alto:
        avisos.append(
            f"O intervalo de 95% do excesso {'líquido ' if liquido else ''}"
            f"sobre a Selic vai de {baixo:+.1%} "
            f"a {alto:+.1%} por safra: ele **atravessa o zero**. Nesta "
            "amostra, o acaso pode explicar a vantagem observada. "
            "Ordenar não é superar: o Rank-IC pode mostrar que o motor "
            "separa bem os retornos, sem que isso vire ganho líquido."
        )
    if baixo_ew is not None and baixo_ew <= 0 <= alto_ew:
        avisos.append(
            f"O intervalo de 95% do excesso {'líquido ' if liquido else ''}"
            "sobre o equal-weight vai de "
            f"{baixo_ew:+.1%} a {alto_ew:+.1%} por safra: ele **atravessa o "
            "zero**. Nesta amostra, o acaso pode explicar a diferença para "
            "comprar o universo inteiro em partes iguais.")
    if loo["safras_que_viram"] > 0:
        avisos.append(
            f"O veredito muda se {loo['safras_que_viram']} dos "
            f"{loo['n_safras']} anos for removido. Se a conclusão depende de "
            "um ano só, ela não vale para a estratégia: vale para aquele ano."
        )

    # N-3: a causa vem do que `_ics_por_ano` VIU (os pares), não de
    # `rank_ic_values`. As duas ausências são opostas e a tela culpava a
    # errada: com pares presentes e nenhum ano elegível ela dizia "os pares
    # não vieram", e a frase correta ficava inalcançável três linhas abaixo.
    if anos:
        limitacao_ev = ""
    elif not pares:
        limitacao_ev = (
            "Veredito não publicado: os pares (ano, score, retorno) não "
            "vieram nos resultados, e só eles permitem reduzir a um Rank-IC "
            "por ano. A lista `rank_ic_values` está disponível, mas ela é "
            "por segmento — usá-la multiplicaria a mesma evidência pelo "
            "número de segmentos e inflaria a significância por √k.")
    else:
        # A-2: a causa sai da MEDIÇÃO. `pooled_yearly_ics` descarta o ano
        # por duas razões opostas — menos de `MIN_ATIVOS_ANO` observações,
        # ou postos degenerados (score ou retorno idêntico no ano inteiro,
        # `rank.std() <= 0`). A frase culpava sempre a primeira e chegava a
        # contradizer o próprio número que imprimia: com 6 pares num único
        # ano ela dizia que "nenhum ano juntou os 5 ativos mínimos".
        com_ativos = sorted(ano for ano, n in _observacoes_por_ano(pares).items()
                            if n >= MIN_ATIVOS_ANO)
        if not com_ativos:
            limitacao_ev = (
                f"Veredito não publicado: {len(pares)} observação(ões) (ano, "
                "score, retorno) chegaram, mas nenhum ano juntou os "
                f"{MIN_ATIVOS_ANO} ativos mínimos com score e retorno — sem "
                "isso o Rank-IC do ano não é calculável.")
        else:
            lista = ", ".join(str(ano) for ano in com_ativos)
            limitacao_ev = (
                f"Veredito não publicado: {len(pares)} observação(ões) (ano, "
                f"score, retorno) chegaram e {len(com_ativos)} ano(s) "
                f"({lista}) juntaram os {MIN_ATIVOS_ANO} ativos mínimos, mas "
                "em todos eles os postos são degenerados — score ou retorno "
                "idêntico no ano inteiro —, e sem variação nos postos o "
                "Rank-IC do ano não é calculável.")

    n_banda = len(excessos)
    if baixo is not None:
        limitacao = ""
    elif n_banda == 0:
        limitacao = ("Banda não publicada: nenhuma safra mensurável até "
                     "agora, e portanto nenhum excesso observado para "
                     "reamostrar.")
    else:
        limitacao = (f"Banda não publicada: {n_banda} safra(s) mensurável(is) "
                     "— abaixo de 2 não há dispersão entre safras para "
                     "reamostrar, e um ponto central sozinho seria um número "
                     "sem incerteza medida.")

    # F-2 + A-2: o zero da fragilidade tem TRÊS causas, e só uma é verde.
    # (a) amostra abaixo do piso -- não houve o que remover; (b) veredito
    # inconclusivo -- o zero afirma robustez da ignorância; (c) conclusão
    # medida que nenhuma remoção derruba. O texto do estado neutro carrega
    # a causa, derivada da própria medição.
    n_loo = loo["n_safras"]
    if not loo["medido"]:
        texto_frag, positivo_frag = "—", None
        ajuda_frag = (
            f"{n_loo} ano(s) com Rank-IC: abaixo de {MIN_SAFRAS_LOO} a taxa "
            "de virada do leave-one-out é a mesma para sinal nulo e para "
            "sinal forte (amplitude medida de 0,012 em n=3 contra 0,216 em "
            "n=4), então o número existiria sem carregar informação")
    else:
        texto_frag = f"{loo['safras_que_viram']} de {n_loo} anos"
        # A banda NAO se repete aqui: ela ja vai em `nota_fragilidade`,
        # que a view publica em `st.caption`. Repetida no `ajuda` (o
        # `title=` do card), quem passava o mouse lia a mesma frase duas
        # vezes -- e o tooltip nao e onde a margem precisa estar.
        if loo["robusto"]:
            positivo_frag = True
            ajuda_frag = f"Nenhum dos {n_loo} anos derruba o veredito."
        elif loo["safras_que_viram"] > 0:
            positivo_frag = False
            ajuda_frag = ("Quantos anos precisam sair para o veredito "
                          "virar.")
        elif not loo["conclusivo"]:
            positivo_frag = None
            ajuda_frag = (
                "Nesta amostra, remover um ano não é capaz de mudar o "
                "veredito — e o veredito é inconclusivo. Zero aqui é "
                "insensibilidade do teste sobre uma não-conclusão, não "
                "robustez.")
        else:
            # N-1: zero viradas sobre veredito CONCLUSIVO, sem selo verde.
            # O ramo anterior afirmava "o veredito é inconclusivo" ao lado
            # de um card dizendo "Evidência contra" — em [-0.1, -0.1, -0.1,
            # -0.5] as subamostras idênticas não têm dispersão, o p-valor
            # não existe e a margem some, mas a conclusão continua de pé.
            positivo_frag = None
            sem_p = sum(1 for p in loo["p_loo"] if p is None)
            causa = (
                f"{sem_p} das {n_loo} subamostras ficam sem dispersão entre "
                "os Rank-ICs e o p-valor nem existe nelas"
                if sem_p else
                f"a banda de p-valores atravessa α = {loo['alpha']:.2f}")
            ajuda_frag = (
                f"Nenhum dos {n_loo} anos derruba o veredito "
                f"({veredito.rotulo}), mas a margem não sustenta selo: "
                f"{causa}. A contagem diz que nenhum ano virou; sem margem, "
                "ela não diz por quanto.")

    # A banda de p-valores é o "por quanto passou" — e é ela que impede o
    # selo verde de ser lido como salvaguarda testada. Vai em texto
    # VISÍVEL: no `ajuda` ela virava `title=` do card, tooltip de hover, e
    # o usuário via "0 de 8 anos" em verde e mais nada.
    nota_frag = _texto_banda_p(loo) if loo["medido"] else ""
    if loo["medido"] and not nota_frag:
        # A-5: `p_banda == (None, None)` é o ÚNICO ramo em que a banda de
        # fato reprova o selo — e era justamente nele que `nota_fragilidade`
        # ficava vazia e a explicação da margem ausente vivia só no
        # tooltip, o oposto do que a banda saiu do `ajuda=` para fazer.
        sem_banda = sum(1 for p in loo["p_loo"] if p is None)
        nota_frag = (
            f"A margem não foi calculável: {sem_banda} das {n_loo} "
            "subamostras do leave-one-out ficam sem dispersão entre os "
            "Rank-ICs, e sem dispersão não há p-valor — o selo não é "
            "publicado porque a conclusão não tem por quanto, não porque "
            "ela tenha caído.")
    # N-5: as duas contagens da tela medem coisas diferentes e ficavam
    # lado a lado sem explicação — "Safras medidas: N" (janela fechada com
    # pregão) contra "0 de M anos" (anos com Rank-IC calculável).
    if loo["medido"] and n_banda and n_banda != n_loo:
        if ic_medido:
            nota_frag = _frase(
                nota_frag,
                f"A fragilidade conta os {n_loo} ano(s) de Rank-IC do "
                f"universo inteiro, não as {n_banda} safra(s) da carteira "
                "escolhida em cada abril: são populações diferentes.")
        else:
            nota_frag = _frase(
                nota_frag,
                f"A fragilidade conta os {n_loo} ano(s) com Rank-IC "
                f"calculável (≥ {MIN_ATIVOS_ANO} ativos no universo), não as "
                f"{n_banda} safra(s) mensurável(is) do bloco acima: são "
                "populações diferentes.")

    safras_banda = fontes.get("safras") or []
    if banda_medida:
        periodo = (f" ({safras_banda[0]}–{safras_banda[-1]})"
                   if safras_banda else "")
        fonte_banda = (f"**Supera?** e **Supera o mercado?** usam as {n_banda} "
                       f"safra(s) medidas{periodo} da líder de cada segmento, "
                       "cada uma com a carteira escolhida naquele abril.")
        ajuda_banda = (f"Intervalo de 95% por reamostragem de {n_banda} "
                       "safra(s), cada uma com a carteira escolhida naquele "
                       "abril")
        ajuda_banda_ew = ("Intervalo de 95% do excesso sobre pesos iguais no "
                          "universo daquele abril, por reamostragem das "
                          "mesmas safras")
    else:
        fonte_banda = ("**Supera?** e **Supera o mercado?** refazem cada "
                       "safra só com os segmentos que o portão aprova hoje, "
                       "que já conhece o passado: falta a medição gravada "
                       "da líder de cada segmento.")
        ajuda_banda = (f"Intervalo de 95% por reamostragem de {n_banda} "
                       "safra(s) mensurável(is)")
        ajuda_banda_ew = ("Intervalo de 95% do excesso sobre o equal-weight "
                          "do universo, com saltos de preço neutralizados e "
                          "retornos winsorizados a 1%/99% por safra")
    if ic_medido:
        med = fontes.get("medicao_ic") or {}
        quando = f", medido em {med['medido_em']}" if med.get("medido_em") else ""
        fonte_ic = ("**Ordena?** e **Fragilidade** usam o Rank-IC de cada "
                    "ano sobre o universo inteiro, sem portão e fora da "
                    f"amostra{quando}.")
    else:
        fonte_ic = ("**Ordena?** e **Fragilidade** usam o Rank-IC dos "
                    "segmentos que o portão aprova hoje, que já conhece o "
                    "passado.")
    avisos.extend(fontes.get("avisos") or [])

    return {
        "ic_values": ic_values,
        "anos": anos,
        "veredito": veredito,
        "ajuda_ordena": _ajuda_ordena(veredito),
        "nota_independencia": _nota_independencia(anos),
        "nota_fragilidade": nota_frag,
        "limitacao_evidencia": limitacao_ev,
        "texto_fragilidade": texto_frag,
        "positivo_fragilidade": positivo_frag,
        "ajuda_fragilidade": ajuda_frag,
        "banda": (baixo, alto),
        "banda_ew": (baixo_ew, alto_ew),
        "texto_banda_ew": (f"{baixo_ew:+.1%} a {alto_ew:+.1%}"
                           if baixo_ew is not None else "—"),
        "n_safras_banda": n_banda,
        "texto_banda": (f"{baixo:+.1%} a {alto:+.1%}"
                        if baixo is not None else "—"),
        "liquido": liquido,
        "texto_banda_bruta": (f"{bb:+.1%} a {ba:+.1%}"
                              if bb is not None else "—"),
        "texto_banda_ew_bruta": (f"{bb_ew:+.1%} a {ba_ew:+.1%}"
                                 if bb_ew is not None else "—"),
        "loo": loo,
        "avisos": avisos,
        "limitacao_banda": limitacao,
        "ajuda_banda": ajuda_banda,
        "ajuda_banda_ew": ajuda_banda_ew,
        "fonte": _frase(fonte_banda, fonte_ic),
        "banda_medida": banda_medida,
        "ic_medido": ic_medido,
    }


def _cartao(titulo: str, valor: str, *, delta: str | None = None,
            positivo: bool | None = None, ajuda: str | None = None) -> dict:
    return {"titulo": titulo, "valor": valor, "delta": delta,
            "positivo": positivo, "ajuda": ajuda}


def ic_medio(exp: dict) -> float | None:
    """Média dos Rank-ICs anuais finitos que o card "Ordena?" resume."""
    ics = [v for v in exp["ic_values"] if np.isfinite(v)]
    return float(np.mean(ics)) if ics else None


def cartoes_expectativa(exp: dict) -> list[dict]:
    """Os quatro cartões do Bloco 3, na ordem da tela: Ordena?, Supera?,
    Fragilidade e Supera o mercado?"""
    medio = ic_medio(exp)
    qual = "líquido" if exp["liquido"] else "bruto"
    baixo = exp["banda"][0]
    baixo_ew = exp["banda_ew"][0]
    return [
        _cartao("Ordena?", evidence_label(exp["veredito"]),
                delta=(f"Rank-IC médio {medio:+.3f}"
                       if medio is not None else None),
                ajuda=exp["ajuda_ordena"]),
        _cartao(f"Supera? (excesso {qual} s/ Selic)", exp["texto_banda"],
                positivo=(baixo is not None and baixo > 0),
                ajuda=(exp["ajuda_banda"]
                       + (f". Bruto: {exp['texto_banda_bruta']}"
                          if exp["liquido"] else ""))),
        _cartao("Fragilidade", exp["texto_fragilidade"],
                positivo=exp["positivo_fragilidade"],
                ajuda=exp["ajuda_fragilidade"]),
        _cartao(f"Supera o mercado? ({qual} s/ equal-weight)",
                exp["texto_banda_ew"],
                positivo=(baixo_ew is not None and baixo_ew > 0),
                ajuda=(exp["ajuda_banda_ew"]
                       + (f". Bruto: {exp['texto_banda_ew_bruta']}"
                          if exp["liquido"] else ""))),
    ]


def detalhes_expectativa(exp: dict) -> list[dict]:
    """Avisos e notas do Bloco 3, com o código que a aba Restrições usa.

    A ressalva e a margem vão em texto visível, não em tooltip: `ajuda`
    vira `title=` do card e não existe no toque."""
    itens = [{"codigo": "portfolio_b3.safras_expectativa_aviso", "texto": str(a)}
             for a in exp["avisos"] if a]
    for chave, codigo in (
            ("nota_independencia", "portfolio_b3.safras_nota_independencia"),
            ("nota_fragilidade", "portfolio_b3.safras_nota_fragilidade"),
            ("limitacao_evidencia", "portfolio_b3.safras_limitacao_evidencia"),
            ("limitacao_banda", "portfolio_b3.safras_limitacao_banda")):
        if exp[chave]:
            itens.append({"codigo": codigo, "texto": str(exp[chave])})
    return itens


def expectativa_para_tela(resultados: list[dict], tabela: pd.DataFrame,
                          fontes: dict | None = None) -> dict:
    """Tudo que o Bloco 3 mostra, em texto pronto: cartões, legendas,
    leitura e explicação do Rank-IC e os detalhes técnicos."""
    exp = _expectativa(resultados, tabela, fontes)
    medio = ic_medio(exp)
    return {
        "titulo": TITULO_EXPECTATIVA,
        "cartoes": cartoes_expectativa(exp),
        "legenda": LEGENDA_ORDENA_SUPERA,
        "fonte": exp["fonte"],
        "leitura": leitura_rank_ic(medio, periodo=PERIODO_RANK_IC) or None,
        "ic_medio": medio,
        "explicacao": explicacao_rank_ic(medio, periodo=PERIODO_RANK_IC),
        "detalhes": detalhes_expectativa(exp),
    }
