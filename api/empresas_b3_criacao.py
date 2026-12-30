"""Payload da aba 🚀 Criação de Portfólio de Empresas B3 (etapas 6c1 e 3b).

A aba tem uma carteira só: a rota de valor com até 20 empresas, uma classe de
ação por empresa e pesos iguais (``core.b3_rota_valor`` e, para o corte de 20,
``core.b3_lista_estudo``). Controles, perfis e selo saem de
``core.criacao_portfolio_b3``, a mesma regra de ``views/portfolio_b3.py``.

O botão **Gerar portfólio B3** (:func:`rodar`) roda a sequência da tela antiga,
``core.b3_geracao_runner`` (universo e seleção), monta a carteira e o
desempenho safra a safra (``api.empresas_b3_safras``). Diferenças de propósito:
os preços mensais vêm só do armazém (a web não busca no yfinance) e a rodada
não é gravada (``persist_validation_run``): é leitura.

Informação técnica (medição, limites, intervalos, ressalva) não vai para a
tela: entra em ``detalhes``, o que o Streamlit manda para a aba Restrições. O
botão Salvar grava o que a tela mostrou (``api.b3_gravacao``).

``scripts/acompanhar_ideias_papel.py`` usa :func:`gerar_para_estudo`, a mesma
geração sem montar a tela.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import date
from typing import Any, Mapping

import pandas as pd

import api.empresas_b3_safras as saf
import core.b3_geracao_carga as carga
import core.b3_geracao_runner as runner
import core.b3_lista_estudo as le
import core.b3_rota_valor as rv
import core.criacao_portfolio_b3 as cr
from api import b3_gravacao as _b3_gravacao
from api import empresas_b3_paineis as paineis
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _do_cache, _guardar
from api.empresas_b3_payload import MERCADO, _reserva, _selo, conferir_volta_do_armazem
from api.investimentos_payload import _json_seguro
from api.progresso_portfolio import Progresso
from core import b3_paineis
from core.b3_precos_mensais import precos_mensais_do_armazem, texto_fonte_precos
from core.fonte_b3 import geracao

_log = logging.getLogger("api")
proteger_logger(_log)

TITULO = "🚀 Criação de Portfólio"
NOTA_STREAMLIT = ("Aqui você monta a configuração e gera o portfólio. O botão "
                  "Salvar portfólio padrão grava a carteira que está na tela.")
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


def _textos() -> dict[str, Any]:
    return {
        "intro": cr.INTRO, "titulo_parametros": cr.TITULO_PARAMETROS,
        "legenda_parametros": cr.LEGENDA_PARAMETROS,
        "rotulo_botao": cr.ROTULO_BOTAO,
        "titulo_perfil": cr.TITULO_PERFIL, "ajuda_perfil": cr.AJUDA_PERFIL,
        "rotulo_aplicar": cr.ROTULO_APLICAR, "nota_streamlit": NOTA_STREAMLIT,
        "nota_demora": NOTA_DEMORA, "sem_execucao": rv.SEM_LISTA,
    }


def _estado(valores: Mapping[str, Any]) -> dict[str, Any]:
    """Selo e alertas do perfil para os valores dados."""
    return {"perfil": cr.estado_perfil(valores)}


def montar_spec() -> dict[str, Any]:
    """Controles, perfis e textos da aba, antes de rodar."""
    conferir_volta_do_armazem()
    valores = cr.valores_iniciais()
    perfis = cr.perfis()
    detalhes = [f"{p['nome']}: {p[campo]}" if campo != "evidencias" else
                f"{p['nome']}: " + " ".join(str(x) for x in p[campo])
                for p in perfis for campo in ("evidencias", "ressalva") if p.get(campo)]
    out: dict[str, Any] = {
        "titulo": TITULO, "metadados": [{"rotulo": "Mercado", "valor": MERCADO}],
        "avisos": [], "detalhes": detalhes, "vazio": None,
        "grupos": list(cr.GRUPOS), "parametros": list(cr.PARAMETROS),
        "perfis": [{k: p[k] for k in ("nome", "resumo", "valores")} for p in perfis],
        "valores": valores, **_estado(valores),
        "textos": _textos(),
    }
    _selo(out)
    _reserva(out)
    return _json_seguro(out)


def montar_perfil(brutos: Mapping[str, object]) -> dict[str, Any]:
    """Selo e alertas para os valores atuais dos controles.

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
                perfil: str, out: dict[str, Any], df_set=None,
                quadro: pd.DataFrame | None = None) -> dict[str, Any]:
    """A carteira da tela, como ``views/portfolio_b3_rota_valor.py``.

    ``quadro`` é o quadro de decisão enriquecido pela geração, o mesmo que o
    Streamlit lê: traz os anos de dividendo que o desempate exige. Medição,
    cobertura e detalhe da escolha vão para ``out["detalhes"]``.
    """
    import core.b3_oos_carteira as oos
    from core.b3_methodology import SCORE_VERSION
    from core.b3_portfolio_presets import VERSION as PRESETS_VERSION

    secao: dict[str, Any] = {
        "titulo": rv.TITULO, "legenda": rv.LEGENDA, "avisos": [],
        "cartoes": [], "renda": [], "previa": None, "safra": None,
        "tabela": None, "vazio": None, "cuidados": None, "painel": None,
        "salvar": None,
    }
    dados = oos.carregar(rv.CAMINHO_MEDICAO)
    out["detalhes"].extend(rv.avisos_da_medicao(dados, perfil or None, SCORE_VERSION,
                                                PRESETS_VERSION))
    if dados and rv.BRACO in (dados.get("estrategias") or {}):
        secao["cartoes"] = rv.cartoes_evidencia(dados)
        renda = rv.renda_ano_a_ano(dados)
        secao["renda"] = renda.astype(object).where(renda.notna(), None).to_dict("records")
        out["detalhes"].append(rv.detalhe_medicao(dados))

    ano = int(pd.Timestamp.now().year)
    try:
        estado = rv.formar_hoje(
            resultados, universo.df_mult_todos if quadro is None else quadro,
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
    out["detalhes"].append(rv.texto_cobertura(estado))
    carteira = le.carteira_da_tela(estado, universo.adtvs, universo.parados_hoje, df_set)
    secao["previa"] = rv.texto_previa(carteira)
    exibir = le.tabela_para_exibicao(carteira)
    if exibir.empty:
        secao["vazio"] = rv.SEM_OPORTUNIDADE
        return secao
    secao["safra"] = rv.texto_safra(carteira, len(exibir))
    secao["tabela"] = _tabela(exibir, _COLUNAS_ROTA, rv.AJUDA)
    secao["cuidados"] = le.texto_cuidados(carteira)
    out["detalhes"].append(le.detalhe_da_escolha(carteira))
    itens = b3_paineis.itens_rota_valor(carteira, resultados, df_set)
    secao["painel"] = paineis.painel(itens, carteira.get("safra"))
    secao["salvar"] = _b3_gravacao.bloco_pesos_iguais(itens, carteira, "rota_valor")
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


def universo_e_geracao(valores: Mapping[str, Any], params: Mapping[str, Any], *,
                       avisos: list[str], detalhes: list[str],
                       progresso: Progresso | None = None) -> tuple[Any, Any]:
    """``(universo, geração)``; a geração é ``None`` se o universo se interrompe
    (o motivo fica em ``universo.interrupcao``)."""
    progresso = progresso or Progresso(None)
    interrupcao: list[runner.Interrupcao] = []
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
        return universo, None

    def _avisar_precos(df: pd.DataFrame, uso: str) -> None:
        aviso = texto_fonte_precos(df, uso)
        if aviso:
            avisos.append(aviso[1])

    return universo, runner.gerar(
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


def gerar_para_estudo() -> dict[str, Any]:
    """A geração com os valores iniciais, sem montar a tela (rotina mensal).

    Devolve universo, geração (``None`` se não há o que gerar), perfil e
    motivo. Falha ao carregar levanta ``RuntimeError``."""
    valores = cr.normalizar_valores({})
    params = cr.params_de_valores(valores)
    conferir_volta_do_armazem()
    universo, geracao_b3 = universo_e_geracao(valores, params, avisos=[], detalhes=[])
    motivo = universo.interrupcao
    if motivo is not None and motivo.tipo in ("erro", "falha"):
        raise RuntimeError(motivo.mensagem)
    return {"universo": universo, "geracao": geracao_b3,
            "perfil": cr.estado_perfil(valores)["ativo"],
            "motivo": motivo.mensagem if motivo else None}


def _gerar(valores: Mapping[str, Any], params: Mapping[str, Any], *,
           progresso: Progresso | None = None) -> dict[str, Any]:
    """Universo, seleção e a carteira; o resultado vai pronto para a tela.

    Exceção sobe (a rota nomeia). Interrupção do universo vira ``erro`` ou
    ``vazio``, como o ``_interromper_tela`` do Streamlit."""
    progresso = progresso or Progresso(None)
    avisos: list[str] = []
    detalhes: list[str] = [NOTA_PRECOS]
    out: dict[str, Any] = {"avisos": avisos, "detalhes": detalhes, "erro": None,
                           "vazio": None, "n_segmentos": 0, "rota_valor": None,
                           "safras": None, "execucao": uuid.uuid4().hex,
                           "gerado_em": date.today().isoformat()}
    universo, geracao_b3 = universo_e_geracao(
        valores, params, avisos=avisos, detalhes=detalhes, progresso=progresso)
    if geracao_b3 is None:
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

    progresso.atualizar("Montando as carteiras")
    out["n_segmentos"] = len(geracao_b3.resultados or [])
    perfil = cr.estado_perfil(valores)["ativo"]
    out["rota_valor"] = _rota_valor(geracao_b3.resultados or [], universo, perfil, out,
                                    geracao_b3.df_set_atual, geracao_b3.df_mult_todos)
    progresso.atualizar("Calculando o desempenho histórico")
    out["safras"] = _safras(out)
    progresso.atualizar("Finalizando a seleção de ativos")
    paineis.incluir_qualidade(out, geracao_b3)
    return out


def _safras(out: dict[str, Any]) -> dict[str, Any]:
    """A seção "Desempenho safra a safra", lida da medição gravada."""
    try:
        return saf.secao(out["detalhes"])
    except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
        _log.warning("Desempenho safra a safra indisponível", exc_info=True)
        out["detalhes"].append(f"Safras: {type(exc).__name__}.")
        return saf.vazia(saf.FALHA)


def rodar(brutos: Mapping[str, object], acompanhamento: str | None = None) -> dict[str, Any]:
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
        progresso = Progresso(acompanhamento)
        try:
            progresso.iniciar()
            pronto = _rodar_e_guardar(valores, params, chave, progresso=progresso)
            if not pronto.get("erro") and not pronto.get("vazio"):
                progresso.concluir()
            return pronto
        finally:
            progresso.remover()


def _rodar_e_guardar(valores: Mapping[str, Any], params: Mapping[str, Any],
                     chave: tuple, *, progresso: Progresso | None = None) -> dict[str, Any]:
    pronto = _gerar_pronto(valores, params, progresso=progresso)
    if not pronto.get("erro"):
        _guardar(_resultado_cache, chave, _RESULTADO_TTL_S, pronto, _RESULTADO_TETO)
    return pronto


def _gerar_pronto(valores: Mapping[str, Any], params: Mapping[str, Any], *,
                  progresso: Progresso | None = None) -> dict[str, Any]:
    """Gera e deixa pronto para o JSON; falha vira ``erro`` nomeado."""
    try:
        out = _gerar(valores, params, progresso=progresso)
    except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao gerar o portfólio B3", exc_info=True)
        out = {"avisos": [], "detalhes": [f"Geração do portfólio: {type(exc).__name__}."],
               "erro": AVISO_FALHA, "vazio": None, "n_segmentos": 0,
               "rota_valor": None, "safras": None, "execucao": None,
               "gerado_em": date.today().isoformat()}
    _reserva(out)
    return _json_seguro(out)
