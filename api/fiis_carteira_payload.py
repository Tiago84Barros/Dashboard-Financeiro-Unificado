"""Payload da Carteira-modelo de FIIs na web, só leitura (etapa 7c1).

Modo "Diversificada por liquidez": a regra é a de
``core.fii_metodo_liquidez`` e os textos saem de ``core.fii_carteira_liquidez``,
as mesmas casas da tela do Streamlit (``views/fiis.py::_carteira_por_liquidez``).

A montagem não grava nada: guarda a carteira mostrada em ``api.fiis_gravacao``
e devolve em ``gravacao`` o id que o botão **💾 Salvar carteira-modelo**
reenvia (``api.carteira_padrao.salvar_fii``). O modo
"Seleção integrada" mora em ``api.fiis_carteira_integrada`` (etapa 7c2). O que o Streamlit registra como
lacuna (falha de leitura da vitrine, vitrine fora do prazo) vai aqui em
``falha`` e ``detalhes``.
"""
from __future__ import annotations

import logging
import math
import re
from datetime import date
from typing import Any

import core.market_read as _mr
from api import fiis_gravacao as _gravacao
from api.comum import proteger_logger
from api.investimentos_payload import _json_seguro
from api.progresso_portfolio import etapa
from core import fii_carteira_gravacao as _fgr
from core import fii_carteira_liquidez as _fcl
from core import fii_lista_estudo as _fle
from core import fii_metodo_liquidez as _fml

_log = logging.getLogger("api")
proteger_logger(_log)

NOTA = ("Na web, a Carteira-modelo monta e salva os três modos: Seleção integrada, "
        "Diversificada por liquidez e Lista do estudo.")
NOTA_INTEGRADA = ("Na Seleção integrada, o download da revisão segue no modo legado "
                  "(Streamlit), na aba 💼 Carteira-modelo da Seleção de FIIs.")
NOTA_SALVAR = ("A lista fica fixa enquanto a página estiver aberta. Salve a "
               "carteira-modelo para guardá-la até a revisão.")
AVISO_FALHA_INESPERADA = "A carteira por liquidez não pôde ser montada agora."
AVISO_FALHA_ESTUDO = "A lista do estudo não pôde ser montada agora."
MODO_INTEGRADO = "Seleção integrada"

#: Limites das entradas, os mesmos dos ``number_input`` do Streamlit.
LIMITES = {
    "n_alvo": (1, 60), "liquidez_mi": (0.0, 100.0), "historico": (0, 240),
    "teto": (1, 100), "aporte": (0.0, 1e12),
}
MAX_FUNDOS_APORTE = 60
_TOLERANCIA_SOMA = 1e-6  # folga do arredondamento do 1/N vindo da tela
_TICKER = re.compile(r"^[A-Z0-9]{4,12}$")


def montar_spec() -> dict[str, Any]:
    """Textos, padrões e limites dos controles; não lê dado nenhum."""
    padrao = _fml.RegraDiversificada()
    return {
        "nota": NOTA, "nota_integrada": NOTA_INTEGRADA,
        "modos": [MODO_INTEGRADO, _fml.METODO_NOME, _fle.METODO_NOME],
        "modo_padrao": MODO_INTEGRADO,
        "metodo_nome": _fml.METODO_NOME, "texto_metodo": _fcl.TEXTO_METODO,
        "o_que_nao_faz": _fcl.O_QUE_A_REGRA_NAO_FAZ,
        "estudo": {"metodo_nome": _fle.METODO_NOME, "subtitulo": _fle.SUBTITULO,
                   "texto_metodo": _fle.TEXTO_METODO, "limites": list(_fle.LIMITES)},
        "padrao": {
            "n_alvo": padrao.n_alvo,
            "liquidez_mi": padrao.liquidez_minima / 1e6,
            "historico": padrao.historico_minimo_meses,
            **{campo: int(round(100 * getattr(padrao, campo)))
               for campo, _ in _fcl.CAMPOS_TETO},
        },
        "tetos": [{"campo": campo, "rotulo": rotulo} for campo, rotulo in _fcl.CAMPOS_TETO],
        "limites": {chave: list(par) for chave, par in LIMITES.items()},
    }


def _regra(n_alvo: int, liquidez_mi: float, historico: int,
           tetos: dict[str, int]) -> _fml.RegraDiversificada:
    """ValueError com a frase da regra quando um parâmetro é inválido."""
    return _fml.RegraDiversificada(
        n_alvo=int(n_alvo), liquidez_minima=float(liquidez_mi) * 1e6,
        historico_minimo_meses=int(historico),
        **{campo: int(valor) / 100.0 for campo, valor in tetos.items()})


def _textos_resultado(resultado: dict, formacao: date, snapshot_as_of: str) -> dict:
    status = resultado["status"]
    aviso_medida = resultado.get("aviso_medida")
    outros = [a for a in resultado["avisos"] if a != aviso_medida]
    out: dict[str, Any] = {
        "cabecalho": (f"Fila ordenada por **{resultado['medida_rotulo']}** · "
                      f"{resultado['n_elegiveis']} de {resultado['n_universo']} fundos "
                      f"passaram nos critérios operacionais · montada em "
                      f"{formacao.strftime('%d/%m/%Y')} com a vitrine de "
                      f"{snapshot_as_of or 'data não informada'}"),
        "aviso_medida": aviso_medida,
        "status": status, "rotulo_status": _fcl.ROTULO_STATUS[status],
        "texto_status": None, "lista_status": [], "outros_avisos": [],
        "revisao": None,
    }
    if status == "inviavel":
        out["texto_status"] = "Nenhum peso foi gerado."
        out["lista_status"] = list(resultado["motivos_inviavel"])
        out["rodape_status"] = ("Para montar, mude os critérios ou os tetos acima, "
                                "sabendo o que cada mudança afrouxa.")
    elif status == "incompleta":
        out["lista_status"] = outros
    else:
        out["texto_status"] = (f"{len(resultado['pesos'])} fundos com o mesmo peso, "
                               "todos os tetos ativos respeitados.")
        out["outros_avisos"] = outros
    if resultado["carteira"]:
        revisao = _fml.proxima_revisao(formacao, resultado["regra"]["revisao_meses"])
        out["revisao"] = (f"Próxima revisão da lista: **{revisao.strftime('%d/%m/%Y')}** "
                          "(anual, contada da montagem). Até lá, a lista não muda; só os "
                          "aportes reequilibram.")
        out["proxima_revisao"] = revisao.isoformat()
    sem_dados = [c["rotulo"] for c in resultado["controles"] if c["situacao"] == "sem dados"]
    out["sem_dados"] = (("Sem dados: " + ", ".join(sem_dados) + ". Esses tetos não "
                         "foram aplicados, e a carteira não afirma cumpri-los.")
                        if sem_dados else None)
    return out


def _abrir_vitrine(aviso: str) -> tuple[dict[str, Any], Any]:
    """O envelope da resposta e o quadro da vitrine; ``None`` quando não leu."""
    out: dict[str, Any] = {"falha": None, "detalhes": [], "avisos": [],
                           "resultado": None, "textos": None, "nota_salvar": NOTA_SALVAR,
                           "gravacao": None}
    try:
        inputs = _mr.load_fii_methodology_inputs()
    except Exception as exc:  # noqa: BLE001 - a tela diz que falhou, não some
        _log.warning("Falha ao ler a vitrine de FIIs para a carteira", exc_info=True)
        out["avisos"].append(aviso)
        out["detalhes"].append(f"Leitura da vitrine de FIIs: {type(exc).__name__}.")
        return out, None
    falha = _fcl.falha_de_leitura(inputs.attrs, inputs.empty)
    if falha is not None:
        out["falha"] = {"titulo": falha["titulo"], "texto": falha["texto"]}
        out["detalhes"].append(f"A seleção não rodou porque {falha['causa_tecnica']}."
                               f"{falha['detalhe']} {falha['saida_tecnica']}")
        return out, None
    idade = _fcl.texto_idade_vitrine(inputs.attrs)
    if idade:
        out["detalhes"].append(idade)
    return out, inputs


def montar_liquidez(*, n_alvo: int, liquidez_mi: float, historico: int,
                    tetos: dict[str, int], hoje: date | None = None) -> dict[str, Any]:
    """Monta a carteira por liquidez com a vitrine de agora. Só lê.

    ``ValueError`` quando a regra recusa um parâmetro (a rota devolve 422).
    """
    regra = _regra(n_alvo, liquidez_mi, historico, tetos)
    out, inputs = _abrir_vitrine(AVISO_FALHA_INESPERADA)
    if inputs is None:
        return out
    formacao = hoje or date.today()
    snapshot_as_of = str(inputs.attrs.get("snapshot_as_of") or "")
    try:
        etapa("Selecionando FIIs por liquidez e aplicando os limites")
        resultado = _fml.montar_carteira(inputs.to_dict("records"), regra)
    except Exception as exc:  # noqa: BLE001
        _log.warning("Falha ao montar a carteira por liquidez", exc_info=True)
        out["avisos"].append(AVISO_FALHA_INESPERADA)
        out["detalhes"].append(f"Montagem da carteira: {type(exc).__name__}.")
        return out
    etapa("Preparando a carteira por liquidez")
    out["data_formacao"] = formacao.isoformat()
    out["snapshot_as_of"] = snapshot_as_of
    out["resultado"] = {
        chave: resultado[chave] for chave in (
            "status", "medida", "medida_rotulo", "carteira", "pesos", "controles",
            "pulados_por_teto", "excluidos", "n_elegiveis", "n_universo", "regra")
    }
    out["textos"] = _textos_resultado(resultado, formacao, snapshot_as_of)
    # O bloco do botão de salvar, com os mesmos argumentos da tela.
    out["gravacao"] = _gravacao.bloco(
        *_fgr.payload_liquidez(resultado, snapshot_as_of=snapshot_as_of,
                               data_formacao=formacao.isoformat()),
        _fgr.motivos_liquidez(resultado))
    return _json_seguro(out)


def montar_estudo(*, hoje: date | None = None) -> dict[str, Any]:
    """Monta a lista do estudo (10 fundos) com a vitrine de agora. Só lê."""
    out, inputs = _abrir_vitrine(AVISO_FALHA_ESTUDO)
    if inputs is None:
        return out
    formacao = hoje or date.today()
    snapshot_as_of = str(inputs.attrs.get("snapshot_as_of") or "")
    etapa("Conferindo quem pagou todo mês e formando a lista")
    try:
        resultado = _fle.montar_da_vitrine(
            inputs.to_dict("records"), _mr.load_fii_rendimentos, formacao)
    except _fle.RendimentosIndisponiveis:
        falha = _fle.FALHA_RENDIMENTOS
        out["falha"] = {"titulo": falha["titulo"], "texto": falha["texto"]}
        out["detalhes"].append(falha["detalhe"])
        return out
    except Exception as exc:  # noqa: BLE001 - a tela diz que falhou, não some
        _log.warning("Falha ao montar a lista do estudo", exc_info=True)
        out["avisos"].append(AVISO_FALHA_ESTUDO)
        out["detalhes"].append(f"Montagem da lista do estudo: {type(exc).__name__}.")
        return out
    out.update(data_formacao=formacao.isoformat(), snapshot_as_of=snapshot_as_of,
               resultado=resultado,
               textos=_fle.textos_resultado(resultado, formacao, snapshot_as_of))
    out["gravacao"] = _gravacao.bloco(
        *_fgr.payload_estudo(resultado, snapshot_as_of=snapshot_as_of,
                             data_formacao=formacao.isoformat()),
        _fgr.motivos_estudo(resultado))
    return _json_seguro(out)


def ler_alvo(tickers: str, pesos: str) -> dict[str, float]:
    """Lista-alvo ecoada pela tela: tickers e pesos da última montagem.

    ``ValueError`` quando a lista não é uma carteira possível.
    """
    nomes = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    valores = [p.strip() for p in pesos.split(",") if p.strip()]
    if not nomes or len(nomes) != len(valores):
        raise ValueError("tickers e pesos precisam ter o mesmo tamanho")
    if len(nomes) > MAX_FUNDOS_APORTE:
        raise ValueError(f"no máximo {MAX_FUNDOS_APORTE} fundos")
    if len(set(nomes)) != len(nomes):
        raise ValueError("ticker repetido")
    alvo: dict[str, float] = {}
    for nome, texto in zip(nomes, valores):
        if not _TICKER.match(nome):
            raise ValueError("ticker inválido")
        peso = float(texto)
        if not math.isfinite(peso) or not 0.0 < peso <= 1.0:
            raise ValueError("peso fora de (0, 1]")
        alvo[nome] = peso
    # A lista-alvo é a da montagem (pesos iguais, somam 100%). Soma menor faria o
    # aporte inteiro ir para os fundos listados, como se fossem a carteira toda.
    if abs(sum(alvo.values()) - 1.0) > _TOLERANCIA_SOMA:
        raise ValueError("os pesos precisam somar 100%")
    return alvo


def montar_aporte(alvo: dict[str, float], valor: float) -> dict[str, Any]:
    """Sugestão de aporte: só compras, nada é vendido. Lê a carteira, não grava."""
    out: dict[str, Any] = {"motivo": None, "avisos": [], "aviso_cotacao": None,
                           "compras": [], "mantidos_fora": None}
    if not valor or valor <= 0:
        out["motivo"] = ("Informe um valor para ver como reparti-lo entre os fundos "
                         "abaixo do peso-alvo.")
        return out
    posicoes, motivo, origens = _fcl.posicoes_fii_do_usuario()
    if posicoes is None:
        out["motivo"] = f"Sem sugestão de aporte: {motivo}. Nada foi suposto no lugar."
        return out
    sugestao = _fml.sugerir_aporte(alvo, posicoes, valor)
    out["avisos"] = list(sugestao["avisos"])
    sem_cotacao = _fcl.fundos_sem_cotacao_do_dia(posicoes, alvo, origens)
    if sem_cotacao:
        out["aviso_cotacao"] = _fcl.texto_sem_cotacao_do_dia(sem_cotacao, origens)
    out["compras"] = [{
        "ticker": c["ticker"], "valor": c["valor"], "posicao_atual": c["posicao_atual"],
        "preco_da_posicao": _fcl.preco_da_posicao(c["ticker"], c["posicao_atual"], origens),
        "peso_atual": c["peso_atual"], "peso_depois": c["peso_depois"],
        "peso_alvo": c["peso_alvo"],
    } for c in sugestao["compras"]]
    if sugestao["mantidos_fora_do_alvo"]:
        out["mantidos_fora"] = _fcl.texto_mantidos_fora(sugestao["mantidos_fora_do_alvo"])
    return _json_seguro(out)
