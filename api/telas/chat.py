"""Rotas dos chats da web (etapa 8). Toda escrita exige o token de partida."""
from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import chat_ativo as ativo
from api import chat_carteira_fii as carteira_fii
from api import chat_casa as casa
from api import chat_controle_financeiro as controle_financeiro
from api import chat_imoveis as imoveis
from api import chat_portfolio_b3 as portfolio_b3
from api import chat_portfolio_eua as portfolio_eua
from api import chat_portfolio_fii as portfolio_fii
from api import chat_portfolio_global as portfolio_global
from api.chat_payload import (
    Classe,
    ClasseDossie,
    gerar_dossie,
    limpar,
    montar_chat,
    responder,
)
from api.seguranca_escrita import exigir_token
from api.tarefa_longa import executar
from api.telas.controle_financeiro import _inteiro_ou_padrao
from api.telas.fiis import CriteriosIntegrada, preferencias_integrada

router = APIRouter(prefix="/api/chat")


class Pergunta(BaseModel):
    """Só a pergunta e a escolha dos reais; usuário nunca vem do cliente."""
    model_config = ConfigDict(extra="forbid")

    pergunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                               max_length=4000)]
    valores_reais: bool = False


# Classe fora da lista leva 422 antes de qualquer leitura.
@router.get("/carteira/{classe}")
def carteira(classe: Classe) -> dict:
    return montar_chat(classe)


@router.post("/carteira/{classe}/mensagem", dependencies=[Depends(exigir_token)])
def carteira_mensagem(classe: Classe, corpo: Pergunta) -> dict:
    return responder(classe, corpo.pergunta, corpo.valores_reais)


@router.post("/carteira/{classe}/limpar", dependencies=[Depends(exigir_token)])
def carteira_limpar(classe: Classe) -> dict:
    return limpar(classe)


class PedidoDossie(BaseModel):
    """Só a escolha dos reais: o pedido do dossiê é fixo, dito pelo servidor."""
    model_config = ConfigDict(extra="forbid")

    valores_reais: bool = False


# A Visão Geral ("geral") fica fora da lista: 422 antes de qualquer leitura.
@router.post("/carteira/{classe}/dossie", dependencies=[Depends(exigir_token)])
def carteira_dossie(classe: ClasseDossie, corpo: PedidoDossie) -> dict:
    return gerar_dossie(classe, corpo.valores_reais)


class PerguntaPortfolio(BaseModel):
    """Só a pergunta: o chat do portfólio não mostra valores em reais."""
    model_config = ConfigDict(extra="forbid")

    pergunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                               max_length=4000)]


@router.get("/portfolio-b3")
def portfolio_b3_chat() -> dict:
    return portfolio_b3.montar_chat()


@router.post("/portfolio-b3/mensagem", dependencies=[Depends(exigir_token)])
def portfolio_b3_mensagem(corpo: PerguntaPortfolio) -> dict:
    return portfolio_b3.responder(corpo.pergunta)


class PedidoAnaliseB3(BaseModel):
    """A análise roda sobre a carteira B3 salva; só a chave da espera longa."""
    model_config = ConfigDict(extra="forbid")

    acompanhamento: UUID | None = None


@router.post("/portfolio-b3/analise", dependencies=[Depends(exigir_token)])
def portfolio_b3_analise(request: Request, corpo: PedidoAnaliseB3) -> dict:
    """Análise qualitativa da carteira salva: chama a LLM paga, uma de cada vez."""
    from api.empresas_b3_analise_llm import executar_analise
    # Repetir com a mesma chave entra na mesma rodada: a IA paga roda uma vez só.
    return executar(request, corpo.acompanhamento, executar_analise)


_ChaveControle = Annotated[str, StringConstraints(min_length=1, max_length=40)]
_ValorControle = Annotated[str, StringConstraints(max_length=40)]


class PedidoCriacaoComPortao(BaseModel):
    """Os controles da Criação de Portfólio B3, os mesmos da geração comum."""
    model_config = ConfigDict(extra="forbid")

    controles: dict[_ChaveControle, _ValorControle] = Field(default_factory=dict,
                                                           max_length=64)
    acompanhamento: UUID | None = None


@router.post("/empresas-b3/criacao/rodar-com-portao",
             dependencies=[Depends(exigir_token)])
def empresas_b3_criacao_rodar_com_portao(request: Request,
                                         corpo: PedidoCriacaoComPortao) -> dict:
    """Gerar portfólio B3 com o parecer qualitativo (LLM paga, uma de cada vez)."""
    from api.empresas_b3_criacao import rodar_com_portao
    try:
        # Repetir com a mesma chave entra na mesma rodada: a IA paga roda uma vez só.
        return executar(request, corpo.acompanhamento,
                        lambda: rodar_com_portao(corpo.controles), corpo.controles)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/portfolio-b3/limpar", dependencies=[Depends(exigir_token)])
def portfolio_b3_limpar() -> dict:
    return portfolio_b3.limpar()


@router.get("/portfolio-fii")
def portfolio_fii_chat() -> dict:
    return portfolio_fii.montar_chat()


@router.post("/portfolio-fii/mensagem", dependencies=[Depends(exigir_token)])
def portfolio_fii_mensagem(corpo: PerguntaPortfolio) -> dict:
    return portfolio_fii.responder(corpo.pergunta)


class PedidoAnaliseFii(BaseModel):
    """A análise roda sobre a Carteira-modelo de FIIs salva; só a chave da espera longa."""
    model_config = ConfigDict(extra="forbid")

    acompanhamento: UUID | None = None


@router.post("/portfolio-fii/analise", dependencies=[Depends(exigir_token)])
def portfolio_fii_analise(request: Request, corpo: PedidoAnaliseFii) -> dict:
    """Análise qualitativa da carteira salva: chama a LLM paga, uma de cada vez."""
    from api.fiis_analise_llm import executar_analise
    # Repetir com a mesma chave entra na mesma rodada: a IA paga roda uma vez só.
    return executar(request, corpo.acompanhamento, executar_analise)


@router.post("/portfolio-fii/limpar", dependencies=[Depends(exigir_token)])
def portfolio_fii_limpar() -> dict:
    return portfolio_fii.limpar()


class PerguntaPortfolioEua(PerguntaPortfolio):
    """A pergunta e os controles macro mexidos na aba (vazio = cenário observado)."""

    cenario: dict[str, float] = {}


@router.get("/portfolio-eua")
def portfolio_eua_chat() -> dict:
    return portfolio_eua.montar_chat()


@router.post("/portfolio-eua/mensagem", dependencies=[Depends(exigir_token)])
def portfolio_eua_mensagem(corpo: PerguntaPortfolioEua) -> dict:
    try:
        return portfolio_eua.responder(corpo.pergunta, corpo.cenario)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


class PedidoAnaliseEua(BaseModel):
    """Os controles macro mexidos na aba (vazio = cenário observado)."""
    model_config = ConfigDict(extra="forbid")

    cenario: dict[str, float] = {}
    acompanhamento: UUID | None = None


@router.post("/portfolio-eua/analise", dependencies=[Depends(exigir_token)])
def portfolio_eua_analise(request: Request, corpo: PedidoAnaliseEua) -> dict:
    """Análise qualitativa da carteira americana salva: LLM paga, uma de cada vez."""
    from api.empresas_americanas_analise_llm import executar_analise
    try:
        # Repetir com a mesma chave entra na mesma rodada: a IA paga roda uma vez só.
        return executar(request, corpo.acompanhamento,
                        lambda: executar_analise(corpo.cenario), corpo.cenario)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/portfolio-eua/limpar", dependencies=[Depends(exigir_token)])
def portfolio_eua_limpar() -> dict:
    return portfolio_eua.limpar()


# ── Carteira-modelo de FIIs (Seleção integrada) ──────────────────────────────

ConversaFii = Annotated[str, StringConstraints(pattern=carteira_fii.CONVERSA)]


class ConsultaChatCarteiraFii(CriteriosIntegrada):
    """Os critérios da montagem mostrada e a conversa que ela devolveu."""

    conversa: ConversaFii


class PerguntaCarteiraFii(PerguntaPortfolio):
    """A pergunta, os critérios da Seleção integrada mostrada na aba e a conversa
    que a montagem devolveu: o chat confere que ainda fala daquela seleção."""

    criterios: CriteriosIntegrada = CriteriosIntegrada()
    conversa: ConversaFii


class LimparCarteiraFii(BaseModel):
    """Só a conversa mostrada: limpar não depende de remontar a seleção."""
    model_config = ConfigDict(extra="forbid")

    conversa: ConversaFii


@router.get("/carteira-fii")
def carteira_fii_chat(consulta: Annotated[ConsultaChatCarteiraFii, Query()]) -> dict:
    criterios = CriteriosIntegrada(**consulta.model_dump(exclude={"conversa"}))
    return carteira_fii.montar_chat(preferencias_integrada(criterios), consulta.conversa)


@router.post("/carteira-fii/mensagem", dependencies=[Depends(exigir_token)])
def carteira_fii_mensagem(corpo: PerguntaCarteiraFii) -> dict:
    return carteira_fii.responder(corpo.pergunta, preferencias_integrada(corpo.criterios),
                                  corpo.conversa)


@router.post("/carteira-fii/limpar", dependencies=[Depends(exigir_token)])
def carteira_fii_limpar(corpo: LimparCarteiraFii) -> dict:
    return carteira_fii.limpar(corpo.conversa)


# ── Portfólio Global ─────────────────────────────────────────────────────────

ConversaGlobal = Annotated[str, StringConstraints(pattern=portfolio_global.CONVERSA)]
VersaoGlobal = Annotated[str, StringConstraints(pattern=portfolio_global.VERSAO)]


class ConsultaChatGlobal(BaseModel):
    """A conversa que a tela do Portfólio Global devolveu."""
    model_config = ConfigDict(extra="forbid")

    conversa: ConversaGlobal


class LeituraChatGlobal(ConsultaChatGlobal):
    """A conversa e a versão do patrimônio que a tela do Portfólio Global devolveu."""

    versao: VersaoGlobal


class PerguntaGlobal(PerguntaPortfolio):
    """A pergunta, a conversa e a versão que a tela devolveu e o alvo do motor mostrado."""

    conversa: ConversaGlobal
    versao: VersaoGlobal
    alvo_motor: Literal["tilt", "bl"] = "tilt"


@router.get("/portfolio-global")
def portfolio_global_chat(consulta: Annotated[LeituraChatGlobal, Query()]) -> dict:
    return portfolio_global.montar_chat(consulta.conversa, consulta.versao)


@router.post("/portfolio-global/mensagem", dependencies=[Depends(exigir_token)])
def portfolio_global_mensagem(corpo: PerguntaGlobal) -> dict:
    return portfolio_global.responder(corpo.pergunta, corpo.conversa, corpo.versao,
                                      corpo.alvo_motor)


@router.post("/portfolio-global/limpar", dependencies=[Depends(exigir_token)])
def portfolio_global_limpar(corpo: ConsultaChatGlobal) -> dict:
    return portfolio_global.limpar(corpo.conversa)


# ── Controle Financeiro: Analista Pessoal (Análises) e do Cartão ─────────────

Ano = Annotated[int, Field(ge=2000, le=2100)]
Mes = Annotated[int, Field(ge=1, le=12)]
Texto = Annotated[str, StringConstraints(max_length=200)]
_PERGUNTA = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                             max_length=4000)]


class MesEscolhido(BaseModel):
    """O mês do topo da tela; usuário nunca vem do cliente."""
    model_config = ConfigDict(extra="forbid")

    ano: Ano
    mes: Mes


class PerguntaFinanceiro(MesEscolhido):
    pergunta: _PERGUNTA


class FiltrosCartao(BaseModel):
    """Os filtros da aba Cartão, como a rota da aba os recebe."""
    model_config = ConfigDict(extra="forbid")

    ref_ano: Ano
    ref_mes: Mes
    ano: Ano | Literal["todos"] | None = None
    mes: Mes | Literal["todos"] | None = None
    final: Texto = "Todos"
    categoria: Texto = "Todas"
    tipo: Texto = "Todos"
    texto: Texto = ""
    parceladas: bool = False
    valor_minimo: float = Field(0.0, ge=0, allow_inf_nan=False)


class PerguntaCartao(FiltrosCartao):
    pergunta: _PERGUNTA


@router.get("/imoveis-dividas")
def imoveis_chat() -> dict:
    return imoveis.montar()


@router.post("/imoveis-dividas/mensagem", dependencies=[Depends(exigir_token)])
def imoveis_mensagem(corpo: PerguntaPortfolio) -> dict:
    return imoveis.responder(corpo.pergunta, date.today())


@router.post("/imoveis-dividas/limpar", dependencies=[Depends(exigir_token)])
def imoveis_limpar() -> dict:
    return imoveis.limpar()


@router.get("/casa-financiada")
def casa_chat() -> dict:
    return casa.montar()


@router.post("/casa-financiada/mensagem", dependencies=[Depends(exigir_token)])
def casa_mensagem(corpo: PerguntaPortfolio) -> dict:
    return casa.responder(corpo.pergunta, date.today())


@router.post("/casa-financiada/limpar", dependencies=[Depends(exigir_token)])
def casa_limpar() -> dict:
    return casa.limpar()


@router.get("/controle-financeiro")
def controle_financeiro_chat(
    ano: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
) -> dict:
    return controle_financeiro.montar_pessoal(ano, mes)


@router.post("/controle-financeiro/mensagem", dependencies=[Depends(exigir_token)])
def controle_financeiro_mensagem(corpo: PerguntaFinanceiro) -> dict:
    return controle_financeiro.responder_pessoal(corpo.pergunta, corpo.ano, corpo.mes)


@router.post("/controle-financeiro/limpar", dependencies=[Depends(exigir_token)])
def controle_financeiro_limpar(corpo: MesEscolhido) -> dict:
    return controle_financeiro.limpar_pessoal(corpo.ano, corpo.mes)


def _filtros(corpo: FiltrosCartao) -> dict[str, Any]:
    return corpo.model_dump(exclude={"pergunta"})


@router.get("/cartao-credito")
def cartao_credito_chat(
    ref_ano: int = Query(..., ge=2000, le=2100),
    ref_mes: int = Query(..., ge=1, le=12),
    ano: str | None = Query(None, max_length=10),
    mes: str | None = Query(None, max_length=10),
    final: str = Query("Todos", max_length=200),
    categoria: str = Query("Todas", max_length=200),
    tipo: str = Query("Todos", max_length=200),
    texto: str = Query("", max_length=200),
    parceladas: bool = False,
    valor_minimo: float = Query(0.0, ge=0, allow_inf_nan=False),
) -> dict:
    return controle_financeiro.montar_cartao({
        "ref_ano": ref_ano, "ref_mes": ref_mes,
        "ano": _inteiro_ou_padrao(ano, "ano", 2000, 2100),
        "mes": _inteiro_ou_padrao(mes, "mes", 1, 12),
        "final": final, "categoria": categoria, "tipo": tipo, "texto": texto,
        "parceladas": parceladas, "valor_minimo": valor_minimo,
    })


@router.post("/cartao-credito/mensagem", dependencies=[Depends(exigir_token)])
def cartao_credito_mensagem(corpo: PerguntaCartao) -> dict:
    return controle_financeiro.responder_cartao(corpo.pergunta, _filtros(corpo))


@router.post("/cartao-credito/limpar", dependencies=[Depends(exigir_token)])
def cartao_credito_limpar(corpo: FiltrosCartao) -> dict:
    return controle_financeiro.limpar_cartao(_filtros(corpo))


# ── Chat de um ativo (análise da empresa americana ou da B3) ────────────────

# Mercado com chat na web; outro leva 422.
Mercado = Annotated[Literal["us", "b3", "fii"], Path()]
# Símbolo da vitrine (BRK.B, BF-B, PETR4): fora do formato leva 422.
Simbolo = Annotated[str, Path(pattern=r"^[A-Za-z0-9.\-]{1,12}$")]


def _ativo(chamada, *args: Any) -> dict:
    try:
        return chamada(*args)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/ativo/{mercado}/{ticker}")
def ativo_chat(mercado: Mercado, ticker: Simbolo) -> dict:
    return ativo.montar_chat(mercado, ticker)


@router.post("/ativo/{mercado}/{ticker}/mensagem", dependencies=[Depends(exigir_token)])
def ativo_mensagem(mercado: Mercado, ticker: Simbolo, corpo: PerguntaPortfolio) -> dict:
    return _ativo(ativo.responder, mercado, ticker, corpo.pergunta)


@router.post("/ativo/{mercado}/{ticker}/limpar", dependencies=[Depends(exigir_token)])
def ativo_limpar(mercado: Mercado, ticker: Simbolo) -> dict:
    return _ativo(ativo.limpar, mercado, ticker)


class PedidoResumoRelatorios(BaseModel):
    """A versão dos trechos que a tela mostra (``relatorios_versao``)."""
    model_config = ConfigDict(extra="forbid")
    versao: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16}$")]


@router.post("/inteligencia/relatorios/{ticker}/resumo",
             dependencies=[Depends(exigir_token)])
def inteligencia_relatorios_resumo(ticker: Simbolo,
                                   corpo: PedidoResumoRelatorios) -> dict:
    """Resumo por IA dos relatórios de um ativo: chama a LLM paga, um por vez."""
    from api.inteligencia_relatorios_ia import resumir
    return resumir(ticker, corpo.versao)


class PedidoLeituraFit(BaseModel):
    """A versão do contexto do ativo que a tela mostra (``fit_versao``)."""
    model_config = ConfigDict(extra="forbid")
    versao: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16}$")]


@router.post("/inteligencia/fit/{ticker}/leitura",
             dependencies=[Depends(exigir_token)])
def inteligencia_fit_leitura(ticker: Simbolo, corpo: PedidoLeituraFit) -> dict:
    """Leitura de Portfolio Fit por LLM de um ativo (etapa 4g6). Não grava
    a foto no histórico da Inteligência, como o Streamlit faz."""
    from api.inteligencia_fit_ia import ler
    return ler(ticker, corpo.versao)
