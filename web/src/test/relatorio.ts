import type { RelatorioAnalista } from "@/kit/RelatorioAnalista"

// Dados 100% sintéticos (repositório público): ticker, nome e números inventados.
export const relatorioFixture: RelatorioAnalista = {
  ticker: "AAAA3", nome: "EMPRESA TESTE",
  limite: "REDUZIR", rotulo_limite: "Reduzir", simbolo: "▼", tom: "alerta",
  frase: "Leitura sintética do portão.", motivo: "Valuation caro contra o próprio histórico.",
  leituras: [
    { dimensao: "Valuation", leitura: "Caro", simbolo: "▼", tom: "negativo", favoraveis: 1, desfavoraveis: 3, nota: null },
    { dimensao: "Qualidade", leitura: "Forte", simbolo: "▲", tom: "positivo", favoraveis: 4, desfavoraveis: 0,
      nota: "Margem estável." },
  ],
  tese: ["Margem acima dos pares."], riscos: [], contexto: ["Setor teste em alta."],
  faixas: [{ rotulo: "P/L", atual: "12,0x", intervalo: "8,0x a 10,0x", preco_min: "R$ 8,00", preco_max: "R$ 10,00",
             premissa: "Lucro dos últimos 12 meses constante." }],
  leitura_faixas: "Preço acima da faixa histórica.",
  gatilhos: [{ indicador: "ROE", atual: "9,0%", regra: "ROE abaixo de 10%", simbolo: "⚠", estado: "Acionado",
               tom: "alerta" }],
  tom_gatilhos: "alerta",
  noticias: [], aviso: "Relatório por regras fixas, sem IA. Não é recomendação.",
  vazio_lista: "Nenhum ponto apurado nos dados de hoje.",
  vazio_gatilhos: "Nenhum gatilho conferido com os dados de hoje.",
}
