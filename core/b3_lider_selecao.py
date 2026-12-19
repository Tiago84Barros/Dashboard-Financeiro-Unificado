"""Estratégia "Líder de cada segmento" da Criação de Portfólio B3.

Saiu de `views/portfolio_b3.py` (dezembro de 2026) para que a API da web
monte a mesma carteira que a tela, sem importar a tela. A tela chama estas
funções na mesma ordem e com os mesmos controles; os nomes antigos com
sublinhado continuam na view como apelidos, porque scripts e testes leem de
lá.

A ordem dos passos é a de sempre:

1. por segmento aprovado (``selecionar_por_segmento``): o líder do Score, a
   maior participação quando cabe, o piso absoluto de qualidade, o filtro
   nota + fatores (opcional), o portão da Inteligência dos Ativos e, só
   quando ligado, o parecer de LLM (``aplicar_gate_qualitativo``);
2. orçamento igual por segmento e soma das duplicatas
   (``orcamento_e_dedup``);
3. piso de negociabilidade por classe (``aplicar_liquidez``);
4. diversificação por correlação e reponderação min-variance
   (``aplicar_correlacao``);
5. limite por ativo e tetos de setor e de ciclo (``aplicar_limites``);
6. a camada macro nos pesos, de novo projetada nos mesmos tetos
   (``aplicar_macro``), só na carteira viável e dentro dos limites.

O parecer de LLM é pago e só roda quando quem chama liga o portão: a tela
pela caixa "Parecer qualitativo (LLM) na seleção" e a web pela rota de
escrita ``/api/chat/empresas-b3/criacao/rodar-com-portao``. Os dois passam
``gate_quali`` montado sobre ``aplicar_gate_qualitativo``, cada um com o seu
avaliador (cache de sessão na tela, cache do pedido na web); sem ele, o passo
não roda.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core import pesos_por_score as _pps
from core.b3_aprovacao_segmento import margem_pct
from core.inteligencia_ativos import veredito

_log = logging.getLogger(__name__)

#: Cobertura mínima de pares com janela comum para a correlação decidir.
MIN_CORR_PAIR_COVERAGE = 0.60


def novo_quali_log() -> dict:
    return {"vetados": [], "substituicoes": [], "ressalvas": {},
            "nao_avaliados": {}, "avisos_ancoragem": {}}


def vetados_do_gate(log: dict | None) -> frozenset[str]:
    """Tickers que o parecer da IA vetou, para as trocas posteriores.

    As trocas de liquidez e de correlação recebem este conjunto e nunca
    trazem de volta uma empresa que o portão qualitativo rejeitou."""
    return frozenset(str(v.get("tk", "")).upper()
                     for v in (log or {}).get("vetados", []) if v.get("tk"))


def ranking_sem_vetados(ranked: list[tuple[str, float]],
                        vetados: frozenset[str]) -> list[tuple[str, float]]:
    """O ranking do segmento sem os tickers de ``vetados``.

    O portão de LLM troca o vetado pelo próximo do ranking que recebe. Se
    esse ranking ainda tiver quem a Inteligência dos Ativos barrou, a troca
    da IA desfaz o portão da Inteligência (Codex no #993)."""
    if not vetados:
        return list(ranked)
    return [(t, s) for t, s in ranked if str(t).upper() not in vetados]


MOTIVO_ENTROU_POR_CORRELACAO = "entrou pela troca por correlação, sem parecer da IA"


def marcar_entradas_sem_parecer(log: dict | None, corr_log: list[dict] | None,
                                itens: list[dict]) -> list[str]:
    """Põe em ``log["nao_avaliados"]`` quem entrou pela troca por correlação.

    A troca por correlação escolhe pelo ranking e pela correlação, depois do
    portão; o substituto chega sem parecer (``quali`` zerado). Sem esta marca
    a seção do portão diria "nenhum veto" para uma carteira com empresa que a
    IA nunca leu. Só marca quem ficou na carteira final. A troca de liquidez
    fica de fora: ela troca a classe da MESMA empresa, que o parecer cobre.
    Devolve os tickers marcados."""
    if log is None:
        return []
    finais = {str(i.get("tk", "")).upper() for i in itens or []}
    nao_avaliados = log.setdefault("nao_avaliados", {})
    marcados: list[str] = []
    for troca in corr_log or []:
        tk = str(troca.get("entra") or "")
        if tk and tk.upper() in finais and tk not in nao_avaliados:
            nao_avaliados[tk] = MOTIVO_ENTROU_POR_CORRELACAO
            marcados.append(tk)
    return marcados


def novo_piso_log() -> dict:
    return {"reprovados": [], "substituicoes": [], "sem_substituto": [],
            "afrouxado_por_viabilidade": []}


# ── Regras por ticker ────────────────────────────────────────────────────────

def entry_guard_exclui(entry_guard: dict, tk: str) -> bool:
    """Mesma regra de exclusão do Score de Entrada usada na montagem da carteira."""
    entry = (entry_guard.get(str(tk).upper().replace(".SA", ""), {})
             if isinstance(entry_guard, dict) else {})
    if not entry:
        return False
    status = str(entry.get("status_entrada", "")).lower()
    score_e = float(entry.get("score_entrada", 0.0) or 0.0)
    return status.startswith("exclu") or score_e < 30.0


def barrado(entry_guard: dict, tk: str,
            exclui_extra: Callable[[str], bool] | None = None) -> bool:
    """Guarda de entrada mais a barreira opcional de quem chama.

    ``exclui_extra`` é o filtro nota + fatores da rota líder
    (`core.b3_nota_fatores.trocar_piores`): os piores ficam fora também das
    trocas que vêm depois dele (Inteligência, gate de LLM e correlação)."""
    return entry_guard_exclui(entry_guard, tk) or bool(exclui_extra and exclui_extra(tk))


def aplicar_piso_qualidade(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    df_mult: pd.DataFrame,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    selic: float,
) -> list[str]:
    """Adaptador fino sobre core.b3_quality_floor (a regra mora lá, pura)."""
    from core.b3_quality_floor import apply_with_substitution

    if df_mult is None or getattr(df_mult, "empty", True):
        return selecionados
    return apply_with_substitution(
        selecionados, ranked_prox, df_mult, seg_label=seg_label,
        selic=selic, pesos=pesos_p, log=log,
    )


def aplicar_portao_inteligencia(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    entry_guard: dict,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    *,
    avaliador: Callable[[str], object],
    exclui_extra: Callable[[str], bool] | None = None,
) -> list[str]:
    """A carteira criada é compra: nome que a Inteligência dos Ativos barra
    ("avaliar troca" ou "não aportar") não entra, e o próximo do ranking do
    segmento herda a vaga e o peso (``veredito.filtrar_selecao``). Sem ele, a
    tela recomendaria comprar o que a Inteligência manda trocar."""
    return veredito.filtrar_selecao(
        selecionados, ranked_prox,
        avaliador=avaliador,
        pesos=pesos_p, seg_label=seg_label, log=log,
        exclui=lambda tk: barrado(entry_guard, tk, exclui_extra))


#: Classificação do parecer que não é veredito (falha de LLM ou de dado).
#: Repete ``core.dossie_b3.NAO_AVALIADO`` para não carregar o dossiê aqui.
NAO_AVALIADO = "nao_avaliado"


def registrar_aviso_ancoragem(log: dict, tk: str, aval: dict) -> None:
    """Guarda no log do portão o aviso de número sem lastro do parecer de ``tk``.

    O parecer já saía com ``aviso_ancoragem`` desde o PR #506 (LLM-A9), mas a
    Criação de Portfólio -- a única tela que mostra o parecer, pelo motivo do
    veto/ressalva -- não o exibia: o aviso morria no cache de sessão.
    """
    aviso = str((aval or {}).get("aviso_ancoragem") or "").strip()
    if aviso:
        log.setdefault("avisos_ancoragem", {})[tk] = aviso


def _marcar_mantido(log: dict, tk: str, aval: dict) -> None:
    """Ticker que fica: não avaliado ou aprovado com ressalva vão ao log."""
    if aval["classificacao"] == NAO_AVALIADO:
        log.setdefault("nao_avaliados", {})[tk] = str(
            aval.get("motivo") or "parecer indisponível")
    elif aval["classificacao"] == "aprovar_com_ressalvas" and aval.get("motivo"):
        log["ressalvas"][tk] = str(aval["motivo"])


def aplicar_gate_qualitativo(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    entry_guard: dict,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    *,
    avaliador: Callable[[str], dict],
    max_substitutos_avaliados: int = 2,
    exclui_extra: Callable[[str], bool] | None = None,
) -> list[str]:
    """
    Veto qualitativo com substituição pelo próximo do ranking do segmento.

    Roda DEPOIS do ranking estatístico e não altera score algum: um nome
    vetado sai com motivo registrado e o próximo elegível do MESMO segmento
    (na ordem do score) herda a vaga e o orçamento de peso. Veto é exceção
    grave e documentada no parecer; falha de LLM nunca veta, mas o ativo fica
    em ``log["nao_avaliados"]`` -- mantido, não aprovado.

    ``avaliador(ticker)`` devolve o parecer ``{"classificacao", "motivo",
    "aviso_ancoragem"}`` e nunca levanta: quem chama transforma a falha em
    ``NAO_AVALIADO``.
    """
    finais: list[str] = []
    log.setdefault("nao_avaliados", {})
    for tk in selecionados:
        aval = avaliador(tk)
        registrar_aviso_ancoragem(log, tk, aval)
        if aval["classificacao"] != "vetar":
            _marcar_mantido(log, tk, aval)
            finais.append(tk)
            continue
        log["vetados"].append({"tk": tk, "segmento": seg_label,
                               "motivo": str(aval.get("motivo", ""))})
        substituto = None
        avaliacoes = 0
        for cand, _sc in ranked_prox:
            cand = str(cand)
            if cand in finais or cand in selecionados:
                continue
            if barrado(entry_guard, cand, exclui_extra):
                continue
            aval_c = avaliador(cand)
            registrar_aviso_ancoragem(log, cand, aval_c)
            avaliacoes += 1
            if aval_c["classificacao"] != "vetar":
                substituto = cand
                _marcar_mantido(log, cand, aval_c)
                break
            log["vetados"].append({"tk": cand, "segmento": seg_label,
                                   "motivo": str(aval_c.get("motivo", ""))})
            if avaliacoes >= max_substitutos_avaliados:
                break
        if substituto:
            finais.append(substituto)
            pesos_p[substituto] = pesos_p.get(substituto) or pesos_p.get(tk, 0.0)
            log["substituicoes"].append({"entra": substituto, "sai": tk,
                                         "segmento": seg_label})
    return finais


def motivo_afrouxamento_lider(tk: str, piso_log: dict) -> str | None:
    """Etiqueta de ressalva quando o líder entrou pela guarda de viabilidade
    da Task 5 (``core/b3_quality_floor.py``) — nenhum candidato do segmento
    sobreviveu à confirmação histórica de payout, e o líder foi readmitido
    marcado em vez de deixar a vaga vazia."""
    _afrouxado = next(
        (a for a in piso_log.get("afrouxado_por_viabilidade", []) if a["tk"] == tk),
        None,
    )
    if not _afrouxado:
        return None
    return ("⚠️ Entrou com ressalva: distribuição historicamente "
            "acima do lucro; nenhum candidato do segmento passou")


def motivos_dy_sustentavel(tk: str, df_mult_todos: pd.DataFrame) -> list[str]:
    """Linha de DY sustentável (Task 6, ``core/b3_renda_sustentavel.py``) para
    o card do líder. A coluna que decide é a coluna que aparece: nunca mostra
    o DY divulgado sozinho quando a sustentabilidade está disponível, e nunca
    omite a linha quando falta histórico — ausência de evidência não vira
    0.0, vira uma frase que diz que faltou evidência."""
    if df_mult_todos is None:
        return []
    _lin_rs = df_mult_todos[df_mult_todos["Ticker"] == tk]
    if _lin_rs.empty or "payout_sustentabilidade" not in _lin_rs.columns:
        return []
    _sust = _lin_rs["payout_sustentabilidade"].iloc[0]
    _dy_s = _lin_rs.get("dy_sustentavel", pd.Series([float("nan")])).iloc[0]
    _n_anos = _lin_rs.get("n_anos_payout", pd.Series([0])).iloc[0]
    # A coluna "DY" é buscada, não pressuposta: esta função é chamada de forma
    # INCONDICIONAL no caminho de criação de carteira, e um KeyError aqui
    # zeraria o portfólio — a restrição inviolável do projeto. Hoje
    # load_multiplos_todos() sempre entrega a coluna; o guard existe para que
    # uma mudança de contrato do carregador vire "faltou evidência", não uma
    # criação vazia.
    _dy_div = _lin_rs.get("DY", pd.Series([float("nan")])).iloc[0]
    # `int(nan)` levanta ValueError, e esta função roda INCONDICIONALMENTE no
    # caminho de criação de carteira: a exceção zeraria o portfólio — a
    # restrição inviolável do projeto. É a mesma classe do KeyError: 'DY'
    # guardado acima, no mesmo caminho. Hoje `n_anos_payout` vem preenchida
    # sempre que `payout_sustentabilidade` vem; a guarda existe para que uma
    # mudança de contrato do carregador vire texto, não carteira vazia.
    try:
        _anos_txt = f"{int(_n_anos)} anos"
    except (TypeError, ValueError):  # NaN, None, texto
        _anos_txt = "número de anos não informado"
    if _sust == _sust:  # NaN != NaN
        # Sustentabilidade presente com DY ausente ocorre em 81 das 426 linhas
        # do universo real (27 delas aprovadas pelo piso). Imprimir "nan%" ali
        # é ausência virando ruído; a docstring promete o contrário.
        if _dy_s == _dy_s and _dy_div == _dy_div:
            return [
                f"DY sustentável {float(_dy_s):.1%} "
                f"(divulgado {float(_dy_div):.1%} × "
                f"sustentabilidade {float(_sust):.0%} em "
                f"{_anos_txt})"
            ]
        return [
            "DY sustentável indisponível — sem DY divulgado para aplicar a "
            f"sustentabilidade de {float(_sust):.0%} medida em "
            f"{_anos_txt}"
        ]
    return ["DY sustentável indisponível — menos de 3 anos de payout observados"]


def avisos_afrouxamento_piso(piso_log: dict) -> list[str]:
    """Mensagens da seção de transparência do piso para cada líder readmitido
    pela guarda de viabilidade (Task 5) — a carteira não perde o segmento,
    mas a distribuição da empresa deve ser tratada como não confirmada."""
    return [
        f"Segmento **{_afr['segmento']}**: **{_afr['tk']}** entrou "
        f"MARCADO — {_afr['motivo']}. A carteira não perde o segmento, "
        "mas trate a distribuição desta empresa como não confirmada."
        for _afr in piso_log.get("afrouxado_por_viabilidade", [])
    ]


def nome_curto(df_set: pd.DataFrame | None, tk: str) -> str | None:
    """Os 24 primeiros caracteres do nome da empresa em ``df_set``."""
    if df_set is None or getattr(df_set, "empty", True) or "ticker" not in df_set.columns:
        return None
    nome_row = df_set[df_set["ticker"] == tk]
    if nome_row.empty:
        return None
    return str(nome_row["nome_empresa"].iloc[0])[:24]


def motivos_do_ticker(
    tk: str,
    *,
    entry: dict,
    ticker_lider: str,
    ticker_maior: str | None,
    maior_info: tuple | None,
    ano_ref: int,
    piso_ativo: bool,
    piso_log: dict,
    filtro_nf_log: list[dict],
    intel_log: dict,
    df_mult_todos: pd.DataFrame,
    quali_log: dict | None,
) -> list[str]:
    """Por que o ticker entrou, na ordem em que os cards da tela mostram.

    ``quali_log`` só vem quando o parecer de LLM rodou; sem ele, as linhas
    do portão de LLM não aparecem."""
    status_norm = str(entry.get("status_entrada", "")).lower()
    score_entrada = float(entry.get("score_entrada", 0.0) or 0.0)
    motivos: list[str] = []
    if entry and status_norm.startswith("observ"):
        motivos.append(f"Score Entrada em observacao ({score_entrada:.1f})")
    if tk == ticker_lider:
        motivos.append(f"Líder no Score ({ano_ref})")
    if ticker_maior == tk:
        if maior_info and maior_info[1]:
            motivos.append(maior_info[1])
        else:
            motivos.append("Maior participação no segmento")
    if piso_ativo:
        _sub_piso = next((s["sai"] for s in piso_log["substituicoes"]
                          if s["entra"] == tk), None)
        if _sub_piso:
            motivos.append(f"Entrou por piso de qualidade sobre {_sub_piso}")
        _motivo_afr = motivo_afrouxamento_lider(tk, piso_log)
        if _motivo_afr:
            motivos.append(_motivo_afr)
    _sub_nf = next((t["sai"] for t in filtro_nf_log if t["entra"] == tk), None)
    if _sub_nf:
        motivos.append(f"Entrou pelo filtro nota + fatores sobre {_sub_nf}")
    _sub_intel = next((s["sai"] for s in intel_log["substituicoes"]
                       if s["entra"] == tk), None)
    if _sub_intel:
        motivos.append(f"Entrou pela Inteligência dos Ativos sobre {_sub_intel}")
    if any(s["tk"] == tk for s in intel_log["indisponiveis"]):
        motivos.append("Não avaliado pela Inteligência dos Ativos (avaliação indisponível)")
    motivos.extend(motivos_dy_sustentavel(tk, df_mult_todos))
    if quali_log is not None:
        _sub_de = next((s["sai"] for s in quali_log["substituicoes"]
                        if s["entra"] == tk), None)
        if _sub_de:
            motivos.append(f"Entrou por veto qualitativo a {_sub_de}")
        if tk in quali_log["ressalvas"]:
            motivos.append("Parecer LLM com ressalva")
        if tk in quali_log["nao_avaliados"]:
            motivos.append("Não avaliado pelo portão (parecer LLM indisponível)")
    return motivos


# ── 1. Seleção por segmento ─────────────────────────────────────────────────

@dataclass
class LogsLider:
    """Os registros que a seleção preenche; a tela e a web os mostram."""

    piso: dict = field(default_factory=novo_piso_log)
    intel: dict = field(default_factory=veredito.novo_log_selecao)
    filtro_nf: list[dict] = field(default_factory=list)
    quali: dict = field(default_factory=novo_quali_log)


def selecionar_por_segmento(
    aprovados: list[dict],
    *,
    entry_guard: dict,
    df_mult_todos: pd.DataFrame,
    df_set: pd.DataFrame,
    taxa_selic_aa: float,
    ano_atual: int,
    max_anos_lid: int,
    piso_ativo: bool,
    piores_nf: frozenset[str] | set[str] | None,
    avaliador_intel: Callable[[str, str | None], object],
    logs: LogsLider,
    gate_quali: Callable[..., list[str]] | None = None,
    parecer_quali: Callable[[str], dict | None] | None = None,
) -> list[dict]:
    """Os líderes de cada segmento aprovado, antes do orçamento.

    ``avaliador_intel(ticker, setor)`` devolve a avaliação da Inteligência dos
    Ativos. ``gate_quali(selecionados, ranked, pesos, seg_label)`` é o portão
    de LLM da tela; ``None`` desliga o passo (a web não o chama).
    ``parecer_quali(ticker)`` devolve o parecer já guardado, para o card.
    """
    barra_nf = piores_nf.__contains__ if piores_nf else None
    piso_log, intel_log = logs.piso, logs.intel
    filtro_nf_log, quali_log = logs.filtro_nf, logs.quali
    proximos: list[dict] = []
    for res in aprovados:
        score_prox = res["score_proximo"]
        pesos_p = dict(res["pesos_prox"])  # cópia: o gate pode realocar peso
        ano_ref = int(res.get("ano_ref_score", ano_atual - 1))
        ranked_prox = sorted(score_prox.items(),
                             key=lambda x: (-float(x[1]), str(x[0])))
        if not ranked_prox:
            continue
        seg_label = f"{res['setor']} › {res['segmento']}"

        ticker_lider = ranked_prox[0][0]
        ticker_maior = res.get("ticker_maior_part")
        selecionados = [ticker_lider]
        maior_info: tuple[bool, str, int | None, int | None] | None = None

        if ticker_maior and ticker_maior != ticker_lider:
            maior_info = _pps.pode_incluir_maior_participacao(
                str(ticker_maior), res.get("ultimo_lid", {}), score_prox,
                ano_ref, int(max_anos_lid),
            )
            if maior_info[0]:
                selecionados.append(str(ticker_maior))

        # PISO ABSOLUTO antes do gate de LLM: é determinístico e não custa
        # chamada de API, então filtrar aqui evita pedir parecer sobre nome que
        # já está reprovado. A vaga do segmento é preservada por substituição —
        # é o que permite exigir qualidade SEM abrir mão de diversificação.
        if piso_ativo:
            selecionados = aplicar_piso_qualidade(
                selecionados, ranked_prox, df_mult_todos, pesos_p,
                seg_label, piso_log, float(taxa_selic_aa),
            )

        # FILTRO NOTA + FATORES (opcional): depois do piso, antes dos portões.
        # O substituto passa na guarda e no piso; os piores seguem barrados nas
        # trocas seguintes (``exclui_extra``). A medição refaz o mesmo passo
        # (scripts/medir_lider_filtro_nota_fatores_b3.py).
        if piores_nf:
            from core.b3_nota_fatores import trocar_piores as _trocar_piores_nf
            from core.b3_quality_floor import reprovados as _reprovados_piso
            _rep_piso = (_reprovados_piso(df_mult_todos, [t for t, _ in ranked_prox],
                                          selic=float(taxa_selic_aa))
                         if piso_ativo else frozenset())
            selecionados, pesos_p, _trocas_nf = _trocar_piores_nf(
                selecionados, ranked_prox, pesos_p, piores_nf,
                exclui=lambda c, _r=_rep_piso: (entry_guard_exclui(entry_guard, c)
                                                or c in _r))
            filtro_nf_log.extend({**t, "segmento": seg_label} for t in _trocas_nf)

        # PORTÃO DA INTELIGÊNCIA DOS ATIVOS, sempre ligado: o mesmo veredito
        # da aba Inteligência e dos chats. Determinístico; antes do parecer
        # de LLM pelo mesmo motivo do piso.
        _setor = res.get("setor")
        selecionados = aplicar_portao_inteligencia(
            selecionados, ranked_prox, entry_guard, pesos_p, seg_label, intel_log,
            avaliador=lambda tk, _s=_setor: avaliador_intel(tk, _s),
            exclui_extra=barra_nf,
        )

        # O ranking que o portão de LLM usa para trocar não tem quem a
        # Inteligência barrou: a troca da IA não desfaz o portão anterior.
        if gate_quali is not None:
            selecionados = gate_quali(
                selecionados,
                ranking_sem_vetados(ranked_prox, vetados_do_gate(intel_log)),
                pesos_p, seg_label)

        for tk in selecionados:
            score = score_prox.get(tk, 0.0)
            peso = pesos_p.get(tk, 0.0)
            entry = (entry_guard.get(str(tk).upper().replace(".SA", ""), {})
                     if isinstance(entry_guard, dict) else {})
            status_entrada = str(entry.get("status_entrada", ""))
            score_entrada = float(entry.get("score_entrada", 0.0) or 0.0)
            if float(peso or 0.0) <= 0.0:
                continue
            if entry and (status_entrada.lower().startswith("exclu") or score_entrada < 30.0):
                continue
            motivos = motivos_do_ticker(
                tk, entry=entry, ticker_lider=ticker_lider, ticker_maior=ticker_maior,
                maior_info=maior_info, ano_ref=ano_ref, piso_ativo=piso_ativo,
                piso_log=piso_log, filtro_nf_log=filtro_nf_log, intel_log=intel_log,
                df_mult_todos=df_mult_todos,
                quali_log=quali_log if gate_quali is not None else None,
            )
            _aval_quali = (parecer_quali(tk)
                           if gate_quali is not None and parecer_quali is not None
                           else None)
            proximos.append({
                "tk": tk, "nome": nome_curto(df_set, tk) or tk,
                "score": score, "peso": peso,
                "score_sem_par": bool(res.get("score_sem_par")),
                "score_entrada": score_entrada,
                "status_entrada": status_entrada,
                "motivos": motivos,
                "setor": res["setor"],
                "subsetor": res["subsetor"],
                "segmento": res["segmento"],
                "alpha_selic": margem_pct(res.get("val_est_oos", 0.0), res.get("val_selic_oos", 0.0)),
                "alpha_ew": margem_pct(res.get("val_est_oos", 0.0), res.get("val_ew_oos", 0.0)),
                "rank_score": _pps.rank_ticker(score_prox, tk),
                "ano_lider": ano_ref if tk == ticker_lider else res.get("ultimo_lid", {}).get(tk),
                "quali": ({"classificacao": _aval_quali.get("classificacao"),
                           "motivo": str(_aval_quali.get("motivo", ""))[:300]}
                          if _aval_quali else None),
            })
    return proximos


# ── 2. Orçamento por segmento e duplicatas ──────────────────────────────────

def orcamento_e_dedup(proximos: list[dict]) -> list[dict]:
    """Orçamento explícito: cada segmento aprovado recebe a mesma fração da
    carteira; dentro dele, os líderes selecionados dividem o orçamento pelos
    pesos do score. Pesos internos de segmentos distintos não são comparáveis.

    Depois remove duplicatas (mesmo ticker em múltiplos segmentos), somando
    os orçamentos atribuídos e preservando a melhor ficha/motivos."""
    _seg_groups: dict[tuple[str, str, str], list[dict]] = {}
    for item in proximos:
        key = (item["setor"], item["subsetor"], item["segmento"])
        _seg_groups.setdefault(key, []).append(item)
    _seg_budget = 1.0 / len(_seg_groups) if _seg_groups else 0.0
    for group_items in _seg_groups.values():
        local_total = sum(float(item.get("peso") or 0.0) for item in group_items)
        for item in group_items:
            item["peso"] = (
                _seg_budget * float(item.get("peso") or 0.0) / local_total
                if local_total > 0 else _seg_budget / len(group_items)
            )

    mapa_prox: dict[str, dict] = {}
    for p in sorted(proximos, key=lambda x: x["score"], reverse=True):
        tk = p["tk"]
        if tk not in mapa_prox:
            mapa_prox[tk] = p
            continue
        cur = mapa_prox[tk]
        combined_weight = float(cur.get("peso") or 0.0) + float(p.get("peso") or 0.0)
        combined_motivos = list(dict.fromkeys(
            (cur.get("motivos") or []) + (p.get("motivos") or [])
        ))
        if float(p.get("score", 0.0)) > float(cur.get("score", 0.0)):
            cur.update({k: v for k, v in p.items() if k != "motivos"})
        cur["peso"] = combined_weight
        cur["motivos"] = combined_motivos
    return sorted(mapa_prox.values(),
                  key=lambda x: (-float(x.get("score") or 0.0), str(x["tk"])))


# ── 3. Piso de negociabilidade por classe ───────────────────────────────────

def aplicar_liquidez(
    proximos_uniq: list[dict],
    giro: dict,
    irmas: dict,
    *,
    df_mult_todos: pd.DataFrame,
    df_set: pd.DataFrame,
    taxa_selic_aa: float,
    barra_nf: Callable[[str], bool] | None,
    vetados_quali: set[str] | frozenset[str] | None = None,
) -> tuple[list[dict], list[dict], list[str]]:
    """Troca ON por PN da MESMA empresa quando a irmã negocia muito mais.

    ``vetados_quali`` são os tickers que o parecer da IA vetou na seleção:
    a troca de classe nunca traz de volta um deles.

    Roda ANTES da correlação, porque dali em diante o ticker é usado para
    buscar série de preços. Sem toggle, de propósito: nunca exclui ativo, só
    troca a classe. ``giro`` e ``irmas`` vêm de quem chama; vazios, o piso não
    é aplicado e o aviso diz isso (dado ausente não decide, mas é nomeado)."""
    if not proximos_uniq:
        return proximos_uniq, [], []
    if not (giro and irmas):
        # INF-M4: dado ausente não decide — mas a carteira sai sem o piso,
        # e antes isso era indistinguível de "nenhuma troca necessária".
        return proximos_uniq, [], [
            "Piso de negociabilidade **não aplicado**: "
            + ("giro diário" if not giro else "classes irmãs")
            + " indisponível. Ordinárias pouco negociadas não foram "
            "trocadas pela classe irmã."
        ]
    from core.b3_holdings_health import CRITICO, check_holdings
    from core.b3_liquidity import LiquidityPolicy, aplicar_piso_de_liquidez

    _candidatas = sorted({
        t for tk in (str(i["tk"]).upper() for i in proximos_uniq)
        for t in irmas.get(tk, (tk,))
    })
    _saude_liq = {
        h.ticker: h for h in check_holdings(
            df_mult_todos, _candidatas, selic=float(taxa_selic_aa))
    }

    def _veto_liquidez(candidata: str) -> str | None:
        """Impede que a troca entre com papel que o piso reprovaria."""
        # Filtro nota + fatores ligado: a classe irmã entre os piores
        # não volta pela troca ON/PN (a barreira das outras trocas).
        if barra_nf and barra_nf(str(candidata).upper()):
            return "entre os 30% piores da nota + fatores"
        if vetados_quali and str(candidata).upper() in vetados_quali:
            return "vetada pelo parecer da IA"
        h = _saude_liq.get(str(candidata).upper())
        if h is None:
            return "sem dados de saúde para a classe irmã"
        if h.nivel == CRITICO:
            return f"reprovada no piso de qualidade ({h.resumo})"
        return None

    proximos_uniq, liq_trocas, liq_avisos = aplicar_piso_de_liquidez(
        proximos_uniq, irmas, giro,
        policy=LiquidityPolicy(), veto=_veto_liquidez,
    )
    for _t in liq_trocas:
        for _item in proximos_uniq:
            if _item["tk"] == _t["entra"]:
                _nome = nome_curto(df_set, _t["entra"])
                if _nome is not None:
                    _item["nome"] = _nome
                _item["motivos"] = list(_item.get("motivos") or []) + [
                    f"Classe trocada de {_t['sai']} (mais negociável)"]
    return proximos_uniq, liq_trocas, liq_avisos


# ── 4. Diversificação por correlação ────────────────────────────────────────

def aplicar_diversificacao_correlacao(
    items: list[dict],
    aprovados: list[dict],
    returns: pd.DataFrame,
    entry_guard: dict,
    threshold: float,
    max_substituicoes: int = 3,
    exclui_extra: Callable[[str], bool] | None = None,
) -> tuple[list[dict], list[dict]]:
    """
    Troca o mais fraco de um par muito correlacionado (rho >= threshold) pelo
    próximo do ranking do MESMO segmento — nunca troca entre segmentos
    distintos, isso quebraria a ideia de "líder do segmento".

    Roda DEPOIS da seleção estatística e do gate qualitativo, sobre a lista
    final já deduplicada entre segmentos. A cada iteração:
      1. mede a correlação da seleção atual;
      2. pega o par mais correlacionado acima do limiar;
      3. tenta substituir o mais fraco (menor score) por candidatos do
         PRÓPRIO segmento, na ordem do ranking, aceitando o primeiro que
         reduz a correlação média da carteira e passa no entry guard;
      4. se nenhum candidato do primeiro par ajuda, tenta o próximo par mais
         correlacionado na mesma rodada, para não travar num par sem saída.
    Para quando não há mais par acima do limiar, quando nenhum par tem
    substituto que ajude, ou após max_substituicoes trocas.
    """
    from core.b3_correlation_diversification import (
        average_pairwise_correlation,
        common_returns_for_comparison,
        correlation_matrix,
        high_correlation_pairs,
    )

    items = [dict(it) for it in items]
    log: list[dict] = []
    res_by_segmento = {
        (r["setor"], r["subsetor"], r["segmento"]): r for r in aprovados
    }

    for _ in range(max_substituicoes):
        # Ordem canônica das colunas: a matriz de correlação é simétrica, então
        # ordenar não muda valor nenhum — mas fixa a enumeração dos pares, que
        # de outro modo herda a ordem de montagem da carteira.
        # A base é a carteira inteira, inclusive quando algum ticker não tem
        # série. O helper é estrito e interrompe a decisão nesse caso; filtrar
        # antes daqui permitiria trocar B por X sem evidência para B.
        cols = sorted({str(it["tk"]) for it in items})
        if len(cols) < 2:
            break
        # A matriz que elege o par também é complete-case: os pares da
        # carteira são comparados na mesma janela, sem misturar históricos.
        current_returns = common_returns_for_comparison(returns, cols)
        if current_returns.empty:
            break
        corr = correlation_matrix(current_returns)
        pairs = high_correlation_pairs(corr, threshold)
        if not pairs:
            break
        existing = {it["tk"] for it in items}

        troca = None  # (idx_do_fraco, cand_tk, cand_score, rho, seg_label)
        for tk_a, tk_b, rho in pairs:
            idx_a = next(i for i, it in enumerate(items) if it["tk"] == tk_a)
            idx_b = next(i for i, it in enumerate(items) if it["tk"] == tk_b)
            fraco_idx, forte_idx = (
                (idx_a, idx_b)
                if float(items[idx_a].get("score", 0.0)) <= float(items[idx_b].get("score", 0.0))
                else (idx_b, idx_a)
            )
            fraco = items[fraco_idx]
            seg_key = (fraco["setor"], fraco["subsetor"], fraco["segmento"])
            res = res_by_segmento.get(seg_key)
            if res is None:
                continue
            # Desempate pelo TICKER: sem chave secundária, empates de score
            # seguem a ordem do dict de origem, que varia com PYTHONHASHSEED
            # entre processos (medido em 29/07/2026: GOAU4 vs SHUL4).
            ranked = sorted(res["score_proximo"].items(),
                            key=lambda kv: (-float(kv[1]), str(kv[0])))
            for cand_tk, cand_score in ranked:
                cand_tk = str(cand_tk)
                if cand_tk in existing or cand_tk == fraco["tk"]:
                    continue
                if cand_tk not in returns.columns:
                    continue
                if barrado(entry_guard, cand_tk, exclui_extra):
                    continue
                trial_cols = [cand_tk if c == fraco["tk"] else c for c in cols]
                # A-135: base e tentativa precisam usar a MESMA interseção.
                # Sem o candidato no quadro comum, uma aparente melhora pode
                # ser apenas o efeito de trocar 60 meses por 18 de histórico.
                comparison_returns = common_returns_for_comparison(
                    returns, cols + [cand_tk]
                )
                if comparison_returns.empty:
                    continue
                baseline_corr = correlation_matrix(comparison_returns[cols])
                baseline_pairs = high_correlation_pairs(baseline_corr, threshold)
                if not any({a, b} == {tk_a, tk_b} for a, b, _ in baseline_pairs):
                    continue
                baseline_avg = average_pairwise_correlation(baseline_corr)
                trial_corr = correlation_matrix(comparison_returns[trial_cols])
                trial_avg = average_pairwise_correlation(trial_corr)
                if trial_avg < baseline_avg - 1e-6:
                    rho_comparavel = float(baseline_corr.loc[tk_a, tk_b])
                    troca = (fraco_idx, cand_tk, float(cand_score), rho_comparavel,
                             f"{fraco['setor']} › {fraco['segmento']}")
                    break
            if troca:
                break

        if troca is None:
            break
        idx, cand_tk, cand_score, rho, seg_label = troca
        antigo = items[idx]
        novo = dict(antigo)
        novo["tk"] = cand_tk
        novo["score"] = cand_score
        novo["rank_score"] = _pps.rank_ticker(res_by_segmento[
            (antigo["setor"], antigo["subsetor"], antigo["segmento"])
        ]["score_proximo"], cand_tk)
        novo["quali"] = None
        novo["motivos"] = list(dict.fromkeys(
            (antigo.get("motivos") or [])
            + [f"Entrou por diversificação no lugar de {antigo['tk']} (correlação {rho:.2f})"]
        ))
        items[idx] = novo
        log.append({
            "sai": antigo["tk"], "entra": cand_tk, "rho": rho, "segmento": seg_label,
        })

    return items, log


def aplicar_correlacao(
    proximos_uniq: list[dict],
    aprovados: list[dict],
    df_precos_all: pd.DataFrame,
    entry_guard: dict,
    *,
    ativo: bool,
    threshold: float,
    alpha: float,
    cap: float,
    barra_nf: Callable[[str], bool] | None,
    vetados_quali: set[str] | frozenset[str] | None = None,
) -> tuple[list[dict], list[dict], dict]:
    """A seleção por segmento é decidida sem olhar para os OUTROS segmentos —
    produz diversificação nominal (segmentos distintos, mesmo fator de risco
    macro). Aqui, sobre a lista já deduplicada: (1) troca o mais fraco de um
    par muito correlacionado pelo próximo do ranking do MESMO segmento, se
    isso reduzir a correlação média; (2) repondera por min-variance
    (Ledoit-Wolf), encolhendo quem carrega risco redundante mesmo sem sair
    da carteira. Devolve ``(itens, trocas, diagnóstico)``.

    ``vetados_quali`` são os tickers que o parecer da IA vetou na seleção: a
    troca por correlação nunca traz de volta um deles (o portão pago não pode
    ser desfeito por uma etapa posterior)."""
    from core.b3_correlation_diversification import (
        MIN_OBS_CORRELACAO,
        average_pairwise_correlation,
        common_returns_for_comparison,
        correlation_coverage,
        correlation_matrix,
        diversification_index,
        high_correlation_pairs,
        monthly_returns_for,
    )

    corr_log: list[dict] = []
    corr_diag: dict = {"aplicado": False, "motivo_pulado": None}
    if not (ativo and proximos_uniq):
        return proximos_uniq, corr_log, corr_diag
    _universo_tickers = [it["tk"] for it in proximos_uniq] + [
        str(tk) for res in aprovados for tk in res["score_proximo"]
    ]
    _returns_universo = monthly_returns_for(df_precos_all, _universo_tickers)
    # O diagnóstico usa a mesma carteira integral da decisão. Um ticker
    # sem série torna a evidência insuficiente, em vez de desaparecer da
    # métrica de correlação exibida.
    _cols_antes = [it["tk"] for it in proximos_uniq]
    if len(_cols_antes) < 2:
        corr_diag["motivo_pulado"] = "menos de 2 ativos na carteira para comparar"
        return proximos_uniq, corr_log, corr_diag
    _returns_antes = common_returns_for_comparison(
        _returns_universo, _cols_antes, MIN_OBS_CORRELACAO
    )
    if _returns_antes.empty:
        corr_diag["motivo_pulado"] = (
            "sem janela comum suficiente para comparar a carteira "
            f"(mínimo de {MIN_OBS_CORRELACAO} retornos mensais)"
        )
        return proximos_uniq, corr_log, corr_diag
    _ok_pares, _tot_pares = correlation_coverage(
        _returns_universo[_cols_antes], MIN_OBS_CORRELACAO
    )
    if _tot_pares and (_ok_pares / _tot_pares) < MIN_CORR_PAIR_COVERAGE:
        corr_diag["motivo_pulado"] = (
            f"sobreposição de preço insuficiente entre os ativos "
            f"({_ok_pares}/{_tot_pares} pares com ≥{MIN_OBS_CORRELACAO} "
            "meses em comum)"
        )
        return proximos_uniq, corr_log, corr_diag

    _corr_antes = correlation_matrix(_returns_antes)
    avg_antes = average_pairwise_correlation(_corr_antes)
    div_antes = diversification_index(
        {it["tk"]: float(it.get("peso") or 0.0) for it in proximos_uniq}
    )

    exclui = barra_nf
    if vetados_quali:
        def exclui(tk: str) -> bool:
            return (str(tk).upper() in vetados_quali
                    or bool(barra_nf and barra_nf(tk)))
    proximos_uniq, corr_log = aplicar_diversificacao_correlacao(
        proximos_uniq, aprovados, _returns_universo, entry_guard,
        threshold=threshold, exclui_extra=exclui,
    )

    _cols_dep = [it["tk"] for it in proximos_uniq]
    _returns_depois = common_returns_for_comparison(
        _returns_universo, _cols_dep, MIN_OBS_CORRELACAO
    )
    _corr_depois = (
        correlation_matrix(_returns_depois)
        if len(_cols_dep) >= 2 and not _returns_depois.empty else pd.DataFrame()
    )
    avg_depois_subst = average_pairwise_correlation(_corr_depois)

    _mk_res = None
    _ret_final = _returns_depois
    if len(_cols_dep) >= 2 and len(_ret_final) >= MIN_OBS_CORRELACAO:
        try:
            from core.markowitz import (
                min_variance_capped,
                pesos_hibridos_score_markowitz,
            )
            _mk_res = min_variance_capped(
                _cols_dep, _ret_final[_cols_dep].to_numpy(),
                cap=cap, shrinkage=True,
            )
            _score_weights = {
                it["tk"]: float(it.get("peso") or 0.0) for it in proximos_uniq
            }
            _blended = pesos_hibridos_score_markowitz(
                _score_weights, _mk_res, alpha=alpha, cap=cap,
            )
            for item in proximos_uniq:
                if item["tk"] in _blended:
                    item["peso"] = _blended[item["tk"]]
        except Exception as exc:  # noqa: BLE001 - nomeada no diagnóstico
            corr_diag["reponderacao_pulada"] = (
                f"otimização min-variance falhou ({type(exc).__name__})"
            )

    div_depois = diversification_index(
        {it["tk"]: float(it.get("peso") or 0.0) for it in proximos_uniq}
    )
    corr_diag.update({
        "aplicado": True,
        "avg_corr_antes": avg_antes,
        "avg_corr_apos_substituicao": avg_depois_subst,
        "div_index_antes": div_antes,
        "div_index_depois": div_depois,
        "markowitz_method": _mk_res.method if _mk_res else None,
        "markowitz_convergiu": _mk_res.converged if _mk_res else None,
        "pares_alta_correlacao_restantes": (
            high_correlation_pairs(_corr_depois, threshold)
            if len(_cols_dep) >= 2 else []
        ),
    })
    return proximos_uniq, corr_log, corr_diag


# ── 5. Limites de concentração ──────────────────────────────────────────────

def normalizar_pesos_relaxados(itens: list[dict]) -> None:
    """Normaliza os pesos da rota normal quando os limites não fecham.

    Mesma conta de `core.b3_oos_carteira.montar_carteira` para a safra marcada
    como inviável: os pesos ficam como a montagem os deixou e só são
    reescalados para somar 100%. Peso ausente ou não finito conta como zero.
    """
    pesos = []
    for it in itens:
        try:
            w = float(it.get("peso") or 0.0)
        except (TypeError, ValueError):
            w = 0.0
        pesos.append(w if np.isfinite(w) and w > 0 else 0.0)
    total = sum(pesos)
    if total <= 0:
        return
    for it, w in zip(itens, pesos):
        it["peso"] = w / total


@dataclass
class ResultadoLimites:
    portfolio_viavel: bool
    required_global: int
    limites_relaxados: list[str]
    #: Avisos da projeção conjunta dos tetos, já com o sufixo dos cíclicos.
    avisos_tetos: list[str]

    @property
    def relaxada(self) -> bool:
        return bool(self.limites_relaxados)


def mapa_setor(df_set: pd.DataFrame | None) -> dict[str, str]:
    """Ticker -> SETOR, como os tetos de concentração leem."""
    if df_set is None or df_set.empty or "SETOR" not in df_set.columns:
        return {}
    _ctk = "ticker" if "ticker" in df_set.columns else "Ticker"
    if _ctk not in df_set.columns:
        return {}
    return {str(r[_ctk]).upper(): str(r["SETOR"] or "") for _, r in df_set.iterrows()}


def aplicar_limites(
    proximos_uniq: list[dict],
    *,
    cap: float,
    teto_setor: float,
    teto_ciclico: float,
    df_set: pd.DataFrame,
    corr_aplicado: bool,
) -> ResultadoLimites:
    """Limite por ativo e tetos de setor e de ciclo, nos pesos dos itens.

    Limites que não fecham NÃO trocam mais a carteira pela composição para
    revisão (decisão do usuário de 16/11/2026): a carteira fica na rota
    normal e ``limites_relaxados`` diz quais limites ficaram de fora; os
    pesos são então só normalizados (`normalizar_pesos_relaxados`), a mesma
    conta de `core.b3_oos_carteira.montar_carteira`."""
    from core.portfolio_constraints import (
        minimum_assets_for_cap,
        project_capped_simplex,
        project_dual_capped,
    )
    required = minimum_assets_for_cap(cap)
    viavel = len(proximos_uniq) >= required
    relaxados: list[str] = []
    avisos: list[str] = []
    if proximos_uniq and viavel:
        if (not corr_aplicado
                or any(float(it.get("peso") or 0.0) > cap + 1e-6 for it in proximos_uniq)):
            # Sem correlação: pesos só do orçamento/score, projetados no cap.
            # Com ela, a reponderação já aplica o cap; isto é só a salvaguarda
            # para quando ela foi pulada por dados insuficientes.
            _projected = project_capped_simplex(
                {item["tk"]: float(item.get("peso") or 0.0) for item in proximos_uniq},
                cap,
            )
            for item in proximos_uniq:
                item["peso"] = _projected[item["tk"]]

        # ── TETOS DE CONCENTRAÇÃO (setor + classe de ciclo) ───────────────
        # Segmento não é setor, e setor não é fator: quatro segmentos podem
        # viver em dois setores e num único fator de risco. Os dois tetos são
        # aplicados EM CONJUNTO — aplicá-los em sequência fazia o segundo
        # desfazer o primeiro em silêncio (a varredura automatizada de
        # 29/07/2026 flagrou Utilidade Pública a 25,2% com teto de 25%).
        if teto_setor < 1.0 or teto_ciclico < 1.0:
            from core.b3_holdings_health import classify_cycle
            _mapa_setor = mapa_setor(df_set)
            _pesos_ini = {item["tk"]: float(item.get("peso") or 0.0)
                          for item in proximos_uniq}
            _grupos = {item["tk"]: _mapa_setor.get(str(item["tk"]).upper(), "")
                       for item in proximos_uniq}
            _eh_ciclico = {
                item["tk"]: classify_cycle(
                    _mapa_setor.get(str(item["tk"]).upper(), "")) == "ciclico"
                for item in proximos_uniq
            }
            _pesos_fin, _avisos_tetos = project_dual_capped(
                _pesos_ini, _grupos, _eh_ciclico, cap,
                float(teto_setor), float(teto_ciclico),
            )
            # A projeção legada pode devolver pesos normalizados com excesso
            # quando os grupos não comportam 100%. Usar capital residual.
            exceeds = (
                any(weight > cap+1e-6 for weight in _pesos_fin.values())
                or any(sum(_pesos_fin[tk] for tk in _pesos_fin if _grupos[tk] == sector)
                       > float(teto_setor)+1e-6 for sector in set(_grupos.values()))
                or sum(_pesos_fin[tk] for tk in _pesos_fin if _eh_ciclico[tk])
                > float(teto_ciclico)+1e-6
            )
            for item in proximos_uniq:
                item["peso"] = _pesos_fin[item["tk"]]
            if exceeds:
                relaxados.append(
                    "os tetos por ativo, por setor e por classe de ciclo não "
                    "cabem juntos nestes ativos")
            _n_ciclicos = sum(1 for v in _eh_ciclico.values() if v)
            for _aviso in _avisos_tetos:
                _sufixo = ("" if "classe" not in _aviso.lower() else
                           f" Há {_n_ciclicos} cíclico(s) de "
                           f"{len(proximos_uniq)} ativos — o gargalo está na "
                           "SELEÇÃO, não na ponderação.")
                avisos.append(_aviso + _sufixo)
    elif proximos_uniq:
        relaxados.append(
            f"o limite de {cap:.0%} por ativo exige pelo menos "
            f"{required} ativos e a carteira tem {len(proximos_uniq)}")
    if relaxados and proximos_uniq:
        normalizar_pesos_relaxados(proximos_uniq)
    return ResultadoLimites(viavel, required, relaxados, avisos)


@dataclass
class ResultadoMacro:
    """O que a camada macro fez nos pesos da Líder.

    ``snapshot`` ``None`` quer dizer que ela não rodou (sem fonte ou erro de
    leitura): os pesos ficaram os fundamentalistas e ``turnover`` é zero."""
    snapshot: object | None = None
    fonte: object | None = None
    turnover: float = 0.0
    #: Avisos da projeção nos tetos, como ``apply_b3_macro`` os dá; a tela e
    #: a web os mostram com o prefixo ``PREFIXO_PROJECAO``.
    avisos: list[str] = field(default_factory=list)


PREFIXO_PROJECAO = "Projeção macro: "
MACRO_INDISPONIVEL = ("Camada macro indisponível (sem Docker local e sem arquivo "
                      "publicado recente); os pesos permanecem fundamentalistas.")
MACRO_NAO_PREVISAO = "O ajuste macro não é previsão."


def texto_macro_fonte(resultado: ResultadoMacro, rotulo_fonte: str) -> str:
    """A linha de origem da camada macro: fonte, corte, cobertura e giro."""
    snap = resultado.snapshot
    return (f"{rotulo_fonte} · corte {snap.as_of:%d/%m/%Y %H:%M UTC} · "
            f"cobertura {snap.coverage:.0%} · "
            f"turnover macro {resultado.turnover:.1%}.")


def aplicar_macro(
    proximos_uniq: list[dict],
    *,
    modo: str,
    cap: float,
    teto_setor: float,
    teto_ciclico: float,
    fonte_macro: Callable[[], object | None],
    carregar_snapshot: Callable[..., object],
) -> ResultadoMacro:
    """Camada macro nos pesos da Líder, igual na tela e na web.

    Roda depois da correlação e dos limites e projeta de novo nos mesmos
    tetos: o contexto não escolhe empresas nem enfraquece restrições. Quem
    chama decide se a carteira é elegível (viável e fora da rota relaxada).

    ``fonte_macro`` e ``carregar_snapshot`` chegam de fora porque a tela os
    importa no próprio módulo (e os testes os trocam lá). Erro de banco ou de
    dado (``SQLAlchemyError``/``ValueError``) vira "sem camada macro"; os
    itens ganham ``peso_fundamental``, ``macro_impact``,
    ``macro_score_adjustment`` e ``score_contextual``, que a carteira salva
    grava."""
    from sqlalchemy.exc import SQLAlchemyError

    resultado = ResultadoMacro()
    if not proximos_uniq:
        return resultado
    fonte = fonte_macro()
    resultado.fonte = fonte
    if fonte is None:
        return resultado
    try:
        snapshot = carregar_snapshot(
            fonte, asset_class="b3",
            assets={item["tk"]: item["setor"] for item in proximos_uniq})
    except (SQLAlchemyError, ValueError):
        _log.warning("Contexto macro da Líder indisponível", exc_info=True)
        return resultado
    if snapshot is None:
        return resultado
    from core.macro_data.b3_weights import apply_b3_macro

    base = {item["tk"]: float(item.get("peso") or 0.0) for item in proximos_uniq}
    frame = apply_b3_macro(
        pd.DataFrame([{
            "symbol": item["tk"], "sector": item["setor"], "weight": item["peso"],
            "score": item.get("score", 0.0),
        } for item in proximos_uniq]),
        snapshot.impacts, mode=modo,
        cap=cap, sector_cap=float(teto_setor), cyclical_cap=float(teto_ciclico),
    )
    proposto = dict(zip(frame["symbol"], frame["weight"]))
    resultado.avisos = [str(w) for w in frame.attrs.get("macro_warnings", [])]
    resultado.turnover = 0.5 * sum(abs(float(proposto[tk]) - base[tk]) for tk in base)
    meta = frame.set_index("symbol").to_dict("index")
    for item in proximos_uniq:
        item["peso_fundamental"] = base[item["tk"]]
        item["peso"] = float(proposto[item["tk"]])
        item["macro_impact"] = meta[item["tk"]].get("macro_impact")
        item["macro_score_adjustment"] = meta[item["tk"]].get("macro_score_adjustment")
        item["score_contextual"] = meta[item["tk"]].get("contextual_score")
    resultado.snapshot = snapshot
    return resultado


def texto_relaxada(proximos_uniq: list[dict], limites_relaxados: list[str]) -> str:
    """O aviso da carteira que não fecha nos limites, igual na tela e na web."""
    _maior = max(proximos_uniq, key=lambda it: float(it.get("peso") or 0.0))
    return (
        "A carteira segue a regra normal, mas não fecha nos limites de "
        "concentração: " + "; ".join(limites_relaxados) + ". "
        f"Maior peso: {_maior['tk']} com {float(_maior.get('peso') or 0.0):.1%}. "
        "A camada macro não é aplicada e o botão de salvar fica desligado; "
        "por isso a medição fora da amostra conta esta safra como caixa a "
        "Selic, não com estes pesos, que só entram numa sensibilidade à parte. "
        "Para uma carteira dentro dos limites, ligue o cap adaptativo, "
        "afrouxe os tetos ou amplie o universo."
    )
