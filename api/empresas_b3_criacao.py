"""Payload da aba 🚀 Criação de Portfólio de Empresas B3 (etapas 6c1 e 3b).

A regra mora em ``core.criacao_portfolio_b3``, a mesma que o ``render`` de
``views/portfolio_b3.py`` chama: os 26 controles, os perfis medidos, o selo do
perfil em uso e o quadro "Como os segmentos são aprovados".

O botão **Gerar portfólio B3** (:func:`rodar`) roda a mesma sequência da tela
antiga, ``core.b3_geracao_runner`` (universo e seleção), e monta as duas
carteiras do seletor de estratégia: a padrão "rota de valor"
(``core.b3_rota_valor``), a ampla "nota + fatores"
(``core.b3_nota_fatores_tela``) e a "Líder de cada segmento"
(``core.b3_lider_selecao``, em :func:`_lider`). Monta também o "Desempenho safra a safra"
(``api.empresas_b3_safras``). Diferenças, de propósito:

- os preços mensais vêm só do armazém (``precos_mensais_do_armazem``): a web
  não busca no yfinance; sem preço, o aviso diz que faltou;
- a web não grava a rodada (``persist_validation_run``): é leitura;
- o parecer qualitativo por IA (veto com substituição na Líder) só roda
  pelo botão protegido por token (:func:`rodar_com_portao`, rota
  ``POST /api/chat/empresas-b3/criacao/rodar-com-portao``): é IA paga, uma
  geração por vez, e o resultado não entra no cache da geração comum. O
  ``GET /criacao/rodar`` nunca chama LLM. O portão da Inteligência dos
  Ativos roda pelas regras (``veredito.avaliar_acao_b3``) nos dois;
- o filtro nota + fatores da Líder é a mesma caixa da tela (``pb3_filtro_nf``,
  desligada por padrão), com a frase da medição gravada; a camada macro nos
  pesos é a da tela (``core.b3_lider_selecao.aplicar_macro``), com o modo
  escolhido no controle "Influência da economia nos pesos da carteira".

Ficam fora do site, por decisão do usuário (23/12/2026), e seguem no
Streamlit: os textos que explicam a validação histórica da nota + fatores
(leitura do intervalo, legenda do acumulado e rodapé) e a explicação do
Rank-IC. Os números, os avisos e a ressalva da rota de valor ficam.

O botão **Salvar portfólio padrão** grava a carteira Líder que a tela
mostrou: :func:`_bloco_salvar` guarda o que se grava em ``api.b3_gravacao``
e a rota protegida por token (``api.carteira_padrao.salvar_b3``) lê de lá.
Os parâmetros e as métricas saem de ``core.b3_carteira_gravacao``, a regra
da tela antiga. A API não registra lacuna: o que o Streamlit manda para a
aba Restrições vai aqui em ``detalhes``.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import date
from typing import Any, Mapping

import pandas as pd

import core.b3_geracao_carga as carga
import core.b3_geracao_runner as runner
import core.b3_lista_estudo as le
import core.b3_nota_fatores as nf
import core.b3_nota_fatores_tela as nft
import core.b3_rota_valor as rv
import core.b3_veredito_estrategias as _veredito
import core.criacao_portfolio_b3 as cr
from api import b3_gravacao as _b3_gravacao
from api import empresas_b3_paineis as paineis
from api.comum import TelaIndisponivel, proteger_logger
from api.empresas_americanas_criacao import _com_cache, _do_cache, _guardar
from api.empresas_b3_payload import MERCADO, _reserva, _selo, conferir_volta_do_armazem
from api.investimentos_payload import _json_seguro
from api.progresso_portfolio import Progresso
from core import b3_carteira_gravacao as _bgr
from core import b3_paineis
from core.b3_precos_mensais import precos_mensais_do_armazem, texto_fonte_precos
from core.empresas_b3_setores import logo_url
from core.fonte_b3 import geracao

_log = logging.getLogger("api")
proteger_logger(_log)

TITULO = "🚀 Criação de Portfólio"
NOTA_STREAMLIT = ("Aqui você monta a configuração e gera o portfólio. Na estratégia "
                  "Líder de cada segmento, o botão Salvar portfólio padrão grava a "
                  "carteira que está na tela.")
AVISO_GATE_QUALI = ("O parecer qualitativo (LLM) ficou desligado nesta geração: "
                    "a carteira saiu só pela estatística e pelas regras.")
AJUDA_GATE_WEB = ("Com a caixa ligada, o botão Gerar usa IA paga e pede o token "
                  "de escrita. A geração leva mais tempo: a IA lê o dossiê de "
                  "cada líder antes de decidir.")
SEM_GATE_QUALI = ("O parecer qualitativo (LLM) não está disponível agora: "
                  "nenhum provedor de IA respondeu.")
OCUPADA_PORTAO = ("A geração com o parecer qualitativo já está rodando. Espere "
                  "ela terminar para rodar de novo.")
TITULO_GATE = "🧠 Gate qualitativo (parecer LLM) — vetos e substituições"
LEGENDA_GATE = (
    "Vem DEPOIS do ranking estatístico. A IA lê o dossiê fixo "
    "(fundamentos, dividendo recorrente e extraordinário, eventos "
    "societários da CVM e alertas sobre os dados) e só veta caso grave "
    "e documentado. Quem entra no lugar é o próximo do ranking do MESMO "
    "segmento. Nada aqui altera score, FDR ou Rank-IC. Se a IA falhar, "
    "ninguém é vetado, mas ninguém é aprovado também: o ativo fica "
    "marcado como não avaliado.")
SEM_VETO_GATE = ("✅ Nenhum veto ou ressalva — todas as líderes "
                 "estatísticas passaram no parecer qualitativo.")
NOTA_DEMORA = ("A geração lê o histórico de todas as empresas e pode levar "
               "alguns minutos.")
AVISO_FALHA = "O portfólio B3 não pôde ser gerado agora."
NOTA_PRECOS = ("Na versão web, os preços mensais vêm só do armazém local; ela não "
               "busca preço no yfinance.")

_RESULTADO_TTL_S = 900.0
#: Avaliação por regras da Inteligência dos Ativos, como o
#: ``_intel_avaliar_cached`` da tela antiga (cache por ticker).
_AVALIACAO_TTL_S = 3600.0
_AVALIACAO_TETO = 4096
_avaliacao_cache: dict[tuple, tuple[float, Any]] = {}
_RESULTADO_TETO = 8
_resultado_cache: dict[tuple, tuple[float, Any]] = {}
#: Uma geração por vez: o segundo clique espera e lê o resultado guardado.
_rodando = threading.Lock()
#: Uma geração com o parecer de LLM por vez: o segundo clique é recusado,
#: nunca paga de novo esperando na fila.
_rodando_portao = threading.Lock()

#: Colunas da tabela da rota de valor: casas decimais como o ``format="%.1f"``
#: do Streamlit; ``None`` é texto.
_COLUNAS_ROTA = (("Ticker", None), ("Nota da rota", 1), (rv.COL_MARGEM, 1),
                 ("Folga de solvência", 1), ("Por quê", None))
#: Colunas da carteira nota + fatores: as de ``tabela_para_exibicao``, com o
#: ``format="%.1f"`` do ``_column_config`` da tela antiga.
_COLUNAS_NF = (("Ticker", None),) + tuple((c, 1) for c in nft.AJUDA)


def _textos() -> dict[str, Any]:
    return {
        "intro": cr.INTRO, "titulo_parametros": cr.TITULO_PARAMETROS,
        "legenda_parametros": cr.LEGENDA_PARAMETROS,
        "titulo_aprovacao": cr.TITULO_APROVACAO, "rotulo_botao": cr.ROTULO_BOTAO,
        "titulo_perfil": cr.TITULO_PERFIL, "ajuda_perfil": cr.AJUDA_PERFIL,
        "rotulo_aplicar": cr.ROTULO_APLICAR, "nota_streamlit": NOTA_STREAMLIT,
        "nota_demora": NOTA_DEMORA, "sem_execucao": rv.SEM_LISTA,
        "estrategias": [{"chave": k, "rotulo": v} for k, v in nft.ESTRATEGIAS.items()],
        "ajuda_estrategia": nft.AJUDA_ESTRATEGIA,
    }


def _estado(valores: Mapping[str, Any]) -> dict[str, Any]:
    """Selo do perfil e quadro de aprovação para os valores dados."""
    params = cr.params_de_valores(valores)
    return {"perfil": cr.estado_perfil(valores),
            "aprovacao": cr.textos_aprovacao(params["criterio_modo"],
                                             params["usar_ew_como_criterio"])}


def montar_spec() -> dict[str, Any]:
    """Controles, perfis e textos da aba, antes de rodar."""
    conferir_volta_do_armazem()
    valores = cr.valores_iniciais()
    out: dict[str, Any] = {
        "titulo": TITULO, "metadados": [{"rotulo": "Mercado", "valor": MERCADO}],
        "avisos": [], "detalhes": [], "vazio": None,
        "grupos": list(cr.GRUPOS), "parametros": list(cr.PARAMETROS),
        "gate_quali": {**cr.PARAMETRO_GATE_QUALI,
                       "disponivel": _gate_disponivel(),
                       "aviso": AJUDA_GATE_WEB},
        "filtro_nf": {**cr.PARAMETRO_FILTRO_NF,
                      "medicao": nft.medicao_filtro()},
        "perfis": cr.perfis(), "valores": valores, **_estado(valores),
        "comparacao": _veredito.carregar_quadro(),
        "textos": _textos(),
    }
    _selo(out)
    _reserva(out)
    return _json_seguro(out)


def montar_perfil(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Selo, alertas e quadro de aprovação para os valores atuais dos controles.

    A caixa do filtro nota + fatores não entra no perfil: é lida e
    conferida, e o resto segue para ``normalizar_valores``.

    ``ValueError`` sobe para a rota, que responde 422."""
    resto, _filtro = cr.separar_filtro_nf(brutos)
    return _json_seguro(_estado(cr.normalizar_valores(resto)))


# ── Gerar portfólio B3 ───────────────────────────────────────────────────────

def _coletor(destino: list[str]):
    """Recebe ``aviso_lacuna``/``detalhe_tecnico`` do runner e guarda só o texto."""
    def _anotar(texto: Any = "", *_a: Any, **_k: Any) -> None:
        if texto:
            destino.append(str(texto))
    return _anotar


def _lista_estudo(estado: dict, resultados: list[dict], universo: runner.UniversoB3,
                  df_set=None) -> dict[str, Any] | None:
    """As até 20 empresas do estudo, com gravação própria (``render_lista_estudo``)."""
    estudo = le.estado_do_estudo(estado, universo.adtvs, universo.parados_hoje)
    if estudo is None:
        return None
    itens = b3_paineis.itens_rota_valor(estudo, resultados, df_set)
    return {
        "titulo": le.TITULO, "legenda": le.LEGENDA, "limites": list(le.LIMITES),
        "lista": le.texto_lista(estudo), "sem_volume": le.texto_sem_volume(estudo),
        "tabela": _tabela(le.tabela_para_exibicao(estudo), _COLUNAS_ROTA, rv.AJUDA),
        "salvar": _b3_gravacao.bloco_pesos_iguais(itens, estudo, le.ESTRATEGIA),
    }


def _rota_valor(resultados: list[dict], universo: runner.UniversoB3,
                perfil: str, out: dict[str, Any], df_set=None) -> dict[str, Any]:
    """A seção "Carteira padrão: rota de valor", como ``render_rota_valor``."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    secao: dict[str, Any] = {
        "titulo": rv.TITULO, "legenda": rv.LEGENDA, "avisos": [],
        "cartoes": [], "leitura": None, "ressalva": None, "renda": [],
        "rodape": None, "previa": None, "safra": None, "tabela": None,
        "vazio": None, "estudo": None,
    }
    dados = oos.carregar(rv.CAMINHO_MEDICAO)
    secao["avisos"] = rv.avisos_da_medicao(dados, perfil or None, SCORE_VERSION,
                                           PRESETS_VERSION)
    if dados and rv.BRACO in (dados.get("estrategias") or {}):
        secao["cartoes"] = rv.cartoes_evidencia(dados)
        secao["leitura"] = rv.leitura_evidencia(dados)
        secao["ressalva"] = rv.ressalva_da_regra(dados)
        renda = rv.renda_ano_a_ano(dados)
        secao["renda"] = renda.astype(object).where(renda.notna(), None).to_dict("records")
        secao["rodape"] = rv.rodape_evidencia(dados)
        out["detalhes"].append(rv.detalhe_medicao(dados))

    ano = int(pd.Timestamp.now().year)
    try:
        estado = rv.formar_hoje(
            resultados, universo.df_mult_todos,
            selic=rv.selic_da_safra(universo.selic_macro, ano, universo.taxa_selic_aa),
            perfil=perfil or "")
    except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
        _log.warning("Carteira rota de valor indisponível", exc_info=True)
        secao["vazio"] = "A carteira rota de valor não pôde ser montada agora."
        out["detalhes"].append(f"Rota de valor: {type(exc).__name__}.")
        return secao
    if not estado:
        secao["vazio"] = rv.SEM_LISTA
        return secao
    exibir = rv.tabela_para_exibicao(estado.get("tabela"))
    if exibir.empty:
        secao["vazio"] = rv.SEM_OPORTUNIDADE
        return secao
    secao["previa"] = rv.texto_previa(estado)
    secao["safra"] = rv.texto_safra(estado, len(exibir))
    secao["tabela"] = _tabela(exibir, _COLUNAS_ROTA, rv.AJUDA)
    itens = b3_paineis.itens_rota_valor(estado, resultados, df_set)
    secao["painel"] = paineis.painel(itens, resultados, estado.get("safra"), rota=True)
    secao["salvar"] = _b3_gravacao.bloco_pesos_iguais(itens, estado, "rota_valor")
    secao["estudo"] = _lista_estudo(estado, resultados, universo, df_set)
    out["detalhes"].append(rv.texto_cobertura(estado))
    return secao


def _tabela(exibir: pd.DataFrame, colunas: tuple, ajuda: Mapping[str, str]) -> dict:
    linhas = exibir.astype(object).where(exibir.notna(), None).to_dict("records")
    return {
        "colunas": [{"chave": c, "rotulo": c, "casas": casas, "ajuda": ajuda.get(c)}
                    for c, casas in colunas],
        "linhas": [{c: (round(float(ln[c]), 4) if casas is not None and ln[c] is not None
                        else ln[c])
                    for c, casas in colunas}
                   for ln in linhas],
    }


def _nota_fatores(resultados: list[dict], precos: pd.DataFrame, hist_batch: dict | None,
                  perfil: str, out: dict[str, Any], df_set=None) -> tuple[dict[str, Any], dict | None]:
    """A seção "Carteira nota + fatores", como ``render_nota_fatores``, e a
    carteira de hoje (``None`` quando não se formou), que o filtro da Líder usa."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_nota_fatores import VERSAO
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    secao: dict[str, Any] = {
        "titulo": nft.TITULO, "legenda": nft.LEGENDA, "avisos": [],
        "cartoes": [], "acumulado": None,
        "previa": None, "safra": None, "tabela": None, "vazio": None,
    }
    dados = oos.carregar(nft.CAMINHO_MEDICAO)
    motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                          versao_medicao=VERSAO) if dados else []
    secao["avisos"] = nft.avisos_da_medicao(dados, motivos, perfil or None)
    if dados:
        secao["cartoes"] = nft.cartoes_evidencia(dados)
        cartoes = nft.acumulado(dados)["cartoes"]
        secao["acumulado"] = {"cartoes": cartoes} if cartoes else None
        out["detalhes"].append(nft.detalhe_medicao(dados))

    try:
        estado = nft.formar_hoje(resultados, precos, hist_batch, perfil=perfil or "")
    except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
        _log.warning("Carteira nota + fatores indisponível", exc_info=True)
        secao["vazio"] = "A carteira nota + fatores não pôde ser montada agora."
        out["detalhes"].append(f"Nota + fatores: {type(exc).__name__}.")
        return secao, None
    if not estado:
        secao["vazio"] = nft.SEM_LISTA
        return secao, None
    exibir = nft.tabela_para_exibicao(estado.get("tabela"))
    if exibir.empty:
        secao["vazio"] = nft.SEM_UNIVERSO
        return secao, estado
    secao["previa"] = nft.texto_previa(estado)
    secao["safra"] = nft.texto_safra(estado, len(exibir))
    secao["tabela"] = _tabela(exibir, _COLUNAS_NF, nft.AJUDA)
    pesos = estado.get("pesos") or {}
    itens = b3_paineis.itens_da_revisao(
        {"items": [{"ticker": tk, "weight": peso} for tk, peso in pesos.items()]},
        [], resultados, df_set)
    secao["salvar"] = _b3_gravacao.bloco_pesos_iguais(itens, estado, "nota_fatores")
    out["detalhes"].append(nft.texto_cobertura(estado))
    return secao, estado


def _gate_disponivel() -> bool:
    """Há provedor de LLM para o parecer qualitativo? Só consulta a
    configuração (``quali_gate_disponivel``); nunca chama a IA. Falha vira
    "indisponível"."""
    try:
        from core.dossie_b3 import quali_gate_disponivel
        from core.llm_b3 import pedido_interativo
        with pedido_interativo():
            return bool(quali_gate_disponivel())
    except Exception:  # noqa: BLE001 - sem provedor, a caixa fica desligada
        _log.warning("Disponibilidade do parecer qualitativo", exc_info=True)
        return False


def adiantar_gate() -> None:
    """Consulta o provedor de IA em segundo plano, quando o servidor sobe.

    A primeira consulta monta os clientes e leva segundos: sem isto, quem
    abre a aba primeiro espera por ela. Não chama a IA e não guarda a
    resposta: cada abertura da aba consulta de novo."""
    threading.Thread(target=_gate_disponivel, name="gate-quali-b3", daemon=True).start()


def _avaliador_quali(pareceres: dict[str, dict]) -> Any:
    """O avaliador do portão qualitativo, com o parecer guardado nesta rodada.

    Como o ``_quali_avaliar_cached`` da tela antiga: falha nunca veta nem
    aprova; o ativo sai ``NAO_AVALIADO`` com a categoria da falha
    (``motivo_falha_llm``), nunca o texto da exceção."""
    def avaliar(tk: str) -> dict:
        if tk not in pareceres:
            try:
                from core.dossie_b3 import avaliar_para_selecao
                pareceres[tk] = avaliar_para_selecao(tk)
            except Exception as exc:  # noqa: BLE001 - falha nunca veta
                import core.b3_lider_selecao as lider
                from core.llm_falha import motivo_falha_llm
                motivo = motivo_falha_llm(exc, f"portão qualitativo ({tk})")
                pareceres[tk] = {"classificacao": lider.NAO_AVALIADO,
                                 "motivo": f"avaliação indisponível ({motivo})",
                                 "parecer": {}, "dossie": {}}
        return pareceres[tk]
    return avaliar


def _secao_quali(quali_log: Mapping[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    """A transparência do portão qualitativo, com os textos da tela antiga.

    Os avisos de número a conferir e o motivo de cada "não avaliado" vão para
    ``detalhes``, como o Streamlit os manda para a aba Restrições."""
    nao_avaliados = [str(tk) for tk in (quali_log.get("nao_avaliados") or {})]
    for tk, motivo in (quali_log.get("nao_avaliados") or {}).items():
        out["detalhes"].append(
            f"Não avaliado pelo portão (parecer LLM indisponível): {tk}: {motivo}")
    for tk, aviso in (quali_log.get("avisos_ancoragem") or {}).items():
        out["detalhes"].append(f"Parecer com número a conferir: {tk}: {aviso}")
    vetados = [{"ticker": str(v["tk"]), "segmento": v.get("segmento"),
                "motivo": str(v.get("motivo") or "sem motivo declarado")}
               for v in quali_log.get("vetados") or []]
    substituicoes = [{"sai": str(s["sai"]), "entra": str(s["entra"]),
                      "segmento": s.get("segmento")}
                     for s in quali_log.get("substituicoes") or []]
    ressalvas = [{"ticker": str(tk), "motivo": str(m)}
                 for tk, m in (quali_log.get("ressalvas") or {}).items()]
    nada = not (vetados or substituicoes or ressalvas or nao_avaliados)
    return {
        "titulo": TITULO_GATE, "legenda": LEGENDA_GATE,
        "aviso_nao_avaliados": (
            f"{len(nao_avaliados)} ativo(s) da carteira NÃO foram avaliados pelo "
            f"portão: {', '.join(nao_avaliados)}. Estão na carteira só pela "
            "estatística.") if nao_avaliados else None,
        "sem_veto": SEM_VETO_GATE if nada else None,
        "vetados": vetados, "substituicoes": substituicoes,
        "titulo_ressalvas": (f"⚠️ Aprovadas com ressalva ({len(ressalvas)})"
                             if ressalvas else None),
        "ressalvas": ressalvas, "nao_avaliados": nao_avaliados,
    }


def _gerar(valores: Mapping[str, Any], params: Mapping[str, Any],
           filtro_nf: bool = False, *, portao: bool = False,
           progresso: Progresso | None = None) -> dict[str, Any]:
    """Universo, seleção e as duas carteiras; o resultado vai pronto para a tela.

    Exceção sobe (a rota nomeia). Interrupção do universo vira ``erro`` ou
    ``vazio``, como o ``_interromper_tela`` do Streamlit. Sem ``progresso``
    (rodada com o portão), o andamento não é publicado."""
    progresso = progresso or Progresso(None)
    avisos: list[str] = []
    detalhes: list[str] = []
    interrupcao: list[runner.Interrupcao] = []
    out: dict[str, Any] = {"avisos": avisos, "detalhes": detalhes, "erro": None,
                           "vazio": None, "n_segmentos": 0, "rota_valor": None,
                           "nota_fatores": None, "safras": None, "lider": None,
                           "execucao": uuid.uuid4().hex,
                           "gerado_em": date.today().isoformat()}
    detalhes.append(NOTA_PRECOS)
    universo = runner.preparar_universo(
        min_mcap=params["min_mcap"], min_adtv=params["min_adtv"],
        ano_inicio=params["ano_inicio"], incluir_saidas=params["incluir_saidas"],
        liq_label=str(valores["pb3_min_mcap"]), adtv_label=str(valores["pb3_min_adtv"]),
        carregar_market_caps=carga._load_market_caps,
        carregar_adtv=carga._load_adtv,
        carregar_volume=carga._load_volume_mensal_historico,
        aviso_lacuna=_coletor(avisos), detalhe_tecnico=_coletor(detalhes),
        ao_interromper=interrupcao.append,
    )
    if universo.interrupcao is not None:
        motivo = universo.interrupcao
        if motivo.tipo == "falha":
            _log.warning("Universo B3 não carregou: %s", motivo.mensagem,
                         exc_info=motivo.exc)
            out["erro"] = motivo.mensagem
            if motivo.exc is not None:
                detalhes.append(f"Universo B3: {type(motivo.exc).__name__}.")
        elif motivo.tipo == "erro":
            out["erro"] = motivo.mensagem
        else:
            out["vazio"] = motivo.mensagem
        return out

    def _avisar_precos(df: pd.DataFrame, uso: str) -> None:
        aviso = texto_fonte_precos(df, uso)
        if aviso:
            avisos.append(aviso[1])

    geracao_b3 = runner.gerar(
        universo, aporte=params["aporte_mensal"], ano_inicio=params["ano_inicio"],
        min_anos_dre=params["min_anos_dre"],
        min_empresas_grupo=params["min_empresas_grupo"],
        janela_val_anos=params["janela_val_anos"],
        cheapness_weight=params["cheapness_weight"],
        walk_forward=params["walk_forward"], cap_adaptativo=params["cap_adaptativo"],
        carregar_precos=precos_mensais_do_armazem,
        avisar_fonte_precos=_avisar_precos,
        etapa=progresso.etapa, progresso=progresso.segmentos,
    )
    progresso.atualizar("Montando as carteiras")
    out["n_segmentos"] = len(geracao_b3.resultados or [])
    perfil = cr.estado_perfil(valores)["ativo"]
    out["rota_valor"] = _rota_valor(geracao_b3.resultados or [], universo, perfil, out,
                                    geracao_b3.df_set_atual)
    out["nota_fatores"], estado_nf = _nota_fatores(
        geracao_b3.resultados or [], geracao_b3.df_precos_all,
        geracao_b3.hist_batch, perfil, out, geracao_b3.df_set_atual)
    progresso.atualizar("Calculando o desempenho histórico")
    out["safras"] = _safras(geracao_b3.resultados or [], geracao_b3.df_precos_all,
                            universo, params, out)
    progresso.atualizar("Finalizando a seleção de ativos")
    out["lider"] = _lider(geracao_b3, universo, params, out,
                          filtro_nf=filtro_nf, estado_nf=estado_nf, portao=portao)
    paineis.incluir_qualidade(out, geracao_b3)
    return out


def _safras(resultados: list[dict], precos: pd.DataFrame | None, universo: Any,
            params: Mapping[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    """A seção "Desempenho safra a safra", com a mesma base da tela antiga:
    os segmentos aprovados ou, sem nenhum, todos os analisados."""
    import api.empresas_b3_safras as saf
    import core.b3_aprovacao_segmento as aprov
    try:
        base, sem_aprovados = aprov.base_das_safras(
            list(resultados), params, int(pd.Timestamp.now().year))
        secao = saf.secao(base, precos, selic_por_ano=universo.selic_hist,
                          taxa_selic_aa=universo.taxa_selic_aa,
                          detalhes=out["detalhes"])
        secao["aviso_base"] = aprov.AVISO_SAFRAS_SEM_APROVADOS if sem_aprovados else None
        return secao
    except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
        _log.warning("Desempenho safra a safra indisponível", exc_info=True)
        out["detalhes"].append(f"Safras: {type(exc).__name__}.")
        return {"titulo": saf.TITULO, "vazio": saf.FALHA, "aviso_base": None,
                "topo_lider": None, "topo_rota": None, "grafico": None}


# ── Estratégia "Líder de cada segmento" ─────────────────────────────────────

FALHA_LIDER = "A carteira Líder não pôde ser montada agora."
SEM_LIDER = "Nenhum líder identificado com os parâmetros atuais."
MOTIVO_PADRAO_LIDER = "Líder do segmento"
TITULO_LIQUIDEZ = "💧 Negociabilidade — troca de classe da mesma empresa"
LEGENDA_LIQUIDEZ = (
    "O filtro de porte olha o valor de mercado da EMPRESA, que é o mesmo para "
    "todas as classes de ação. Por isso uma ordinária que quase não negocia "
    "passava junto com a companhia. Aqui a carteira troca para a classe irmã "
    "mais negociada da mesma empresa. A tese não muda, só a facilidade de "
    "entrar e sair. Nenhum ativo é excluído por falta de liquidez (facilidade "
    "de negociar).")
RODAPE_LIQUIDEZ = (
    "A troca NÃO resolve tudo: ordinária e preferencial diferem no direito a "
    "voto e no tag-along (a venda do controle com a mesma oferta aos "
    "minoritários). Aqui a escolha é pela facilidade de negociar, não pelos "
    "direitos de sócio.")
TITULO_CORRELACAO = "🔗 Diversificação por correlação"
LEGENDA_CORRELACAO = (
    "Vem DEPOIS da estatística e do parecer qualitativo, sobre a lista final. "
    "Nunca troca ativos entre segmentos diferentes: só desempata dentro do "
    "ranking do próprio segmento, como o filtro qualitativo já faz.")
AVISO_MARKOWITZ = (
    "O ajuste fino de pesos não convergiu — a carteira usa uma aproximação. "
    "Os ativos escolhidos não mudam; só a divisão entre eles fica menos precisa.")
LEGENDA_PARES = (
    "Não havia substituto no próprio segmento, ou a troca não baixava a "
    "correlação média. O peso desses ativos já foi reduzido pelo ajuste de "
    "mínima variância, mas o risco continua. Considere não comprar os dois "
    "juntos.")
AJUDA_CORRELACAO_MEDIA = (
    "Média dos pares de correlação (Pearson, retornos mensais) entre os ativos "
    "finais. Quanto menor, menos os ativos repetem o mesmo risco.")
AJUDA_DIVERSIFICACAO = (
    "0 = tudo num único ativo; perto de 1 = peso bem espalhado entre os ativos "
    "da carteira.")


def _avaliar_b3(tk: str, setor: str | None = None) -> Any:
    """Inteligência dos Ativos (B3) por regras, como ``_intel_avaliar_cached``.

    Não chama IA. Falha não é guardada: o portão é aberto (o ticker entra em
    ``indisponiveis``) e tenta de novo na próxima geração."""
    from core.inteligencia_ativos import veredito

    chave = str(tk).upper().replace(".SA", "")
    return _com_cache(_avaliacao_cache, (chave,), _AVALIACAO_TTL_S,
                      lambda: veredito.avaliar_acao_b3(chave, None, setor),
                      teto=_AVALIACAO_TETO)


def _num(valor: Any) -> float | None:
    try:
        x = float(valor)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def _secao_liquidez(trocas: list[dict]) -> dict[str, Any] | None:
    from core.b3_liquidity import formata_reais

    if not trocas:
        return None
    # Um par de cartões por troca, como as duas colunas da tela antiga:
    # quem saiu (vermelho) e quem entrou (verde, com o múltiplo de giro).
    cartoes: list[dict[str, Any]] = []
    for t in trocas:
        sai = float(t.get("giro_sai") or 0.0)
        entra = float(t.get("giro_entra") or 0.0)
        cartoes.append({"titulo": f"Saiu · {t['sai']}",
                        "valor": f"R$ {formata_reais(sai / 1000)} mil/dia",
                        "delta": None, "positivo": False, "ajuda": ""})
        cartoes.append({"titulo": f"Entrou · {t['entra']}",
                        "valor": f"R$ {formata_reais(entra / 1000)} mil/dia",
                        "delta": f"{entra / max(sai, 1.0):.0f}× mais negociável",
                        "positivo": True, "ajuda": ""})
    return {"titulo": TITULO_LIQUIDEZ, "legenda": LEGENDA_LIQUIDEZ,
            "cartoes": cartoes, "rodape": RODAPE_LIQUIDEZ}


def _cartao_antes_depois(titulo: str, antes: Any, depois: Any, *,
                         menor_melhor: bool, ajuda: str) -> dict[str, Any]:
    """O ``card_metrica`` da tela antiga: valor de depois, delta contra o de
    antes e a cor pelo sentido bom (variação abaixo de 0,005 fica neutra)."""
    a, d = _num(antes), _num(depois)
    if a is None or d is None:
        return {"titulo": titulo, "valor": "N/D" if d is None else f"{d:.2f}",
                "delta": None, "positivo": None, "ajuda": ajuda}
    var = d - a
    positivo = None if abs(var) < 5e-3 else (var < 0 if menor_melhor else var > 0)
    return {"titulo": titulo, "valor": f"{d:.2f}",
            "delta": f"{var:+.2f} vs {a:.2f} antes", "positivo": positivo,
            "ajuda": ajuda}


def _secao_correlacao(corr_log: list[dict], diag: Mapping[str, Any],
                      threshold: float) -> dict[str, Any]:
    secao: dict[str, Any] = {
        "titulo": TITULO_CORRELACAO, "legenda": None, "aviso": None,
        "cartoes": [], "detalhes": [], "trocas": [], "sem_trocas": None,
        "pares": None,
    }
    motivo = diag.get("motivo_pulado")
    if motivo:
        secao["aviso"] = (
            f"Diversificação por correlação não aplicada: {motivo}. A carteira "
            "segue com os pesos de orçamento por segmento, sem ajuste de "
            "correlação — trate como não verificada quanto a risco redundante "
            "entre segmentos.")
        return secao
    if not diag.get("aplicado"):
        return secao
    secao["legenda"] = LEGENDA_CORRELACAO
    secao["cartoes"] = [
        _cartao_antes_depois(
            "Correlação média da seleção", diag.get("avg_corr_antes"),
            diag.get("avg_corr_apos_substituicao"), menor_melhor=True,
            ajuda=AJUDA_CORRELACAO_MEDIA),
        _cartao_antes_depois(
            "Índice de diversificação (1−HHI)", diag.get("div_index_antes"),
            diag.get("div_index_depois"), menor_melhor=False,
            ajuda=AJUDA_DIVERSIFICACAO),
    ]
    if diag.get("markowitz_convergiu") is False:
        secao["detalhes"].append(AVISO_MARKOWITZ)
    if diag.get("reponderacao_pulada"):
        secao["detalhes"].append(f"{diag['reponderacao_pulada']} — os pesos vieram só "
                               "da substituição de ativos, sem ajuste fino.")
    secao["trocas"] = [
        f"🔁 {s['entra']} herda a vaga de {s['sai']} ({s['segmento']}) — "
        f"correlação {float(s['rho']):.2f}"
        for s in corr_log]
    if not corr_log:
        secao["sem_trocas"] = ("✅ Nenhuma substituição necessária — nenhum par "
                               f"da seleção passou de ρ={float(threshold):.2f}.")
    pares = list(diag.get("pares_alta_correlacao_restantes") or [])
    if pares:
        secao["pares"] = {
            "titulo": f"⚠️ Pares ainda correlacionados após o ajuste ({len(pares)})",
            "legenda": LEGENDA_PARES,
            "linhas": [f"• {a} × {b}: ρ = {float(rho):.2f}" for a, b, rho in pares],
        }
    return secao


def _lider(geracao_b3: Any, universo: Any, params: Mapping[str, Any],
           out: dict[str, Any], *, filtro_nf: bool = False,
           estado_nf: dict | None = None, portao: bool = False) -> dict[str, Any]:
    """A seção "Empresas líderes para o próximo ano", como o corpo da líder
    em ``views/portfolio_b3.py``, sobre o módulo comum
    ``core.b3_lider_selecao``.

    O parecer qualitativo (LLM) só roda com ``portao`` ligado, o que só
    :func:`rodar_com_portao` faz: a regra é a da tela
    (``lider.aplicar_gate_qualitativo``), com o parecer guardado só nesta
    rodada (:func:`_avaliador_quali`). Desligado, ``gate_quali=None`` e o
    aviso diz que a carteira saiu sem o parecer. O filtro nota + fatores é o da tela: com a caixa
    ligada, tira quem está entre os piores da carteira nota + fatores desta
    mesma rodada (``estado_nf``); sem essa carteira, a Líder sai sem o filtro
    e o aviso diz isso. O portão da Inteligência dos Ativos é o mesmo, por regras, e
    a camada macro nos pesos também (``lider.aplicar_macro``)."""
    import core.b3_aprovacao_segmento as aprov
    import core.b3_lider_selecao as lider
    from core.b3_score_entrada import _CAP_DEF
    from core.inteligencia_ativos import veredito

    ano = int(pd.Timestamp.now().year)
    secao: dict[str, Any] = {
        "titulo": f"📋 Empresas líderes para o próximo ano ({ano})",
        "legenda": f"Apenas segmentos aprovados · Para compra em {ano}",
        "ano": ano, "avisos": [], "cartoes": [], "liquidez": None,
        "correlacao": None, "vazio": None, "salvar": None, "macro": None,
        "filtro_nf": None, "quali": None,
    }
    pareceres: dict[str, dict] = {}
    piores = nft.piores_de_hoje(estado_nf) if filtro_nf else None
    barra_nf = piores.__contains__ if piores else None
    try:
        resultados = list(geracao_b3.resultados or [])
        aprov.marcar_fdr(resultados)
        aprovados = [r for r in resultados
                     if aprov.aprovado_pelos_params(r, params, ano)]
        df_set = geracao_b3.df_set_atual
        df_mult = geracao_b3.df_mult_todos
        guarda = geracao_b3.entry_guard
        piso_ativo = bool(params["piso_qualidade"])
        logs = lider.LogsLider(piso=lider.novo_piso_log(),
                               intel=veredito.novo_log_selecao(),
                               filtro_nf=[], quali=lider.novo_quali_log())
        gate_quali = None
        if portao:
            avaliador = _avaliador_quali(pareceres)

            def gate_quali(sel, rk, pp, lbl):
                return lider.aplicar_gate_qualitativo(
                    sel, rk, guarda, pp, lbl, logs.quali, avaliador=avaliador,
                    exclui_extra=barra_nf)
        proximos = lider.selecionar_por_segmento(
            aprovados, entry_guard=guarda, df_mult_todos=df_mult, df_set=df_set,
            taxa_selic_aa=float(universo.taxa_selic_aa), ano_atual=ano,
            max_anos_lid=int(params["max_anos_lideranca"]), piso_ativo=piso_ativo,
            piores_nf=piores, avaliador_intel=_avaliar_b3, logs=logs,
            gate_quali=gate_quali,
            parecer_quali=pareceres.get if portao else None)
        itens = lider.orcamento_e_dedup(proximos)

        giro: dict = {}
        irmas: dict = {}
        if itens:
            try:
                import core.b3_data as db
                import core.b3_troca_codigo as troca
                giro = db.load_giro_diario(trocas=universo.trocas)
                irmas = troca.dobrar_irmas(db.load_classes_irmas(),
                                           universo.mapa_troca)
            except Exception as exc:  # noqa: BLE001 - dado ausente é nomeado
                _log.warning("Giro diário/classes irmãs indisponíveis", exc_info=True)
                out["detalhes"].append(f"Liquidez da Líder: {type(exc).__name__}.")
                giro, irmas = {}, {}
        vetados_quali = lider.vetados_do_gate(logs.quali)
        itens, liq_trocas, liq_avisos = lider.aplicar_liquidez(
            itens, giro, irmas, df_mult_todos=df_mult, df_set=df_set,
            taxa_selic_aa=float(universo.taxa_selic_aa), barra_nf=barra_nf,
            vetados_quali=vetados_quali)

        diversificar = bool(params["diversificar_corr"])
        threshold = float(params["corr_threshold"])
        itens, corr_log, corr_diag = lider.aplicar_correlacao(
            itens, aprovados, geracao_b3.df_precos_all, guarda,
            ativo=diversificar, threshold=threshold,
            alpha=float(params["corr_alpha"]), cap=_CAP_DEF, barra_nf=barra_nf,
            vetados_quali=vetados_quali)
        if portao:
            lider.marcar_entradas_sem_parecer(logs.quali, corr_log, itens)
        limites = lider.aplicar_limites(
            itens, cap=_CAP_DEF, teto_setor=float(params["teto_setor"]),
            teto_ciclico=float(params["teto_ciclico"]), df_set=df_set,
            corr_aplicado=bool(corr_diag.get("aplicado")))
    except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
        _log.warning("Carteira Líder indisponível", exc_info=True)
        secao["vazio"] = FALHA_LIDER
        out["detalhes"].append(f"Líder: {type(exc).__name__}.")
        return secao

    macro = None
    if itens and limites.portfolio_viavel and not limites.relaxada:
        macro = _macro_lider(itens, params, out)

    avisos = secao["avisos"]
    if portao:
        secao["quali"] = _secao_quali(logs.quali, out)
    if filtro_nf and piores is None:
        avisos.append(nft.AVISO_FILTRO_SEM_CARTEIRA)
    if piores:
        trocas = [{"sai": str(t["sai"]),
                   "entra": str(t["entra"]) if t.get("entra") else None,
                   "segmento": str(t["segmento"]) if t.get("segmento") else None}
                  for t in logs.filtro_nf]
        secao["filtro_nf"] = {
            "medicao": nft.medicao_filtro(perfil_ativo=(estado_nf or {}).get("perfil")),
            "titulo": nft.titulo_trocas(trocas) if trocas else None,
            "sem_trocas": None if trocas else nft.texto_sem_trocas(len(piores)),
            "trocas": trocas}
        avisos.extend(nft.aviso_vaga_perdida(t) for t in logs.filtro_nf
                      if not t.get("entra"))
    avisos.extend(limites.avisos_tetos)
    if itens and limites.relaxada:
        avisos.append(lider.texto_relaxada(itens, limites.limites_relaxados))
    avisos.extend(liq_avisos)
    if piso_ativo:
        avisos.extend(lider.avisos_afrouxamento_piso(logs.piso))
        for s in logs.piso.get("sem_substituto", []):
            avisos.append(
                f"Segmento {s['segmento']} ficou sem representante: {s['tk']} foi "
                "reprovado pelo piso de qualidade e nenhum candidato do mesmo "
                "segmento passou.")
    for v in logs.intel.get("vagas_vazias", []):
        avisos.append(
            f"Segmento {v['segmento']} ficou sem representante: {v['sai']} foi "
            "barrado pela Inteligência dos Ativos e nenhum candidato do mesmo "
            "segmento passou.")
    for ind in logs.intel.get("indisponiveis", []):
        out["detalhes"].append(f"Inteligência indisponível para {ind['tk']}: "
                               f"{ind['erro']}.")
    if itens:
        if not portao:
            avisos.append(AVISO_GATE_QUALI)
        if not limites.relaxada:
            if macro is None or macro.snapshot is None:
                avisos.append(lider.MACRO_INDISPONIVEL)
            else:
                secao["macro"] = {"contexto": lider.MACRO_NAO_PREVISAO,
                                  "modo": str(params["macro_mode"]),
                                  "trajetoria": _bloco_trajetoria(itens, params, macro)}

    if not itens:
        secao["vazio"] = SEM_LIDER
        return secao
    secao["cartoes"] = [{
        "ticker": str(it["tk"]),
        "nome": str(it.get("nome") or it["tk"]),
        "logo": logo_url(str(it["tk"])),
        "setor": it.get("setor"), "segmento": it.get("segmento"),
        "peso": _num(it.get("peso")),
        "peso_fundamental": _num(it.get("peso_fundamental")),
        "impacto_macro": _num(it.get("macro_impact")),
        "motivos": [str(m) for m in (it.get("motivos") or [])] or [MOTIVO_PADRAO_LIDER],
        "quali": _quali_do_cartao(it.get("quali")),
    } for it in itens]
    secao["liquidez"] = _secao_liquidez(liq_trocas)
    secao["painel"] = paineis.painel(itens, resultados, ano)
    if diversificar:
        secao["correlacao"] = _secao_correlacao(corr_log, corr_diag, threshold)
    secao["salvar"] = _bloco_salvar(geracao_b3, params, ano, resultados, aprovados,
                                    itens, logs, corr_log, corr_diag, limites, out,
                                    macro=macro, filtro_nf_ligado=bool(piores),
                                    gate_ativo=portao)
    return secao


def _quali_do_cartao(quali: Any) -> dict[str, str] | None:
    """O parecer do card: classificação e motivo, só quando o portão rodou."""
    if not isinstance(quali, Mapping) or not quali.get("classificacao"):
        return None
    return {"classificacao": str(quali["classificacao"]),
            "motivo": str(quali.get("motivo") or "")[:300]}


def _bloco_trajetoria(itens: list, params: Mapping[str, Any],
                      macro: Any) -> dict[str, Any]:
    """Os textos do expander da trajetória macro e o id da carteira mostrada.

    Como no Streamlit, o expander só abre quando a camada macro rodou; o
    cálculo fica para o botão (rota ``/criacao/trajetoria``), que parte
    desta mesma carteira (``api.empresas_b3_trajetoria``)."""
    from api import empresas_b3_trajetoria as trajetoria
    from core.b3_score_entrada import _CAP_DEF
    execucao = trajetoria.guardar(
        itens, modo=str(params["macro_mode"]), cap=_CAP_DEF,
        teto_setor=float(params["teto_setor"]),
        teto_ciclico=float(params["teto_ciclico"]),
        snapshot_id=macro.snapshot.snapshot_id)
    return {**trajetoria.textos(), "execucao": execucao}


def _macro_lider(itens: list, params: Mapping[str, Any],
                 out: dict[str, Any]) -> Any:
    """A camada macro nos pesos da Líder, a mesma regra da tela.

    Lê o contexto do Docker local ou do arquivo publicado
    (``get_macro_source``), nunca do Supabase. Falha vira "sem camada
    macro", nomeada em ``detalhes``; os avisos da projeção e a linha de
    origem (fonte, corte, cobertura, giro) também vão para ``detalhes``, como
    o Streamlit os manda para a aba Restrições."""
    import core.b3_lider_selecao as lider
    from core.b3_score_entrada import _CAP_DEF
    from core.macro_data.database import descrever_fonte_macro, get_macro_source
    from core.macro_data.portfolio_context import load_portfolio_macro_snapshot
    try:
        macro = lider.aplicar_macro(
            itens, modo=str(params["macro_mode"]), cap=_CAP_DEF,
            teto_setor=float(params["teto_setor"]),
            teto_ciclico=float(params["teto_ciclico"]),
            fonte_macro=get_macro_source,
            carregar_snapshot=load_portfolio_macro_snapshot)
    except Exception as exc:  # noqa: BLE001 -- sem a camada, os pesos ficam os de antes
        _log.warning("Camada macro da Líder indisponível", exc_info=True)
        out["detalhes"].append(f"Camada macro da Líder: {type(exc).__name__}.")
        return None
    for aviso in macro.avisos:
        out["detalhes"].append(lider.PREFIXO_PROJECAO + aviso)
    if macro.snapshot is not None:
        out["detalhes"].append(lider.texto_macro_fonte(
            macro, descrever_fonte_macro(macro.fonte)))
    return macro


def _bloco_salvar(geracao_b3: Any, params: Mapping[str, Any], ano: int,
                  resultados: list, aprovados: list, itens: list, logs: Any,
                  corr_log: list, corr_diag: Mapping[str, Any], limites: Any,
                  out: dict[str, Any], *, macro: Any = None,
                  filtro_nf_ligado: bool = False,
                  gate_ativo: bool = False) -> dict[str, Any] | None:
    """O bloco do botão **Salvar portfólio padrão**, com o que se grava.

    Os parâmetros e as métricas saem de ``core.b3_carteira_gravacao``, a regra
    da tela antiga. O parecer qualitativo grava como a tela:
    ``qualitative_gate`` ligado só quando o portão rodou, com o log. O filtro nota + fatores grava
    como a tela: ligado só quando rodou, com a versão e as trocas.
    A camada macro grava como a tela: o modo escolhido e, quando ela rodou, o
    contexto, a cobertura e o giro."""
    from core.b3_score_entrada import _CAP_DEF
    if not itens:
        return None
    snapshot = macro.snapshot if macro is not None else None
    turnover = macro.turnover if macro is not None else 0.0
    try:
        params_modelo = _bgr.params_modelo(
            cap=_CAP_DEF, ano=ano, thr_selic=params["thr_selic_pct"],
            thr_ew=params["thr_ew_pct"],
            uso_ew=cr.PISOS_EW[1] if params["usar_ew_como_criterio"] else cr.PISOS_EW[0],
            max_anos_lideranca=params["max_anos_lideranca"],
            aporte=params["aporte_mensal"], ano_inicio=params["ano_inicio"],
            min_anos_dre=params["min_anos_dre"], n_resultados=len(resultados),
            n_aprovados=len(aprovados),
            quality_summary=getattr(geracao_b3, "quality_summary", None),
            gate_ativo=gate_ativo, filtro_nf_ligado=filtro_nf_ligado,
            filtro_nf_versao=nf.VERSAO_FILTRO_LIDER,
            filtro_nf_log=logs.filtro_nf, quali_log=logs.quali, intel_log=logs.intel,
            diversificar_corr=bool(params["diversificar_corr"]),
            corr_threshold=params["corr_threshold"], corr_alpha=params["corr_alpha"],
            corr_log=corr_log, macro_mode=str(params["macro_mode"]),
            macro_snapshot=snapshot, macro_turnover=turnover)
        metrics_modelo = _bgr.metrics_modelo(itens, aprovados, corr_diag,
                                             macro_snapshot=snapshot,
                                             macro_turnover=turnover)
        return _b3_gravacao.bloco(
            itens, aprovados, params_modelo, metrics_modelo,
            nome=_bgr.nome_modelo(ano), viavel=limites.portfolio_viavel,
            relaxada=bool(limites.relaxada))
    except Exception as exc:  # noqa: BLE001 -- sem o bloco, a tela não oferece salvar
        _log.warning("Gravação da Líder indisponível", exc_info=True)
        out["detalhes"].append(f"Salvar portfólio padrão: {type(exc).__name__}.")
        return None


def rodar(brutos: Mapping[str, object], acompanhamento: str | None = None) -> dict[str, Any]:
    """Botão **Gerar portfólio B3**.

    ``ValueError`` (controle fora da especificação) sobe para a rota. O mesmo
    pedido em 15 minutos, com a mesma geração da B3, devolve o resultado
    guardado; erro nunca é guardado.

    A volta do armazém é conferida **antes** de montar a chave: é a
    conferência que avança ``geracao()`` quando a B3 sai da cópia congelada,
    e só assim o resultado gerado sobre a cópia deixa de ser devolvido.

    A caixa do filtro nota + fatores fica fora do perfil
    (``cr.separar_filtro_nf``) e entra na chave: ligar ou desligar gera de novo."""
    resto, filtro_nf = cr.separar_filtro_nf(brutos)
    valores = cr.normalizar_valores(resto)
    params = cr.params_de_valores(valores)
    conferir_volta_do_armazem()
    chave = (json.dumps(params, sort_keys=True, default=str), filtro_nf, geracao(),
             date.today().isoformat())
    with _rodando:
        achado = _do_cache(_resultado_cache, chave, _RESULTADO_TTL_S)
        if achado is not None:
            return achado
        progresso = Progresso(acompanhamento)
        try:
            progresso.iniciar()
            pronto = _rodar_e_guardar(valores, params, chave, filtro_nf=filtro_nf, progresso=progresso)
            if not pronto.get("erro") and not pronto.get("vazio"):
                progresso.concluir()
            return pronto
        finally:
            progresso.remover()


def rodar_com_portao(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Botão **Gerar portfólio B3** com a caixa do parecer qualitativo ligada.

    É IA paga: só a rota protegida por token chama. Uma de cada vez (o
    segundo clique é recusado, nunca espera para pagar de novo); sem
    provedor de LLM, recusa antes de gerar. O resultado não lê nem grava o
    cache da geração comum: cada clique é uma rodada nova, e só ela fica
    registrada para o botão Salvar. A geração em si espera a vez da comum
    (``_rodando``), como dois cliques no Streamlit.

    ``ValueError`` (controle fora da especificação) sobe para a rota."""
    from core.llm_b3 import pedido_interativo
    resto, filtro_nf = cr.separar_filtro_nf(brutos)
    valores = cr.normalizar_valores(resto)
    params = cr.params_de_valores(valores)
    conferir_volta_do_armazem()
    if not _rodando_portao.acquire(blocking=False):
        raise TelaIndisponivel(OCUPADA_PORTAO)
    try:
        if not _gate_disponivel():
            raise TelaIndisponivel(SEM_GATE_QUALI)
        with _rodando, pedido_interativo():
            return _gerar_pronto(valores, params, filtro_nf=filtro_nf, portao=True)
    finally:
        _rodando_portao.release()


def _rodar_e_guardar(valores: Mapping[str, Any], params: Mapping[str, Any],
                     chave: tuple, *, filtro_nf: bool = False,
                     progresso: Progresso | None = None) -> dict[str, Any]:
    pronto = _gerar_pronto(valores, params, filtro_nf=filtro_nf, progresso=progresso)
    if not pronto.get("erro"):
        _guardar(_resultado_cache, chave, _RESULTADO_TTL_S, pronto, _RESULTADO_TETO)
    return pronto


def _gerar_pronto(valores: Mapping[str, Any], params: Mapping[str, Any], *,
                  filtro_nf: bool = False, portao: bool = False,
                  progresso: Progresso | None = None) -> dict[str, Any]:
    """Gera e deixa pronto para o JSON; falha vira ``erro`` nomeado."""
    try:
        out = _gerar(valores, params, filtro_nf, portao=portao, progresso=progresso)
    except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao gerar o portfólio B3", exc_info=True)
        out = {"avisos": [], "detalhes": [f"Geração do portfólio: {type(exc).__name__}."],
               "erro": AVISO_FALHA, "vazio": None, "n_segmentos": 0,
               "rota_valor": None, "nota_fatores": None, "safras": None,
               "lider": None, "execucao": None,
               "gerado_em": date.today().isoformat()}
    _reserva(out)
    return _json_seguro(out)
