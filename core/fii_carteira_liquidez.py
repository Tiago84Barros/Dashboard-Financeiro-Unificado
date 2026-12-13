"""Textos e leituras da Carteira-modelo "Diversificada por liquidez".

Ponto único das regras de exibição que a tela Streamlit (``views/fiis.py``)
e a API web (``api/fiis_carteira_payload.py``) compartilham: o que a regra não
faz, os rótulos de status e de origem do preço, a frase da falha de leitura da
vitrine e a leitura das posições de FII do usuário para a sugestão de aporte.

Nada aqui escreve em banco nem desenha tela. A regra em si (fila por liquidez,
tetos, pesos iguais, aporte) mora em ``core/fii_metodo_liquidez.py``.
"""
from __future__ import annotations

import logging
import math
from typing import Any, Callable, Mapping

_log = logging.getLogger(__name__)

#: Origem do preço de cada posição (``cotacao_fonte`` de ``get_carteira``).
ROTULO_COTACAO = {
    "live": "cotação do dia",
    "curva_tesouro": "cotação do dia",
    "stale": "cotação antiga",
    "curva_tesouro_antiga": "cotação antiga",
    "snapshot": "sem cotação atual (última foto ou custo)",
}

O_QUE_A_REGRA_NAO_FAZ = (
    "Esta regra **não** prevê juros, **não** tem portão de mercado, **não** "
    "busca DY alto e **não** promete bater o IFIX. Medida nas safras de 2020 a "
    "2025, ela rendeu 2,4 p.p. por ano **abaixo** do IFIX (intervalo de 95% de "
    "−5,3 a +0,5): não passou. Nenhuma seleção medida no app bateu o IFIX. A "
    "regra só diversifica entre os fundos mais negociados. Ela também não vende "
    "nada sozinha."
)

ROTULO_STATUS = {
    "completa": "Carteira completa",
    "incompleta": "Carteira incompleta",
    "inviavel": "Carteira inviável",
}

TEXTO_METODO = (
    "Ordena os fundos elegíveis pela liquidez média de 12 meses (maior "
    "primeiro, empate pelo ticker) e dá o mesmo peso a cada um. O fundo que "
    "estouraria um teto é pulado e o próximo da fila entra. Revisão anual; "
    "entre revisões, o aporte vai para os fundos abaixo do peso-alvo."
)

#: Tetos de concentração, na ordem da tela: (campo da regra, rótulo).
CAMPOS_TETO = (
    ("teto_fundo", "Por fundo"), ("teto_administrador", "Administrador"),
    ("teto_tipo", "Tipo"), ("teto_segmento", "Segmento"),
    ("teto_inquilino", "Inquilino"), ("teto_devedor", "Devedor"),
)

SAIDA_DE_FALHA = {
    "snapshot_stale": ("Rode a atualização a partir do armazém local "
                       "(`python scripts/atualizar_vitrines.py`), que reingere o "
                       "cadastro e republica a vitrine na ordem certa."),
    "database_unavailable": "Verifique a conexão e recarregue a página.",
    "snapshot_hash_invalid": ("Republique a vitrine a partir do armazém local "
                              "(`python scripts/atualizar_vitrines.py`)."),
}

TITULO_FALHA_LEITURA = "Sem carteira: falha ao ler os dados, não reprovação dos fundos"

_RECARREGUE = "Recarregue a página em alguns instantes."


def falha_de_leitura(attrs: Mapping[str, Any], vazio: bool) -> dict[str, str] | None:
    """Separa 'não consegui ler o dado' de 'os fundos reprovaram nos filtros'.

    ``None`` quando a vitrine foi lida. Senão, as frases da falha: a técnica
    (causa crua, data da última publicação e a saída para quem opera) e a do
    usuário, que só nomeia as duas causas que ele entende.
    """
    erro = attrs.get("load_error")
    if not erro and not vazio:
        return None
    from core.market_read import causa_falha_vitrine_fii

    codigo = str(erro or "")
    causa_tecnica = causa_falha_vitrine_fii(erro)
    saida_tecnica = SAIDA_DE_FALHA.get(codigo, _RECARREGUE)
    idade = attrs.get("snapshot_age_days")
    as_of = attrs.get("snapshot_as_of")
    detalhe = ""
    if as_of:
        detalhe = f" A última publicação é de {as_of}"
        if idade is not None:
            detalhe += f", há {int(idade)} dia(s)"
        detalhe += "."
    if codigo in ("snapshot_stale", "database_unavailable"):
        causa = causa_tecnica
        saida = (_RECARREGUE if codigo == "snapshot_stale"
                 else "Verifique a conexão e recarregue a página.")
    else:
        causa = "o universo de FIIs não pôde ser carregado"
        saida = _RECARREGUE
    return {
        "codigo": codigo,
        "causa_tecnica": causa_tecnica,
        "detalhe": detalhe,
        "saida_tecnica": saida_tecnica,
        "titulo": TITULO_FALHA_LEITURA,
        "texto": (f"A seleção não rodou porque {causa}. Nenhum fundo foi avaliado "
                  f"e nenhum filtro reprovou nada — não relaxe os critérios por "
                  f"causa desta tela. {saida}"),
    }


def texto_idade_vitrine(attrs: Mapping[str, Any]) -> str | None:
    """Frase da vitrine velha mas válida; ``None`` quando está no prazo."""
    if not attrs.get("snapshot_stale_warning"):
        return None
    return (f"Vitrine fora do prazo de publicação: dados de "
            f"{attrs.get('snapshot_as_of', 'data desconhecida')}, há "
            f"{attrs.get('snapshot_age_days')} dia(s); alvo de publicação "
            f"{attrs.get('snapshot_max_age_days')} dia(s); a vitrine deixa de "
            f"valer aos {attrs.get('snapshot_hard_max_age_days')}. Fundamentos "
            f"mudam pouco nesse intervalo; preço, liquidez e P/VP mudam.")


def posicoes_fii_do_usuario(
    get_carteira: Callable[[], dict] | None = None,
) -> tuple[dict[str, float] | None, str | None, dict[str, str]]:
    """Valor de mercado de cada FII da carteira do usuário, ou o motivo de não ter.

    O terceiro item é a origem do preço de cada ticker: ``valor_mercado`` pode
    vir da última foto da corretora ou do custo quando falta a cotação do dia,
    e a sugestão precisa dizer em que preço a conta se apoia. Só lê.
    """
    if get_carteira is None:
        from core.investimentos import get_carteira
    try:
        dados = get_carteira()
    except Exception as exc:  # noqa: BLE001 -- a sugestão é opcional
        _log.warning("carteira do usuário ilegível para o aporte: %s", type(exc).__name__)
        return None, "não foi possível ler a sua carteira agora", {}
    fonte = dados.get("data_source")
    if fonte == "error":
        return None, "não foi possível ler a sua carteira agora", {}
    if fonte == "mock":
        return (None, "o app está em modo de demonstração, sem a sua carteira real",
                {})
    posicoes: dict[str, float] = {}
    origens: dict[str, str] = {}
    for posicao in dados.get("posicoes") or []:
        if str(posicao.get("classe") or "") != "FII":
            continue
        ticker = str(posicao.get("ticker") or "").strip().upper()
        try:
            valor = float(posicao.get("valor_mercado") or 0.0)
        except (TypeError, ValueError):
            continue
        if ticker and math.isfinite(valor) and valor > 0:
            posicoes[ticker] = posicoes.get(ticker, 0.0) + valor
            rotulo = ROTULO_COTACAO.get(str(posicao.get("cotacao_fonte") or ""),
                                        "origem não informada")
            data_ref = str(posicao.get("data_referencia") or "").strip()
            if rotulo != "cotação do dia" and data_ref:
                rotulo += f", de {data_ref[:10]}"
            # Duas linhas do mesmo ticker: vale a origem mais fraca.
            if origens.get(ticker, "cotação do dia") == "cotação do dia":
                origens[ticker] = rotulo
    return posicoes, None, origens


def fundos_sem_cotacao_do_dia(posicoes: Mapping[str, float],
                              pesos: Mapping[str, float],
                              origens: Mapping[str, str]) -> list[str]:
    """Fundos da lista cujo peso atual não usa a cotação do dia."""
    return sorted(t for t in posicoes if t in pesos
                  and origens.get(t) != "cotação do dia")


def texto_sem_cotacao_do_dia(fundos: list[str], origens: Mapping[str, str]) -> str:
    """Aviso de que a divisão do aporte se apoia em preço que não é do dia."""
    return ("Os pesos atuais destes fundos não usam a cotação do dia, e a divisão "
            "do aporte se apoia neles: "
            + ", ".join(f"{t} ({origens.get(t, 'origem não informada')})"
                        for t in fundos)
            + ". Confira o preço antes de comprar.")


def texto_mantidos_fora(mantidos: list[str]) -> str:
    """Fundos do usuário fora da lista: ficam como estão."""
    return ("Fundos que você tem e que estão fora da lista ficam como "
            "estão (nenhuma venda sugerida): " + ", ".join(mantidos) + ".")


def preco_da_posicao(ticker: str, posicao_atual: float,
                     origens: Mapping[str, str]) -> str:
    """Em que preço a posição atual se apoia, ou "sem posição"."""
    if posicao_atual > 0:
        return origens.get(ticker, "origem não informada")
    return "sem posição"
