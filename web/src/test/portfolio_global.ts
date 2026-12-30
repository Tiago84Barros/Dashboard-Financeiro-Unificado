import type { EditorAlocacaoPayload } from "@/telas/portfolio_global/editorAlocacaoApi"

const textos = {
  renda_fixa: "Renda fixa (% do patrimônio)", ajuda_renda_fixa: "Ajuda da renda fixa (teste).",
  total: "Patrimônio total em R$ (opcional)", ajuda_total: "Ajuda do total (teste).", botao: "Salvar alocação",
}

/** Editor da alocação-alvo sem nada salvo (dados sintéticos). */
export const editorAlocacaoVazio: EditorAlocacaoPayload = {
  titulo: "⚖️ Alocação-alvo por classe",
  classes: [{ id: "b3", rotulo: "Empresas B3", valor: 0 }, { id: "fii", rotulo: "FIIs", valor: 0 },
            { id: "us", rotulo: "Empresas EUA", valor: 0 }],
  estudo: { botao: "Usar a divisão do estudo (teste)", texto: "Texto do estudo (teste).",
            classes: { b3: 30, fii: 20, us: 40 }, renda_fixa: 10 },
  renda_fixa: 0, total: 0, salva: false, textos, limites: { peso: 100, renda_fixa: 99 },
}

/** Editor com uma alocação salva (dados sintéticos). */
export const editorAlocacaoSalvo: EditorAlocacaoPayload = {
  ...editorAlocacaoVazio,
  classes: [{ id: "b3", rotulo: "Empresas B3", valor: 50 }, { id: "fii", rotulo: "FIIs", valor: 30 },
            { id: "us", rotulo: "Empresas EUA", valor: 20 }],
  renda_fixa: 10, total: 100000, salva: true,
}
