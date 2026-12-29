import type { BarraFaixa } from "@/kit/GraficoBarrasFaixa"
import type { MarcoTempo, PontoTempo, SerieTempo } from "@/kit/GraficoLinhasTempo"
import type { Tom } from "@/types"

// Espelha api/investimentos_payload.py. Só números e textos crus: sem regra financeira no front.
export type FormatoKpi = "moeda" | "moeda_sinal" | "percentual" | "inteiro" | "cambio" | "milhares" | "pct_aa"
export interface KpiInvest { id: string; titulo: string; valor: number | null; formato: FormatoKpi; detalhe: string; tom: Tom }
export interface Selo { rotulo: string; tom: Tom | null }
export interface AbaInvest {
  id: string; rotulo: string; disponivel: boolean
  /** Só a aba "analise": as sete subabas do Streamlit e a nota das que ainda estão lá. */
  subabas?: AbaInvest[]; nota_subaba?: string
}
export interface BaseInvest {
  meta: { referencia: string | null; cotacoes: string; fonte_rotulo: string; fonte_tom: Tom }
  selos: Selo[]; abas: AbaInvest[]; avisos: string[]
}
export interface ItemEstado { tipo: "positivo" | "info" | "alerta" | "negativo"; titulo: string; texto: string }
export interface PontoSnapshot { rotulo: string; mercado: number; investido: number | null; proventos: number | null }
export interface PontoFluxo { rotulo: string; valor: number }
export type Evolucao =
  | { tipo: "snapshots"; nota: string; serie: PontoSnapshot[] }
  | { tipo: "fluxo"; nota: string; serie: PontoFluxo[] }
  | { tipo: "vazio"; nota: string; serie: [] }
export interface Acao { tag: string; titulo: string; texto: string; tom: Tom }
export interface DashboardInvest {
  kpis: KpiInvest[]
  estado: { itens: ItemEstado[]; aviso: string | null }
  evolucao: Evolucao
  radar: { eixos: { rotulo: string; nota: number }[]; legenda: string }
  acoes: Acao[]
  distribuicao: { nome: string; valor: number; cor: string | null }[]
  avisos: string[]
}

// ── Etapa 4b ──
export interface MacroInvest { titulo: string; subtitulo: string; kpis: KpiInvest[]; fontes: string; avisos: string[] }
export interface FatorDep { fator: string; exposicao: number; faixa: string; tom: Tom; texto: string }
export interface LinhaAtivoMacro {
  ticker: string | null; ativo: string; rotulo: string; classe: string | null
  peso: number; sensibilidade: number; contribuicao: number; tom: Tom
}
export interface AtivosMacro {
  titulo: string; subtitulo: string; fatores: string[]; fator_padrao: string
  por_fator: Record<string, { total: number; explicacao: string; linhas: LinhaAtivoMacro[] }>
  nota: string; ajuda: { peso: string; sensibilidade: string; contribuicao: string }
}
export interface DependenciasInvest {
  titulo: string; subtitulo: string
  fatores: FatorDep[]; soma: number; explicacao: string | null; alerta: string | null
  leitura: FatorDep[]; legenda_faixas: { rotulo: string; tom: Tom }[]
  como_calcula: string | null; dica_grafico: string; vazio: string | null
  ativos: AtivosMacro | null; avisos: string[]
}

// ── Etapa 4c ──
export interface ParCorrelacao { par: string; correlacao: number; observacoes: number | null; intervalo: string; leitura: string }
export interface GrupoCorrelacao { id: string; rotulo: string; pares: ParCorrelacao[] }
export interface CorrelacaoDados {
  icone: string; titulo: string; subtitulo: string
  matriz: { ativos: string[]; valores: (number | null)[][] } | null
  escala: { claro: [number, string][]; escuro: [number, string][] }
  kpis: Omit<KpiInvest, "formato">[]; detalhe_ic: string | null
  relacoes: string; grupos: GrupoCorrelacao[]
  ajuda_intervalo: string; legenda_intervalo: string; legenda_janela: string | null; metodologia: string | null
  avisos: string[]; vazio: string | null; indisponivel: string | null
}

// ── Etapa 4d ──
export interface AvisoHist { codigo: string; texto: string; legenda: string | null }
export interface ParcelaGanho { id: string; titulo: string; valor: number | null; detalhe: string; tom: Tom }
export interface PosicaoAnterior {
  titulo: string; explicacao: string
  pendentes: { ativo: string; quantidade: number; valor: number; primeira_venda: string | null }[]
  nota_pendentes: string
  declarados: { ativo: string; quantidade: number; custo_total: number; nota: string | null }[]
}
export interface EvolucaoHist {
  vazio: string | null
  cartoes: KpiInvest[]
  parcelas: { parcelas: ParcelaGanho[]; legenda: string; metodologia: { texto: string; codigo: string } } | null
  periodos: Record<string, PontoSnapshot[]>
  procedencia: { texto: string; codigo: string } | null
  legenda_crescimento: string
  avisos: AvisoHist[]
  posicao_anterior: PosicaoAnterior | null
}
export interface ResumoProventos {
  serie: { rotulo: string; total: number }[]
  media: number | null; rotulo_media: string | null
  total: number; resumo: string; legenda_media: string
}
export interface BasePorAtivo {
  vazio: string | null; ordem: string[]; cores: Record<string, string>; anos: number[]
  situacoes: string[]; carteira_indisponivel: boolean; opcoes: Record<string, string[]>
}
export interface HistoricoInvest {
  evolucao: EvolucaoHist
  proventos: { mensal: ResumoProventos | null; anual: ResumoProventos | null; vazio: string }
  por_ativo_base: BasePorAtivo
  avisos: string[]
}
export interface FiltrosProventosAtivo { situacao: string; periodo: string; agrup: string; ativos: string[] | null }
export interface ProventosAtivo {
  situacao: string; periodo: string; agrup: string; ativos: string[]
  aviso: { codigo: string; texto: string | null; legenda: string | null } | null; vazio: string | null
  periodos: string[]
  series: { ticker: string; cor: string; valores: number[] }[]
  ranking: { ativo: string; total: number; pct: number; media: number; rentabilidade: number | null; pagos: string }[]
  rotulo_media: string; rotulo_rentabilidade: string; legenda: string; avisos: string[]
}

/** Bloco fora do ar: a API manda o texto do Streamlit e os avisos da causa. */
export interface BlocoIndisponivel { disponivel: false; texto: string; avisos: string[] }

// ── Etapa 4e1 (api/investimentos_payload.py::montar_analise_visao_geral e montar_analise_stress) ──
/** KPI com o valor já formatado pela API. */
export interface KpiTexto { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }
/** Cartão de classe: `cor` é a da própria classe (vira borda esquerda). */
export interface CartaoClasse extends KpiTexto { cor: string }
export interface LinhaDestaque { nome: string; valor: string; selo: string; tom: Tom }
/** Linha de Concentração: `largura` em % (0–100); `cor` só nas de classe. */
export interface BarraClasse { nome: string; cor?: string; pct_texto: string; tom: Tom; largura: number; rodape: string }
export type ChaveDestaque = "valorizacao" | "queda" | "peso"
export interface VisaoGeralInvest {
  kpis: KpiTexto[]
  info_cotacoes: string | null
  classes: CartaoClasse[]
  tem_posicoes: boolean
  info_sem_posicoes: string | null
  destaques: Record<ChaveDestaque, LinhaDestaque[]> | null
  titulos_destaques: Record<ChaveDestaque, string>
  alertas_concentracao: { rotulo: string; texto: string }[]
  distribuicao: { nome: string; valor: number; cor: string | null }[]
  top15: BarraFaixa[]
  concentracao_classe: BarraClasse[]
  concentracao_setor: BarraClasse[]
  vazios: { alocacao: string; posicoes: string; setor: string }
  avisos: string[]; detalhes: string[]
}

/** Trecho da frase do pior cenário: `forte` vira negrito; com `tom`, ganha a cor dele. */
export interface ParteBanner { texto: string; forte: boolean; tom: Tom | null }
/** Linha das tabelas do Stress (chaves de `_linha_stress`). Números crus; `null` = sem valor. */
export interface LinhaStress {
  indexador?: string; classe?: string; cenario?: string; periodo?: string
  valor_hoje?: number | null; valor_pos?: number | null; queda?: number | null; perda?: number | null
  contribuicao?: number | null; recuperacao?: number | null; duration_anos?: number | null
}
export interface StressDisponivel {
  disponivel: true
  banner: { rotulo: string; partes: ParteBanner[] }
  kpis: KpiTexto[]
  titulo_grafico: string; titulo_eixo: string
  barras: BarraFaixa[]
  notas_em_curso: string[]
  indexador: { titulo: string; linhas: LinhaStress[] } | null
  classes: { titulo: string; legenda: string; linhas: LinhaStress[] } | null
  titulo_cenarios: string
  cenarios: LinhaStress[]
  titulo_como: string; como_calcula: string[]
  ajudas: { queda_classe: string; contribuicao: string; recuperacao: string }
  avisos: string[]; detalhes: string[]
}
export type StressInvest = StressDisponivel | BlocoIndisponivel

// ── Desempenho por Categoria (Análise › Visão Geral) ──
export interface PeriodoCategoria { chave: string; rotulo: string }
export interface CartaoCategoria {
  pos: number; nome: string; cor: string; retorno: number; retorno_texto: string; tom: Tom; meta: string
  sparkline: { pontos: [number, number][]; zero_y: number | null }
}
export interface LinhaMetodologia { categoria: string; retorno: string; inicio: string; cobertos: string; moeda: string; fonte: string }
/** Subabas de classe da Análise que mostram a oscilação recortada (`CATEGORIAS_DA_SUBABA`). */
export type SubabaClasse = "acoes" | "fiis" | "tesouro" | "exterior"
export interface DesempenhoInvest {
  periodos: PeriodoCategoria[]; periodo: string; titulo: string; subtitulo: string
  tem_series: boolean; vazio: string
  cartoes: CartaoCategoria[]; series: SerieTempo[]; pontos: PontoTempo[]; eventos: MarcoTempo[]
  eventos_titulo: string; eventos_nota: string; rodape: string
  metodologia: { titulo: string; colunas: string[]; linhas: LinhaMetodologia[]; caption: string }
  avisos: string[]
}

// ── Posições da Carteira (Análise › Visão Geral) ──
export interface ColunaPosicoes { rotulo: string; alinhamento: "l" | "r" | "c"; dica: string }
export interface LinhaPosicao {
  ticker: string; tag: string | null; nome: string | null
  total_investido: number | null; quantidade_texto: string; dividendos_12m: number | null
  preco_medio: number | null; preco_medio_usd: number | null
  valor_mercado: number | null; rentab_pct: number | null
  /** Seta, texto e tom da rentabilidade, prontos (o front só desenha); os três são null sem rentabilidade. */
  rentab_seta: string | null; rentab_texto: string | null; rentab_tom: "positivo" | "negativo" | null
  pct_patrimonio: number | null; largura_peso: number | null; pct_setor: number | null; setor: string
  aporte_texto: string | null; aporte_nota: string | null; corretoras: string[]
}
export interface GrupoPosicoes {
  grupo: string; cor: string; icone: string; rotulo_n: string
  total_investido: number | null; dividendos_12m: number | null; valor_mercado: number | null; pct_patrimonio: number | null
  linhas: LinhaPosicao[]
}
export interface TabelaPosicoes {
  titulo: string; n_ativos: number; n_tipos: number; rotulo_tipos: string
  colunas: ColunaPosicoes[]; grupos: GrupoPosicoes[]
  total: { n: number; rotulo: string; total_investido: number | null; dividendos_12m: number | null; valor_mercado: number | null; pct_patrimonio: number | null }
  rodape: [string, string][]; aviso_ausentes: string | null
  /** Frase do rodapé quando falta fonte: [trecho em negrito, texto que segue]; null sem ausência. */
  aviso_ausentes_texto: [string, string] | null
}
export type TomCard = "positivo" | "negativo" | "neutro" | "alerta" | "invest" | "suave" | "sem_base" | "muted"
export interface MetricaCard { rotulo: string; valor: string; tom: TomCard; eh_cotacao: boolean; resumo: boolean }
export interface CardAtivo {
  ticker: string; nome_curto: string; iniciais: string; classe: string; cor: string
  metricas: MetricaCard[]; cotacao: { icone: string; rotulo: string; ponto_tom: TomCard }; logo: string
}
export interface ClasseCards {
  cabecalho: {
    nome: string; cor: string; n: number; rotulo_n: string; valor_mercado: number | null; valor_mercado_texto: string
    pct_carteira: number | null; pct_texto: string; retorno_pct: number | null; retorno_texto: string; seta: string; tom: TomCard
  }
  cards: CardAtivo[]
}
export interface PosicoesInvest {
  tem_posicoes: boolean; tabela: TabelaPosicoes | null; classes: ClasseCards[]; avisos: string[]; detalhes: string[]
}

// ── Etapa 4e3a: Análise › Exterior ──
export interface KpiTexto { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }
export interface CardMedia { chave: string; rotulo: string; valor: string }
export interface GradeMedias { titulo: string; sub: string; cards: CardMedia[]; info: string | null }
export interface ValuationsClasse { titulo: string; disponivel: boolean; info: string | null; grades: GradeMedias[]; legenda: string | null; colunas: number }
export interface LinhaConfronto { ticker: string; subtitulo: string; nota: string; badge: string; tom: Tom; extras: string[] }
export interface ConfrontoUniverso { titulo: string; estado: "erro" | "vazio" | "ok"; mensagem: string | null; linhas: LinhaConfronto[]; rodape: string | null }
export type AnaliseExteriorPayload =
  | { tem_posicoes: false; mensagem: string; avisos: string[]; detalhes: string[] }
  | { tem_posicoes: true; titulo: string; subtitulo: string; kpis: KpiTexto[]; titulo_posicoes: string; cards: CardAtivo[];
      valuations: ValuationsClasse | null; confronto: ConfrontoUniverso | null; avisos: string[]; detalhes: string[] }

/** Análise › Tesouro (4e3b-1): textos e números já formatados no Python. */
export interface CelulaTitulo { rotulo: string; valor: string; tom: Tom | null }
export interface CardTitulo {
  ticker: string; titulo: string; sub: string; retorno: string; tom: Tom
  celulas: CelulaTitulo[]; suficiencia: { icone: string; label: string; msg: string }
}
export interface CardMediaTesouro { titulo: string; valor: string; detalhe: string; tom: Tom }
export interface CardConjuntura { rotulo: string; valor: string; ano: string }
export interface AnoConjuntura { ano: number | string; selic: number | null; ipca: number | null; juros_real_ex_ante: number | null; cambio: number | null }
export interface TesouroSemMarcacao {
  titulo: string; subtitulo: string; kpis: KpiTexto[]; alerta: string
  titulo_cards: string; cards: CardTitulo[]; nota_cards: string
}
export interface ConjunturaTesouro { titulo: string; erro: string | null; cards: CardConjuntura[]; anos: AnoConjuntura[]; nota: string | null }
/** Painel "levar até o vencimento × vender antes" (4e3b-2): tudo pronto no Python. */
export type VereditoVenda = "LEVAR" | "VENDER" | "SEM_RESPOSTA"
export interface ChipEstado { tom: "primario" | "alerta" | "sutil" | "info"; antes: string; negrito: string; depois: string }
export interface KpiVenda { rotulo: string; valor: string; nota: string }
export interface CardVenda {
  titulo: string; vencimento: string; veredito: VereditoVenda; icone: string; selo: string; motivo: string
  celulas: KpiVenda[]
}
export interface BarraVenda { nome: string; investido: number | null; liquido_hoje: number | null; liquido_vencimento: number | null; texto_vencimento: string }
export interface PontoValor { data: string; valor: number }
export interface GraficoTitulo {
  rotulo: string; nome: string; prazo: string; titulo_reais: string; titulo_oscilacao: string | null
  mercado: PontoValor[]; curva: PontoValor[]; trajetoria: PontoValor[]
  final: { data: string; valor: number; texto: string } | null
  oscilacao: { data: string; pct: number }[]
}
export interface PainelVenda {
  titulo: string; subtitulo: string; chips: ChipEstado[]
  hero: { veredito: VereditoVenda; pergunta: string; manchete: string; frase: string; kpis: KpiVenda[] }
  titulo_cards: string; cards: CardVenda[]; barras: BarraVenda[]
  graficos: { titulo: string; nota: string; pergunta: string; destaque: number; frase_destaque: string; itens: GraficoTitulo[] } | null
}
export type AnaliseTesouroPayload =
  | { tem_titulos: false; mensagem: string; avisos: string[]; detalhes: string[] }
  | { tem_titulos: true; painel_venda: boolean; painel: PainelVenda | null; pobre: TesouroSemMarcacao | null
      medias: { titulo: string; nota: string; cards: CardMediaTesouro[]; composicao: string | null }
      conjuntura: ConjunturaTesouro | null; avisos: string[]; detalhes: string[] }

// ── Etapa 4e4: Análise › Ações, FIIs e Alertas ──
/** Tom de uma linha do card de fundamentos (`core.investimentos_fundamentos_tela`). */
export type TomFundamento = "neutro" | "positivo" | "negativo" | "atencao"
export type CorChip = "green" | "red" | "yellow" | "blue"
export interface LinhaFundamento { chave: string; valor: string; tom: TomFundamento }
export interface CardFundamentos {
  ticker: string; nome: string; logo_url: string; preco_texto: string
  variacao: { tom: TomFundamento; texto: string }
  /** Preço atual sobre o preço médio de compra; "—" quando o custo não é conhecido. */
  variacao_custo: { tom: TomFundamento; texto: string }
  chips: { texto: string; cor: CorChip }[]
  secoes: { titulo: string; linhas: LinhaFundamento[] }[]
}
export type AnaliseClassePayload =
  | { tem_posicoes: false; mensagem: string; avisos: string[]; detalhes: string[] }
  | { tem_posicoes: true; cards: CardFundamentos[]; valuations: ValuationsClasse | null
      confronto: ConfrontoUniverso | null; avisos: string[]; detalhes: string[] }
export type NivelAlerta = "red" | "yellow" | "green" | "blue"
export interface AlertaCarteira { nivel: NivelAlerta; classe_rotulo: string; rotulo: string; mensagem: string }
export interface CardValuationPortfolio { chave: string; rotulo: string; valor: string; sub: string; aplicavel: boolean }
export interface ValuationPortfolioPayload {
  titulo: string; aplicavel: boolean; info: string | null; cards: CardValuationPortfolio[]; legenda: string | null
  avisos: string[]; detalhes: string[]
}
export interface AnaliseAlertasPayload {
  alertas: AlertaCarteira[]; titulos_nivel: Record<NivelAlerta, string>; mensagem_vazia: string
  cobertura_completa: boolean
  avisos: string[]; detalhes: string[]
}

// ── Etapa 4f: Imposto de Renda (`core.ir_renda_variavel_tela`) ──
export type BlocoFichaIR =
  | { tipo: "legenda" | "texto" | "subtitulo"; texto: string }
  | { tipo: "lista"; itens: string[] }
  | { tipo: "tabela"; colunas: string[]; linhas: Record<string, string>[]; larga: string | null }
export interface DeclaracaoIR {
  titulo: string; subtitulo: string; aviso_falha: string | null
  abas: { id: string; rotulo: string; blocos: BlocoFichaIR[] }[]
  rodape: string[]
}
export type ValorIR = number | string | null
export interface TabelaValoresIR { colunas: string[]; linhas: Record<string, ValorIR>[]; colunas_moeda: string[] }
export interface ApuracaoIR extends TabelaValoresIR {
  titulo: string; subtitulo: string; vazio: string | null
  resumo: (TabelaValoresIR & { titulo: string }) | null
  regras_titulo: string; regras: string
}
export interface CardIR {
  id: string; titulo: string; valor: string; detalhe: string; ajuda: string | null
  tom: "positivo" | "negativo" | "neutro"
}
export interface TelaIR {
  info: string | null; vazio: string | null; cards: CardIR[]
  declaracao: DeclaracaoIR | null; apuracao: ApuracaoIR | null
}
export interface ImpostoRendaPayload {
  titulo: string; subtitulo: string; info: string | null
  anos: { valor: string; rotulo: string }[]; ano: string | null
  tela: TelaIR | null; avisos: string[]; detalhes: string[]
}

// ── Etapa 4g1: Inteligência dos Ativos, página resumida (`core.inteligencia_ativos_tela`) ──
export type TomIA = "bom" | "normal" | "atencao" | "ruim" | "mudo"
export interface PontoMetricaIA { ticker: string; texto: string; posicao: number; eh_ativo: boolean }
export interface MetricaIA {
  rotulo: string; o_que_mede: string | null; leitura: string; texto_ativo: string; posicao: string
  referencia: string | null; pontos: PontoMetricaIA[]; mediana_pos: number | null
  tipico: string | null; pares: string | null
}
export interface ManchetIA { meta: string; titulo: string; url: string | null }
export type BlocoIA =
  | { tipo: "titulo" | "nota" | "vazio"; texto: string }
  | { tipo: "paragrafos"; itens: string[]; lead: boolean }
  | { tipo: "lista"; itens: string[] }
  | { tipo: "pesos"; itens: { rotulo: string | null; texto: string }[] }
  | { tipo: "leituras"; itens: { rotulo: string; leitura: string; tom: TomIA; frases: string[] }[] }
  | { tipo: "alertas"; itens: { rotulo: string | null; texto: string; critico: boolean }[] }
  | { tipo: "dimensoes"; itens: { rotulo: string; leitura: string; tom: TomIA; contagem: string | null
                                  criterios: { sinal: string; tom: TomIA; texto: string }[] }[] }
  | { tipo: "trocas"; itens: { ticker: string; nome: string | null; apresentacao: string; vantagens: string[]
                               desvantagens: string[]; conclusao: string }[] }
  | { tipo: "legenda"; itens: { ticker: string; nome: string | null; ativo: boolean }[]; tipico: string | null }
  | { tipo: "metricas"; comparar: boolean; itens: MetricaIA[] }
  | { tipo: "rotulados"; itens: { rotulo: string; texto: string; extra: string | null }[] }
  | { tipo: "manchetes"; itens: ManchetIA[] }
  | { tipo: "documentos"; itens: { meta: string; titulo: string; frases: string[] }[] }
  | { tipo: "macro"; itens: { rotulo: string; tendencia: string | null; valor: string; destaque?: DestaqueIA | null; porque: string | null
                              divergente: string | null }[] }
  | { tipo: "cenario"; itens: { rotulo: string; o_que_e: string | null; valor: string | null; destaque?: DestaqueIA | null
                                tendencia: string | null; seta: string | null }[] }
/** O número principal de uma variável da economia e com o que ele se compara. */
export interface DestaqueIA { valor: string; compara: string | null }
export type IdCartaoIA = "explicacao" | "conferir" | "trocas" | "pares" | "papel" | "noticias" | "relatorios" | "macro"
export interface CartaoIA { aviso: boolean; blocos: BlocoIA[]; id?: IdCartaoIA }
// Os números dos gráficos (`core.inteligencia_ativos_visual`); dado ausente vem null ou fora da lista.
export interface MedidaIA { valor: number; texto: string }
export interface ComparaIA { chave: string; rotulo: string; ativo: MedidaIA; historico: MedidaIA | null; pares: MedidaIA | null }
export interface SaudeIA extends MedidaIA { chave: string; rotulo: string; referencia: string | null }
export interface DimensaoVisualIA {
  chave: string; rotulo: string; leitura: string; tom: TomIA; sem_dado: boolean; favor: number; contra: number
}
export interface VisualAtivoIA {
  peso: number | null; ideal: number | null; limite: number | null; certeza: number | null
  porque: string[]; pratica: string[]; dimensoes: DimensaoVisualIA[]
  saude: SaudeIA[]; preco: ComparaIA[]; mercado: ComparaIA[]
  noticias: { positivas: number; neutras: number; negativas: number } | null
}
export interface LinhaPanoramaIA {
  chave: string; rotulo: string; peso: number; peso_texto: string; reserva: number | null; reserva_texto: string | null
  alvo: number | null; alvo_texto: string | null
}
export interface PecaPosicaoIA { rotulo: string; valor: string; detalhe: string; acao: boolean }
export interface AtivoIA {
  ticker: string; nome: string | null; rotulo: string; decisao: string; decisao_rotulo: string
  posicao: PecaPosicaoIA[]; visual: VisualAtivoIA; cartoes: CartaoIA[]; tecnico: CartaoIA[]
}
export interface TituloGrupoIA {
  ticker: string; nome: string | null; peso: string; valor: string; parte: number | null; parte_texto: string | null
}
export interface GrupoIA {
  chave: string; rotulo: string; icone: string; valor: string; peso: string; meta: string | null
  lista: boolean; titulos: TituloGrupoIA[]; vazio: string | null; ativos: AtivoIA[]
}
export interface OnboardingIA {
  kicker: string; titulo: string; paragrafos: string[]; onde: string; para_liberar: string
  checklist: { rotulo: string; feito: boolean }[]; liberado: string; pct: number; progresso: string
}
export interface InteligenciaPayload {
  titulo: string; nota: string; liberada: boolean; info: string | null
  onboarding: OnboardingIA | null
  resumida: { cenario: CartaoIA; panorama: LinhaPanoramaIA[]; grupos: GrupoIA[] } | null
  visao_geral: VisaoGeralIA | null
  confronto: ConfrontoIA | null
  detalhada: AnaliseDetalhadaIA | null
  avisos: string[]; detalhes: string[]
}

// ── Etapa 4g2: Sua carteira × Portfólio Global (`core.inteligencia_ativos_tela.confronto`) ──
export type TomConfrontoIA = TomIA | "info"
export interface ChipIA { rotulo: string; tom: TomConfrontoIA }
export interface QualidadeIA { rotulo: string; nota: string | null; tom: TomConfrontoIA }
export interface KpiConfrontoIA {
  rotulo: string; qualidade: QualidadeIA | null; valor: string | null; sub: string; tom: TomConfrontoIA
}
export interface ItemConfrontoIA {
  ticker: string; entra: string | null; nome: string | null; chip: ChipIA; pesos: string | null
  texto: string; motivos: string[]
}
export interface SecaoConfrontoIA {
  titulo: string; aberta: boolean; vazio: string | null; itens: ItemConfrontoIA[]
  subtitulo: string | null; itens_extra: ItemConfrontoIA[]; notas: string[]
}
export interface ConfrontoIA {
  titulo_secao: string; titulo: string; disponivel: boolean; texto?: string
  kpis?: KpiConfrontoIA[]; nota_qualidade?: string
  qualidade_por_classe?: { rotulo: string; carteira: QualidadeIA; modelo: QualidadeIA }[]
  distribuicao?: { rotulo: string; valores: { real: number | null; modelo: number | null; estrategia: number | null }; real: string; modelo: string; estrategia: string; diferenca: string
                   acentuada: boolean }[]
  leituras?: { rotulo?: string; chip: ChipIA; texto: string }[]
  avisos?: string[]; nota_base?: string; secoes?: SecaoConfrontoIA[]
}

// ── Etapa 4g2: 📊 Visão geral da carteira (`core.inteligencia_ativos_tela.visao_geral`) ──
export interface TextoTomIA { tom: TomConfrontoIA; texto: string }
export interface ResumoCarteiraIA {
  titulo: string
  kpis: { rotulo: string; valor: string; detalhe: string }[]
  alocacao: {
    linhas: { rotulo: string; atual: string; alvo: string; desvio: string; tom: TomConfrontoIA }[]
    fora: string | null; vazio: string | null
  }
  concentracoes: { dimensao: string; chave: string; peso: string; base: string }[]
  concentracoes_vazio: string | null
  objetivo: string; estrategia: string; horizonte: string; perfil: string
  cenario: { texto: string; tom: TomConfrontoIA; revisao: string | null }
  alertas: TextoTomIA[]; alertas_vazio: string | null
  eventos: { data: string; ticker: string; rotulo: string }[]; eventos_vazio: string | null
  revisao: { ticker: string; rotulo: string; tom: TomConfrontoIA; motivo: string | null }[]
  revisao_vazio: string | null
  comparacao: string[]
}
export interface PremissaIA {
  titulo: string
  grade: { rotulo: string; valor: string }[]
  classes: { rotulo: string; atual: string; alvo: string }[]
  fora: string | null
}
export interface CalculosIA {
  titulo: string
  alertas: TextoTomIA[]; alertas_vazio: string | null
  alocacao: { rotulo: string; atual: string; alvo: string; faixa: string; diferenca: string
              overweight: string; underweight: string; status: string; tom: TomConfrontoIA }[]
  concentracao: { rotulo: string; valor: string; detalhe: string }[]
}
export interface LinhaCarteiraIA {
  ativo: string; papel: string; peso: string; classe_vs_alvo: string; acao: string; tom: TomConfrontoIA
}
export interface VisaoGeralIA {
  titulo: string; resumo: ResumoCarteiraIA; premissa: PremissaIA
  calculos: CalculosIA | null; tabela: LinhaCarteiraIA[]
}

// ── Etapa 4g3: 🔎 Análise detalhada por ativo (`core.inteligencia_ativos_detalhe`) ──
export interface CelulaIA {
  texto: string; tom: TomConfrontoIA; forte: boolean; url: string | null
  sub: string | null; sub_url: string | null; span: number
}
export type BlocoDetalheIA =
  | BlocoIA
  | { tipo: "grade"; itens: { rotulo: string; valor: string }[] }
  | { tipo: "subtitulo"; texto: string }
  | { tipo: "frases"; itens: string[] }
  | { tipo: "tabela"; cabecalho: string[]; linhas: CelulaIA[][] }
  | { tipo: "pares"; itens: { ticker: string; nome: string | null; motivo: string }[] }
  | { tipo: "citacoes"; itens: { texto: string; fonte: string }[] }
  | { tipo: "gatilhos"; itens: { marca: string; tom: TomConfrontoIA; texto: string }[] }
  | { tipo: "destaque"; texto: string; tom: TomConfrontoIA }
export interface EtapaIA {
  numero: number; titulo: string; pendente: boolean; tom: TomConfrontoIA | null; blocos: BlocoDetalheIA[]
}
export interface QuestaoIA { pergunta: string; resposta: string; disponivel: boolean }
export interface ConfrontoAtivoIA { titulo: string; item: ItemConfrontoIA }
/** 4g4: Portfolio Fit pelas regras da política (sem LLM). */
export interface FitRegrasIA {
  titulo: string; sub: string; rotulo: string; tom: TomConfrontoIA
  bloqueios: string[]; a_favor: string[]; contra: string[]; vazio: string
}
export interface AvisoCenarioIA { frase: string; motivos: string[]; nota: string }
export interface AtivoDetalhadoIA {
  ticker: string; rotulo: string; questoes: QuestaoIA[]; etapas: EtapaIA[]; corte: number
  relatorios_ia: boolean; relatorios_versao: string | null; referencia: { titulo: string; blocos: BlocoDetalheIA[] }
  divergencia: ConfrontoAtivoIA | null; substituicao: ConfrontoAtivoIA | null
  fit_regras: FitRegrasIA | null
  /** 4g6: versão do contexto do Portfolio Fit; null quando não há leitura por LLM a pedir. */
  fit_versao: string | null
  avisos: string[]; detalhes: string[]
}
/** 4g5: botão do resumo dos relatórios por IA (a LLM roda só quando o usuário pede). */
export interface BotaoRelatoriosIA {
  titulo: string; botao: string; botao_de_novo: string; espera: string; disponivel: boolean; indisponivel: string
  /** Só na leitura de Portfolio Fit: o dado pode ir a uma IA gratuita. */
  aviso_ia?: string | null
}
/** 4g5: o cartão do resumo, pronto da API (core.inteligencia_ativos_detalhe.resumo_relatorios). */
export interface ResumoRelatoriosIA {
  titulo: string; tom: TomConfrontoIA; rejeitado: boolean; sintese: string | null
  grupos: { tema: string; rotulo: string; itens: string[] }[]
  atencao: string[]; lacunas: string[]; validacao: string | null; rodape: string | null; detalhes: string[]
}
/** 4g6: a leitura de Portfolio Fit por LLM, pronta da API (core.inteligencia_ativos_detalhe.leitura_fit). */
export interface LeituraFitIA {
  titulo: string; rejeitado: boolean; aviso_cenario: AvisoCenarioIA | null; detalhes: string[]
  dimensoes: {
    titulo: string; sub: string
    itens: { rotulo: string; nivel: string; tom: TomConfrontoIA; fato: string; interpretacao: string }[]
  } | null
  conclusoes: { titulo: string; sub: string; colunas: string[]; linhas: string[][]; vazio: string } | null
  leitura: {
    titulo: string; tese: string; acao: string; papeis: string[]
    textos: { titulo: string; texto: string; mudo: boolean }[]
    listas: { titulo: string; tom: TomConfrontoIA; itens: string[] }[]
    vazio: string
  } | null
  validacao: {
    titulo: string; rotulo: string; tom: TomConfrontoIA; destaque: boolean
    divergencia: { titulo: string; texto: string; mudo: boolean } | null
    numeros_sem_ancora: { titulo: string; itens: string[] } | null
  }
}
export interface AnaliseDetalhadaIA {
  titulo: string; relatorios_ia: BotaoRelatoriosIA; fit_ia: BotaoRelatoriosIA
  aviso_cenario: AvisoCenarioIA | null; ativos: AtivoDetalhadoIA[]
}

export interface LinhaProventoRico {
  id: string; data: string; ticker: string; nome: string; tipo: string
  quantidade: number | null; total: number; situacao: string
}
export interface ProventosRicoPayload {
  subtitulo: string; vazio: string | null
  resumo: { total: number; total_mes: number; pagamentos: number; ativos: number; incluidos: number; desde: string; atualizado_em: string | null } | null
  mensal: { rotulo: string; total: number }[]
  linhas: LinhaProventoRico[]
}
