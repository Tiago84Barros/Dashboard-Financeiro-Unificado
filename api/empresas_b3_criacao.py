"""Payload da aba 🚀 Criação de Portfólio de Empresas B3 (etapas 6c1 e 3b).

A regra mora em ``core.criacao_portfolio_b3``, a mesma que o ``render`` de
``views/portfolio_b3.py`` chama: os 26 controles, os perfis medidos, o selo do
perfil em uso e o quadro "Como os segmentos são aprovados".

O botão **Gerar portfólio B3** (:func:`rodar`) roda a mesma sequência da tela
antiga, ``core.b3_geracao_runner`` (universo e seleção), e monta as duas
carteiras do seletor de estratégia: a padrão "rota de valor"
(``core.b3_rota_valor``) e a ampla "nota + fatores"
(``core.b3_nota_fatores_tela``). Monta também o "Desempenho safra a safra"
(``api.empresas_b3_safras``). Diferenças, de propósito:

- os preços mensais vêm só do armazém (``precos_mensais_do_armazem``): a web
  não busca no yfinance; sem preço, o aviso diz que faltou;
- a web não grava a rodada (``persist_validation_run``): é leitura;
- o parecer qualitativo por IA fica desligado: a API nunca chama LLM.

Fica no Streamlit, por ora: a estratégia "Líder de cada segmento", salvar a
carteira-padrão (escrita) e a expectativa das safras (Bloco 3). A API não
registra lacuna: o que o Streamlit manda para a aba Restrições vai aqui em
``detalhes``.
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
import core.b3_nota_fatores_tela as nft
import core.b3_rota_valor as rv
import core.criacao_portfolio_b3 as cr
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _do_cache, _guardar
from api.empresas_b3_payload import MERCADO, _reserva, _selo, conferir_volta_do_armazem
from api.investimentos_payload import _json_seguro
from core.b3_precos_mensais import precos_mensais_do_armazem, texto_fonte_precos
from core.fonte_b3 import geracao

_log = logging.getLogger("api")
proteger_logger(_log)

TITULO = "🚀 Criação de Portfólio"
NOTA_STREAMLIT = ("A estratégia \"Líder de cada segmento\" e salvar a carteira-padrão "
                  "continuam no modo legado (Streamlit), em Empresas B3 → 🚀 Criação "
                  "de Portfólio. Aqui você monta a configuração e gera o portfólio.")
AVISO_GATE_QUALI = ("O parecer qualitativo (LLM) fica desligado na versão web: "
                    "ela não chama IA.")
NOTA_DEMORA = ("A geração lê o histórico de todas as empresas e pode levar "
               "alguns minutos.")
AVISO_FALHA = "O portfólio B3 não pôde ser gerado agora."
NOTA_PRECOS = ("Na versão web, os preços mensais vêm só do armazém local; ela não "
               "busca preço no yfinance.")

_RESULTADO_TTL_S = 900.0
_RESULTADO_TETO = 8
_resultado_cache: dict[tuple, tuple[float, Any]] = {}
#: Uma geração por vez: o segundo clique espera e lê o resultado guardado.
_rodando = threading.Lock()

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
        "estrategia_legado": nft.ESTRATEGIA_LIDER,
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
        "gate_quali": {**cr.PARAMETRO_GATE_QUALI, "disponivel": False,
                       "aviso": AVISO_GATE_QUALI},
        "perfis": cr.perfis(), "valores": valores, **_estado(valores),
        "textos": _textos(),
    }
    _selo(out)
    _reserva(out)
    return _json_seguro(out)


def montar_perfil(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Selo, alertas e quadro de aprovação para os valores atuais dos controles.

    ``ValueError`` sobe para a rota, que responde 422."""
    return _json_seguro(_estado(cr.normalizar_valores(brutos)))


# ── Gerar portfólio B3 ───────────────────────────────────────────────────────

def _coletor(destino: list[str]):
    """Recebe ``aviso_lacuna``/``detalhe_tecnico`` do runner e guarda só o texto."""
    def _anotar(texto: Any = "", *_a: Any, **_k: Any) -> None:
        if texto:
            destino.append(str(texto))
    return _anotar


def _rota_valor(resultados: list[dict], universo: runner.UniversoB3,
                perfil: str, out: dict[str, Any]) -> dict[str, Any]:
    """A seção "Carteira padrão: rota de valor", como ``render_rota_valor``."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    secao: dict[str, Any] = {
        "titulo": rv.TITULO, "legenda": rv.LEGENDA, "avisos": [],
        "cartoes": [], "leitura": None, "ressalva": None, "renda": [],
        "rodape": None, "previa": None, "safra": None, "tabela": None,
        "vazio": None,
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
                  perfil: str, out: dict[str, Any]) -> dict[str, Any]:
    """A seção "Carteira nota + fatores", como ``render_nota_fatores``."""
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_nota_fatores import VERSAO
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    secao: dict[str, Any] = {
        "titulo": nft.TITULO, "legenda": nft.LEGENDA, "avisos": [],
        "cartoes": [], "leitura": None, "acumulado": None, "rodape": None,
        "previa": None, "safra": None, "tabela": None, "vazio": None,
    }
    dados = oos.carregar(nft.CAMINHO_MEDICAO)
    motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                          versao_medicao=VERSAO) if dados else []
    secao["avisos"] = nft.avisos_da_medicao(dados, motivos, perfil or None)
    if dados:
        secao["cartoes"] = nft.cartoes_evidencia(dados)
        secao["leitura"] = nft.leitura_evidencia(dados)
        acum = nft.acumulado(dados)
        secao["acumulado"] = acum if acum["cartoes"] else None
        secao["rodape"] = nft.rodape_evidencia(dados)
        out["detalhes"].append(nft.detalhe_medicao(dados))

    try:
        estado = nft.formar_hoje(resultados, precos, hist_batch, perfil=perfil or "")
    except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
        _log.warning("Carteira nota + fatores indisponível", exc_info=True)
        secao["vazio"] = "A carteira nota + fatores não pôde ser montada agora."
        out["detalhes"].append(f"Nota + fatores: {type(exc).__name__}.")
        return secao
    if not estado:
        secao["vazio"] = nft.SEM_LISTA
        return secao
    exibir = nft.tabela_para_exibicao(estado.get("tabela"))
    if exibir.empty:
        secao["vazio"] = nft.SEM_UNIVERSO
        return secao
    secao["previa"] = nft.texto_previa(estado)
    secao["safra"] = nft.texto_safra(estado, len(exibir))
    secao["tabela"] = _tabela(exibir, _COLUNAS_NF, nft.AJUDA)
    out["detalhes"].append(nft.texto_cobertura(estado))
    return secao


def _gerar(valores: Mapping[str, Any], params: Mapping[str, Any]) -> dict[str, Any]:
    """Universo, seleção e as duas carteiras; o resultado vai pronto para a tela.

    Exceção sobe (a rota nomeia). Interrupção do universo vira ``erro`` ou
    ``vazio``, como o ``_interromper_tela`` do Streamlit."""
    avisos: list[str] = []
    detalhes: list[str] = []
    interrupcao: list[runner.Interrupcao] = []
    out: dict[str, Any] = {"avisos": avisos, "detalhes": detalhes, "erro": None,
                           "vazio": None, "n_segmentos": 0, "rota_valor": None,
                           "nota_fatores": None, "safras": None,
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
    )
    out["n_segmentos"] = len(geracao_b3.resultados or [])
    perfil = cr.estado_perfil(valores)["ativo"]
    out["rota_valor"] = _rota_valor(geracao_b3.resultados or [], universo, perfil, out)
    out["nota_fatores"] = _nota_fatores(geracao_b3.resultados or [], geracao_b3.df_precos_all,
                                        geracao_b3.hist_batch, perfil, out)
    out["safras"] = _safras(geracao_b3.resultados or [], geracao_b3.df_precos_all,
                            universo, params, out)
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


def rodar(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Botão **Gerar portfólio B3**.

    ``ValueError`` (controle fora da especificação) sobe para a rota. O mesmo
    pedido em 15 minutos, com a mesma geração da B3, devolve o resultado
    guardado; erro nunca é guardado.

    A volta do armazém é conferida **antes** de montar a chave: é a
    conferência que avança ``geracao()`` quando a B3 sai da cópia congelada,
    e só assim o resultado gerado sobre a cópia deixa de ser devolvido."""
    valores = cr.normalizar_valores(brutos)
    params = cr.params_de_valores(valores)
    conferir_volta_do_armazem()
    chave = (json.dumps(params, sort_keys=True, default=str), geracao(),
             date.today().isoformat())
    with _rodando:
        achado = _do_cache(_resultado_cache, chave, _RESULTADO_TTL_S)
        if achado is not None:
            return achado
        return _rodar_e_guardar(valores, params, chave)


def _rodar_e_guardar(valores: Mapping[str, Any], params: Mapping[str, Any],
                     chave: tuple) -> dict[str, Any]:
    try:
        out = _gerar(valores, params)
    except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao gerar o portfólio B3", exc_info=True)
        out = {"avisos": [], "detalhes": [f"Geração do portfólio: {type(exc).__name__}."],
               "erro": AVISO_FALHA, "vazio": None, "n_segmentos": 0,
               "rota_valor": None, "nota_fatores": None, "safras": None,
               "execucao": None,
               "gerado_em": date.today().isoformat()}
    _reserva(out)
    pronto = _json_seguro(out)
    if not pronto.get("erro"):
        _guardar(_resultado_cache, chave, _RESULTADO_TTL_S, pronto, _RESULTADO_TETO)
    return pronto
