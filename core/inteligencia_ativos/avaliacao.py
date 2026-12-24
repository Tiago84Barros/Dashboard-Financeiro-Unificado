"""Avaliação multicritério do ativo: qualidade, valuation, mercado e riscos.

Pedido do usuário (01/10/2026): "Coloque fundamentos e valuation na decisão
também... comparar com outras empresas, avaliar setores críticos, justificar
o argumento... não só do ponto de vista fundamentalista, mas também de
sentimento do mercado".

Lê só o que a análise já carrega (seções ``fundamentos``, ``valuation``,
``pares`` e ``noticias``) e devolve, por dimensão, uma leitura e os critérios
com número e referência que a sustentam. Puro: nenhuma consulta a banco.

Quatro decisões de método, porque já custaram caro neste projeto:

* **Alerta eliminatório elimina.** Fraude, recuperação judicial, patrimônio
  negativo, juros maiores que o resultado operacional, dividendo pago sem
  lucro nem caixa: qualquer um deles põe a qualidade em "frágil", e nenhuma
  quantidade de critério bom compensa (a média ponderada que compensa defeito
  eliminatório já foi um erro aqui).
* **Barato exige as duas réguas.** Um múltiplo só conta como barato (ou caro)
  quando o histórico do próprio ativo e os pares concordam; com uma régua só
  ele conta pela metade. Múltiplo abaixo do normal não é vantagem por si só
  (ordenar não é superar).
* **Setor muda a régua.** Banco e seguradora não têm dívida/EBITDA nem
  EV/EBIT (dívida é matéria-prima); elétricas e saneamento convivem com
  alavancagem maior, regulada; em commodity e siderurgia o P/L baixo costuma
  marcar o pico do ciclo, e não conta como barato. Na incorporadora o EBITDA
  segue o reconhecimento da obra e a dívida financia a produção: a régua é a
  dívida bruta/patrimônio, e dívida/EBITDA vira contexto.
* **Uma régua de dívida só no app.** A dívida é a do balanço da base, a
  mesma que a Empresas B3 e o chat leem, e o teto de dívida bruta/patrimônio
  é o do arquétipo do segmento em ``core.segment_calibration``. Duas telas
  com vereditos opostos sobre a mesma dívida (DIRR3, 10/2026: "Vender" por
  6,44x o EBITDA aqui, "comprar mais" com Dív/PL de 1,27x lá) é defeito.

O sentimento das notícias é, quando a fonte mede, o do provedor: o que ele
mediu para o ticker, e na falta dele o do artigo inteiro (Alpha Vantage e
Marketaux medem os dois); senão, o léxico do próprio app
(``core.noticias.sentimento``), que não é modelo: serve de termômetro, e o
texto diz quantas notícias vieram de cada método -- e, do provedor, quantas
com o tom do ticker e quantas com o do artigo. Quando os dois existem e
discordam de sinal, o critério conta a divergência. Momento de preço é o
retorno de 12 meses com proventos reinvestidos (publicado em
``data/public/valuation_historico``), lido contra a mediana dos pares.
"""
from __future__ import annotations

import statistics
import unicodedata
from dataclasses import dataclass

from core.inteligencia_ativos import fontes_fundamentos as ff
from core.inteligencia_ativos import fundamentos as fnd
from core.inteligencia_ativos import informacoes as inf
from core.inteligencia_ativos import modelos as m
from core.inteligencia_ativos import pares as prs
from core.inteligencia_ativos import valuation as val

# -- leituras ------------------------------------------------------------------------

FORTE, ADEQUADA, FRAGIL, INSUFICIENTE = "forte", "adequada", "fragil", "insuficiente"
BARATO, JUSTO, CARO = "barato", "justo", "caro"
POSITIVO, NEUTRO, NEGATIVO, MISTO = "positivo", "neutro", "negativo", "misto"
SEM_LEITURA = "sem_leitura"

ROTULO_LEITURA = {
    FORTE: "Forte", ADEQUADA: "Adequada", FRAGIL: "Frágil",
    INSUFICIENTE: "Dado insuficiente",
    BARATO: "Abaixo do normal (barato)", JUSTO: "Em linha / misto",
    CARO: "Acima do normal (caro)",
    POSITIVO: "Positivo", NEUTRO: "Neutro", NEGATIVO: "Negativo",
    MISTO: "Misto", SEM_LEITURA: "Sem leitura",
}

QUALIDADE, VALUATION, MERCADO = "qualidade", "valuation", "mercado"
ROTULO_DIMENSAO = {QUALIDADE: "Qualidade e fundamentos",
                   VALUATION: "Valuation (histórico e pares)",
                   MERCADO: "Mercado e notícias"}

# Perfis setoriais (a régua muda com o negócio).
GERAL, FINANCEIRA, REGULADA, CICLICA, FII, INCORPORADORA = (
    "geral", "financeira", "regulada", "ciclica", "fii", "incorporadora")
ROTULO_PERFIL = {
    GERAL: "régua geral",
    FINANCEIRA: "banco/seguradora: sem dívida/EBITDA nem EV/EBIT; pesa ROE e P/VP",
    REGULADA: "setor regulado (energia, saneamento): tolera alavancagem maior",
    CICLICA: "commodity/cíclica: P/L baixo pode ser pico de ciclo",
    FII: "fundo imobiliário: vacância, inadimplência, alavancagem e P/VP",
    INCORPORADORA: ("incorporadora: dívida medida por dívida bruta/patrimônio; "
                    "dívida/EBITDA só como contexto"),
}
# Dívida líquida/EBITDA: (bom até, alto acima de, crítico acima de).
LIMITES_ALAVANCAGEM = {GERAL: (1.5, 3.0, 4.5), CICLICA: (1.0, 2.5, 4.0),
                       REGULADA: (3.0, 4.0, 5.5)}

# Dívida bruta/patrimônio acima deste múltiplo do teto do segmento elimina a
# incorporadora (nela, é a régua que substitui a de dívida/EBITDA).
FATOR_CRITICO_DIVIDA_PL = 2.0

# Cobertura de juros (resultado operacional/juros): (fraca abaixo de,
# eliminatória abaixo de).
COBERTURA_JUROS = (1.5, 1.0)
# Payout (%) acima do qual a empresa distribui mais que o lucro; com caixa
# livre negativo elimina (fora do setor regulado).
PAYOUT_ACIMA_DO_LUCRO = 100.0
# Réguas do FII, em % : (desfavorável acima de, eliminatório acima de).
VACANCIA_FII = (15.0, 30.0)
INADIMPLENCIA_FII = (5.0, 10.0)
# Alavancagem do FII (% do patrimônio) acima da qual pesa contra.
ALAVANCAGEM_FII_ALTA = 30.0

_TERMOS_INCORPORADORA = ("incorpora", "construcao civil", "edificac")
_TERMOS_FINANCEIRA = ("financ", "banco", "bancos", "segur", "previdencia",
                      "intermediarios", "bank", "insurance", "credit")
_TERMOS_CICLICA = ("materiais basicos", "petroleo", "refino", "exploracao",
                   "combustiveis", "mineracao", "minerais",
                   "siderurgia", "metalurgia", "papel e celulose", "quimic",
                   "madeira", "oil", "mining", "steel", "metal", "chemical")
_TERMOS_REGULADA = ("utilidade publica", "energia eletrica", "saneamento",
                    "agua", "distribuicao de gas", "transmissao",
                    "electric", "utilit", "water")

# Categorias de notícia que, sobre o próprio ativo, eliminam.
CATEGORIAS_CRITICAS = ("recuperacao_judicial", "fraude")
CATEGORIAS_NEGATIVAS = ("litigio",)
# Notícia de recuperação judicial que fala da SAÍDA dela não é fato novo de
# insolvência (AMER3, 09/2026: "Recuperação judicial é página virada?").
_TERMOS_SAIDA = ("pagina virada", "sai da", "saida da", "deixa a", "encerra",
                 "encerramento", "fim da", "termino", "emerge",
                 "exits", "emerges")

AVISO = ("Avaliação por regras sobre os dados do app: cada "
         "critério traz o número e a referência. Sentimento vem do provedor "
         "da notícia quando ele mede (o do ticker, ou na falta dele o do "
         "artigo inteiro), senão do léxico do app (termômetro, não "
         "modelo); momento de preço é o retorno de 12 meses contra os pares, "
         "descreve o passado recente e não promete o próximo ano.")

# Momento: diferença, em pontos percentuais, contra a mediana dos pares para
# contar como favorável ou desfavorável. Retorno de 12 meses tem dispersão de
# dezenas de pontos entre pares; 10 p.p. separa o que destoa do ruído.
MOMENTO_DIFERENCA_PP = 10.0
# Queda absoluta que vira alerta (não eliminatório) mesmo em linha com pares
# que também caíram: o mercado está precificando algo no segmento.
MOMENTO_QUEDA_ALERTA = -30.0
# Tom acima disto (em módulo) conta como positivo/negativo.
LIMIAR_TOM = 0.15


@dataclass(frozen=True)
class Criterio:
    texto: str
    sinal: int          # +1 favorável, -1 desfavorável, 0 contexto
    # A mesma leitura em linguagem de investidor iniciante, para a tela
    # resumida (``linguagem_simples``). ``texto`` continua o técnico: é ele
    # que vai para as LLMs e para a análise detalhada. Vazio: sem versão
    # simples, e a tela não o mostra na conversa.
    simples: str = ""
    # Só no critério do noticiário próprio: quantas notícias soam
    # (positivas, neutras, negativas), para a web desenhar.
    tons: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class Alerta:
    texto: str
    critico: bool       # eliminatório: põe a qualidade em frágil
    # Veio de manchete, não do balanço: pede confirmação no documento
    # oficial antes de virar venda (``resumida.decisao``).
    noticia: bool = False
    simples: str = ""   # ver ``Criterio.simples``


@dataclass(frozen=True)
class Dimensao:
    chave: str
    leitura: str
    criterios: tuple[Criterio, ...] = ()
    nota: str | None = None

    @property
    def rotulo(self) -> str:
        return ROTULO_DIMENSAO[self.chave]

    @property
    def rotulo_leitura(self) -> str:
        return ROTULO_LEITURA[self.leitura]

    @property
    def favoraveis(self) -> int:
        return sum(1 for c in self.criterios if c.sinal > 0)

    @property
    def desfavoraveis(self) -> int:
        return sum(1 for c in self.criterios if c.sinal < 0)


@dataclass(frozen=True)
class Avaliacao:
    perfil: str
    dimensoes: tuple[Dimensao, ...]
    alertas: tuple[Alerta, ...] = ()

    @property
    def rotulo_perfil(self) -> str:
        return ROTULO_PERFIL[self.perfil]

    def dimensao(self, chave: str) -> Dimensao:
        return next(d for d in self.dimensoes if d.chave == chave)

    @property
    def qualidade(self) -> str:
        return self.dimensao(QUALIDADE).leitura

    @property
    def preco(self) -> str:
        return self.dimensao(VALUATION).leitura

    @property
    def mercado(self) -> str:
        return self.dimensao(MERCADO).leitura

    @property
    def criticos(self) -> tuple[Alerta, ...]:
        return tuple(a for a in self.alertas if a.critico)

    @property
    def avaliou_algo(self) -> bool:
        return any(d.criterios for d in self.dimensoes)

    def resumo(self) -> str:
        """Uma linha: as três leituras e o pior alerta."""
        partes = [f"qualidade {ROTULO_LEITURA[self.qualidade].lower()}",
                  f"preço {ROTULO_LEITURA[self.preco].lower()}",
                  f"mercado {ROTULO_LEITURA[self.mercado].lower()}"]
        if self.criticos:
            partes.append(f"alerta: {self.criticos[0].texto}")
        return "; ".join(partes)


# -- utilidades ----------------------------------------------------------------------

def _norm(t: str | None) -> str:
    t = unicodedata.normalize("NFKD", str(t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else f


def _br(x: float, casas: int = 1) -> str:
    return f"{x:,.{casas}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def _pct(x: float, casas: int = 1) -> str:
    return f"{_br(x, casas)}%"


def _x(x: float) -> str:
    return f"{_br(x, 2 if abs(x) < 10 else 1)}x"


def _pares(n: int) -> str:
    return f"{n} par" if n == 1 else f"{n} pares"


def _vezes(x: float) -> str:
    """7,07 → "7,1 vezes": o múltiplo dito como se fala."""
    return f"{_br(x, 1)} vezes"


# Nome do setor na régua, para a frase simples.
_SETOR_SIMPLES = {REGULADA: "empresas de energia e saneamento",
                  CICLICA: "empresas de commodities"}


def _fmt(x: float, unidade: str) -> str:
    return _pct(x) if unidade == fnd.PCT else _x(x)


def _ref(ind: fnd.Indicador | None) -> str:
    return f" ({ind.referencia})" if ind is not None and ind.referencia else ""


def _secao(sec: m.Secao | None) -> dict:
    return (sec.dados if sec is not None and isinstance(sec.dados, dict)
            else {}) or {}


# -- perfil setorial -----------------------------------------------------------------

def perfil(a: m.AnaliseAtivo, f: fnd.Fundamentos, v: val.Valuation,
           c: prs.ComparacaoPares | None) -> str:
    tipo = f.tipo or v.tipo or (c.tipo if c else None)
    if tipo == fnd.FII:
        return FII
    ev = v.linha("ev_ebit")
    if ev is not None and ev.motivo == val.NAO_SE_APLICA["financeira"]:
        return FINANCEIRA
    textos = [a.ativo.setor, a.ativo.subclasse]
    if c is not None:
        textos.append(c.grupo.valor)
    texto = " ".join(_norm(t) for t in textos if t)
    if any(t in texto for t in _TERMOS_FINANCEIRA):
        return FINANCEIRA
    if any(t in texto for t in _TERMOS_INCORPORADORA):
        return INCORPORADORA
    # Cíclica antes de regulada: "Petróleo, Gás e Biocombustíveis" é commodity.
    if any(t in texto for t in _TERMOS_CICLICA):
        return CICLICA
    if any(t in texto for t in _TERMOS_REGULADA):
        return REGULADA
    return GERAL


def teto_divida_patrimonio(a: m.AnaliseAtivo, f: fnd.Fundamentos,
                           c: prs.ComparacaoPares | None
                           ) -> tuple[float, str] | None:
    """(teto, origem) de dívida bruta/patrimônio para ação da B3: o mesmo da
    Empresas B3, para as duas telas não darem vereditos opostos. O teto é o
    do arquétipo do segmento (``core.segment_calibration``), refinado como
    lá: não fica abaixo do p90 observado, aqui o dos pares. Banco e
    seguradora não têm teto; ação de fora da B3 também não (a régua é da
    base brasileira)."""
    if (f.moeda or "").upper() != "BRL":
        return None
    from core.segment_calibration import classificar_arquetipo
    nivel = (c.grupo.nivel if c is not None else None) or ""
    grupo = c.grupo.valor if c is not None else None
    segmento = grupo if nivel in ("segmento", "subsetor") else None
    setor = grupo if nivel == "setor" else a.ativo.setor
    arq = classificar_arquetipo(setor or "", segmento or a.ativo.subclasse or "")
    if arq.endividamento_teto is None:
        return None
    teto = arq.endividamento_teto
    origem = f"teto do segmento {arq.label}, o mesmo da Empresas B3"
    amostra = sorted(c.grupo.valores("divida_bruta_patrimonio")) if c else []
    if len(amostra) >= prs.N_MINIMO:
        p90 = statistics.quantiles(amostra, n=10, method="inclusive")[8]
        if p90 > teto:
            teto = round(p90, 2)
            origem = (f"p90 de {len(amostra)} pares, acima do teto de "
                      f"{_x(arq.endividamento_teto)} do segmento "
                      f"{arq.label}")
    return teto, origem


# -- qualidade -----------------------------------------------------------------------

# O que a métrica mede, dito para quem está começando.
_SIMPLES_PARES = {
    "roe": "lucra {v} ao ano sobre o dinheiro dos sócios (ROE), {rel} as "
           "concorrentes ({m})",
    "margem_liquida": "de cada R$ 100 que vende, fica com {v} de lucro "
                      "(margem líquida), {rel} as concorrentes ({m})",
}


def _contra_pares(c: prs.ComparacaoPares | None, chave: str, rotulo: str,
                  maior_melhor: bool = True) -> Criterio | None:
    ln = c.linha(chave) if c is not None else None
    if ln is None or ln.posicao not in (val.ACIMA, val.ABAIXO) \
            or ln.valor is None or ln.mediana_pares is None:
        return None
    melhor = (ln.posicao == val.ACIMA) == maior_melhor
    rel = "acima" if ln.posicao == val.ACIMA else "abaixo"
    modelo = _SIMPLES_PARES.get(chave)
    simples = modelo.format(
        v=_pct(ln.valor), m=_pct(ln.mediana_pares),
        rel="mais que" if ln.posicao == val.ACIMA else "menos que",
    ) if modelo else ""
    return Criterio(
        f"{rotulo} {_pct(ln.valor)} {rel} da mediana de {_pares(ln.n_pares)} "
        f"({_pct(ln.mediana_pares)})", 1 if melhor else -1, simples)


def _qualidade_acao(f: fnd.Fundamentos, c, perfil_: str,
                    crits: list[Criterio], alertas: list[Alerta],
                    teto_pl: tuple[float, str] | None = None) -> None:
    def ind(chave):
        i = f.indicador(chave)
        return i if i is not None and _num(i.valor) is not None else None

    def val_(chave):
        i = ind(chave)
        return _num(i.valor) if i else None

    # Rentabilidade: ROE contra os pares; sem pares, régua absoluta.
    roe_par = _contra_pares(c, "roe", "ROE")
    roe = ind("roe")
    if roe_par is not None:
        crits.append(roe_par)
    elif roe is not None:
        r = _num(roe.valor)
        bom, fraco = (15.0, 10.0) if perfil_ == FINANCEIRA else (15.0, 8.0)
        if r >= bom:
            crits.append(Criterio(
                f"ROE de {_pct(r)}{_ref(roe)}: alto", 1,
                f"lucra {_pct(r)} ao ano sobre o dinheiro dos sócios (ROE): "
                "uma boa rentabilidade"))
        elif r < fraco:
            crits.append(Criterio(
                f"ROE de {_pct(r)}{_ref(roe)}: baixo "
                f"(abaixo de {_pct(fraco, 0)})", -1,
                f"lucra só {_pct(r)} ao ano sobre o dinheiro dos sócios "
                "(ROE): rentabilidade baixa"))
        else:
            crits.append(Criterio(
                f"ROE de {_pct(r)}{_ref(roe)}: médio", 0,
                f"lucra {_pct(r)} ao ano sobre o dinheiro dos sócios (ROE): "
                "rentabilidade média"))
    margem_par = _contra_pares(c, "margem_liquida", "Margem líquida")
    if margem_par is not None:
        crits.append(margem_par)

    lucro = val_("lucro_liquido")
    if lucro is not None and lucro <= 0:
        crits.append(Criterio("Prejuízo no último exercício"
                              f"{_ref(ind('lucro_liquido'))}", -1,
                              "teve prejuízo no último ano"))
        alertas.append(Alerta("prejuízo no último exercício", False,
                              simples="a empresa teve prejuízo no último ano"))

    cresc_l = val_("crescimento_lucro")
    if cresc_l is not None:
        if cresc_l <= -20:
            crits.append(Criterio(f"Lucro caiu {_pct(-cresc_l)}"
                                  f"{_ref(ind('crescimento_lucro'))}", -1,
                                  f"o lucro caiu {_pct(-cresc_l)}"
                                  f"{_ref(ind('crescimento_lucro'))}"))
        elif cresc_l >= 10:
            crits.append(Criterio(f"Lucro cresceu {_pct(cresc_l)}"
                                  f"{_ref(ind('crescimento_lucro'))}", 1,
                                  f"o lucro cresceu {_pct(cresc_l)}"
                                  f"{_ref(ind('crescimento_lucro'))}"))

    payout = val_("payout")
    if perfil_ == FINANCEIRA:
        if payout is not None and payout > PAYOUT_ACIMA_DO_LUCRO:
            crits.append(Criterio(f"Payout de {_pct(payout)}: distribui mais "
                                  "que o lucro", -1,
                                  "paga mais dividendos do que lucra"))
        return

    roic = ind("roic")
    if roic is not None:
        r = _num(roic.valor)
        if r >= 12:
            crits.append(Criterio(f"ROIC de {_pct(r)}{_ref(roic)}: retorno "
                                  "sobre o capital alto", 1,
                                  f"cada real investido no negócio rende "
                                  f"{_pct(r)} ao ano (ROIC): bom retorno"))
        elif r < 6:
            crits.append(Criterio(f"ROIC de {_pct(r)}{_ref(roic)}: abaixo do "
                                  "custo de capital típico", -1,
                                  f"cada real investido no negócio rende só "
                                  f"{_pct(r)} ao ano (ROIC): pouco"))
    if margem_par is None:
        ml = val_("margem_liquida")
        if ml is not None and ml <= 0:
            crits.append(Criterio(f"Margem líquida de {_pct(ml)}", -1,
                                  "está vendendo com prejuízo (margem de "
                                  f"{_pct(ml)})"))

    cresc = val_("crescimento_receita")
    if cresc is not None:
        if cresc >= 5:
            crits.append(Criterio(f"Receita cresceu {_pct(cresc)}"
                                  f"{_ref(ind('crescimento_receita'))}", 1,
                                  f"as vendas cresceram {_pct(cresc)}"
                                  f"{_ref(ind('crescimento_receita'))}"))
        elif cresc < 0:
            crits.append(Criterio(f"Receita encolheu {_pct(-cresc)}"
                                  f"{_ref(ind('crescimento_receita'))}", -1,
                                  f"as vendas encolheram {_pct(-cresc)}"
                                  f"{_ref(ind('crescimento_receita'))}"))

    # O lucro vira caixa?
    fco = val_("fluxo_caixa_operacional")
    if fco is not None and lucro is not None and lucro > 0:
        conv = fco / lucro
        if fco <= 0:
            crits.append(Criterio("Caixa operacional negativo com lucro "
                                  "positivo: lucro que não vira caixa", -1,
                                  "o lucro aparece no papel, mas não está "
                                  "entrando dinheiro no caixa"))
        elif conv > 5:
            # Lucro perto de zero: a razão explode e não mede conversão.
            crits.append(Criterio("Lucro pequeno demais diante do caixa "
                                  "operacional para medir conversão", 0))
        elif conv >= 0.8:
            crits.append(Criterio(f"Caixa operacional de {_br(conv, 2)}x o "
                                  "lucro: o lucro vira caixa", 1,
                                  "o lucro está virando dinheiro de verdade "
                                  "no caixa"))
        elif conv < 0.5:
            crits.append(Criterio(f"Caixa operacional de só {_br(conv, 2)}x o "
                                  "lucro: lucro que não vira caixa", -1,
                                  "só uma parte pequena do lucro vira "
                                  "dinheiro no caixa"))
    fcl = val_("fluxo_caixa_livre")
    if fcl is not None:
        crits.append(Criterio("Fluxo de caixa livre positivo", 1,
                              "sobra dinheiro depois de pagar os "
                              "investimentos") if fcl > 0
                     else Criterio("Fluxo de caixa livre negativo: consome "
                                   "caixa", -1,
                                   "gasta mais dinheiro do que gera, "
                                   "somando os investimentos"))

    # Endividamento, com a régua do setor.
    bruto = f.indicador("divida_liquida_ebitda")
    if bruto is not None and _num(bruto.valor) is None and \
            (bruto.nota or "").startswith(ff.NOTA_EBITDA_NEGATIVO):
        crits.append(Criterio("EBITDA de 12 meses negativo: a operação não "
                              "gera caixa para servir a dívida", -1,
                              "a operação está dando prejuízo e não gera "
                              "dinheiro para pagar a dívida"))
        alertas.append(Alerta("EBITDA de 12 meses negativo: a operação não "
                              "paga a dívida", True,
                              simples="a operação da empresa está dando "
                                      "prejuízo e não gera dinheiro para "
                                      "pagar a dívida"))
    if bruto is not None and _num(bruto.valor) is None and \
            (bruto.nota or "").startswith(ff.NOTA_FONTES_DIVERGENTES):
        # Número que contradiz o balanço não elimina: avisa e pede conferência.
        alertas.append(Alerta(f"Dívida líquida/EBITDA sem leitura. "
                              f"{bruto.nota}", False,
                              simples="as fontes de dados discordam sobre o "
                                      "tamanho da dívida; vale conferir no "
                                      "balanço"))
    dl_ebitda = ind("divida_liquida_ebitda")
    if dl_ebitda is not None and perfil_ == INCORPORADORA:
        # O EBITDA da incorporadora acompanha o reconhecimento da receita
        # pela obra, e boa parte da dívida financia a produção com o
        # recebível como lastro: a razão informa, não julga.
        crits.append(Criterio(
            f"Dívida líquida/EBITDA de {_x(_num(dl_ebitda.valor))}"
            f"{_ref(dl_ebitda)}: contexto (em incorporadora o EBITDA segue a "
            "obra e a dívida financia a produção; a régua é dívida "
            "bruta/patrimônio)", 0))
    elif dl_ebitda is not None:
        x = _num(dl_ebitda.valor)
        bom, alto, critico = LIMITES_ALAVANCAGEM.get(perfil_,
                                                     LIMITES_ALAVANCAGEM[GERAL])
        regua = (" (régua de setor regulado)" if perfil_ == REGULADA else
                 " (régua de cíclica)" if perfil_ == CICLICA else "")
        setor = _SETOR_SIMPLES.get(perfil_)
        divida = (f"dívida de {_vezes(x)} o que a operação gera por ano "
                  "(dívida líquida/EBITDA)")
        if x <= 0:
            crits.append(Criterio("Caixa líquido (dívida líquida negativa)", 1,
                                  "tem mais dinheiro em caixa do que dívidas"))
        elif x <= bom:
            crits.append(Criterio(f"Dívida líquida/EBITDA de {_x(x)}"
                                  f"{_ref(dl_ebitda)}: confortável{regua}", 1,
                                  f"{divida}: confortável"))
        elif x > alto:
            crits.append(Criterio(
                f"Dívida líquida/EBITDA de {_x(x)}"
                f"{_ref(dl_ebitda)}: alta (acima de "
                f"{_x(alto)}){regua}", -1,
                f"{divida}: alta (o sinal de atenção é {_vezes(alto)})"))
            if x > critico:
                alertas.append(Alerta(
                    f"alavancagem de {_x(x)} o EBITDA, acima "
                    f"do limite de {_x(critico)}{regua}", True,
                    simples=(f"a dívida está muito alta: {_vezes(x)} o que a "
                             "operação gera por ano, acima do máximo de "
                             f"{_vezes(critico)}"
                             + (f" aceito para {setor}" if setor else ""))))
    dpl = ind("divida_bruta_patrimonio")
    if dpl is not None and teto_pl is not None and perfil_ != FINANCEIRA:
        x, (teto, origem) = _num(dpl.valor), teto_pl
        txt = f"Dívida bruta/patrimônio de {_x(x)}{_ref(dpl)}"
        frase = (f"a dívida equivale a {_vezes(x)} o patrimônio da empresa "
                 f"(o máximo para o setor é {_vezes(teto)})")
        if x > teto:
            crits.append(Criterio(f"{txt}: acima do teto de {_x(teto)} "
                                  f"({origem})", -1,
                                  f"{frase}: acima do aceitável"))
            if perfil_ == INCORPORADORA and x > FATOR_CRITICO_DIVIDA_PL * teto:
                alertas.append(Alerta(
                    f"dívida bruta de {_x(x)} o patrimônio, mais de "
                    f"{_br(FATOR_CRITICO_DIVIDA_PL, 0)} vezes o teto de "
                    f"{_x(teto)} ({origem})", True,
                    simples=(f"a dívida está muito alta: {_vezes(x)} o "
                             "patrimônio, mais que o dobro do máximo do "
                             f"setor ({_vezes(teto)})")))
        elif perfil_ == INCORPORADORA:
            crits.append(Criterio(f"{txt}: dentro do teto de {_x(teto)} "
                                  f"({origem})", 1,
                                  f"{frase}: dentro do aceitável"))
    cob = ind("cobertura_juros")
    if cob is not None:
        x = _num(cob.valor)
        if x >= 3:
            crits.append(Criterio(f"Resultado operacional cobre os juros "
                                  f"{_x(x)}", 1,
                                  "o lucro da operação paga os juros da "
                                  f"dívida com folga ({_vezes(x)})"))
        elif x < COBERTURA_JUROS[0]:
            crits.append(Criterio(f"Cobertura de juros de {_x(x)}: o resultado "
                                  "operacional mal paga os juros", -1,
                                  "o lucro da operação mal dá para pagar os "
                                  "juros da dívida"))
            if x < COBERTURA_JUROS[1]:
                alertas.append(Alerta("o resultado operacional não paga os "
                                      f"juros (cobertura de {_x(x)})", True,
                                      simples="o lucro da operação não é "
                                              "suficiente para pagar os "
                                              "juros da dívida"))

    if payout is not None and payout > PAYOUT_ACIMA_DO_LUCRO:
        if fcl is not None and fcl < 0:
            # Em setor regulado, caixa livre negativo costuma ser ciclo de
            # investimento com retorno contratado: alerta, não eliminação.
            regulada = perfil_ == REGULADA
            alertas.append(Alerta(
                f"payout de {_pct(payout)} com caixa livre negativo: "
                + ("dividendo pago com dívida durante o ciclo de investimento"
                   if regulada else "dividendo insustentável"),
                not regulada,
                simples=("paga mais dividendos do que lucra e está pegando "
                         "dívida para isso enquanto investe"
                         if regulada else
                         "paga mais dividendos do que lucra sem ter caixa "
                         "para isso: esse dividendo não se sustenta")))
        crits.append(Criterio(f"Payout de {_pct(payout)}: distribui mais que o "
                              "lucro", -1, "paga mais dividendos do que lucra"))


def _qualidade_fii(f: fnd.Fundamentos, c, crits: list[Criterio],
                   alertas: list[Alerta]) -> None:
    def val_(chave):
        i = f.indicador(chave)
        return _num(i.valor) if i is not None else None

    vac = val_("vacancia_financeira")
    rot_vac = "Vacância financeira"
    if vac is None:
        vac, rot_vac = val_("vacancia_fisica"), "Vacância física"
    if vac is not None:
        vagos = f"{_pct(vac)} dos imóveis estão vagos (vacância)"
        if vac <= 5:
            crits.append(Criterio(f"{rot_vac} de {_pct(vac)}: baixa", 1,
                                  f"{vagos}: pouco"))
        elif vac > VACANCIA_FII[0]:
            crits.append(Criterio(f"{rot_vac} de {_pct(vac)}: alta", -1,
                                  f"{vagos}: muito"))
            if vac > VACANCIA_FII[1]:
                alertas.append(Alerta(f"{rot_vac.lower()} de {_pct(vac)}",
                                      True, simples=f"{vagos}: é muito "
                                      "imóvel parado sem gerar aluguel"))
    inad = val_("inadimplencia")
    if inad is not None:
        calote = f"{_pct(inad)} dos aluguéis não estão sendo pagos (inadimplência)"
        if inad > INADIMPLENCIA_FII[0]:
            crits.append(Criterio(f"Inadimplência de {_pct(inad)}", -1,
                                  f"{calote}: alto"))
            if inad > INADIMPLENCIA_FII[1]:
                alertas.append(Alerta(f"inadimplência de {_pct(inad)}", True,
                                      simples=f"{calote}: muito alto"))
        elif inad <= 1:
            crits.append(Criterio(f"Inadimplência de {_pct(inad)}: baixa", 1,
                                  f"{calote}: quase nada"))
    alav = val_("alavancagem")
    if alav is None and c is not None:
        ln = c.linha("alavancagem")
        alav = ln.valor if ln is not None else None
    if alav is not None:
        if alav > ALAVANCAGEM_FII_ALTA:
            crits.append(Criterio(f"Alavancagem de {_pct(alav)} do patrimônio",
                                  -1, f"o fundo deve o equivalente a "
                                  f"{_pct(alav)} do patrimônio: dívida alta"))
        elif alav <= 10:
            crits.append(Criterio(f"Alavancagem de {_pct(alav)}: baixa", 1,
                                  f"o fundo deve pouco ({_pct(alav)} do "
                                  "patrimônio)"))
    wault = val_("wault")
    if wault is not None:
        crits.append(Criterio(f"WAULT de {_br(wault)} anos", 1 if wault >= 5
                              else -1 if wault < 2 else 0,
                              "os contratos de aluguel ainda duram, em "
                              f"média, {_br(wault)} anos"
                              + (": renda garantida por bastante tempo"
                                 if wault >= 5 else
                                 ": pouco tempo, há risco de renegociação"
                                 if wault < 2 else "")))
    # Dividend yield e P/VP ficam no valuation, para não contar duas vezes.
    liq = c.linha("liquidez_diaria") if c is not None else None
    if liq is not None and liq.posicao == val.ABAIXO:
        crits.append(Criterio(f"Liquidez diária abaixo da mediana de "
                              f"{_pares(liq.n_pares)}", -1,
                              "é negociado menos que os concorrentes: pode "
                              "ser mais difícil vender rápido"))


def _leitura_qualidade(crits, alertas) -> str:
    if any(a.critico for a in alertas):
        return FRAGIL
    assinados = [c.sinal for c in crits if c.sinal]
    if len(assinados) < 3:
        return INSUFICIENTE
    saldo = sum(assinados) / len(assinados)
    if saldo >= 0.4:
        return FORTE
    if saldo <= -0.2:
        return FRAGIL
    return ADEQUADA


# -- valuation -----------------------------------------------------------------------

_MENOR_E_BARATO = {"p_l", "p_vp", "ev_ebit"}

# Por qual régua o preço foi medido, para a frase simples.
NOME_SIMPLES = {
    "p_l": "pelo lucro (P/L {v})",
    "p_vp": "pelo patrimônio (P/VP {v})",
    "ev_ebit": "pelo lucro operacional (EV/EBIT {v})",
    "dividend_yield": "pelos dividendos ({v} ao ano)",
    "cap_rate": "pelo aluguel ({v} ao ano)",
}


def _valuation(v: val.Valuation, perfil_: str, crits: list[Criterio],
               alertas: list[Alerta]) -> tuple[str, str | None]:
    nota = None
    saldo, medidos = 0.0, 0
    for ln in v.linhas:
        if ln.motivo == val.NAO_SE_APLICA["patrimonio_negativo"]:
            alertas.append(Alerta("patrimônio líquido negativo", True,
                                  simples="a empresa deve mais do que tem "
                                          "(patrimônio negativo)"))
        if not ln.aplicavel or ln.atual is None:
            continue
        sinais = []
        partes = []
        leigo = []
        for pos, est, nome in ((ln.posicao_historica, ln.historico,
                                "do histórico"),
                               (ln.posicao_pares, ln.pares, "dos pares")):
            if pos not in (val.ACIMA, val.ABAIXO) or est is None:
                continue
            barato = (pos == val.ABAIXO) == (ln.chave in _MENOR_E_BARATO)
            sinais.append(1 if barato else -1)
            rel = "acima" if pos == val.ACIMA else "abaixo"
            extra = (f", percentil {ln.percentil_historico:.0f}"
                     if nome == "do histórico"
                     and ln.percentil_historico is not None else "")
            partes.append(f"{rel} da mediana {nome} "
                          f"({_fmt(est.mediana, ln.unidade)}{extra})")
            leigo.append((barato, "o normal dela" if nome == "do histórico"
                          else "as concorrentes",
                          _fmt(est.mediana, ln.unidade)))
        if not sinais:
            continue
        medidos += 1
        atual = _fmt(ln.atual, ln.unidade)
        # As duas réguas concordando valem 1; uma só, meia.
        s = (sum(sinais) / 2.0) if len(sinais) == 2 else sinais[0] / 2.0
        if ln.chave == "p_l" and s > 0 and ln.atual < 3:
            nota = ("P/L abaixo de 3x costuma vir de lucro não recorrente "
                    "(venda de ativo, crédito fiscal); não contou como barato.")
            s = 0.0
        elif ln.chave == "p_l" and perfil_ == CICLICA and s > 0:
            nota = ("P/L baixo em empresa cíclica costuma marcar lucro no pico "
                    "do ciclo; não contou como barato.")
            s = 0.0
        saldo += s
        simples = _valuation_simples(ln.chave, ln.rotulo, atual, leigo)
        if s == 0 and any(x > 0 for x in sinais) and nota:
            simples += " (aqui isso não conta como barato)"
        crits.append(Criterio(f"{ln.rotulo} de {atual}: " + " e ".join(partes),
                              0 if s == 0 else 1 if s > 0 else -1, simples))
    if medidos == 0:
        return SEM_LEITURA, nota
    media = saldo / medidos
    leitura = BARATO if media >= 0.4 else CARO if media <= -0.4 else JUSTO
    return leitura, nota


def _valuation_simples(chave: str, rotulo: str, atual: str,
                       leigo: list[tuple[bool, str, str]]) -> str:
    """"pelo lucro (P/L 8,58x): barata frente às concorrentes (10,2x), mas
    cara frente ao histórico dela (11,0x)"."""
    nome = NOME_SIMPLES.get(chave, rotulo + " {v}").format(v=atual)
    crase = {"o normal dela": "ao histórico dela",
             "as concorrentes": "às concorrentes"}

    def lado(barato: bool, itens) -> str:
        refs = " e ".join(f"{crase.get(ref, ref)} ({med})"
                          for _, ref, med in itens)
        return f"{'barata' if barato else 'cara'} frente {refs}"
    baratos = [x for x in leigo if x[0]]
    caros = [x for x in leigo if not x[0]]
    grupos = [lado(b, g) for b, g in ((True, baratos), (False, caros)) if g]
    return f"{nome}: " + ", mas ".join(grupos)


# -- mercado e notícias --------------------------------------------------------------

def _lexico(n: inf.Noticia, moeda: str) -> float | None:
    """Tom pelo léxico do app. Sem idioma detectado, tenta os dois léxicos
    e fica com o que reconhece algum termo (manchete curta engana o
    detector)."""
    from core.noticias import normalizacao, sentimento
    texto = f"{n.headline}. {n.summary or ''}"
    idioma = normalizacao.detectar_idioma(texto)
    if idioma:
        return sentimento.calcular(texto, idioma)
    preferido = "pt" if moeda == "BRL" else "en"
    for lingua in (preferido, "en" if preferido == "pt" else "pt"):
        s = sentimento.calcular(texto, lingua)
        if s is not None:
            return s
    return None


def _sentimento_medido(n: inf.Noticia, moeda: str
                       ) -> tuple[float | None, str | None, bool]:
    """(tom, método, divergência). Prefere o do provedor, que lê o texto
    inteiro; o léxico fica para quem não tem. O método diz de quem é o tom
    do provedor: ``provedor_ticker`` (medido para este ativo) ou
    ``provedor_artigo`` (a matéria inteira; arquivo sem o campo de escopo é
    anterior ao tom por ticker e cai aqui). Divergência: os dois medem e
    apontam sinais opostos além do limiar."""
    api = _num(n.sentimento_api)
    lex = _lexico(n, moeda)
    if api is not None:
        diverge = (lex is not None and abs(api) > LIMIAR_TOM
                   and abs(lex) > LIMIAR_TOM and (api > 0) != (lex > 0))
        metodo = ("provedor_ticker" if n.sentimento_escopo == "ticker"
                  else "provedor_artigo")
        return api, metodo, diverge
    if lex is not None:
        return lex, "léxico", False
    return None, None, False


def _sentimento(n: inf.Noticia, moeda: str) -> float | None:
    return _sentimento_medido(n, moeda)[0]


def _momento(c, crits: list[Criterio], alertas: list[Alerta]) -> None:
    """Retorno de 12 meses contra a mediana dos pares (diferença em p.p.)."""
    ln = c.linha("retorno_12m") if c is not None else None
    if ln is None or ln.valor is None:
        return
    r = _num(ln.valor)
    med = _num(ln.mediana_pares)
    if r is None:
        return
    if med is None or not ln.n_pares:
        crits.append(Criterio(f"Retorno de 12 meses de {_pct(r)} (sem pares "
                              "para comparar)", 0,
                              f"rendeu {_pct(r)} em 12 meses, contando os "
                              "dividendos"))
    else:
        dif = r - med
        sinal = (1 if dif >= MOMENTO_DIFERENCA_PP else
                 -1 if dif <= -MOMENTO_DIFERENCA_PP else 0)
        rel = ("acima da" if sinal > 0 else "abaixo da" if sinal < 0 else
               "em linha com a")
        compara = ("mais que" if sinal > 0 else "menos que" if sinal < 0
                   else "parecido com")
        crits.append(Criterio(
            f"Retorno de 12 meses de {_pct(r)}, {rel} mediana de "
            f"{_pares(ln.n_pares)} ({_pct(med)}; diferença de "
            f"{_br(dif)} p.p.)", sinal,
            f"rendeu {_pct(r)} em 12 meses contando os dividendos, {compara} "
            f"as concorrentes ({_pct(med)})"))
    if r <= MOMENTO_QUEDA_ALERTA:
        alertas.append(Alerta(f"preço caiu {_pct(-r)} em 12 meses (com "
                              "proventos): o mercado precifica alguma "
                              "deterioração; confirme nos fundamentos e nas "
                              "notícias", False,
                              simples=f"o preço caiu {_pct(-r)} em 12 meses: "
                              "o mercado pode estar enxergando algum problema; "
                              "vale conferir o balanço e as notícias"))


def _mercado(a: m.AnaliseAtivo, c, crits: list[Criterio],
             alertas: list[Alerta]) -> tuple[str, str | None]:
    nots = inf.Noticias.de_dict(_secao(a.noticias))
    escores = []
    metodos = {"provedor_ticker": 0, "provedor_artigo": 0, "léxico": 0,
               "categoria": 0}
    divergentes = 0
    for n in nots.itens:
        if n.categoria in CATEGORIAS_CRITICAS and any(
                t in _norm(n.headline) for t in _TERMOS_SAIDA):
            alertas.append(Alerta(f"{n.rotulo_categoria.lower()} citada no "
                                  f"noticiário ({(n.date or '')[:10]}), mas a "
                                  f"notícia fala da saída: {n.headline}",
                                  False,
                                  simples=f"o noticiário fala de "
                                  f"{n.rotulo_categoria.lower()}, mas da saída "
                                  f"dela: \"{n.headline}\""))
            crits.append(Criterio(f"{n.rotulo_categoria} em pauta, sem fato "
                                  f"novo: {n.headline}", 0))
            continue
        if n.categoria in CATEGORIAS_CRITICAS:
            alertas.append(Alerta(f"{n.rotulo_categoria.lower()} no noticiário"
                                  f" ({(n.date or '')[:10]}): {n.headline}",
                                  True, noticia=True,
                                  simples=f"saiu notícia de "
                                  f"{n.rotulo_categoria.lower()} envolvendo a "
                                  f"empresa: \"{n.headline}\""))
            crits.append(Criterio(f"{n.rotulo_categoria}: {n.headline}", -1,
                                  f"notícia de {n.rotulo_categoria.lower()}: "
                                  f"\"{n.headline}\""))
            escores.append(-1.0)
            metodos["categoria"] += 1
            continue
        s, metodo, diverge = _sentimento_medido(n, a.ativo.moeda)
        if n.categoria in CATEGORIAS_NEGATIVAS and (s is None or s > 0):
            s, metodo = -0.5, "categoria"
        if s is None:
            continue
        if metodo:
            metodos[metodo] += 1
        divergentes += diverge
        escores.append(s)
    nota = None
    if escores:
        pos = sum(1 for s in escores if s > LIMIAR_TOM)
        neg = sum(1 for s in escores if s < -LIMIAR_TOM)
        media = sum(escores) / len(escores)
        rotulos = {"provedor_ticker": "pelo provedor para o ticker",
                   "provedor_artigo": "pelo provedor para o artigo inteiro",
                   "léxico": "pelo léxico",
                   "categoria": "pela categoria do fato"}
        origem = ", ".join(f"{q} {rotulos[k]}" for k, q in metodos.items()
                           if q)
        origem = f" ({origem})" if origem else ""
        aviso = (f"; {divergentes} com provedor e léxico em sinais opostos"
                 if divergentes else "")
        crits.append(Criterio(
            f"{len(escores)} notícia(s) própria(s) com tom medido em "
            f"{nots.janela_dias or 60} dias{origem}: {pos} positiva(s), {neg} "
            f"negativa(s), tom médio {_br(media, 2)}{aviso}",
            1 if media > LIMIAR_TOM else -1 if media < -LIMIAR_TOM else 0,
            f"das {len(escores)} notícias recentes sobre a empresa, {pos} "
            f"soam positivas e {neg} negativas",
            tons=(pos, len(escores) - pos - neg, neg)))
    elif nots.itens:
        nota = "Notícias próprias sem termo que o léxico meça."
    else:
        nota = (f"Sem notícia própria nos últimos {nots.janela_dias or 60} "
                "dias.")
    setor = [s for s in (_sentimento(n, a.ativo.moeda) for n in nots.setor)
             if s is not None]
    if setor:
        ms = sum(setor) / len(setor)
        crits.append(Criterio(f"Tom do noticiário do segmento "
                              f"({len(setor)} notícia(s) de pares): "
                              f"{_br(ms, 2)}", 0))

    # Risco de mercado contra os pares.
    for chave, rotulo in (("volatilidade", "Volatilidade"),
                          ("max_drawdown", "Queda máxima")):
        ln = c.linha(chave) if c is not None else None
        if ln is None or ln.posicao not in (val.ACIMA, val.ABAIXO) \
                or ln.valor is None or ln.mediana_pares is None:
            continue
        maior = ln.posicao == val.ACIMA
        simples = (
            f"o preço sobe e desce {'mais' if maior else 'menos'} que o das "
            f"concorrentes ({_pct(abs(ln.valor))} contra "
            f"{_pct(abs(ln.mediana_pares))} ao ano de oscilação)"
            if chave == "volatilidade" else
            f"a maior queda do preço foi de {_pct(abs(ln.valor))}, "
            f"{'pior' if maior else 'menor'} que a das concorrentes "
            f"({_pct(abs(ln.mediana_pares))})")
        crits.append(Criterio(
            f"{rotulo} de {_pct(abs(ln.valor))} "
            f"{'acima' if maior else 'abaixo'} da mediana de "
            f"{_pares(ln.n_pares)} ({_pct(abs(ln.mediana_pares))})",
            -1 if maior else 1, simples))
    _momento(c, crits, alertas)

    assinados = [x.sinal for x in crits if x.sinal]
    if not assinados:
        return SEM_LEITURA, nota
    if any(s > 0 for s in assinados) and any(s < 0 for s in assinados) \
            and abs(sum(assinados)) <= 1 and len(assinados) >= 2:
        return MISTO, nota
    saldo = sum(assinados)
    return (POSITIVO if saldo > 0 else NEGATIVO if saldo < 0 else NEUTRO), nota


# -- avaliação -----------------------------------------------------------------------

def avaliar(a: m.AnaliseAtivo) -> Avaliacao:
    """Avalia o ativo em três dimensões e levanta os alertas. Puro."""
    f = fnd.Fundamentos.de_dict(_secao(a.fundamentos))
    v = val.Valuation.de_dict(_secao(a.valuation))
    dp = _secao(a.pares)
    c = prs.ComparacaoPares.de_dict(dp) if dp else None
    perfil_ = perfil(a, f, v, c)
    alertas: list[Alerta] = []

    q: list[Criterio] = []
    if perfil_ == FII:
        _qualidade_fii(f, c, q, alertas)
    elif (f.tipo or v.tipo) == fnd.ACAO:
        _qualidade_acao(f, c, perfil_, q, alertas,
                        teto_divida_patrimonio(a, f, c))
    vc: list[Criterio] = []
    leitura_v, nota_v = _valuation(v, perfil_, vc, alertas)
    mc: list[Criterio] = []
    leitura_m, nota_m = _mercado(a, c, mc, alertas)

    leitura_q = _leitura_qualidade(q, alertas)
    nota_q = None
    if leitura_q == FRAGIL and leitura_v == BARATO:
        nota_q = ("Preço baixo com qualidade frágil: pode ser armadilha de "
                  "valor, o mercado pode estar certo.")
    if leitura_q == INSUFICIENTE and not q:
        nota_q = (f.motivo or "Sem fundamentos publicados para este ativo.")
    return Avaliacao(perfil_, (
        Dimensao(QUALIDADE, leitura_q, tuple(q), nota_q),
        Dimensao(VALUATION, leitura_v, tuple(vc), nota_v),
        Dimensao(MERCADO, leitura_m, tuple(mc), nota_m),
    ), tuple(alertas))


def argumentos(av: Avaliacao, n: int = 2) -> tuple[str, ...]:
    """Uma linha por dimensão: a leitura e os critérios que a puxaram.

    Os critérios escolhidos são os do mesmo lado da leitura (os contra numa
    leitura ruim, os a favor numa boa); leitura mista mostra um de cada.
    """
    saida = []
    for d in av.dimensoes:
        if d.leitura in (INSUFICIENTE, SEM_LEITURA):
            saida.append(f"{d.rotulo}: {d.rotulo_leitura.lower()}"
                         + (f" ({d.nota})" if d.nota else ""))
            continue
        bons = [c.texto for c in d.criterios if c.sinal > 0]
        ruins = [c.texto for c in d.criterios if c.sinal < 0]
        if d.leitura in (FORTE, BARATO, POSITIVO):
            esc = bons[:n]
        elif d.leitura in (FRAGIL, CARO, NEGATIVO):
            esc = ruins[:n]
        else:
            esc = bons[:1] + ruins[:1]
        saida.append(f"{d.rotulo}: {d.rotulo_leitura.lower()}"
                     + (f" — {'; '.join(esc)}" if esc else ""))
    for al in av.alertas:
        saida.append(f"Alerta{' eliminatório' if al.critico else ''}: "
                     f"{al.texto}")
    return tuple(saida)


def texto(av: Avaliacao, ticker: str) -> str:
    """Bloco para a LLM: leituras, critérios e alertas, com a régua usada."""
    linhas = [f"[Avaliação multicritério (regras) — {ticker}]",
              f"Régua setorial: {av.rotulo_perfil}."]
    for d in av.dimensoes:
        linhas.append(f"{d.rotulo}: {d.rotulo_leitura}"
                      f" ({d.favoraveis} a favor, {d.desfavoraveis} contra)")
        for c in d.criterios:
            sinal = "+" if c.sinal > 0 else "−" if c.sinal < 0 else "·"
            linhas.append(f"  {sinal} {c.texto}")
        if d.nota:
            linhas.append(f"  nota: {d.nota}")
    for al in av.alertas:
        linhas.append(f"ALERTA{' ELIMINATÓRIO' if al.critico else ''}: "
                      f"{al.texto}")
    linhas.append(AVISO)
    return "\n".join(linhas)
