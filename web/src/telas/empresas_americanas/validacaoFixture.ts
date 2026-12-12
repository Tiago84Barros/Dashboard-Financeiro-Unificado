import type { CartaoValidacao, ValidacaoHistorica } from "./tipos"

// Dados 100% sintéticos (repositório público): rótulos e números inventados.
const cartao = (rotulo: string, valor: string, extra: Partial<CartaoValidacao> = {}): CartaoValidacao =>
  ({ rotulo, valor, ajuda: null, delta: null, ...extra })

export const validacaoSintetica = (sobre: Partial<ValidacaoHistorica> = {}): ValidacaoHistorica => ({
  titulo: "Teste histórico sintético",
  legenda: "Legenda **do teste**.",
  controles: {
    top_n: { rotulo: "Top N por período", min: 5, max: 40, padrao: 20, valor: 20 },
    ponderacao: { rotulo: "Ponderação", valor: "score", opcoes: [{ valor: "score", rotulo: "Por score" }, { valor: "equal", rotulo: "Pesos iguais" }] },
    benchmark: { rotulo: "Índice de comparação", valor: "LIDER", opcoes: ["LIDER", "COADJUVANTE"] },
  },
  vazio: null,
  rank_ic: { titulo: "Rank-IC sintético", legenda: "Legenda do IC.", cartoes: [cartao("IC médio", "0,05", { ajuda: "Ajuda do IC" }), cartao("Períodos", "12")],
             leitura: "Leitura do IC.", escala: "Escala do IC." },
  liquido: { ok: true, aviso: null, titulo: "Líquido em reais", cartoes: [cartao("Retorno líquido", "10,00%", { delta: "+1,00 p.p." })],
             cartoes_indice: [cartao("Índice líquido", "8,00%")], legenda: "Legenda do líquido." },
  bruto: { titulo: "Bruto em dólar", legenda: "Legenda do bruto.", cartoes: [cartao("Retorno bruto", "12,00%"), cartao("Drawdown", "-5,00%")] },
  benchmark: { modo: "indice", titulo: "Contra o índice", cartoes: [cartao("Excesso", "+2,00 p.p.")], detalhe: "Detalhe do índice.", aviso: null, legenda: null },
  alerta: "Alerta de concentração sintético.",
  curva: {
    series: [
      { nome: "Estratégia", cor: "#4C78A8", traco: "solid", largura: 3, visivel: true },
      { nome: "LIDER", cor: "#E45756", traco: "dash", largura: 2, visivel: true },
      { nome: "Pesos iguais", cor: "#9CA3AF", traco: "dot", largura: 2, visivel: false },
    ],
    pontos: [
      { data: "2020-01-31", valores: { "Estratégia": 1, LIDER: 1, "Pesos iguais": 1 } },
      { data: "2020-06-30", valores: { "Estratégia": 1.1, LIDER: 1.05, "Pesos iguais": null } },
      { data: "2020-12-31", valores: { "Estratégia": 1.2, LIDER: 1.1, "Pesos iguais": 1.15 } },
    ],
    legenda: "Legenda da curva.",
    detalhe: "Detalhe da janela.",
  },
  avisos: ["Aviso sintético da validação."],
  detalhes: ["Detalhe sintético da validação."],
  ...sobre,
})
