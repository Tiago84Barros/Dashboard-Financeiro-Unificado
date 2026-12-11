"""core/portfolio_global_aporte.py — Plano de aporte do 🌐 Portfólio Global.

A quinta parte do Portfólio Global sem Streamlit: a mesma regra serve à tela
do Streamlit (``views/portfolio_global.py::_painel_aporte``) e à rota GET da
web (``api/portfolio_global_payload.py::montar_aporte_payload``). Antes, a
base do plano, o texto dos cards, o alerta de convergência e as linhas da
tabela moravam na view; com duas telas, duas cópias divergiriam em silêncio
(regra dos gêmeos do CLAUDE.md).

Nenhuma conta nova entra aqui. O plano vem de ``core.aporte``
(``plano_de_aporte`` e ``com_convergencia``) e a base de
``core.global_portfolio.carteira_real.base_do_plano``; este módulo só liga as
peças e escolhe texto e formato.

O valor em reais dos cards sai em formato brasileiro (``R$ 1.234,50``). A
view fazia ``f"R$ {x:,.2f}".replace(",", ".")``, que trocava a vírgula de
milhar por ponto mas deixava o ponto decimal: R$ 1.234,50 aparecia como
``R$ 1.234.50``. As duas telas passam a ler ``_reais`` daqui.

O texto do aviso de carteira indisponível (``texto_carteira_indisponivel``)
repete o que a view passa a ``aviso_lacuna``. A view não pode trocar essa
linha por constante sem apagar a chamada do log de lacunas
(``tests/test_lacunas_guarda.py``), então a igualdade entre os dois é
garantida por teste de equivalência (``tests/test_portfolio_global_aporte.py``).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite

from core.aporte import PlanoAporte, com_convergencia, plano_de_aporte
from core.global_portfolio import carteira_real
from core.portfolio_global_tela import fmt as _fmt

TITULO = "Plano de aporte"
CAPTION = "Sobre a sua carteira real (aba Investimentos), com renda fixa como classe."

TEXTO_SEM_ALVOS = "Defina a alocação-alvo por classe para calcular o plano de aporte."
TEXTO_CARTEIRA_INDISPONIVEL = "Carteira real indisponível."
TEXTO_SEM_POSICOES = "Nenhuma posição com valor de mercado na aba Investimentos."
CAPTION_MOCK = "⚠️ Modo demonstração: posições fictícias."
CAPTION_RENDA_FIXA_FORA = ("Renda fixa fora do plano: defina a fatia de renda fixa na "
                           "alocação-alvo para ela entrar na conta.")

ROTULO_APORTE = "Aporte a distribuir (R$)"
AJUDA_APORTE = ("Quanto entra de dinheiro novo. O plano nunca vende: distribui "
                "entre as classes abaixo do peso-alvo.")
PASSO_APORTE = 500.0
# Teto do campo na web. Não é regra de investimento: só barra número absurdo
# (inf, 1e300) antes de ele chegar ao motor. Um trilhão cobre qualquer aporte.
APORTE_MAXIMO = 1e12

# Premissa do número de convergência, e ela precisa aparecer na tela junto
# com o número — `memoria: declaracao-de-rigor-nao-verificada`.
PREMISSA_CONVERGENCIA = (
    "Convergência calculada a preços constantes: responde “quantos aportes "
    "iguais fecham a diferença se nada se mover”, não é projeção de mercado."
)

AJUDA_DESVIO = ("Fração do patrimônio fora do peso-alvo (soma |peso − alvo| ÷ 2), "
                "antes e depois deste aporte.")
AJUDA_NAO_ALOCADO = ("Dinheiro que o plano não conseguiu direcionar. Deve ser zero "
                     "no nível de classe; diferente de zero indica alvo mal definido.")

TEXTO_NAO_CONVERGE = (
    "⚠️ Com este aporte a carteira não chega ao alvo dentro do horizonte "
    "avaliado. Aumentar o aporte ou revisar a alocação-alvo são as duas "
    "saídas — vender não é a única, e não é a assumida aqui."
)
# Acima de dois anos de aportes a convergência é "lenta": o plano vale, mas
# o alvo demora a ser atingido só com dinheiro novo.
LIMIAR_CONVERGENCIA_LENTA = 24

NOTA_TABELA = (
    "Diferença negativa = classe **acima** do alvo. Ela não recebe aporte e "
    "também não é vendida: o peso se corrige sozinho conforme as outras "
    "crescem. " + PREMISSA_CONVERGENCIA
    + " “Outros” (cripto e o que não tem classe) não tem alvo: pesa no "
    "patrimônio e nunca recebe aporte."
)

# Colunas da tabela, na ordem do Streamlit.
COL_CLASSE = "Classe"
COL_PESO_ATUAL = "Peso atual"
COL_ALVO = "Alvo"
COL_DIFERENCA = "Diferença até o alvo (R$)"
COL_APORTAR = "Aportar (R$)"
COL_PESO_DEPOIS = "Peso depois"


def texto_convergencia_lenta(meses: int) -> str:
    return (f"Convergência lenta: {meses} aportes. "
            "O plano continua válido, mas o alvo demora a ser atingido só com "
            "dinheiro novo.")


def texto_carteira_indisponivel(carteira: dict) -> str:
    """O texto que a view passa a ``aviso_lacuna`` quando a carteira falha."""
    return carteira.get("error_message") or TEXTO_CARTEIRA_INDISPONIVEL


def _reais(valor: float) -> str:
    return f"R$ {_fmt(float(valor))}"


def aporte_valido(valor: object) -> float:
    """Aporte saneado: número finito entre 0 e ``APORTE_MAXIMO``; o resto vira 0."""
    try:
        v = float(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    if not isfinite(v) or v < 0:
        return 0.0
    return min(v, APORTE_MAXIMO)


@dataclass(frozen=True)
class BasePlano:
    """O que o painel sabe antes do aporte.

    ``info`` preenchido = o painel para ali e mostra só esse texto.
    ``aviso`` preenchido = a carteira falhou; a view registra a lacuna e a
    web põe o texto na lista de avisos.
    """

    info: str | None = None
    aviso: str | None = None
    valores: dict[str, float] = field(default_factory=dict)
    alvos: dict[str, float] = field(default_factory=dict)
    captions: tuple[str, ...] = ()


def base_do_plano(alvos: dict | None, renda_fixa: float | None,
                  carregar_carteira: Callable[[], dict]) -> BasePlano:
    """Base do plano: carteira real por classe e alvos globais.

    Sem alvo, a carteira nem é lida (como no Streamlit, que retornava antes).
    """
    if not alvos:
        return BasePlano(info=TEXTO_SEM_ALVOS)
    carteira = carregar_carteira()
    if carteira.get("data_source") == "error":
        return BasePlano(aviso=texto_carteira_indisponivel(carteira))
    valores, alvos_plano, fora = carteira_real.base_do_plano(
        carteira.get("posicoes"), alvos, renda_fixa,
    )
    if not valores:
        return BasePlano(info=TEXTO_SEM_POSICOES)
    captions: list[str] = []
    if carteira.get("data_source") == "mock":
        captions.append(CAPTION_MOCK)
    if fora:
        captions.append(CAPTION_RENDA_FIXA_FORA)
    return BasePlano(valores=valores, alvos=alvos_plano, captions=tuple(captions))


def calcular(base: BasePlano, aporte: float) -> PlanoAporte:
    """O plano para ``aporte``; a convergência só é avaliada com aporte > 0."""
    plano = plano_de_aporte(base.valores, base.alvos, aporte)
    if aporte > 0:
        plano = com_convergencia(plano, base.valores, base.alvos, aporte)
    return plano


def cards(plano: PlanoAporte) -> list[dict]:
    """Os quatro cards, na ordem do Streamlit. ``positivo`` None = neutro."""
    if not plano.convergencia_avaliada:
        convergencia, positivo = "—", None
    elif plano.meses_para_convergir is None:
        convergencia, positivo = "não converge", False
    else:
        convergencia, positivo = f"{plano.meses_para_convergir} mês(es)", True
    return [
        {"id": "aporte", "titulo": "Aporte", "valor": _reais(plano.aporte),
         "positivo": None, "ajuda": None},
        {"id": "desvio", "titulo": "Desvio da carteira",
         "valor": f"{plano.desvio_antes * 100:.1f}% → {plano.desvio_depois * 100:.1f}%",
         "positivo": plano.desvio_depois <= plano.desvio_antes, "ajuda": AJUDA_DESVIO},
        {"id": "convergencia", "titulo": "Aportes até o alvo", "valor": convergencia,
         "positivo": positivo, "ajuda": PREMISSA_CONVERGENCIA},
        {"id": "nao_alocado", "titulo": "Não alocado", "valor": _reais(plano.sobra),
         "positivo": plano.sobra <= 0.005, "ajuda": AJUDA_NAO_ALOCADO},
    ]


def alerta(plano: PlanoAporte) -> dict | None:
    """``{"nivel": "warning"|"info", "texto"}`` ou None."""
    if not plano.convergencia_avaliada:
        return None
    if plano.meses_para_convergir is None:
        return {"nivel": "warning", "texto": TEXTO_NAO_CONVERGE}
    if plano.meses_para_convergir > LIMIAR_CONVERGENCIA_LENTA:
        return {"nivel": "info", "texto": texto_convergencia_lenta(plano.meses_para_convergir)}
    return None


def linhas(plano: PlanoAporte) -> list[dict]:
    """Uma linha por classe, ordenada por aporte (maior primeiro) e classe.

    Os pesos saem em % (0–100) e os valores em R$, sem arredondar: quem
    exibe formata.
    """
    brutas = [
        {
            COL_CLASSE: carteira_real.ROTULOS.get(a.symbol, a.symbol),
            COL_PESO_ATUAL: a.peso_atual * 100.0,
            COL_ALVO: a.peso_alvo * 100.0,
            COL_DIFERENCA: a.deficit,
            COL_APORTAR: a.valor_aportado,
            COL_PESO_DEPOIS: a.peso_depois * 100.0,
        }
        for a in plano.alocacoes
    ]
    return sorted(brutas, key=lambda r: (-r[COL_APORTAR], r[COL_CLASSE]))


def _pct(valor: float) -> str:
    return _fmt(valor, "%")


def _linha_web(linha: dict) -> dict:
    pct = _pct
    return {
        "classe": linha[COL_CLASSE],
        "peso_atual": linha[COL_PESO_ATUAL], "alvo": linha[COL_ALVO],
        "diferenca": linha[COL_DIFERENCA], "aportar": linha[COL_APORTAR],
        "peso_depois": linha[COL_PESO_DEPOIS],
        "textos": {
            "peso_atual": pct(linha[COL_PESO_ATUAL]), "alvo": pct(linha[COL_ALVO]),
            "diferenca": _reais(linha[COL_DIFERENCA]), "aportar": _reais(linha[COL_APORTAR]),
            "peso_depois": pct(linha[COL_PESO_DEPOIS]),
        },
    }


def montar_aporte(alvos: dict | None, renda_fixa: float | None, aporte: object,
                  *, carregar_carteira: Callable[[], dict]) -> dict:
    """O painel inteiro para a web, com os mesmos textos do Streamlit.

    ``avisos`` leva o texto que o Streamlit registra no log de lacunas; a
    web só o mostra. A API não grava lacuna.
    """
    valor = aporte_valido(aporte)
    out: dict = {
        "titulo": TITULO, "caption": CAPTION, "info": None, "captions": [],
        "campo": {"rotulo": ROTULO_APORTE, "ajuda": AJUDA_APORTE, "passo": PASSO_APORTE,
                  "minimo": 0.0, "maximo": APORTE_MAXIMO, "valor": valor},
        "cards": [], "alerta": None,
        "colunas": {"classe": COL_CLASSE, "peso_atual": COL_PESO_ATUAL, "alvo": COL_ALVO,
                    "diferenca": COL_DIFERENCA, "aportar": COL_APORTAR,
                    "peso_depois": COL_PESO_DEPOIS},
        "linhas": [], "nota": None, "avisos": [], "detalhes": [],
    }
    base = base_do_plano(alvos, renda_fixa, carregar_carteira)
    if base.aviso is not None:
        out["avisos"].append(base.aviso)
        out["campo"] = None
        return out
    if base.info is not None:
        out["info"] = base.info
        out["campo"] = None
        return out
    plano = calcular(base, valor)
    out["captions"] = list(base.captions)
    out["cards"] = cards(plano)
    out["alerta"] = alerta(plano)
    out["linhas"] = [_linha_web(r) for r in linhas(plano)]
    # A web mostra texto puro (sem markdown): o negrito do Streamlit sai.
    out["nota"] = NOTA_TABELA.replace("**", "")
    return out
