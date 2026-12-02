"""Carteira de FIIs diversificada por liquidez (regra simples congelada).

Parecer conjunto de 30/11/2026, depois das hipóteses 2 e 3 das safras de FII
(``docs/metodologia_fii_safras_carteira.md``): nenhuma regra de seleção medida
bateu o IFIX. Em vez de outra seleção "esperta", congela-se uma regra que não
depende de previsão.

O que se mediu depois (mesmo documento): a própria regra, como hipótese 4
(01/12/2026, safras 2020-2025), rendeu -2,4 p.p./ano contra o IFIX, intervalo
de 95% de -5,3 a +0,5 -- não passa. O +2,5 p.p./ano da H3 que motivou o
parecer vinha do rendimento inflado do motor PIT; remedida em 02/12/2026, a H3
deu -1,1. A tela diz isso no aviso e na gravação; a regra continua sendo só
uma forma de diversificar:

1. elegíveis = fundos com liquidez e histórico mínimos (critérios
   operacionais, não sinais de retorno);
2. ordem = liquidez média de 12 meses, maior primeiro; empate pelo ticker;
3. pesos-alvo iguais (``1/N``), ``N`` = 20 por padrão;
4. tetos por fundo, administrador, tipo, segmento e, quando há cobertura
   confiável, inquilino e devedor -- o fundo que estouraria um teto é pulado
   e o próximo da fila entra;
5. revisão anual; entre revisões, aportes vão para os fundos abaixo do peso.

O que a regra **não** faz, e a tela diz: não prevê juros, não tem portão de
mercado, não busca DY alto e não promete bater o IFIX. Também não vende nada
sozinha (``sugerir_aporte`` só compra).

Teto nenhum é afrouxado em silêncio. Teto sem dado suficiente aparece como
"sem dados"; carteira menor que o alvo aparece como incompleta, com o motivo;
carteira que não fecha sob os tetos aparece como inviável, sem pesos.

Os padrões vêm dos presets já usados pela seleção integrada
(``core.fii_portfolio_v4.PortfolioPolicy`` e
``core.fii_integrated_model``): teto de administrador e de segmento 25%,
inquilino 15%, devedor 10%, tipo 70%, liquidez mínima R$ 1 milhão/dia,
cobertura mínima 80% e histórico de 24 meses. O teto por fundo é 10%.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Iterable

from core.fii_lookthrough import dimension_is_applicable, normalized_dimension_mapping
from core.fii_portfolio_v4 import PortfolioPolicy

METODO_ID = "fii_diversificada_liquidez_v1"
METODO_NOME = "Diversificada por liquidez"

#: Liquidez média dos 12 meses encerrados, da fita oficial da B3.
MEDIDA_12M = "liquidez_media_12m"
#: Mediana de 6 meses arbitrada (fita × cadastro), já usada pelo piso de
#: liquidez da seleção integrada. Só é usada quando NENHUM fundo tem a de 12
#: meses -- vitrine publicada antes desta medida existir.
MEDIDA_6M = "liquidez_diaria"

ROTULO_MEDIDA = {
    MEDIDA_12M: "liquidez média de 12 meses (fita da B3)",
    # Não é uma régua só: o app arbitra, fundo a fundo, entre a mediana de 6
    # meses da fita da B3 e a liquidez declarada no cadastro.
    MEDIDA_6M: "liquidez diária arbitrada (fita da B3 ou cadastro, por fundo)",
}

#: Origem da liquidez arbitrada (``liquidez_origem`` da vitrine), para a tela.
ROTULO_ORIGEM = {"fita_b3": "fita da B3", "declarada": "cadastro",
                 "ausente": "não informada"}

_EPS = 1e-9
_POLITICA = PortfolioPolicy()

#: Controles de concentração por grupo, na ordem em que a tela os mostra.
#: ``campo`` é a chave da linha; ``lookthrough`` marca as dimensões que vêm em
#: frações por fundo (inquilino, devedor) e só valem para os tipos aplicáveis.
CONTROLES = (
    {"chave": "administrador", "rotulo": "Administrador", "campo": "manager",
     "teto": "teto_administrador", "lookthrough": False},
    {"chave": "tipo", "rotulo": "Tipo (tijolo, papel, FoF, híbrido)",
     "campo": "tipo", "teto": "teto_tipo", "lookthrough": False},
    {"chave": "segmento", "rotulo": "Segmento", "campo": "sector",
     "teto": "teto_segmento", "lookthrough": False},
    {"chave": "inquilino", "rotulo": "Inquilino", "campo": "tenant",
     "teto": "teto_inquilino", "lookthrough": True},
    {"chave": "devedor", "rotulo": "Devedor", "campo": "debtor",
     "teto": "teto_devedor", "lookthrough": True},
)

#: A gestora não está no dado do app. O campo ``manager`` é o ADMINISTRADOR
#: do informe da CVM -- outra pessoa jurídica. Dizer "teto por gestora" e
#: medir administrador seria afirmar um controle que não existe.
CONTROLE_GESTORA = {
    "chave": "gestora", "rotulo": "Gestora",
    "situacao": "sem dados",
    "motivo": ("o app não tem a gestora de cada fundo; o campo disponível é o "
               "administrador, que é outra empresa e tem teto próprio acima"),
}


@dataclass(frozen=True)
class RegraDiversificada:
    """Parâmetros da regra. Todos aparecem na tela e vão para o registro."""

    n_alvo: int = 20
    liquidez_minima: float = _POLITICA.min_daily_liquidity
    historico_minimo_meses: int = 24
    teto_fundo: float = .10
    teto_administrador: float = _POLITICA.max_manager
    teto_tipo: float = _POLITICA.max_single_type
    teto_segmento: float = _POLITICA.max_sector
    teto_inquilino: float = _POLITICA.max_tenant
    teto_devedor: float = _POLITICA.max_debtor
    cobertura_minima: float = _POLITICA.min_dimension_coverage
    revisao_meses: int = 12

    def __post_init__(self) -> None:
        if int(self.n_alvo) < 1:
            raise ValueError("n_alvo precisa ser ao menos 1")
        if float(self.liquidez_minima) < 0:
            raise ValueError("liquidez_minima não pode ser negativa")
        if int(self.historico_minimo_meses) < 0:
            raise ValueError("historico_minimo_meses não pode ser negativo")
        for nome in ("teto_fundo", "teto_administrador", "teto_tipo",
                     "teto_segmento", "teto_inquilino", "teto_devedor",
                     "cobertura_minima"):
            valor = float(getattr(self, nome))
            if not (0.0 < valor <= 1.0):
                raise ValueError(f"{nome} precisa estar em (0, 1], veio {valor}")
        if int(self.revisao_meses) < 1:
            raise ValueError("revisao_meses precisa ser ao menos 1")

    def como_dict(self) -> dict[str, Any]:
        return asdict(self)


def _numero(valor: Any) -> float | None:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) else None


def _texto(valor: Any) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    texto = str(valor).strip()
    return texto or None


def _tipo(linha: dict) -> str | None:
    texto = _texto(linha.get("tipo"))
    return texto.lower() if texto else None


def escolher_medida(linhas: Iterable[dict]) -> tuple[str, str | None]:
    """Qual medida de liquidez ordena a fila, e o aviso quando não é a de 12 m.

    As duas medidas nunca se misturam na mesma fila: um fundo sem a média de
    12 meses não ganha a mediana de 6 no lugar, porque a ordem passaria a
    comparar números de régua diferente. Ele sai como "sem liquidez de 12
    meses medida". A troca só acontece quando a medida de 12 meses não existe
    para NINGUÉM, isto é, quando a vitrine é anterior a ela -- e a tela diz.
    """
    linhas = list(linhas)
    if any(_numero(linha.get(MEDIDA_12M)) is not None for linha in linhas):
        return MEDIDA_12M, None
    contagem: dict[str, int] = {}
    for linha in linhas:
        if _numero(linha.get(MEDIDA_6M)) is None:
            continue
        origem = _texto(linha.get("liquidez_origem")) or ""
        rotulo = {"fita_b3": "da fita da B3",
                  "declarada": "do cadastro"}.get(origem, "sem origem informada")
        contagem[rotulo] = contagem.get(rotulo, 0) + 1
    partes = ", ".join(f"{n} {rotulo}" for rotulo, n in
                       sorted(contagem.items(), key=lambda par: (-par[1], par[0])))
    return MEDIDA_6M, (
        "A vitrine lida ainda não traz a liquidez média de 12 meses (ela entra "
        "na próxima publicação). Até lá, a fila usa a liquidez diária que o app "
        "arbitra fundo a fundo, a mesma do piso da seleção integrada: a mediana "
        "de 6 meses da fita da B3 quando ela existe e confere, ou a liquidez "
        "declarada no cadastro. Não é uma régua só, e a coluna \"Origem da "
        "liquidez\" mostra a de cada fundo"
        + (f" ({partes})." if partes else "."))


def _ticker(linha: dict) -> str:
    return str(linha.get("ticker") or "").strip().upper()


def _elegibilidade(linhas: list[dict], regra: RegraDiversificada,
                   medida: str) -> tuple[list[dict], list[dict]]:
    elegiveis: list[dict] = []
    excluidos: list[dict] = []
    vistos: set[str] = set()
    for linha in linhas:
        ticker = _ticker(linha)
        if not ticker or ticker in vistos:
            continue
        vistos.add(ticker)
        liquidez = _numero(linha.get(medida))
        historico = _numero(linha.get("history_months"))
        motivo = None
        if liquidez is None:
            motivo = ("sem liquidez de 12 meses medida" if medida == MEDIDA_12M
                      else "sem liquidez medida")
        elif liquidez < float(regra.liquidez_minima):
            motivo = "liquidez abaixo do mínimo"
        elif historico is None:
            motivo = "sem histórico medido"
        elif historico < int(regra.historico_minimo_meses):
            motivo = "histórico abaixo do mínimo"
        if motivo:
            excluidos.append({"ticker": ticker, "motivo": motivo,
                              "liquidez": liquidez, "historico_meses": historico})
            continue
        elegiveis.append({**linha, "ticker": ticker, "_liquidez": liquidez})
    elegiveis.sort(key=lambda linha: (-linha["_liquidez"], linha["ticker"]))
    return elegiveis, excluidos


def exposicao_do_fundo(linha: dict, controle: dict) -> dict[str, float] | None:
    """Exposição de UM fundo num controle, em frações que somam até 1.

    ``None`` = o dado não existe para o fundo (conta contra a cobertura);
    ``{}`` = o controle não se aplica a ele (papel não tem inquilino).
    """
    campo = controle["campo"]
    if controle["lookthrough"]:
        if not dimension_is_applicable(linha, campo):
            return {}
        mapa = normalized_dimension_mapping(linha, campo)
        if not mapa:
            return None
        total = sum(mapa.values())
        # O informe pode trazer percentuais (somam ~100) ou frações; o que
        # interessa é a participação de cada nome no fundo.
        if total > 1.0 + 1e-6:
            mapa = {nome: valor / total for nome, valor in mapa.items()}
        return mapa
    valor = _tipo(linha) if campo == "tipo" else _texto(linha.get(campo))
    return {valor: 1.0} if valor else None


def _situacao_dos_controles(elegiveis: list[dict], regra: RegraDiversificada
                            ) -> list[dict]:
    situacoes = []
    for controle in CONTROLES:
        aplicaveis = 0
        conhecidos = 0
        for linha in elegiveis:
            exposicao = exposicao_do_fundo(linha, controle)
            if exposicao == {}:
                continue
            aplicaveis += 1
            if exposicao:
                conhecidos += 1
        teto = float(getattr(regra, controle["teto"]))
        if not elegiveis:
            situacao, cobertura = "sem dados", None
            motivo = "nenhum fundo elegível para medir"
        elif aplicaveis == 0:
            situacao, cobertura = "não se aplica", None
            motivo = "nenhum fundo elegível é do tipo a que este controle se aplica"
        else:
            cobertura = conhecidos / aplicaveis
            if cobertura + _EPS >= float(regra.cobertura_minima):
                situacao, motivo = "ativo", None
            else:
                situacao = "sem dados"
                motivo = (f"só {conhecidos} de {aplicaveis} fundos elegíveis têm "
                          f"o dado ({cobertura:.0%}); o mínimo para o teto valer "
                          f"é {float(regra.cobertura_minima):.0%}. O teto NÃO "
                          "foi aplicado")
        situacoes.append({
            "chave": controle["chave"], "rotulo": controle["rotulo"],
            "teto": teto, "situacao": situacao, "cobertura": cobertura,
            "fundos_aplicaveis": aplicaveis, "fundos_com_dado": conhecidos,
            "motivo": motivo,
        })
    situacoes.append({**CONTROLE_GESTORA, "teto": None, "cobertura": None,
                      "fundos_aplicaveis": None, "fundos_com_dado": 0})
    return situacoes


def _conferir_cobertura_na_carteira(situacoes: list[dict], escolhidos: list[dict],
                                    regra: RegraDiversificada) -> list[str]:
    """Mede a cobertura de cada teto ativo nos fundos ESCOLHIDOS.

    A cobertura dos elegíveis decide se o teto entra na montagem. Mas um fundo
    sem o dado não soma exposição a nada, e a fila pode escolher justamente os
    que não têm o dado: 80% dos 100 elegíveis com administrador e nenhum dos 20
    escolhidos. Aí o teto "ativo" não mediu a carteira. Quando a cobertura na
    carteira fica abaixo do mínimo, o controle passa a "sem dados" -- a tela
    não pode dizer que a carteira cumpre um teto que ela não consegue medir.
    """
    avisos = []
    por_chave = {controle["chave"]: controle for controle in CONTROLES}
    for item in situacoes:
        controle = por_chave.get(item["chave"])
        item.setdefault("cobertura_carteira", None)
        if controle is None or not escolhidos:
            continue
        aplicaveis = conhecidos = 0
        for linha in escolhidos:
            exposicao = exposicao_do_fundo(linha, controle)
            if exposicao == {}:
                continue
            aplicaveis += 1
            if exposicao:
                conhecidos += 1
        if aplicaveis == 0:
            continue
        cobertura = conhecidos / aplicaveis
        item["cobertura_carteira"] = cobertura
        if item["situacao"] != "ativo" or                 cobertura + _EPS >= float(regra.cobertura_minima):
            continue
        item["situacao"] = "sem dados"
        item["motivo"] = (
            f"o teto foi usado na montagem ({item['cobertura']:.0%} dos elegíveis "
            f"têm o dado), mas só {conhecidos} de {aplicaveis} fundos da carteira "
            f"têm o dado ({cobertura:.0%}); abaixo do mínimo de "
            f"{float(regra.cobertura_minima):.0%}, a carteira NÃO pode afirmar "
            "que cumpre este teto")
        avisos.append(f"Teto por {item['rotulo'].split(' (')[0].lower()} sem "
                      f"dados na carteira: {item['motivo']}.")
    return avisos


def _controles_ativos(situacoes: list[dict]) -> list[dict]:
    ativos = {item["chave"] for item in situacoes if item["situacao"] == "ativo"}
    return [controle for controle in CONTROLES if controle["chave"] in ativos]


def exposicoes(pesos: dict[str, float], linhas_por_ticker: dict[str, dict],
               controle: dict) -> dict[str, float]:
    """Peso total da carteira em cada nome de um controle."""
    total: dict[str, float] = {}
    for ticker, peso in pesos.items():
        exposicao = exposicao_do_fundo(linhas_por_ticker[ticker], controle) or {}
        for nome, fracao in exposicao.items():
            total[nome] = total.get(nome, 0.0) + float(peso) * float(fracao)
    return total


def verificar_tetos(pesos: dict[str, float], linhas: Iterable[dict],
                    regra: RegraDiversificada,
                    controles_ativos: Iterable[str] | None = None) -> list[dict]:
    """Recalcula, do zero, cada teto sobre os pesos finais.

    É o conferente independente da montagem: não reaproveita contagem nenhuma
    do laço que escolheu os fundos. ``controles_ativos`` limita a conferência
    aos tetos que a montagem declarou ativos (os "sem dados" não são cobrados);
    ``None`` cobra todos.
    """
    por_ticker = {_ticker(linha): linha for linha in linhas}
    violacoes: list[dict] = []
    for ticker, peso in pesos.items():
        if float(peso) > float(regra.teto_fundo) + _EPS:
            violacoes.append({"controle": "fundo", "nome": ticker,
                              "exposicao": float(peso),
                              "teto": float(regra.teto_fundo)})
    filtro = None if controles_ativos is None else set(controles_ativos)
    for controle in CONTROLES:
        if filtro is not None and controle["chave"] not in filtro:
            continue
        teto = float(getattr(regra, controle["teto"]))
        for nome, valor in sorted(exposicoes(pesos, por_ticker, controle).items()):
            if valor > teto + _EPS:
                violacoes.append({"controle": controle["chave"], "nome": nome,
                                  "exposicao": valor, "teto": teto})
    return violacoes


def _bloqueio(linha: dict, peso: float, acumulado: dict[str, dict[str, float]],
              ativos: list[dict], regra: RegraDiversificada) -> str | None:
    for controle in ativos:
        teto = float(getattr(regra, controle["teto"]))
        exposicao = exposicao_do_fundo(linha, controle) or {}
        atual = acumulado[controle["chave"]]
        for nome, fracao in exposicao.items():
            if atual.get(nome, 0.0) + peso * fracao > teto + _EPS:
                return (f"{controle['rotulo'].split(' (')[0].lower()} "
                        f"\"{nome}\" passaria de {teto:.0%}")
    return None


def montar_carteira(linhas: Iterable[dict],
                    regra: RegraDiversificada | None = None) -> dict[str, Any]:
    """Monta a carteira-alvo pela regra. Função pura: sem banco, sem tela."""
    regra = regra or RegraDiversificada()
    linhas = [dict(linha) for linha in linhas]
    medida, aviso_medida = escolher_medida(linhas)
    elegiveis, excluidos = _elegibilidade(linhas, regra, medida)
    situacoes = _situacao_dos_controles(elegiveis, regra)
    ativos = _controles_ativos(situacoes)
    n_alvo = int(regra.n_alvo)
    peso_alvo = 1.0 / n_alvo
    motivos_inviavel: list[str] = []
    avisos: list[str] = []
    if aviso_medida:
        avisos.append(aviso_medida)
    for item in situacoes:
        if item["situacao"] == "sem dados" and item["chave"] != "gestora":
            avisos.append(f"Teto por {item['rotulo'].split(' (')[0].lower()} sem "
                          f"dados: {item['motivo']}.")

    escolhidos: list[dict] = []
    pulados: list[dict] = []
    minimo_pelo_teto = math.ceil(1.0 / float(regra.teto_fundo) - _EPS)
    if peso_alvo > float(regra.teto_fundo) + _EPS:
        motivos_inviavel.append(
            f"Com teto de {float(regra.teto_fundo):.0%} por fundo são precisos "
            f"ao menos {minimo_pelo_teto} fundos; a quantidade-alvo é {n_alvo}.")
    else:
        acumulado: dict[str, dict[str, float]] = {c["chave"]: {} for c in CONTROLES}
        for linha in elegiveis:
            if len(escolhidos) >= n_alvo:
                break
            motivo = _bloqueio(linha, peso_alvo, acumulado, ativos, regra)
            if motivo:
                pulados.append({"ticker": linha["ticker"], "motivo": motivo,
                                "liquidez": linha["_liquidez"]})
                continue
            escolhidos.append(linha)
            for controle in ativos:
                for nome, fracao in (exposicao_do_fundo(linha, controle) or {}).items():
                    atual = acumulado[controle["chave"]]
                    atual[nome] = atual.get(nome, 0.0) + peso_alvo * fracao

    k = len(escolhidos)
    pesos: dict[str, float] = {}
    if motivos_inviavel:
        status = "inviavel"
    elif k == 0:
        status = "inviavel"
        motivos_inviavel.append(
            "Nenhum fundo passou nos critérios operacionais (liquidez e "
            "histórico mínimos)." if not elegiveis else
            "Nenhum fundo elegível cabe nos tetos ativos.")
    elif k == n_alvo:
        status = "completa"
        pesos = {linha["ticker"]: peso_alvo for linha in escolhidos}
    else:
        pesos_k = {linha["ticker"]: 1.0 / k for linha in escolhidos}
        violacoes_k = verificar_tetos(pesos_k, escolhidos, regra,
                                      [c["chave"] for c in ativos])
        falta = (f"Só {k} de {n_alvo} fundos couberam: "
                 f"{len(elegiveis)} passaram nos critérios operacionais"
                 + (f" e {len(pulados)} foram pulados por teto" if pulados else "")
                 + ".")
        if violacoes_k:
            status = "inviavel"
            motivos_inviavel.append(falta)
            # Uma linha por teto, com os grupos que estouram, e não uma por
            # fundo: seis linhas iguais escondem o que importa.
            por_teto: dict[tuple[str, float], list[dict]] = {}
            for violacao in violacoes_k:
                por_teto.setdefault((violacao["controle"], violacao["teto"]),
                                    []).append(violacao)
            for (controle, teto), grupo in por_teto.items():
                nomes = ", ".join(f"\"{v['nome']}\" ({v['exposicao']:.1%})"
                                  for v in grupo[:5])
                resto = f" e mais {len(grupo) - 5}" if len(grupo) > 5 else ""
                motivos_inviavel.append(
                    f"Com {k} fundos o peso de cada um sobe para {1.0 / k:.1%}, e "
                    f"o teto por {controle} ({teto:.0%}) estoura em {len(grupo)} "
                    f"caso(s): {nomes}{resto}. O teto não foi afrouxado.")
        else:
            status = "incompleta"
            pesos = pesos_k
            avisos.insert(0, falta + f" Cada fundo fica com {1.0 / k:.1%}, "
                          "e todos os tetos ativos continuam respeitados.")

    violacoes = verificar_tetos(pesos, escolhidos, regra,
                                [c["chave"] for c in ativos]) if pesos else []
    if violacoes:  # pragma: no cover -- a montagem não deveria chegar aqui
        status = "inviavel"
        motivos_inviavel.append("A conferência independente achou teto estourado.")
        pesos = {}

    escolhidos_set = set(pesos)
    avisos.extend(_conferir_cobertura_na_carteira(
        situacoes, [linha for linha in escolhidos if linha["ticker"] in escolhidos_set],
        regra))
    candidatos = [{
        "posicao": posicao, "ticker": linha["ticker"],
        "nome": linha.get("name"), "tipo": _tipo(linha),
        "segmento": _texto(linha.get("sector")),
        "administrador": _texto(linha.get("manager")),
        "liquidez": linha["_liquidez"],
        "historico_meses": _numero(linha.get("history_months")),
        # A média de 12 meses só existe na fita da B3; a de 6 é arbitrada.
        "origem_liquidez": ("fita da B3" if medida == MEDIDA_12M else
                            ROTULO_ORIGEM.get(_texto(linha.get("liquidez_origem")) or "",
                                              "não informada")),
        # Valores da vitrine, gravados com a carteira para o painel geral
        # calcular DY e P/VP ponderados -- os mesmos campos da seleção integrada.
        "dy_12m": _numero(linha.get("dy_12m")),
        "pvp": _numero(linha.get("pvp")),
        "na_carteira": linha["ticker"] in escolhidos_set,
    } for posicao, linha in enumerate(elegiveis, start=1)]
    carteira = [{**item, "peso": pesos[item["ticker"]]}
                for item in candidatos if item["ticker"] in escolhidos_set]
    return {
        "metodo": METODO_ID, "regra": regra.como_dict(),
        "medida": medida, "medida_rotulo": ROTULO_MEDIDA[medida],
        "aviso_medida": aviso_medida, "status": status,
        "carteira": carteira, "pesos": pesos, "candidatos": candidatos,
        "motivos_inviavel": motivos_inviavel, "avisos": avisos,
        "controles": situacoes, "pulados_por_teto": pulados,
        "excluidos": excluidos, "n_elegiveis": len(elegiveis),
        "n_universo": len({_ticker(linha) for linha in linhas if _ticker(linha)}),
        "violacoes": violacoes,
    }


def proxima_revisao(data_base: date, meses: int = 12) -> date:
    """Mesma data ``meses`` adiante; dia que não existe cai no último do mês."""
    total = data_base.year * 12 + (data_base.month - 1) + int(meses)
    ano, mes = divmod(total, 12)
    mes += 1
    for dia in (data_base.day, 30, 29, 28):
        try:
            return date(ano, mes, dia)
        except ValueError:
            continue
    raise ValueError("data inválida")  # pragma: no cover


def sugerir_aporte(pesos_alvo: dict[str, float], posicoes: dict[str, float],
                   aporte: float) -> dict[str, Any]:
    """Divide um aporte entre os fundos abaixo do peso-alvo. Nunca vende.

    ``posicoes`` é o valor de mercado atual por ticker. Quem está na carteira
    atual e fora da carteira-alvo continua onde está (a regra não gera venda);
    aparece em ``mantidos_fora_do_alvo`` e não entra na base dos pesos.

    Compra de cada fundo = aporte × (falta dele) / (soma das faltas), com
    falta = max(peso-alvo × (posições na lista + aporte) − posição, 0). A soma
    das faltas é sempre ≥ aporte, então o aporte inteiro é distribuído e
    nenhum fundo passa do peso-alvo por causa da compra.
    """
    aporte = _numero(aporte) or 0.0
    posicoes = {str(t).strip().upper(): float(v) for t, v in (posicoes or {}).items()
                if _numero(v) is not None and float(v) > 0}
    alvo = {str(t).strip().upper(): float(p) for t, p in (pesos_alvo or {}).items()
            if _numero(p) is not None and float(p) > 0}
    fora = sorted(t for t in posicoes if t not in alvo)
    resultado: dict[str, Any] = {
        "compras": [], "vendas": [], "mantidos_fora_do_alvo": fora,
        "base": None, "avisos": [],
    }
    if not alvo:
        resultado["avisos"].append("Sem carteira-alvo: nada a sugerir.")
        return resultado
    if aporte <= 0:
        resultado["avisos"].append("Informe um aporte maior que zero.")
        return resultado
    base = sum(posicoes.get(t, 0.0) for t in alvo) + aporte
    faltas = {t: max(peso * base - posicoes.get(t, 0.0), 0.0) for t, peso in alvo.items()}
    soma = sum(faltas.values())
    compras = []
    for ticker in sorted(alvo, key=lambda t: (-faltas[t], t)):
        if faltas[ticker] <= 0:
            continue
        valor = aporte * faltas[ticker] / soma
        atual = posicoes.get(ticker, 0.0)
        compras.append({
            "ticker": ticker, "valor": valor, "posicao_atual": atual,
            "peso_atual": atual / (base - aporte) if base - aporte > 0 else 0.0,
            "peso_alvo": alvo[ticker], "peso_depois": (atual + valor) / base,
        })
    resultado["compras"] = compras
    resultado["base"] = base
    if fora:
        resultado["avisos"].append(
            "Fundos que você tem e que estão fora da carteira-alvo ficam como "
            "estão: a regra não gera venda. Eles não entram na conta dos pesos.")
    return resultado
