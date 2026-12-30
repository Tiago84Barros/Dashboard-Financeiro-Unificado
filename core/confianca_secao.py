# -*- coding: utf-8 -*-
"""Grau de confianca por secao do app, em percentual.

Responde a pergunta que o usuario faz antes de agir: "o quanto eu posso
confiar no que esta nesta tela?". Nao e nota de qualidade de codigo nem
cobertura de teste - e uma medida do DADO que sustenta o que a secao afirma.

Dois eixos, deliberadamente separados porque o usuario age diferente em cada:

``confiabilidade``  o que a tela mostra esta certo? (integridade, frescor,
                    metodologia validada). E isto que "grau de confianca"
                    quer dizer, e leva o peso.
``abrangencia``     quanto do mercado a tela alcanca. Uma secao pode ser
                    altamente confiavel sobre uma fatia pequena. Entra com
                    peso baixo de proposito: 1.111 acoes americanas sustentam
                    carteira mesmo sendo 36% do cadastro, e punir isso como
                    se fosse defeito empurraria para inflar universo com dado
                    ruim - exatamente o oposto do que se quer.

Regra que vale para todo componente: **o que nao foi medido nao vira 100**.
Componente sem medicao sai da media ponderada e declara que saiu. Assumir
perfeicao no que nao se olhou foi o defeito A-124, e ele nao se repete aqui.
"""
from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from core.fii_integridade import (
    SQL_PROVENTO_IMPLAUSIVEL,
    VALIDADE_DIAS,
    carregar_medicao,
    flagrados_no_universo,
    idade_dias,
)
from core.fii_integridade import vencida as _medicao_vencida
from core.universo_decisao import Universo, universo_b3, universo_fii, universo_us

logger = logging.getLogger(__name__)

def _metodologia(est, peso: float, sufixo: str = "") -> "Componente":
    """Componente "Metodologia validada" a partir do estado do motor.

    Ate 27/08/2026 os tres blocos abaixo montavam este componente cada um do seu
    jeito, e todos com a mesma formula: ``100.0 if ok else 50.0``. O 50 era uma
    constante apresentada como percentual -- credito nao merecido por uma
    validacao que nao aconteceu. E, pior, ela nao se movia: a B3 marcava 50 antes
    de o PIT estrito ser liberado em producao e 50 depois, incapaz de registrar
    que um dos dois bloqueadores tinha caido de verdade.

    Agora a nota e a fracao dos portoes declarados que foram vencidos. Portao nao
    apurado sai da conta e declara que saiu -- a mesma regra que vale para todo
    componente deste modulo. Uma classe com portao unico reprovado tira zero:
    credito parcial exige que alguma condicao real tenha sido cumprida.
    """
    frac = est.fracao_aprovada
    if frac is None:
        return Componente("Metodologia validada", None, peso,
                          est.detalhe or "nao apurado")
    apurados = [p for p in est.portoes if p.ok is not None]
    if apurados:
        venc = [p.nome for p in apurados if p.ok]
        falt = [f"{p.nome} ({p.detalhe[:60]})" if p.detalhe else p.nome
                for p in apurados if not p.ok]
        partes = [f"{len(venc)}/{len(apurados)} portoes"]
        if venc:
            partes.append("ok: " + ", ".join(venc))
        if falt:
            partes.append("pendente: " + "; ".join(falt))
        nao_apurados = [p.nome for p in est.portoes if p.ok is None]
        if nao_apurados:
            partes.append("nao apurado: " + ", ".join(nao_apurados))
        evid = " - ".join(partes)[:220]
    else:
        evid = "validacao aprovada" if frac >= 1.0 else "validacao pendente"
    return Componente("Metodologia validada", frac * 100.0, peso, evid + sufixo)


# Peso dos dois componentes que TODA secao de mercado mede. Declarado fora das
# funcoes de proposito: a estrutura de pesos de uma secao nao pode depender de a
# fonte ter respondido. Quando o banco cai, o componente simplesmente sumia da
# lista e a media se renormalizava sobre o que sobrou -- a secao passava a ser
# medida por 40% do proprio peso e o numero nao se mexia. O usuario lia
# "confianca" de uma tela que ninguem tinha medido.
PESOS_MEDICAO = {"Integridade": 0.35, "Frescor": 0.25}

# Desde 29/10/2026 o chat do ativo de Empresas B3 e de FIIs cita o pregao diario
# do COTAHIST (``core/pregoes_recentes.py``), e nao mais so o preco que o motor
# da tela le. A tela passou a mostrar dois precos, entao o bloco de frescor
# (0,25) foi repartido entre os dois -- repartido, nao ampliado, como no EUA
# (A-153). O pregao vem de arquivo publicado: segue medido com o banco fora,
# entao fica fora dos pesos que ``_declarar_nao_medidos`` completa.
PREGAO_DO_CHAT = "Pregão diário (chat)"
PESO_PREGAO_DO_CHAT = 0.05
#: Dias uteis de atraso com que o pregao do chat ja vale zero.
PREGAO_VELHO_UTEIS = 10

# Desde 03/11/2026 os chats de Empresas B3, de FIIs e de Investimentos citam os
# proventos por acao ou cota do arquivo publicado
# (``data/public/proventos_b3.json.gz``, ``core.llm_ferramentas.proventos_ativo``),
# com ou sem o armazem. Terceira fonte de numero na tela, entao o frescor (0,25)
# de B3 e FII foi repartido de novo: 0,15 do preco + 0,05 do pregao + 0,05 dos
# proventos. Tambem de arquivo publicado, tambem medido com o banco fora.
PROVENTOS_DO_CHAT = "Proventos publicados (chat)"
PESO_PROVENTOS_DO_CHAT = 0.05
PESOS_COM_PREGAO = {"Integridade": 0.35, "Frescor": 0.15}  # 0,15 + 0,05 + 0,05 = 0,25

# Desde 08/11/2026 os chats do ativo de Empresas B3, Empresas Americanas e
# Seleção de FIIs citam tambem o DETALHE do armazem local (pregao, trimestres,
# informe CVM, composicao, imoveis, score) e a VARREDURA do armazem, lidos pelo
# tunel quando o PC do usuario esta ligado. Essa fonte NAO entra na nota: a
# producao nao alcanca o armazem, e medir o tunel mediria a disponibilidade do
# PC, nao o dado. O que a tela de fato mostra e declarado aqui, como nota da
# secao, e no proprio prompt, que nomeia linha a linha se cada fonte foi lida
# ("lido pelo tunel", "nao feita", "nao consultada").
NOTA_DETALHE_DO_CHAT = (
    "o chat do ativo cita tambem o detalhe e a varredura do armazem local, "
    "lidos pelo tunel quando o PC esta ligado; fonte fora da nota: a producao "
    "nao a mede, e o prompt declara, linha a linha, se ela foi lida")
# Desde 23/12/2026 as telas web de criação de carteira de Empresas B3, Empresas
# Americanas e Seleção de FIIs, e desde 24/12/2026 a do Portfólio Global,
# desenham um globo com o lugar de cada nome
# (``data/public/globo_empresas.json.gz``, de ``scripts/gerar_globo_empresas.py``).
# Fica fora da nota: é ilustração, nao entra em score nem em peso de carteira, e
# o arquivo e uma foto gerada a mao, sem frescor a cobrar.
NOTA_GLOBO = (
    "o globo da criacao de carteira (site) mostra o lugar de cada nome: sede "
    "pela SEC (EUA) e pela CVM (B3), estado com mais imoveis pelo Status Invest "
    "e brapi (FIIs); fonte fora da nota: e ilustracao, nao entra em score nem "
    "em peso, e a tela conta quem ficou sem lugar")
# A aba Avaliação de Portfólio (Empresas B3, Empresas Americanas e, desde
# 29/12/2026, Seleção de FIIs) mostra cards do cenário econômico: ``public.macro``
# no Brasil (``core.b3_data.load_macro_history``) e o FRED nos EUA
# (``core.us_data.macro_observado``). Nenhum componente mede essas fontes.
NOTA_MACRO_AVALIACAO = (
    "a aba Avaliação de Portfólio mostra tambem o cenario economico "
    "(tabela macro no Brasil, FRED nos EUA); fonte fora da nota: o frescor dela "
    "nao e medido aqui")
# Desde 23/12/2026 os chats do Portfólio Global e da Visao Geral de Investimentos
# citam tambem "quanto de bolsa combina com a queda tolerada"
# (``core.estrategia.encaixe_llm``) e quanto o aporte e o tempo pesam
# (``core.estrategia.aporte_tempo_llm``): a estrategia salva e a carteira de verdade.
# Desde 28/12/2026 citam tambem a distancia da carteira ate a divisao alvo e a
# divisao dos estudos, 30/20/40/10 (``core.estrategia.carteira_referencia_llm``).
# Fica fora da nota pelo mesmo motivo da Inteligencia dos Ativos: a queda que a
# pessoa aguenta e resposta dela, nao dado com fonte a medir, e o proprio bloco
# diz no prompt quando falta resposta, valor ou cambio.
# A aba nao soma em nenhum numero da carteira: medi-la aqui mudaria a nota por um
# dado que o resto da tela nao usa.
NOTA_IMOVEIS_FORA = (
    "A aba Imóveis e dívidas não entra nesta nota: cada número dela mostra o próprio "
    "grau de certeza, a fonte e a data.")

NOTA_CASA_FORA = (
    "A aba Casa financiada não entra nesta nota: cada número dela mostra o próprio "
    "grau de certeza, a fonte e a data.")

NOTA_ENCAIXE_DO_CHAT = (
    "o chat cita tambem a estrategia salva e a carteira real (quanto de bolsa "
    "combina com a queda tolerada, quanto o aporte e o tempo pesam, e a distancia "
    "ate a divisao alvo e a dos estudos, 30/20/40/10); fonte "
    "fora da nota: e resposta do usuario, "
    "e o prompt declara quando falta resposta, valor ou cambio")
#: Dias corridos da resposta da brapi a partir dos quais ainda vale 100%: a
#: coleta e diaria e o fim de semana nao renova.
PROVENTOS_FRESCO_DIAS = 3


def nota_medicao_nota_fatores() -> str:
    """Nota da carteira ampla "nota + fatores" da Criacao de Portfolio B3.

    A lista de hoje sai dos mesmos precos, notas e ROE que esta secao ja mede;
    o que e proprio dela e a medicao fora da amostra gravada em
    data/oos_nota_fatores_b3.json. A nota diz de quando e de que versao ela
    e, e se a tela a mostra como vencida -- a mesma regra da tela."""
    try:
        import core.b3_nota_fatores as nf
        import core.b3_oos_carteira as oos
        from core.b3_methodology import SCORE_VERSION
        from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
        caminho = Path(__file__).resolve().parents[1] / "data" / "oos_nota_fatores_b3.json"
        dados = oos.carregar(caminho)
        if not dados:
            return ("carteira ampla nota + fatores: sem medicao gravada "
                    "(data/oos_nota_fatores_b3.json)")
        motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                              versao_medicao=nf.VERSAO)
        base = (f"carteira ampla nota + fatores: medicao {dados.get('versao_medicao')} "
                f"de {str(dados.get('medido_em') or '')[:10]}, "
                f"{len(dados.get('safras') or [])} safras, perfil "
                f"{dados.get('perfil')} (data/oos_nota_fatores_b3.json); a lista de "
                "hoje usa os mesmos precos, notas e ROE medidos acima")
        return base + ("; VENCIDA: " + "; ".join(motivos) if motivos else "")
    except Exception as exc:  # noqa: BLE001
        return f"carteira ampla nota + fatores: medicao nao lida ({type(exc).__name__})"


def nota_medicao_rota_valor() -> str:
    """Nota da carteira "rota de valor", a estrategia padrao da Criacao de
    Portfolio B3 desde 26/11/2026 (escolha do usuario apos a comparacao da
    secao 29 do guia).

    A lista de hoje sai dos mesmos multiplos e notas que esta secao ja mede; o
    que e proprio dela e a comparacao fora da amostra gravada em
    data/oos_comparacao_estrategias_b3.json. A nota diz de quando e de que
    versao ela e, e se a tela a mostra como vencida -- a mesma regra da tela
    (core.b3_comparacao_estrategias.motivos_vencida)."""
    try:
        import json

        import core.b3_comparacao_estrategias as ce
        from core.b3_methodology import SCORE_VERSION
        from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
        caminho = (Path(__file__).resolve().parents[1] / "data"
                   / "oos_comparacao_estrategias_b3.json")
        dados = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else None
        if not dados or "rota_valor" not in (dados.get("estrategias") or {}):
            return ("carteira padrao rota de valor: sem medicao gravada "
                    "(data/oos_comparacao_estrategias_b3.json)")
        motivos = ce.motivos_vencida(dados, SCORE_VERSION, PRESETS_VERSION)
        base = (f"carteira padrao rota de valor: comparacao {dados.get('versao_regua')} "
                f"de {str(dados.get('medido_em') or '')[:10]}, "
                f"{len(dados.get('safras') or [])} safras, perfil "
                f"{dados.get('perfil')} (data/oos_comparacao_estrategias_b3.json); "
                "a lista de hoje usa os mesmos multiplos e notas medidos acima")
        return base + ("; VENCIDA: " + "; ".join(motivos) if motivos else "")
    except Exception as exc:  # noqa: BLE001
        return f"carteira padrao rota de valor: medicao nao lida ({type(exc).__name__})"


def nota_medicao_filtro_lider() -> str:
    """Nota do filtro nota + fatores na rota "Lider de cada segmento".

    Opcional e desligado por padrao: tira da lider os 30% de pior sinal nota +
    fatores e troca pela proxima do segmento. A tela le a mesma carteira nota
    + fatores medida acima; o que e proprio do filtro e a medicao pareada
    gravada em data/oos_lider_filtro_nota_fatores_b3.json. A nota diz de
    quando e de que versao ela e, a decisao e se a tela a mostra como
    vencida -- a mesma regra da tela."""
    try:
        import core.b3_nota_fatores as nf
        import core.b3_oos_carteira as oos
        from core.b3_methodology import SCORE_VERSION
        from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
        caminho = (Path(__file__).resolve().parents[1] / "data"
                   / "oos_lider_filtro_nota_fatores_b3.json")
        dados = oos.carregar(caminho)
        if not dados:
            return ("filtro nota + fatores na lider (opcional, desligado): sem "
                    "medicao gravada (data/oos_lider_filtro_nota_fatores_b3.json)")
        motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION,
                              versao_medicao=nf.VERSAO_FILTRO_LIDER)
        base = (f"filtro nota + fatores na lider: medicao {dados.get('versao_medicao')} "
                f"de {str(dados.get('medido_em') or '')[:10]}, perfil "
                f"{dados.get('perfil')}, decisao: {dados.get('decisao')} "
                "(data/oos_lider_filtro_nota_fatores_b3.json, sem o portao de LLM)")
        return base + ("; VENCIDA: " + "; ".join(motivos) if motivos else "")
    except Exception as exc:  # noqa: BLE001
        return f"filtro nota + fatores na lider: medicao nao lida ({type(exc).__name__})"


def nota_medicao_acumulado_safras() -> str:
    """Nota do acumulado (R$ 1) do "Desempenho safra a safra" da B3.

    Desde 20/11/2026 os cartoes, a tabela e o grafico (barras do ano a ano e
    linha acumulada) nao usam a reconstrucao com os segmentos aprovados hoje:
    leem as medicoes fora da amostra gravadas, em que cada safra usa a
    carteira escolhida naquele abril. Desde a mesma data o bloco "O que
    esperar da safra vigente" tambem: as bandas saem das mesmas safras
    medidas, e "Ordena?"/"Fragilidade" do Rank-IC de cada ano sobre o
    universo inteiro, sem portao (data/vantagem_oos.json), so quando a versao
    gravada e a do motor. A reconstrucao com os segmentos de hoje so aparece
    sem essas medicoes, e a tela diz isso.
    A lider de cada segmento vem de data/oos_carteira_b3.json; nota + fatores,
    de data/oos_nota_fatores_b3.json; a rota de valor (desde 28/11/2026 a
    tabela padrao das safras), de data/oos_comparacao_estrategias_b3.json
    (notas acima). Diz de quando e de que versao e cada uma, e se a tela a
    mostra como vencida."""
    try:
        import core.b3_oos_carteira as oos
        from core.b3_methodology import SCORE_VERSION
        from core.b3_portfolio_presets import VERSION as PRESETS_VERSION
        dados = oos.carregar(oos.CAMINHO_MEDICAO)
        if not dados:
            return ("acumulado das safras: sem medicao da lider de cada segmento "
                    "(data/oos_carteira_b3.json); a linha dela fica de fora")
        motivos = oos.vencida(dados, SCORE_VERSION, PRESETS_VERSION)
        base = (f"cartoes, tabela, grafico e bandas da expectativa das safras: "
                f"carteiras escolhidas ano a ano, lidas da medicao "
                f"{dados.get('versao_medicao')} de "
                f"{str(dados.get('medido_em') or '')[:10]} "
                "(data/oos_carteira_b3.json, sem o portao de LLM), da medicao "
                "de nota + fatores e, na rota de valor, da comparacao de "
                "estrategias (data/oos_comparacao_estrategias_b3.json), que so "
                "entra quando os pesos iguais dela batem com os da tabela; as "
                "bandas da expectativa medem a lider tambem na rota de valor")
        base += "; " + _nota_ic_da_expectativa()
        return base + ("; VENCIDA: " + "; ".join(motivos) if motivos else "")
    except Exception as exc:  # noqa: BLE001
        return f"acumulado das safras: medicao nao lida ({type(exc).__name__})"


def _nota_ic_da_expectativa() -> str:
    """De onde sai o "Ordena?" e a "Fragilidade" do bloco de expectativa:
    o Rank-IC anual do universo gravado em data/vantagem_oos.json, que so
    entra com a versao do motor -- a mesma checagem da tela."""
    try:
        from core.vantagem_oos import carregar_medicao, versao_corrente
        med = carregar_medicao("b3")
        atual = versao_corrente("b3")
        if not med or not (med.get("extras") or {}).get("ic_por_ano"):
            return ("Rank-IC da expectativa: sem medicao em data/vantagem_oos.json; "
                    "a tela usa a reconstrucao com os segmentos de hoje")
        versao = med.get("versao_metodologia")
        if versao != atual:
            return (f"Rank-IC da expectativa: medicao {versao} difere do motor "
                    f"{atual}; a tela usa a reconstrucao com os segmentos de hoje")
        return (f"Rank-IC da expectativa: {med.get('n_periodos')} anos do "
                f"universo, sem portao, medicao {versao} de "
                f"{med.get('medido_em')} (data/vantagem_oos.json)")
    except Exception as exc:  # noqa: BLE001
        return f"Rank-IC da expectativa: medicao nao lida ({type(exc).__name__})"


def _declarar_nao_medidos(comps: list["Componente"], motivo: str,
                          pesos: dict[str, float] | None = None
                          ) -> list["Componente"]:
    """Faz o componente sem medicao APARECER, em vez de sumir da lista.

    A regra do modulo -- "o que nao foi medido nao vira 100" -- so se sustenta
    se o componente continuar visivel declarando que saiu. Sumir e pior que
    zerar: zerar puniria de menos ou de mais, sumir esconde que a pergunta
    deixou de ser feita.
    """
    presentes = {c.nome for c in comps}
    for nome, peso in (pesos or PESOS_MEDICAO).items():
        if nome not in presentes:
            comps.append(Componente(nome, None, peso, motivo))
    return comps


FAIXA_ALTA = 75.0
FAIXA_MEDIA = 55.0


def faixa_do_pct(p: float | None) -> str:
    """Faixa de um percentual de confianca: ``Alta``, ``Media``, ``Baixa`` ou
    ``Nao medido``. Regua unica da secao, do numero geral do app (Streamlit) e
    do app web -- tres copias da mesma comparacao divergiriam na primeira
    mudanca de limiar."""
    if p is None:
        return "Nao medido"
    if p >= FAIXA_ALTA:
        return "Alta"
    if p >= FAIXA_MEDIA:
        return "Media"
    return "Baixa"


def resumo_detalhe(detalhe: object, limite: int = 420) -> str:
    """Encurta o detalhe do portao SEM apagar a ressalva em silencio.

    O corte anterior era em 150 caracteres e sem marca: a justificativa dos EUA
    reprova pelo intervalo e ressalva na sequencia que o score ainda ordena o
    universo -- exatamente a metade que sumia. Truncar e aceitavel; truncar sem
    o leitor perceber transforma uma meia-verdade em conclusao. Mora aqui para
    o Streamlit (``views/confianca.py``) e o app web cortarem no mesmo ponto.
    """
    texto = str(detalhe)
    return texto if len(texto) <= limite else texto[:limite - 1].rstrip() + "…"

# Telas do menu que nao fazem afirmacao sobre dado (ajuste, texto, mapa).
# Declarar "nao se aplica" e diferente de declarar 0%, e a tela de Grau de
# Confianca escreve a declaracao: tela ausente pareceria tela sem problema.
# A Documentacao saiu daqui em 29/10/2026: deixou de ser rota em 24/09 e
# vive dentro de Configuracoes. Os blocos de Seguranca que entraram em
# 14/11/2026 nao mudam isso: "Usuarios logados agora" conta sessoes do proprio
# servidor (core.presenca, em memoria) e "Excluir conta" e acao, nao leitura --
# nenhum dos dois afirma dado de mercado ou de carteira que a nota mediria.
SECOES_SEM_AFIRMACAO = ("Configurações",)

# Subabas cujo numero a nota da tela NAO mede. A nota de uma tela e a do dado
# que o motor dela le; subaba que mostra outro dado fica fora, e o card diz
# isso -- sem a declaracao, 80% em "Empresas B3" parece valer tambem para a
# Carteira 20, que nenhum componente olha.
#   * Carteira 20: registro imutavel e desempenho diario publicados a parte.
#   * Inteligencia dos Ativos: estrategia, politicas e LLM; a nota de
#     Investimentos so mede o registro de operacoes. Por isso o crescimento do
#     lucro e da receita B3 em 12 meses (24/12/2026), lido dos trimestres de
#     ``market.income_statements``, tambem nao entra na nota.
#   * Proventos Rico: o que a corretora informou pelo Open Finance
#     (open_finance.proventos), que nenhum componente mede.
#   * Imoveis e dividas: valores estimados do imovel, que nao somam em nenhum numero
#     da carteira; cada um ja mostra o proprio grau de certeza, fonte e data.
#   * Casa financiada: saldo e juros calculados do contrato; cada um mostra o
#     proprio grau de certeza, fonte e data.
# Subaba nova entra aqui ou fica coberta pela nota, decidido no mesmo PR
# (``tests/test_configuracoes_sincronizadas.py``).
SUBABAS_FORA_DA_NOTA: dict[str, tuple[str, ...]] = {
    "Controle Financeiro": ("Casa financiada",),
    "Empresas B3": ("Carteira 20",),
    "Investimentos": ("Proventos Rico", "Inteligência dos Ativos", "Imóveis e dívidas"),
}


def _dobra(nome: str) -> str:
    base = unicodedata.normalize("NFKD", nome)
    return "".join(c for c in base if not unicodedata.combining(c)).casefold()


def fora_da_nota(secao: str) -> tuple[str, ...]:
    """Subabas fora da nota de ``secao``. Compara sem acento porque a medicao
    gravada antes de 29/10/2026 traz "Selecao de FIIs" e "Portfolio Global"."""
    alvo = _dobra(secao)
    return next((abas for nome, abas in SUBABAS_FORA_DA_NOTA.items()
                 if _dobra(nome) == alvo), ())


@dataclass(frozen=True)
class Componente:
    """Uma dimensao medida da confianca. ``pct=None`` significa NAO MEDIDO."""

    nome: str
    pct: float | None
    peso: float
    evidencia: str

    @property
    def medido(self) -> bool:
        return self.pct is not None


@dataclass(frozen=True)
class ConfiancaSecao:
    secao: str
    componentes: tuple[Componente, ...]
    universo: Universo | None = None
    notas: tuple[str, ...] = ()
    aplicavel: bool = True

    @property
    def medidos(self) -> tuple[Componente, ...]:
        return tuple(c for c in self.componentes if c.medido)

    @property
    def nao_medidos(self) -> tuple[Componente, ...]:
        return tuple(c for c in self.componentes if not c.medido)

    @property
    def pct(self) -> float | None:
        """Media ponderada apenas dos componentes MEDIDOS, com os pesos
        renormalizados. ``None`` quando nada pode ser medido - o que e uma
        resposta honesta e diferente de zero."""
        med = self.medidos
        if not med:
            return None
        peso = sum(c.peso for c in med)
        if peso <= 0:
            return None
        return sum((c.pct or 0.0) * c.peso for c in med) / peso

    @property
    def cobertura_da_medicao(self) -> float:
        """Fracao do peso total que foi efetivamente medida. Um 90% apoiado em
        40% do peso nao vale o mesmo que um 90% apoiado em 100%, e esconder
        isso seria a mesma omissao que o modulo tenta evitar."""
        total = sum(c.peso for c in self.componentes)
        if total <= 0:
            return 0.0
        return sum(c.peso for c in self.medidos) / total

    @property
    def faixa(self) -> str:
        return faixa_do_pct(self.pct)


# ── auxiliares de medicao ────────────────────────────────────────────────────

# --------------------------------------------------------------------------
# A-132: provento de magnitude implausivel em FII.
#
# A regra -- limiar, janela, SQL e predicado -- mora em `core/fii_integridade.py`
# desde 18/09/2026, junto com o artefato que a leva para producao. Os nomes
# ficam re-exportados aqui porque este modulo e quem os aplica.
#
# Por que houve mudanca de casa: a serie de preco que o check precisa
# (`market.fii_b3_security_history`, 243 MB) nao esta no Supabase. A consulta
# ao vivo levanta `ProgrammingError` em TODA execucao publicada, e o
# componente de peso 0,35 vinha saindo da media com a frase "nao medido:
# ProgrammingError" -- que soa transitoria para um defeito permanente e nomeia
# o passo errado. O caminho gravado abaixo resolve isso do mesmo jeito que
# `core/us_survivorship.py`: quem tem o armazem mede, a tela le a medicao.
# --------------------------------------------------------------------------


def _componente_integridade_fii(investivel: int, tickers_flag: int,
                                julgados: int, total: int) -> Componente:
    """Fracao dos fundos investiveis sem evento implausivel JULGADO.

    A cobertura do check entra na evidencia porque 96% apoiado em 74% dos
    eventos nao vale o mesmo que 96% apoiado em todos, e o modulo inteiro
    existe para nao esconder essa diferenca.
    """
    if not investivel or julgados <= 0:
        return Componente("Integridade", None, 0.35,
                          "sem evento julgavel: nenhum preco na epoca")
    limpos = max(0, investivel - int(tickers_flag))
    cob = 100.0 * julgados / total if total else 0.0
    return Componente(
        "Integridade", 100.0 * limpos / investivel, 0.35,
        f"{tickers_flag} fundos com provento implausivel ante o preco da epoca "
        f"(A-132); check cobre {cob:.0f}% dos {total} eventos de renda")


def _integridade_fii(conn, u: Universo) -> Componente:
    """A-132 ao vivo quando a fita da B3 existe nesta base; gravada quando nao.

    O `try` cobre a consulta e SO ela. Envolver o resto da funcao faria a
    falha permanente do Supabase engolir caminhos que nada tem a ver com ela
    ([[guarda-que-cobre-metade-da-funcao]]).

    O `rollback` antes do plano B nao e zelo: no Postgres, statement que
    falha aborta a transacao inteira, e toda consulta seguinte na mesma
    conexao morre com `InFailedSqlTransaction`. Sem ele o fallback existia
    no codigo e nunca produzia numero no Supabase -- a base onde ele e a
    unica medicao possivel, porque a fita da B3 so mora no armazem local.
    """
    from sqlalchemy import text as _text
    try:
        linha = conn.execute(_text(SQL_PROVENTO_IMPLAUSIVEL)).mappings().one()
    except Exception as exc:  # noqa: BLE001
        logger.info("A-132 ao vivo indisponivel (%s); tentando medicao gravada",
                    type(exc).__name__)
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        return _integridade_fii_gravada(conn, u)
    return _componente_integridade_fii(
        investivel=u.investivel,
        tickers_flag=int(linha["tickers_flag"] or 0),
        julgados=int(linha["julgados"] or 0),
        total=int(linha["total"] or 0))


def _integridade_fii_gravada(conn, u: Universo) -> Componente:
    """O A-132 medido no armazem, aplicado ao universo investivel DESTA base.

    O artefato guarda a lista de acusados, nao a contagem: o numerador sai de
    `market.fiis` da mesma base que serve o denominador, senao a fracao
    mistura duas safras ([[medicao-comparou-safras-diferentes]]).

    Ausencia e vencimento NAO viram zero. Em media renormalizada `0.0` pune e
    `None` e neutro ([[medicao-que-pune-a-evidencia]]), e um numero velho
    apresentado como atual e pior do que a ausencia declarada.
    """
    med = carregar_medicao()
    if med is None:
        return Componente(
            "Integridade", None, 0.35,
            "nao medido: o historico de preco da B3 so existe no armazem "
            "local e nao ha medicao gravada em data/fii_integridade.json "
            "(rode scripts/medir_integridade_fii.py)")
    if _medicao_vencida(med):
        return Componente(
            "Integridade", None, 0.35,
            f"nao medido: medicao de {med['medido_em']} tem "
            f"{idade_dias(med)} dias, acima dos {VALIDADE_DIAS} de validade "
            "(rode scripts/medir_integridade_fii.py)")
    flag = flagrados_no_universo(conn, med["tickers_flag"])
    comp = _componente_integridade_fii(
        investivel=u.investivel, tickers_flag=flag,
        julgados=int(med["eventos_julgados"]), total=int(med["eventos_total"]))
    if comp.pct is None:
        return comp
    return Componente(
        comp.nome, comp.pct, comp.peso,
        f"{comp.evidencia}; medido no armazem em {med['medido_em']}")


def _dias_desde(valor) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        ref = valor.date() if valor.tzinfo is None else valor.astimezone(
            timezone.utc).date()
    elif isinstance(valor, date):
        ref = valor
    else:
        return None
    return (date.today() - ref).days


def _frescor_pct(dias: int | None, fresco: int, velho: int) -> float | None:
    """Decaimento linear entre ``fresco`` (100%) e ``velho`` (0%)."""
    if dias is None:
        return None
    if dias <= fresco:
        return 100.0
    if dias >= velho:
        return 0.0
    return 100.0 * (1.0 - (dias - fresco) / (velho - fresco))


def _abrangencia(u: Universo | None) -> Componente:
    if u is None or not u.investivel:
        return Componente("Abrangência", None, 0.15,
                          "universo nao pode ser medido")
    return Componente(
        "Abrangência", u.share_apto * 100.0, 0.15,
        f"{u.apto} de {u.investivel} ativos negociaveis sustentam decisao",
    )


def _pregao_do_chat(hoje: date | None = None) -> Componente:
    """Idade do pregao diario que o chat do ativo cita.

    Le o mesmo arquivo que o chat le, com a regua do cabecalho que ele recebe:
    ate ``ATRASO_UTEIS`` dias uteis e o atraso normal da B3. Arquivo ausente e
    medicao, nao falta dela: o chat fica so com o fechamento mensal, e diz isso.
    """
    from core import pregoes_recentes as pr
    peso = PESO_PREGAO_DO_CHAT
    art = pr.carregar()
    base = art.get("base_ate") or (art.get("pregoes") or [None])[-1]
    if not base:
        return Componente(PREGAO_DO_CHAT, 0.0, peso,
                          "arquivo pregoes_recentes_b3 ausente ou ilegivel: o chat "
                          "do ativo fica so com o fechamento mensal")
    ref = date.fromisoformat(base)
    atraso = pr.dias_uteis_entre(ref, hoje or date.today())
    return Componente(
        PREGAO_DO_CHAT, _frescor_pct(atraso, pr.ATRASO_UTEIS, PREGAO_VELHO_UTEIS), peso,
        f"chat do ativo cita {len(art.get('pregoes') or [])} pregoes do COTAHIST ate "
        f"{ref:%d/%m}, {atraso} dias uteis atras; fechamento bruto, so B3 e FII")


def _proventos_do_chat(hoje: date | None = None) -> Componente:
    """Idade dos proventos publicados que os chats citam.

    Le o mesmo arquivo que ``proventos_ativo`` le. Zero em
    ``FOTO_MAXIMA_DIAS``, a idade com que o proprio publicador recusa o
    arquivo. Arquivo ausente e medicao, nao falta dela: o chat fica sem os
    proventos de cada ano e diz isso.
    """
    from core import proventos_b3 as pb
    peso = PESO_PROVENTOS_DO_CHAT
    art = pb.carregar()
    foto = art.get("foto_mais_nova")
    if not foto:
        return Componente(PROVENTOS_DO_CHAT, 0.0, peso,
                          "arquivo proventos_b3 ausente ou ilegivel: os chats "
                          "ficam sem os proventos de cada ano")
    try:
        ref = date.fromisoformat(str(foto)[:10])
    except ValueError:
        return Componente(PROVENTOS_DO_CHAT, 0.0, peso,
                          f"data da resposta ilegivel no arquivo ({foto!r})")
    dias = ((hoje or date.today()) - ref).days
    return Componente(
        PROVENTOS_DO_CHAT,
        _frescor_pct(dias, PROVENTOS_FRESCO_DIAS, pb.FOTO_MAXIMA_DIAS), peso,
        f"chats citam proventos de {art.get('n_tickers') or '?'} ativos da B3, "
        f"resposta mais nova da brapi de {ref:%d/%m}, {dias} dias atras")


def _scalar(conn, sql: str, params: dict | None = None):
    from sqlalchemy import text
    return conn.execute(text(sql), params or {}).scalar()


# ── secoes de mercado ────────────────────────────────────────────────────────

def confianca_b3(engine=None) -> ConfiancaSecao:
    from core.data_confidence import compute_confidence
    comps: list[Componente] = []
    notas: list[str] = []
    u = None
    try:
        u = universo_b3(engine)
    except Exception as exc:  # noqa: BLE001
        notas.append(f"universo indisponivel: {type(exc).__name__}")

    try:
        scored = compute_confidence(engine)
        aptos = [s for s in scored if s.get("dias_preco") is not None]
        if aptos:
            # Integridade: media do pilar de integridade SOBRE OS APTOS. Medir
            # sobre o cadastro inteiro deixaria a nota refem de tickers que a
            # politica ja descartou - o usuario nunca os ve.
            from core.data_confidence import LIMIAR_MEDIA
            bons = [s for s in aptos
                    if float(s.get("score") or 0) >= LIMIAR_MEDIA]
            if bons:
                integ = sum(float(s.get("integridade") or 0)
                            for s in bons) / len(bons)
                comps.append(Componente(
                    "Integridade", integ, 0.35,
                    f"media do pilar de integridade em {len(bons)} tickers aptos"))
                fr = [s.get("dias_preco") for s in bons
                      if s.get("dias_preco") is not None]
                if fr:
                    mediana = sorted(fr)[len(fr) // 2]
                    # Regua 3->30 dias e a do proprio projeto
                    # (data_confidence.price_freshness_factor). Zero aqui nao e
                    # calibracao apertada: e o feed de cotacoes parado, e a
                    # acao correspondente e rodar a ingestao.
                    comps.append(Componente(
                        "Frescor", _frescor_pct(mediana, 3, 30),
                        PESOS_COM_PREGAO["Frescor"],
                        f"preco mediano com {mediana} dias"
                        + (" - ingestao de cotacoes parada" if mediana > 30 else "")))
    except Exception as exc:  # noqa: BLE001
        logger.warning("confianca B3: %s", exc)
        notas.append(f"indice de confianca indisponivel: {type(exc).__name__}")
        _declarar_nao_medidos(comps, f"nao medido: {type(exc).__name__}",
                              PESOS_COM_PREGAO)
    comps.append(_pregao_do_chat())
    comps.append(_proventos_do_chat())
    _declarar_nao_medidos(comps, "nao medido: sem ticker apto no indice",
                          PESOS_COM_PREGAO)

    comps.append(_abrangencia(u))

    try:
        from core.validacao_motor import validacao_b3
        comps.append(_metodologia(validacao_b3(engine=engine), 0.25))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente("Metodologia validada", None, 0.25,
                                f"nao medido: {type(exc).__name__}"))

    # Desde 15/11/2026 a tela le a B3 do armazem local (core.fonte_b3), e
    # compute_confidence/universo_b3 sem engine leem pela mesma fonte. Se o
    # armazem nao respondeu, a medida saiu da copia congelada do Supabase, e a
    # nota diz isso -- igual ao aviso da tela.
    if engine is None:
        from core.fonte_b3 import aviso_reserva
        motivo = aviso_reserva()
        if motivo:
            notas.append("medido na copia do Supabase congelada em 15/11/2026: "
                         + motivo)
    notas.append(NOTA_COTACAO_ACAO)
    notas.append(NOTA_INDICADORES_CORRENTES_B3)
    notas.append(nota_selic_mensal(engine))
    notas.append(NOTA_DETALHE_DO_CHAT)
    notas.append(NOTA_GLOBO)
    notas.append(NOTA_MACRO_AVALIACAO)
    notas.append(nota_medicao_rota_valor())
    notas.append(nota_medicao_nota_fatores())
    notas.append(nota_medicao_filtro_lider())
    notas.append(nota_medicao_acumulado_safras())
    return ConfiancaSecao("Empresas B3", tuple(comps), u, tuple(notas))


# Selic mensal (`public.info_economica_mensal`, coluna `Selic_Media`): desde o
# D13 (PR #763) e o benchmark de caixa da tabela de safras e da medicao fora da
# amostra -- cada janela 31/03->31/03 compoe a Selic REALIZADA mes a mes. Nao
# e um pilar com peso (a nota da secao nao muda com ela), mas a tela le esta
# tabela, e o Grau de Confianca diz de onde ela vem e ate que mes vai. Mes sem
# dado cai na meta anual e a propria tela nomeia o mes; aqui fica o ultimo mes
# com dado, para quem ver "2026-01" saber que fev e mar usam a meta.
_SQL_SELIC_MENSAL = """
    SELECT max(data), count(*) FROM public.info_economica_mensal
    WHERE "Selic_Media" IS NOT NULL
"""


def nota_selic_mensal(engine=None) -> str:
    """Nota de procedencia da Selic mensal que o benchmark das safras le.

    Nunca derruba a secao: falha vira "nao medido", com o motivo nomeado.
    """
    base = ("Selic do benchmark das safras: realizada mes a mes de "
            "public.info_economica_mensal (Selic_Media); mes sem dado usa a meta "
            "anual e a tela o nomeia. Insumo do benchmark, sem peso na nota")
    try:
        from sqlalchemy import text

        from core.database import get_engine
        eng = engine or get_engine()
        with eng.connect() as conn:
            ultimo, meses = conn.execute(text(_SQL_SELIC_MENSAL)).one()
    except Exception as exc:  # noqa: BLE001
        return f"{base} -- nao medido: {type(exc).__name__}."
    if not meses or ultimo is None:
        return f"{base} -- tabela sem nenhum mes com Selic: toda janela usa a meta."
    return (f"{base} -- {int(meses)} meses, ultimo "
            f"{str(ultimo)[:7]}.")


# Frescor de FII: idade MEDIANA do dado que a tela le. Ate 03/11/2026 era
# `max(updated_at)` de `market.fiis`: um unico fundo tocado hoje dava 100% a
# secao inteira, com centenas de linhas paradas atras dele, e a tabela nem era
# a que a selecao e a carteira leem. Com vitrine, mede a vitrine (mesma regra
# do gate de Abrangencia, A-136). A data de cada linha e `reference_date`, o
# dado mais recente do payload -- nao `as_of_date`, que o publicador carimba
# com o instante da publicacao: republicar um armazem parado renova o carimbo
# e nao o dado.
_SQL_FRESCOR_VITRINE_FII = """
    SELECT percentile_disc(0.5) WITHIN GROUP (ORDER BY reference_date), count(*)
    FROM market.fii_selection_inputs
    WHERE quality_status IN ('published', 'accepted')
      AND reference_date IS NOT NULL"""
_SQL_FRESCOR_CADASTRO_FII = """
    SELECT percentile_disc(0.5) WITHIN GROUP (ORDER BY updated_at), count(*)
    FROM market.fiis
    WHERE price > 0 AND updated_at IS NOT NULL"""


# Desde 10/11/2026 o preco que a vitrine publica sai de `market.fiis.price`, e
# este passa a ser o fechamento mais novo da fita da B3
# (`market.fii_b3_security_history`) quando ele e de pregao posterior a cotacao
# da brapi (`fii_ingest.promover_fechamento_pregao`, etapa `fiis-cotahist`). O
# Frescor continua medindo a vitrine -- o que a tela le --, agora alimentada
# pelas duas fontes. A nota abaixo diz ao usuario de onde vem o preco.
NOTA_COTACAO_ACAO = (
    "Cotacao: vale a mais nova entre a ultima barra de preco e o fechamento do pregao da B3 "
    "(COTAHIST, market.b3_cotacao_atual); market cap, P/L, P/VP e DY acompanham o preco "
    "escolhido. Papel com desdobramento, grupamento ou salto de escala fica na barra.")


NOTA_INDICADORES_CORRENTES_B3 = (
    "Indicadores correntes da B3: demonstrações ITR/DFP da CVM, com brapi quando "
    "traz competência mais recente ou a CVM não cobre o papel. O leitor exige "
    "a competência calculada e, para múltiplos de preço, a cotação vigente. "
    "A cópia antiga sem referência verificável fica sem esses indicadores.")


NOTA_LISTA_ESTUDO_FII = (
    "Lista do estudo (10 fundos): le os rendimentos de 12 meses em market.dividends, "
    "a mesma fonte da integridade de proventos; a regra e aceitavel, nao provada, e "
    "nao entra na metodologia validada")
NOTA_COTACAO_FII = (
    "Cotacao: vale a mais nova entre o fechamento do pregao da B3 (COTAHIST) e a "
    "cotacao da brapi; P/VP e DY 12m acompanham o preco escolhido.")


def _frescor_fii(conn) -> Componente:
    from sqlalchemy import text

    from core.universo_decisao import _tem_vitrine_fii
    peso = PESOS_COM_PREGAO["Frescor"]
    com_vitrine = _tem_vitrine_fii(conn)
    sql = _SQL_FRESCOR_VITRINE_FII if com_vitrine else _SQL_FRESCOR_CADASTRO_FII
    mediana, linhas = conn.execute(text(sql)).one()
    dias = _dias_desde(mediana)
    if dias is None:
        return Componente("Frescor", None, peso,
                          "sem carimbo de data no dado que a tela le")
    origem = ("da vitrine que a tela le" if com_vitrine
              else "do cadastro (vitrine indisponivel neste ambiente)")
    return Componente(
        "Frescor", _frescor_pct(dias, 3, 30), peso,
        f"dado mediano com {dias} dias em {int(linhas or 0)} fundos {origem}"
        + (" - ingestao parada" if dias > 30 else ""))


# A Carteira-modelo "Diversificada por liquidez" le a MESMA vitrine que a
# selecao integrada (`market.fii_selection_inputs`), mas ordena pela liquidez
# media de 12 meses (`liquidez_media_12m` no payload). Vitrine publicada antes
# dessa chave faz a fila cair na liquidez diaria arbitrada por fundo (fita
# da B3 ou cadastro), com a origem de cada fundo e aviso na tela. A nota
# mede quantos fundos da vitrine ja trazem a medida -- sem ela, o Grau de
# Confianca diria que mede a vitrine sem dizer que o modo novo le um campo
# que ainda pode nao estar la.
_SQL_LIQUIDEZ_12M_VITRINE_FII = """
    SELECT count(*) FILTER (
               WHERE jsonb_typeof(payload_json::jsonb -> 'liquidez_media_12m') = 'number'),
           count(*)
    FROM market.fii_selection_inputs
    WHERE quality_status IN ('published', 'accepted')"""


def _nota_liquidez_12m_fii(conn) -> str:
    from sqlalchemy import text

    from core.universo_decisao import _tem_vitrine_fii
    if not _tem_vitrine_fii(conn):
        return ("Modo Diversificada por liquidez: vitrine indisponivel neste "
                "ambiente; liquidez de 12 meses nao medida.")
    com, total = conn.execute(text(_SQL_LIQUIDEZ_12M_VITRINE_FII)).one()
    com, total = int(com or 0), int(total or 0)
    if not com:
        return (f"Modo Diversificada por liquidez: nenhum dos {total} fundos da "
                "vitrine traz a liquidez de 12 meses; ate a proxima publicacao "
                "a fila usa a liquidez diaria arbitrada por fundo (fita da B3 "
                "ou cadastro).")
    return (f"Modo Diversificada por liquidez: {com} de {total} fundos da vitrine "
            "com liquidez media de 12 meses (fita da B3).")


def confianca_fii(engine=None) -> ConfiancaSecao:
    from core.database import get_engine
    comps: list[Componente] = []
    notas: list[str] = []
    u = None
    try:
        u = universo_fii(engine)
    except Exception as exc:  # noqa: BLE001
        notas.append(f"universo indisponivel: {type(exc).__name__}")

    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            comps.append(_frescor_fii(conn))
            # Integridade: proventos ja passam pelo filtro renda-vs-capital
            # (A-128) e pelo dedup de eco de classe (A-129). O que resta medir
            # e a fracao de aptos SEM evento de magnitude implausivel (A-132),
            # comparado ao preco da EPOCA -- ver core/fii_integridade.py.
            if u and u.investivel:
                comps.append(_integridade_fii(conn, u))
            try:
                notas.append(_nota_liquidez_12m_fii(conn))
            except Exception as exc:  # noqa: BLE001
                conn.rollback()
                notas.append("Modo Diversificada por liquidez: liquidez de 12 "
                             f"meses nao medida ({type(exc).__name__}).")
    except Exception as exc:  # noqa: BLE001
        logger.warning("confianca FII: %s", exc)
        notas.append(f"medicao parcial: {type(exc).__name__}")
        _declarar_nao_medidos(comps, f"nao medido: {type(exc).__name__}",
                              PESOS_COM_PREGAO)
    comps.append(_pregao_do_chat())
    comps.append(_proventos_do_chat())
    _declarar_nao_medidos(comps, "nao medido: universo investivel vazio",
                          PESOS_COM_PREGAO)

    comps.append(_abrangencia(u))
    # Le o certificado que a PRODUCAO enxerga, nao o que o armazem local sabe.
    # Ate 25/08/2026 este componente era a constante 50.0 com o texto
    # "producao le unvalidated" cravado; publicada a validacao, a constante
    # passou a mentir na direcao oposta - conservadora, mas ainda errada.
    # Numero cravado envelhece em silencio; medicao nao.
    try:
        from core.market_read import load_fii_validation_status
        from core.validacao_motor import validacao_fii
        ref = (load_fii_validation_status(engine=engine) or {}).get("as_of_date")
        comps.append(_metodologia(
            validacao_fii(engine=engine), 0.25,
            sufixo=f", referencia {ref}" if ref else ""))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente("Metodologia validada", None, 0.25,
                                f"nao medido: {type(exc).__name__}"))
    notas.append(NOTA_COTACAO_FII)
    notas.append(NOTA_LISTA_ESTUDO_FII)
    notas.append(NOTA_DETALHE_DO_CHAT)
    notas.append(NOTA_GLOBO)
    notas.append(NOTA_MACRO_AVALIACAO)
    return ConfiancaSecao("Seleção de FIIs", tuple(comps), u, tuple(notas))


def confianca_us(engine=None) -> ConfiancaSecao:
    from core.database import get_engine
    comps: list[Componente] = []
    notas: list[str] = []
    u = None
    try:
        u = universo_us(engine)
    except Exception as exc:  # noqa: BLE001
        notas.append(f"universo indisponivel: {type(exc).__name__}")

    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            # Integridade: EUA-Q mediu zero preco nao-positivo e nenhum score
            # fora de [0,100]; o filing mais antigo em decision_grade e FY2024.
            fora = _scalar(conn, """
                SELECT count(*) FROM market_us.company_snapshots
                WHERE score_status = 'decision_grade'
                  AND (score < 0 OR score > 100)""")
            antigos = _scalar(conn, """
                SELECT count(*) FROM market_us.company_snapshots
                WHERE score_status = 'decision_grade'
                  AND last_fiscal_year < :ano""",
                {"ano": date.today().year - 2})
            apto = (u.apto if u else 0) or 1
            ruins = int(fora or 0) + int(antigos or 0)
            comps.append(Componente(
                "Integridade", 100.0 * max(0, apto - ruins) / apto, 0.35,
                f"{fora} scores fora de faixa, {antigos} filings anteriores a "
                f"{date.today().year - 2}"))
            # Frescor da VITRINE, nao do armazem: o usuario le a vitrine.
            dias = _dias_desde(_scalar(conn, """
                SELECT max(month_end) FROM market_us.prices_monthly"""))
            comps.append(Componente(
                "Frescor", _frescor_pct(dias, 35, 120), 0.25,
                f"ultimo preco mensal ha {dias} dias" if dias is not None
                else "sem serie de preco publicada"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("confianca EUA: %s", exc)
        notas.append(f"medicao parcial: {type(exc).__name__}")
        _declarar_nao_medidos(comps, f"nao medido: {type(exc).__name__}")

    comps.append(_abrangencia(u))
    # A pergunta nao e "a vitrine e velha?" e sim "ela foi gerada pelo
    # ranqueador que esta no codigo hoje?". Vitrine de versao anterior carrega
    # os defeitos ja corrigidos e mostra numero que o codigo nao produz mais.
    try:
        from sqlalchemy import text

        from core.database import get_engine
        from core.us_methodology import US_FUNDAMENTAL_SCORE_VERSION as _ver
        eng = engine or get_engine()
        with eng.connect() as conn:
            row = conn.execute(text("""
                SELECT max(generated_at), count(*) FILTER (WHERE score_version = :v)
                FROM market_us.company_snapshots"""), {"v": _ver}).fetchone()
        idade = _dias_desde(row[0] if row else None)
        na_versao = int(row[1] or 0) if row else 0
        if na_versao and idade is not None:
            # Vitrine na versao corrente vale 100 e decai com a idade da
            # geracao; fora da versao corrente e teto de 50 por construcao.
            comps.append(Componente(
                "Vitrine na versão corrente", _frescor_pct(idade, 30, 180), 0.10,
                f"vitrine score_version {_ver} gerada ha {idade} dias, "
                f"{na_versao} empresas"))
        else:
            comps.append(Componente(
                "Vitrine na versão corrente", 50.0, 0.10,
                f"nenhuma empresa na versao corrente {_ver}"))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente("Vitrine na versão corrente", None, 0.10,
                                f"nao medido: {type(exc).__name__}"))

    # A-153: ate 27/08/2026 o componente ACIMA se chamava "Metodologia
    # validada" e media a idade da vitrine. Sao perguntas diferentes: "foi
    # gerada pelo ranqueador de hoje?" nao e "a formula foi verificada fora da
    # amostra?". Sob o rotulo errado o EUA tirava 100 nesse item enquanto a B3,
    # que le a validacao PIT de verdade, tirava 50 -- a classe que TEM a
    # medicao pontuava pior que a que nao tinha. O peso do bloco (0,25)
    # permanece, repartido entre as duas perguntas que ele conflatava.
    try:
        from core.validacao_motor import validacao_us
        comps.append(_metodologia(validacao_us(engine=engine), 0.15))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente("Metodologia validada", None, 0.15,
                                f"nao medido: {type(exc).__name__}"))
    notas.append(NOTA_DETALHE_DO_CHAT)
    notas.append(NOTA_GLOBO)
    notas.append(NOTA_MACRO_AVALIACAO)
    return ConfiancaSecao("Empresas Americanas", tuple(comps), u, tuple(notas))


def confianca_portfolio_global(engine=None) -> ConfiancaSecao:
    """Global nao tem universo proprio: ele consome os tres adaptadores. Sua
    confiabilidade e limitada pela PIOR das fontes, nao pela media - uma
    carteira consolidada com um lado podre nao fica meio boa."""
    comps: list[Componente] = []
    notas: list[str] = [NOTA_ENCAIXE_DO_CHAT, NOTA_GLOBO]
    fontes = []
    for fn in (confianca_b3, confianca_fii, confianca_us):
        try:
            fontes.append(fn(engine))
        except Exception as exc:  # noqa: BLE001
            logger.warning("global: fonte indisponivel: %s", exc)
    pcts = [f.pct for f in fontes if f.pct is not None]
    if pcts:
        comps.append(Componente(
            "Fontes consolidadas", min(pcts), 0.45,
            "limitado pela pior fonte: "
            + min(fontes, key=lambda f: f.pct if f.pct is not None else 1e9).secao))
    else:
        comps.append(Componente("Fontes consolidadas", None, 0.45,
                                "nenhuma fonte pode ser medida"))
    try:
        from core.database import get_engine
        eng = engine or get_engine()
        with eng.connect() as conn:
            posicoes = int(_scalar(conn,
                           "SELECT count(*) FROM public.portfolio_positions") or 0)
            dias = _dias_desde(_scalar(conn,
                               "SELECT max(updated_at) FROM public.portfolio_positions"))
        comps.append(Componente(
            "Posições registradas", 100.0 if posicoes else 0.0, 0.20,
            f"{posicoes} posicoes na carteira"))
        comps.append(Componente(
            "Frescor", _frescor_pct(dias, 7, 60), 0.20,
            f"carteira atualizada ha {dias} dias" if dias is not None
            else "sem carimbo"))
    except Exception as exc:  # noqa: BLE001
        notas.append(f"carteira nao medida: {type(exc).__name__}")
    # Cobertura de risco: a maquina de Cobertura declara o que fica de fora
    # (A-133), entao o painel nunca apresenta fatia como todo.
    comps.append(Componente(
        "Cobertura de risco declarada", 100.0, 0.15,
        "painel informa peso coberto e motivo por simbolo (A-133)"))
    return ConfiancaSecao("Portfólio Global", tuple(comps), None, tuple(notas))


# ── secoes de controle pessoal ───────────────────────────────────────────────

def _confianca_pessoal(engine, secao: str, tabela: str, col_data: str,
                       col_categoria: str | None) -> ConfiancaSecao:
    """Controle pessoal: o dado e digitado ou importado pelo usuario, entao
    confianca aqui e completude e frescor do REGISTRO, nao qualidade de fonte
    externa. Nao ha o que descartar - toda linha e um fato do usuario."""
    from core.database import get_engine
    comps: list[Componente] = []
    notas: list[str] = []
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            n = int(_scalar(conn, f"SELECT count(*) FROM {tabela}") or 0)
            comps.append(Componente(
                "Registro presente", 100.0 if n else 0.0, 0.30,
                f"{n} lancamentos"))
            dias = _dias_desde(_scalar(conn, f"SELECT max({col_data}) FROM {tabela}"))
            comps.append(Componente(
                "Frescor", _frescor_pct(dias, 15, 90), 0.35,
                f"ultimo lancamento ha {dias} dias" if dias is not None
                else "sem lancamento"))
            if col_categoria and n:
                cat = int(_scalar(conn, f"""SELECT count(*) FROM {tabela}
                                            WHERE {col_categoria} IS NOT NULL""") or 0)
                comps.append(Componente(
                    "Classificação", 100.0 * cat / n, 0.35,
                    f"{cat} de {n} lancamentos categorizados"))
            elif col_categoria:
                comps.append(Componente("Classificação", None, 0.35,
                                        "sem lancamento para classificar"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("confianca %s: %s", secao, exc)
        notas.append(f"nao medido: {type(exc).__name__}")
    return ConfiancaSecao(secao, tuple(comps), None, tuple(notas))


def _notas_fonte_cartao(engine=None) -> list[str]:
    """Aba Cartao de Credito: a compra vem da fatura importada (csv) e, desde
    dez/2026, tambem do Open Finance (source='open_banking'). Quando as duas
    origens trazem o mesmo vencimento da mesma conta, vale o csv. A nota diz
    de onde veio o dado e o limite dele; nao entra no calculo da nota.

    Conta so do dono autorizado (a conexao direta nao tem RLS) e mede o
    frescor pela gravacao no banco (created_at), nunca pelo vencimento da
    fatura, que fica no futuro."""
    from core.config import settings
    from core.database import get_engine
    dono = settings.OWNER_USER_ID
    if not dono:
        return []
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            ob = int(_scalar(conn, _SQL_CARTAO_OPEN_BANKING_N,
                             {"uid": dono}) or 0)
            dias = _dias_desde(_scalar(conn, _SQL_CARTAO_OPEN_BANKING_ULT,
                                       {"uid": dono}))
    except Exception as exc:  # noqa: BLE001
        return [f"cartao via Open Finance nao medido: {type(exc).__name__}"]
    if not ob:
        return ["cartao: so fatura importada (nenhuma compra via Open Finance)"]
    dias = max(int(dias), 0) if dias is not None else None
    return [f"cartao: {ob} compras via Open Finance alem da fatura importada; "
            f"ultima gravada ha {dias} dias. O banco pode atrasar a compra e "
            "nao traz parcelas futuras; com as duas origens no mesmo "
            "vencimento, vale a fatura importada"]


_SQL_CARTAO_OPEN_BANKING_N = """
    SELECT count(*) FROM transactions t
    JOIN accounts a ON a.id = t.account_id
    WHERE t.user_id = :uid AND a.type = 'credit_card'
      AND t.source = 'open_banking'"""
_SQL_CARTAO_OPEN_BANKING_ULT = """
    SELECT max(t.created_at) FROM transactions t
    JOIN accounts a ON a.id = t.account_id
    WHERE t.user_id = :uid AND a.type = 'credit_card'
      AND t.source = 'open_banking'"""


def confianca_controle_financeiro(engine=None) -> ConfiancaSecao:
    """Duas fontes independentes por decisao de projeto: o lancamento manual
    (fluxo do mes) e o extrato bancario importado. Medir so a primeira daria
    100% com o extrato parado ha meses - a omissao exata que este modulo diz
    evitar. O extrato entra com peso menor porque atualiza-lo e acao do
    usuario, nao do app: extrato velho e informacao sobre o registro, nao
    defeito do sistema."""
    from core.database import get_engine
    # Previsto (conta a pagar/receber em aberto) nao e registro do que
    # aconteceu: um vencimento no mes que vem faria o "ultimo lancamento"
    # parecer de hoje. A nota do registro olha so o realizado; o previsto
    # tem componente proprio (_componente_previstos_em_dia).
    base = _confianca_pessoal(engine, "Controle Financeiro",
                              _TRANSACOES_REALIZADAS, "due_date", "category_id")
    comps = list(base.componentes)
    notas = list(base.notas)
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            n = int(_scalar(conn,
                    "SELECT count(*) FROM bank_statement_movements") or 0)
            if n:
                dias = _dias_desde(_scalar(conn, """
                    SELECT max(data_movimento) FROM bank_statement_movements"""))
                conf = int(_scalar(conn, """
                    SELECT count(*) FROM bank_statement_movements
                    WHERE status_classificacao = 'confirmada'""") or 0)
                # A-145: o frescor decide o PESO, nao o valor.
                #
                # Antes, extrato velho valia 0% com peso cheio, e extrato
                # inexistente valia None -- que sai da media renormalizada e
                # nao penaliza nada. Quem conciliou 891 movimentos ha dez meses
                # tirava nota MENOR do que quem nunca conciliou: a medicao
                # punia a existencia da evidencia.
                #
                # Conciliacao velha nao esta errada, esta menos relevante: os
                # 891 movimentos de 2024-01 a 2025-10 conferem aquele periodo e
                # continuam conferindo. O que envelhece e o quanto ela fala do
                # mes corrente. Com peso zero o caso limite reencontra
                # exatamente o "nunca importou", que e a unica ancoragem
                # monotona possivel aqui.
                relevancia = (_frescor_pct(dias, 30, 240) or 0.0) / 100.0
                comps.append(Componente(
                    "Conciliação bancária", 100.0 * conf / n, 0.20 * relevancia,
                    f"{conf} de {n} movimentos conferidos; ultimo ha {dias} "
                    f"dias, entao pesa {relevancia:.0%} do previsto"))
                if dias is not None and dias > 90:
                    notas.append("extrato bancario nao e reimportado ha "
                                 f"{dias} dias - o fluxo manual segue atual")
            else:
                comps.append(Componente(
                    "Extrato importado", None, 0.20,
                    "nenhum extrato importado (fluxo manual e suficiente)"))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente("Extrato importado", None, 0.20,
                                f"nao medido: {type(exc).__name__}"))
    notas.extend(_notas_fonte_cartao(engine))
    comps.extend(_componente_saldo_conferido(engine, notas))
    comps.extend(_componente_previstos_em_dia(engine, notas))
    comps.extend(_componente_ipca_grupos(notas))
    comps.extend(_componente_ipca_catalogo(notas))
    return ConfiancaSecao("Controle Financeiro", tuple(comps),
                          notas=(*notas, NOTA_CASA_FORA))


_TRANSACOES_REALIZADAS = """(
    SELECT t.* FROM public.transactions t
    LEFT JOIN public.accounts ac ON ac.id = t.account_id
    WHERE NOT (t.status = 'pending' AND COALESCE(ac.type, '') <> 'credit_card')
) AS realizadas"""

_SQL_PREVISTOS = """
    SELECT count(*)
    FROM public.transactions t
    LEFT JOIN public.accounts ac ON ac.id = t.account_id
    WHERE t.user_id = CAST(:uid AS uuid)
      AND t.status = 'pending' AND COALESCE(ac.type, '') <> 'credit_card'
"""
TOLERANCIA_PREVISTO_DIAS = 7


def _componente_previstos_em_dia(engine, notas: list[str]) -> list[Componente]:
    """A aba A pagar e receber (no modo legado, o Streamlit aberto por
    ``scripts/abrir_streamlit_legado.bat``) afirma o que ainda vai sair e
    entrar. A medida fica porque a aba segue aberta ali. Previsto
    vencido ha mais de uma semana ou nao foi pago, ou foi pago e ninguem deu
    baixa -- nos dois casos a projecao de saldo esta errada. Sem previsto nao
    ha o que medir."""
    from core.config import settings
    from core.database import get_engine
    dono = settings.OWNER_USER_ID
    if not dono:
        return []
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            total = int(_scalar(conn, _SQL_PREVISTOS, {"uid": dono}) or 0)
            atrasados = int(_scalar(
                conn, _SQL_PREVISTOS + " AND t.due_date < CURRENT_DATE - :dias",
                {"uid": dono, "dias": TOLERANCIA_PREVISTO_DIAS}) or 0) if total else 0
    except Exception as exc:  # noqa: BLE001
        return [Componente("Previstos em dia", None, 0.10,
                           f"nao medido: {type(exc).__name__}")]
    if not total:
        return []
    if atrasados:
        notas.append(f"{atrasados} previsto(s) vencido(s) ha mais de "
                     f"{TOLERANCIA_PREVISTO_DIAS} dias sem baixa")
    return [Componente(
        "Previstos em dia", 100.0 * (total - atrasados) / total, 0.10,
        f"{total - atrasados} de {total} previstos sem atraso de baixa")]


def _componente_ipca_grupos(notas: list[str]) -> list[Componente]:
    """A aba IPCA Pessoal (a primeira versão, no modo legado) afirma a
    inflação do usuário com a série do IBGE publicada em
    ``data/public/ipca_grupos.json.gz``. A medida fica porque a aba segue
    aberta no modo legado.

    Arquivo ausente ou ilegível é defeito (``pct=0.0``): a aba não calcula.
    O IBGE publica o mês M por volta do dia 10 de M+1, então o último mês tem
    ~40 a ~70 dias numa série em dia: 75 dias é fresco, 150 é velho.
    """
    from core.ipca_grupos import ler_ipca_grupos_publicado

    ultimo = ler_ipca_grupos_publicado().ultimo_mes()
    if ultimo is None:
        notas.append("serie do IPCA por grupo ausente: a aba IPCA Pessoal nao calcula")
        return [Componente("Série do IPCA por grupo", 0.0, 0.05,
                           "arquivo ipca_grupos.json.gz ausente ou ilegivel")]
    dias = _dias_desde(ultimo)
    return [Componente("Série do IPCA por grupo", _frescor_pct(dias, 75, 150), 0.05,
                       f"ultimo mes publicado {ultimo:%m/%Y}; ha {dias} dias")]


def _componente_ipca_catalogo(notas: list[str]) -> list[Componente]:
    """A aba Inflação pessoal afirma a inflação da cesta com o catálogo de
    subitens do IBGE (SIDRA 7060) publicado em ``data/public/ipca_catalogo.json.gz``.

    Arquivo ausente ou ilegível é defeito (``pct=0.0``): a aba não calcula.
    Mesma régua de frescor da série por grupo: 75 dias fresco, 150 velho.
    """
    from pathlib import Path

    from core.ipca_pessoal_v2.catalogo import desserializar_catalogo

    caminho = Path(__file__).resolve().parents[1] / "data" / "public" / "ipca_catalogo.json.gz"
    try:
        comps_cat = desserializar_catalogo(caminho.read_bytes()).competencias()
    except Exception:
        comps_cat = ()
    if not comps_cat:
        notas.append("catalogo do IPCA por subitem ausente: a aba Inflação pessoal nao calcula")
        return [Componente("Catálogo do IPCA por subitem", 0.0, 0.05,
                           "arquivo ipca_catalogo.json.gz ausente ou ilegivel")]
    ultimo = max(comps_cat)
    dias = _dias_desde(ultimo)
    return [Componente("Catálogo do IPCA por subitem", _frescor_pct(dias, 75, 150), 0.05,
                       f"ultimo mes publicado {ultimo:%m/%Y}; ha {dias} dias")]


# ── Controle CNPJ ────────────────────────────────────────────────────────────

_SQL_CNPJ_DIFERENCA_DE_SALDO = """
    -- Mesma conta de core.pj.relatorios.saldo_ate: para frente depois da
    -- âncora (saldo de abertura), para trás antes dela.
    SELECT s.saldo - (e.saldo_inicial + COALESCE((
               SELECT SUM(CASE
                   WHEN l.data > e.data_saldo_inicial AND l.data <= s.data THEN l.valor
                   WHEN l.data > s.data AND l.data <= e.data_saldo_inicial THEN -l.valor
                   ELSE 0 END)
               FROM pj_lancamentos l
               WHERE l.user_id = s.user_id AND l.status = 'pago'), 0))
    FROM pj_saldos_extrato s
    JOIN pj_empresas e ON e.user_id = s.user_id
    WHERE s.user_id = CAST(:uid AS uuid) AND e.saldo_inicial IS NOT NULL
    ORDER BY s.data DESC
    LIMIT 1
"""


def confianca_controle_cnpj(engine=None) -> ConfiancaSecao:
    """Financeiro da empresa: registro, frescor do extrato, classificação e
    saldo conferido com o banco. Tudo filtrado pelo dono da sessão, desde o
    primeiro dia (a lição do PR #647: contagem sem dono mede os outros)."""
    from core.config import settings
    from core.database import get_engine
    dono = settings.OWNER_USER_ID
    secao = "Controle CNPJ"
    if not dono:
        return ConfiancaSecao(secao, (Componente("Registro presente", None, 1.0,
                                                 "sem dono na sessao"),), None, ())
    filtro = {"uid": dono}
    comps: list[Componente] = []
    notas: list[str] = []
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            n = int(_scalar(conn, """SELECT count(*) FROM pj_lancamentos
                                     WHERE user_id = CAST(:uid AS uuid)""", filtro) or 0)
            comps.append(Componente("Registro presente", 100.0 if n else 0.0, 0.25,
                                    f"{n} lancamentos da empresa"))
            if n:
                dias = _dias_desde(_scalar(conn, """
                    SELECT max(data) FROM pj_lancamentos
                    WHERE user_id = CAST(:uid AS uuid) AND chave IS NOT NULL""", filtro))
                comps.append(Componente(
                    "Frescor do extrato", _frescor_pct(dias, 15, 90), 0.30,
                    f"ultimo movimento do extrato ha {dias} dias" if dias is not None
                    else "nenhum extrato importado"))
                pagos = int(_scalar(conn, """SELECT count(*) FROM pj_lancamentos
                    WHERE user_id = CAST(:uid AS uuid) AND status = 'pago'""", filtro) or 0)
                cat = int(_scalar(conn, """SELECT count(*) FROM pj_lancamentos
                    WHERE user_id = CAST(:uid AS uuid) AND status = 'pago'
                      AND categoria IS NOT NULL""", filtro) or 0)
                comps.append(Componente(
                    "Classificação", 100.0 * cat / pagos if pagos else None, 0.25,
                    f"{cat} de {pagos} lancamentos pagos com categoria (fora da DRE sem ela)"))
                diferenca = _scalar(conn, _SQL_CNPJ_DIFERENCA_DE_SALDO, filtro)
                if diferenca is None:
                    comps.append(Componente("Saldo conferido com o banco", None, 0.20,
                                            "nenhum extrato com saldo importado"))
                else:
                    fecha = abs(float(diferenca)) < 0.01
                    if not fecha:
                        notas.append(f"saldo da empresa difere do extrato em R$ {float(diferenca):,.2f}")
                    comps.append(Componente(
                        "Saldo conferido com o banco", 100.0 if fecha else 0.0, 0.20,
                        "saldo do ultimo extrato fecha com o app" if fecha
                        else f"diferenca de R$ {float(diferenca):,.2f} no ultimo extrato"))
    except Exception as exc:  # noqa: BLE001
        logger.warning("confianca %s: %s", secao, exc)
        notas.append(f"nao medido: {type(exc).__name__}")
    return ConfiancaSecao(secao, tuple(comps), None, tuple(notas))


# Saldo do último extrato contra o saldo do app na mesma data e conta:
# initial_balance + lançamentos pagos até ali (core/conciliacao_bancaria.py).
_SQL_ULTIMA_DIFERENCA_DE_SALDO = """
    SELECT b.saldo_extrato - (
               a.initial_balance + COALESCE((
                   SELECT SUM(t.amount) FROM transactions t
                   WHERE t.account_id = b.account_id AND t.user_id = b.user_id
                     AND t.status = 'settled' AND t.due_date <= b.data_saldo), 0))
    FROM bank_statement_balances b
    JOIN accounts a ON a.id = b.account_id
    WHERE b.user_id = CAST(:uid AS uuid)
    ORDER BY b.data_saldo DESC
    LIMIT 1
"""


def _componente_saldo_conferido(engine, notas: list[str]) -> list[Componente]:
    """Classificar o extrato confere a categoria; o saldo confere o total.

    Com o saldo do banco guardado na importação, dá para afirmar se o app
    fecha com o banco -- a pergunta que a conciliação existe para responder.
    Sem saldo guardado não entra componente (nada a medir, e o fluxo manual
    continua suficiente). O frescor decide o peso pelo mesmo motivo do A-145.
    """
    from core.config import settings
    from core.database import get_engine
    dono = settings.OWNER_USER_ID
    if not dono:
        return []
    filtro = {"uid": dono}
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            if not int(_scalar(conn, """SELECT count(*) FROM bank_statement_balances
                                       WHERE user_id = CAST(:uid AS uuid)""", filtro) or 0):
                return []
            data_saldo = _scalar(conn, """
                SELECT max(data_saldo) FROM bank_statement_balances
                WHERE user_id = CAST(:uid AS uuid)""", filtro)
            diferenca = float(_scalar(conn, _SQL_ULTIMA_DIFERENCA_DE_SALDO, filtro) or 0.0)
    except Exception as exc:  # noqa: BLE001
        return [Componente("Saldo conferido com o banco", None, 0.10,
                           f"nao medido: {type(exc).__name__}")]
    dias = _dias_desde(data_saldo)
    relevancia = (_frescor_pct(dias, 30, 240) or 0.0) / 100.0
    fecha = abs(diferenca) < 0.01
    if not fecha:
        notas.append(f"saldo do app difere do extrato em R$ {diferenca:,.2f} "
                     "- falta ou sobra lancamento")
    return [Componente(
        "Saldo conferido com o banco", 100.0 if fecha else 0.0, 0.10 * relevancia,
        ("saldo do ultimo extrato fecha com o app" if fecha
         else f"diferenca de R$ {diferenca:,.2f} no ultimo extrato")
        + f"; saldo de ha {dias} dias, pesa {relevancia:.0%} do previsto")]


CURVA_DO_TESOURO = "Curva do Tesouro"
PESO_CURVA_DO_TESOURO = 0.15


def _curva_do_tesouro(conn) -> Componente:
    """Idade da curva oficial que marca o Tesouro da carteira (desde 30/10/2026).

    Curva parada nao derruba o valor: o titulo segue pela ultima curva, rotulado
    desatualizado, ou volta ao PU da foto da B3 quando a foto e mais nova. Por
    isso tabela vazia vale zero, e nao "nao medido" -- o numero da tela
    continua de pe, so que velho.
    """
    dias = _dias_desde(_scalar(conn, "SELECT max(base_date) FROM tesouro_market_rates"))
    if dias is None:
        return Componente(CURVA_DO_TESOURO, 0.0, PESO_CURVA_DO_TESOURO,
                          "sem curva: o Tesouro fica com o PU da foto da B3")
    return Componente(
        CURVA_DO_TESOURO, _frescor_pct(dias, 4, 15), PESO_CURVA_DO_TESOURO,
        f"PU de recompra de {dias} dias atras marca os titulos publicos")


TAXA_CONTRATADA_TESOURO = "Taxa contratada do Tesouro"
PESO_TAXA_CONTRATADA_TESOURO = 0.10

_SQL_TAXAS_DO_ULTIMO_EXTRATO = """
SELECT l.contracted_rate
  FROM tesouro_lots l
  JOIN (SELECT security_key, max(report_date) AS report_date
          FROM tesouro_lots
         WHERE user_id = :user_id
         GROUP BY security_key) u
    ON u.security_key = l.security_key
   AND u.report_date = l.report_date
 WHERE l.user_id = :user_id
"""


def _taxa_contratada_do_tesouro(conn, user_id: str) -> Componente:
    """Lotes do extrato mais recente cuja taxa contratada o app consegue ler.

    E a taxa que o painel do Tesouro usa para marcar cada compra e que o chat da
    sub-aba Tesouro repete (desde 31/10/2026). Mede-se com o mesmo leitor do
    painel: texto que ele nao entende e lote sem taxa, nao taxa zero. Sem
    extrato importado fica "nao medido" -- o chat deduz a taxa pela
    Movimentacao e diz que e aproximacao.

    So os lotes de ``user_id``: o chat que repete a taxa le os lotes do dono
    da sessao, e a medida tem de ser a do mesmo extrato. Sem dono nao se le
    nada -- contar os lotes de todo mundo seria a nota de outra carteira.
    """
    if not user_id:
        return Componente(TAXA_CONTRATADA_TESOURO, None, PESO_TAXA_CONTRATADA_TESOURO,
                          "nao medido: sem usuario identificado")
    from sqlalchemy import text

    from core.tesouro_mtm import parse_taxa_contratada
    taxas = [linha[0] for linha in conn.execute(
        text(_SQL_TAXAS_DO_ULTIMO_EXTRATO), {"user_id": user_id})]
    if not taxas:
        return Componente(TAXA_CONTRATADA_TESOURO, None, PESO_TAXA_CONTRATADA_TESOURO,
                          "nenhum Extrato Analitico do Tesouro importado")
    lidas = sum(parse_taxa_contratada(t) is not None for t in taxas)
    return Componente(
        TAXA_CONTRATADA_TESOURO, 100.0 * lidas / len(taxas),
        PESO_TAXA_CONTRATADA_TESOURO,
        f"{lidas} de {len(taxas)} lotes do ultimo extrato com taxa contratada legivel")


def confianca_investimentos(engine=None, user_id: str | None = None) -> ConfiancaSecao:
    """Registro de operacoes, a curva que marca o Tesouro, a taxa de cada compra
    e os proventos publicados que os chats da Analise citam.

    ``user_id`` omitido e o dono da sessao (fora do Streamlit, o dos jobs).
    """
    from core.config import settings
    from core.database import get_engine
    dono = settings.OWNER_USER_ID if user_id is None else user_id
    base = _confianca_pessoal(engine, "Investimentos",
                              "public.investment_transactions",
                              "transaction_date", None)
    comps = list(base.componentes)
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            comps.append(_curva_do_tesouro(conn))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente(CURVA_DO_TESOURO, None, PESO_CURVA_DO_TESOURO,
                                f"nao medido: {type(exc).__name__}"))
    # Conexao propria: uma falha aqui nao pode levar junto a medida da curva.
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            comps.append(_taxa_contratada_do_tesouro(conn, dono))
    except Exception as exc:  # noqa: BLE001
        comps.append(Componente(TAXA_CONTRATADA_TESOURO, None,
                                PESO_TAXA_CONTRATADA_TESOURO,
                                f"nao medido: {type(exc).__name__}"))
    # Os chats de Visao Geral, Acoes e FIIs citam os proventos publicados.
    comps.append(_proventos_do_chat())
    return ConfiancaSecao("Investimentos", tuple(comps), base.universo,
                          (*base.notas, NOTA_INDICADORES_CORRENTES_B3,
                           NOTA_ENCAIXE_DO_CHAT, NOTA_IMOVEIS_FORA))


def confianca_dashboard_geral(engine=None) -> ConfiancaSecao:
    """Dashboard Geral so agrega. Herda o pior entre caixa e investimentos."""
    fontes = [confianca_controle_financeiro(engine),
              confianca_investimentos(engine)]
    pcts = [f.pct for f in fontes if f.pct is not None]
    comp = Componente(
        "Fontes agregadas", min(pcts) if pcts else None, 1.0,
        "limitado pela pior fonte: " + min(
            fontes, key=lambda f: f.pct if f.pct is not None else 1e9).secao
        if pcts else "nenhuma fonte medida")
    return ConfiancaSecao("Dashboard Geral", (comp,))


# ── relatorio ────────────────────────────────────────────────────────────────

_SECOES = (
    ("Dashboard Geral", confianca_dashboard_geral),
    ("Controle Financeiro", confianca_controle_financeiro),
    ("Controle CNPJ", confianca_controle_cnpj),
    ("Investimentos", confianca_investimentos),
    ("Empresas B3", confianca_b3),
    ("Empresas Americanas", confianca_us),
    ("Seleção de FIIs", confianca_fii),
    ("Portfólio Global", confianca_portfolio_global),
)


def relatorio(engine=None) -> list[ConfiancaSecao]:
    """Confianca de todas as secoes analiticas, na ordem da barra lateral.
    Uma secao que estoure vira entrada 'Nao medido' com nota, nunca some do
    relatorio: secao ausente parece secao sem problema."""
    saida: list[ConfiancaSecao] = []
    for nome, fn in _SECOES:
        try:
            saida.append(fn(engine))
        except Exception as exc:  # noqa: BLE001
            logger.warning("relatorio: secao %s falhou: %s", nome, exc)
            saida.append(ConfiancaSecao(
                nome, (Componente("Medição", None, 1.0,
                                  f"falhou: {type(exc).__name__}"),),
                notas=("secao nao pode ser medida nesta execucao",)))
    return saida


def confianca_global(secoes: list[ConfiancaSecao] | None = None,
                     engine=None) -> float | None:
    """Confianca do app inteiro: media das secoes medidas, ponderada pelo peso
    efetivamente medido de cada uma. Secao apoiada em pouca medicao pesa menos
    no numero de manchete."""
    secoes = secoes if secoes is not None else relatorio(engine)
    pares = [(s.pct, s.cobertura_da_medicao) for s in secoes if s.pct is not None]
    if not pares:
        return None
    peso = sum(c for _, c in pares)
    if peso <= 0:
        return None
    return sum(p * c for p, c in pares) / peso
