"""🕘 Histórico, restauração e gravação da carteira-modelo, na web.

Decisão do usuário de 13/12/2026 ("tudo vai para a web"). Espelha o bloco
"Histórico e restauração" de ``views/portfolio_b3.py``, ``views/fiis.py`` e
``views/empresas_americanas.py`` com as MESMAS peças: a listagem e a
restauração de ``core/<classe>_portfolio_model`` (uma transação que trava as
versões do dono, valida a integridade da versão escolhida, arquiva a ativa e
relê a restaurada) e os textos de ``core.carteira_padrao_versoes``.

A gravação da carteira americana (**💾 Salvar como carteira padrão** da aba
🚀 Criação de Portfólio) grava o MESMO resultado que a tela mostrou: lê só o
cache do botão Rodar (``api.empresas_americanas_criacao``) e recusa quando ele
expirou, em vez de recalcular uma carteira que ninguém viu. O que se grava sai
de ``core.criacao_portfolio_eua.payload_carteira_padrao``, a regra do
Streamlit.

A gravação da carteira-modelo de FIIs (**💾 Salvar carteira-modelo** da aba
💼 Carteira-modelo, nos três modos) segue o mesmo princípio: a montagem guarda
a carteira mostrada em ``api.fiis_gravacao`` e o botão reenvia o id. O que se
grava e os motivos de publicação saem de ``core.fii_carteira_gravacao``, a
regra que a tela do Streamlit também usa. Com motivos, a gravação exige a
mesma ciência que a caixa de confirmação da tela.

A gravação da carteira B3 (**Salvar portfólio padrão** da aba 🚀 Criação de
Portfólio, estratégia Líder de cada segmento) segue o mesmo princípio: a seção
Líder guarda a carteira mostrada em ``api.b3_gravacao`` e o botão reenvia o
id. Os parâmetros, as métricas e a regra do botão saem de
``core.b3_carteira_gravacao``, a mesma da tela do Streamlit.

Tudo roda como o dono deste computador (``api.identidade``); a identidade
nunca vem do cliente, e o core recusa a versão de outro usuário. Como no
Streamlit, a tela recebe a recusa sem o texto da exceção.
"""
from __future__ import annotations

import importlib
import logging
from collections.abc import Callable, Mapping
from typing import Any, TypeVar

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

from api import b3_gravacao as _b3_gravacao
from api import fiis_gravacao as _fii_gravacao
from api.comum import proteger_logger
from api.configuracoes_importacao import Indisponivel, PedidoInvalido
from api.identidade import como_dono
from core import b3_carteira_gravacao as _bgr
from core import b3_portfolio_model as _b3
from core import carteira_padrao_versoes as versoes
from core import fii_carteira_gravacao as _fgr
from core import fii_portfolio_model as _fii
from core import portao_inteligencia_texto as portao
from core import us_lista_estudo
from core import us_portfolio_model as _us
from core.inteligencia_ativos import veredito

_log = logging.getLogger("api")
proteger_logger(_log)

T = TypeVar("T")

FALHA_LER = "Não foi possível ler as versões salvas da carteira-modelo."

#: Classe -> módulo do core. As funções são lidas na chamada
#: (``list_<classe>_portfolio_model_versions`` e ``restore_<classe>_portfolio_model``).
_MODULOS = {"b3": _b3, "fii": _fii, "us": _us}


def _funcao(classe: str, nome: str) -> Callable[..., Any]:
    return getattr(_MODULOS[classe], nome.format(classe=classe))


CLASSES = tuple(_MODULOS)

#: Caches da própria API que guardam a carteira ATIVA da classe. O core limpa os
#: dele ao restaurar; estes (TTL de 60 s ou mais) continuariam servindo a versão
#: anterior à Avaliação de Portfólio e ao chat dela (B3, EUA, FII) e à montagem da
#: Seleção integrada, que parte dos pesos da carteira ativa (FII).
_CACHES_DA_API = {
    "b3": (("api.empresas_b3_avaliacao", "_limpar_cache_avaliacao"),),
    "us": (("api.empresas_americanas_avaliacao", "_limpar_cache_avaliacao"),),
    "fii": (("api.fiis_carteira_integrada", "_limpar_cache_integrada"),
            ("api.fiis_avaliacao", "_limpar_cache_avaliacao")),
}


def _limpar_caches_da_api(classe: str) -> None:
    for modulo, funcao in _CACHES_DA_API[classe]:
        getattr(importlib.import_module(modulo), funcao)()


def _classe(classe: str) -> dict[str, str]:
    if classe not in _MODULOS:
        raise PedidoInvalido("Classe de carteira desconhecida.")
    return versoes.CLASSES[classe]


def _portao_da_versao(item: dict, classe: str) -> dict | None:
    """O portão gravado na versão, só para FII (como o Streamlit mostra)."""
    if classe != "fii":
        return None
    try:
        return portao.salvo(veredito.log_do_payload(item.get("params_json")), "fii")
    except Exception as exc:  # noqa: BLE001 - o portão é contexto; a versão continua listada
        _log.warning("histórico da carteira-modelo: portão ilegível (%s)", type(exc).__name__)
        return None


def listar(classe: str) -> dict[str, Any]:
    """As versões arquivadas da classe, mais novas primeiro, com os textos do bloco."""
    textos = _classe(classe)
    listar_versoes = _funcao(classe, "list_{classe}_portfolio_model_versions")
    try:
        todas = como_dono(listar_versoes)
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001
        _log.warning("histórico da carteira-modelo: falha ao listar (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_LER) from None
    itens = [
        {"id": str(item.get("id")), "rotulo": versoes.rotulo(item, classe),
         "portao": _portao_da_versao(dict(item), classe)}
        for item in versoes.arquivadas(todas or [])
    ]
    return {
        "titulo": textos["titulo"],
        "versoes": itens,
        "textos": {"versao": versoes.ROTULO_VERSAO, "confirmar": versoes.CONFIRMAR,
                   "botao": versoes.BOTAO},
    }


def restaurar(classe: str, model_id: str) -> dict[str, str]:
    """Restaura a versão arquivada como a ativa, pela mesma transação do Streamlit."""
    textos = _classe(classe)
    restaurar_versao = _funcao(classe, "restore_{classe}_portfolio_model")
    try:
        restaurada = como_dono(lambda: restaurar_versao(model_id))
    except PermissionError:
        raise
    except (ValueError, RuntimeError) as exc:
        _log.warning("restauração da carteira-modelo recusada (%s)", type(exc).__name__)
        raise PedidoInvalido(textos["recusa"]) from None
    except SQLAlchemyError as exc:
        _log.warning("restauração da carteira-modelo: falha no banco (%s)", type(exc).__name__)
        raise Indisponivel(textos["falha_banco"]) from None
    except Exception as exc:  # noqa: BLE001
        _log.warning("restauração da carteira-modelo: falha (%s)", type(exc).__name__)
        raise Indisponivel(textos["recusa"]) from None
    _limpar_caches_da_api(classe)
    return {"id": str(restaurada), "mensagem": versoes.SUCESSO}


#: A gravação lê só o resultado que a tela mostrou; sem ele, nada a gravar.
RODE_DE_NOVO = ("O resultado desta criação não está mais guardado. Rode a criação "
                "de novo antes de salvar: assim se grava a carteira que está na tela.")
SEM_CARTEIRA = "Nenhuma carteira montada para salvar."
FONTE_OFFLINE = "O armazém americano está fora do ar: não há carteira para salvar."
MONTE_DE_NOVO_FII = ("A carteira desta montagem não está mais guardada. Monte a "
                     "carteira de novo antes de salvar: assim se grava a que está "
                     "na tela.")


def _motivo_para_nao_gravar(result: Mapping[str, Any]) -> str | None:
    """Por que o botão de salvar não aparece ou fica desligado, como no Streamlit.

    O botão só existe quando a tela chega ao resumo (sem composição de revisão,
    sem erro bloqueante, com histórico e com carteira) e fica desligado quando
    ``can_publish`` é falso."""
    if (result.get("review_portfolio") is not None or result.get("blocking_error")
            or result.get("history_required_unavailable")):
        return SEM_CARTEIRA
    holdings = result.get("holdings")
    if holdings is None or getattr(holdings, "empty", True):
        return SEM_CARTEIRA
    if not result.get("can_publish"):
        return str(result.get("publication_blocking_error") or SEM_CARTEIRA)
    return None


def salvar_us(brutos: Mapping[str, object], execucao: str) -> dict[str, Any]:
    """Botão **💾 Salvar como carteira padrão** da Criação de Portfólio americana.

    ``brutos`` são os controles da execução (os mesmos do botão Rodar) e
    ``execucao`` é o id que o Rodar devolveu. Só grava se o resultado guardado
    ainda for o daquela execução: outro cálculo com os mesmos controles troca o
    id e a gravação pede para rodar de novo. A resposta traz o resumo da
    carteira salva já relido, para a tela trocar o que mostrava.
    ``ValueError`` (controle fora da especificação) sobe para a rota."""
    import api.empresas_americanas_criacao as criacao
    import core.criacao_portfolio_eua as cr

    valores = cr.normalizar_valores(brutos)
    params = cr.params_de_valores(valores)
    macro_mode = valores["us_create_macro_mode"]
    if criacao._offline():
        raise Indisponivel(FONTE_OFFLINE)
    achado = criacao._do_cache(criacao._resultado_cache,
                               criacao.chave_resultado(params, macro_mode),
                               criacao._CANDIDATOS_TTL_S)
    if achado is None or len(achado) < 3 or achado[2] != execucao:
        raise PedidoInvalido(RODE_DE_NOVO)
    result = achado[0]
    motivo = _motivo_para_nao_gravar(result)
    if motivo is not None:
        raise PedidoInvalido(motivo)
    return _gravar_us(cr.payload_carteira_padrao(result), result["holdings"])


def salvar_us_estudo() -> dict[str, Any]:
    """Botão da carteira do estudo: grava os três fundos de índice.

    Não depende de execução nem de controles: a composição é fixa e vem de
    ``core.us_lista_estudo``, a mesma que a tela mostra."""
    import api.empresas_americanas_criacao as criacao

    if criacao._offline():
        raise Indisponivel(FONTE_OFFLINE)
    gravar = us_lista_estudo.payload()
    return _gravar_us(gravar, pd.DataFrame(gravar["items"]))


def _gravar_us(gravar: Mapping[str, Any], holdings: pd.DataFrame) -> dict[str, Any]:
    """Grava a carteira americana como o dono e devolve o resumo relido."""
    import api.empresas_americanas_criacao as criacao
    import core.criacao_portfolio_eua as cr

    try:
        model_id = como_dono(lambda: _us.save_us_portfolio_model(
            gravar["items"], params=gravar["params"], metrics=gravar["metrics"],
            name=gravar["name"]))
    except PermissionError:
        raise
    except SQLAlchemyError as exc:
        _log.warning("gravação da carteira-modelo: falha no banco (%s)", type(exc).__name__)
        raise Indisponivel(cr.SALVAR_FALHA) from None
    except (ValueError, RuntimeError) as exc:
        _log.warning("gravação da carteira-modelo recusada (%s)", type(exc).__name__)
        raise PedidoInvalido(cr.SALVAR_FALHA) from None
    except Exception as exc:  # noqa: BLE001
        _log.warning("gravação da carteira-modelo: falha (%s)", type(exc).__name__)
        raise Indisponivel(cr.SALVAR_FALHA) from None
    _limpar_caches_da_api("us")
    model_id = str(model_id)
    return {"id": model_id, "mensagem": cr.SALVAR_SUCESSO.format(id=model_id[:8]),
            "carteira_salva": criacao._carteira_salva(holdings)}


def salvar_fii(execucao: str, ciente: bool) -> dict[str, Any]:
    """Botão **💾 Salvar carteira-modelo** da Seleção de FIIs, nos três modos.

    ``execucao`` é o id que a montagem devolveu em ``gravacao``. Só grava a
    carteira guardada daquela montagem; expirada, pede para montar de novo.
    Com motivos de publicação, exige ``ciente`` como a caixa da tela, e o
    modelo salvo leva ``publication_status`` e ``publication_blockers``."""
    guardado = _fii_gravacao.ler(execucao)
    if guardado is None:
        raise PedidoInvalido(MONTE_DE_NOVO_FII)
    port, params, metrics, motivos = (guardado["port"], guardado["params"],
                                      guardado["metrics"], guardado["motivos"])
    if not port:
        raise PedidoInvalido(SEM_CARTEIRA)
    if motivos and not ciente:
        raise PedidoInvalido(_fgr.AJUDA_CIENTE)
    params_gravados = _fgr.params_gravados(params, motivos)
    try:
        model_id = como_dono(lambda: _fii.save_fii_portfolio_model(
            port, params_gravados, metrics))
    except PermissionError:
        raise
    except SQLAlchemyError as exc:
        _log.warning("gravação da carteira-modelo FII: falha no banco (%s)",
                     type(exc).__name__)
        raise Indisponivel(_fgr.SALVAR_FALHA) from None
    except (ValueError, RuntimeError) as exc:
        _log.warning("gravação da carteira-modelo FII recusada (%s)", type(exc).__name__)
        raise PedidoInvalido(_fgr.SALVAR_FALHA) from None
    except Exception as exc:  # noqa: BLE001
        _log.warning("gravação da carteira-modelo FII: falha (%s)", type(exc).__name__)
        raise Indisponivel(_fgr.SALVAR_FALHA) from None
    _limpar_caches_da_api("fii")
    model_id = str(model_id)
    return {"id": model_id, "mensagem": _fgr.SALVAR_SUCESSO.format(id=model_id[:8])}


#: A seção Líder guardou a carteira por um prazo; depois dele, gera-se de novo.
GERE_DE_NOVO_B3 = ("A carteira desta geração não está mais guardada. Gere o "
                   "portfólio de novo antes de salvar: assim se grava a carteira "
                   "que está na tela.")


def salvar_b3(execucao: str) -> dict[str, Any]:
    """Botão **Salvar portfólio padrão** da Criação de Portfólio B3.

    ``execucao`` é o id que a seção Líder devolveu em ``salvar``. Só grava a
    carteira guardada daquela geração; expirada, pede para gerar de novo. Com
    a carteira inviável ou com limites relaxados, recusa como o botão
    desabilitado da tela antiga."""
    guardado = _b3_gravacao.ler(execucao)
    if guardado is None:
        raise PedidoInvalido(GERE_DE_NOVO_B3)
    itens = guardado["itens"]
    if not itens:
        raise PedidoInvalido(SEM_CARTEIRA)
    if not guardado["pode"]:
        raise PedidoInvalido(guardado["motivo"] or SEM_CARTEIRA)
    try:
        model_id = como_dono(lambda: _b3.save_b3_portfolio_model(
            itens, params=guardado["params"], metrics=guardado["metrics"],
            name=guardado["nome"]))
    except PermissionError:
        raise
    except SQLAlchemyError as exc:
        _log.warning("gravação da carteira-modelo B3: falha no banco (%s)",
                     type(exc).__name__)
        raise Indisponivel(_bgr.SALVAR_FALHA) from None
    except (ValueError, RuntimeError) as exc:
        _log.warning("gravação da carteira-modelo B3 recusada (%s)", type(exc).__name__)
        raise PedidoInvalido(_bgr.SALVAR_FALHA) from None
    except Exception as exc:  # noqa: BLE001
        _log.warning("gravação da carteira-modelo B3: falha (%s)", type(exc).__name__)
        raise Indisponivel(_bgr.SALVAR_FALHA) from None
    _limpar_caches_da_api("b3")
    model_id = str(model_id)
    return {"id": model_id, "mensagem": _bgr.SALVAR_SUCESSO.format(id=model_id[:8])}
