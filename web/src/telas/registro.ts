import type { ComponentType } from "react"
import { TelaDashboardGeral } from "@/telas/dashboard_geral/Tela"
import { TelaControleCnpj } from "@/telas/controle_cnpj/Tela"
import { TelaInvestimentos } from "@/telas/investimentos/Tela"
import { TelaControleFinanceiro } from "@/telas/controle_financeiro/Tela"
import { TelaPortfolioGlobal } from "@/telas/portfolio_global/Tela"
import { TelaEmpresasAmericanas } from "@/telas/empresas_americanas/Tela"
import { TelaEmpresasB3 } from "@/telas/empresas_b3/Tela"
import { TelaFiis } from "@/telas/fiis/Tela"
import { TelaConfiguracoes } from "@/telas/configuracoes/Tela"

export interface TelaDef { id: string; rotulo: string; Componente: ComponentType | null }

// Mesmos ids, rótulos (com emoji) e ordem de app.py::_ROTAS; o teste
// tests/test_web_rotas_espelham_app.py barra qualquer divergência.
// Componente nulo = tela ainda não migrada (a casca mostra "em breve").
// Se o teste acusar diferença só no ⚙️, copie o rótulo de app.py byte a byte (tem U+FE0F).
// As três abas de ⚙️ Configurações (Mapa do App, Documentação, Grau de Confiança) descrevem o app oficial,
// que segue sendo o Streamlit enquanto esta casca roda só em 127.0.0.1. Uma tela migrada aqui é um recorte
// só leitura da tela Streamlit, que continua inteira; as abas passam a descrever o web na etapa que desliga o
// Streamlit, não a cada tela migrada.
export const TELAS: TelaDef[] = [
  { id: "dashboard_geral", rotulo: "📊 Dashboard Geral", Componente: TelaDashboardGeral },
  { id: "controle_financeiro", rotulo: "💰 Controle Financeiro", Componente: TelaControleFinanceiro },
  { id: "controle_cnpj", rotulo: "💼 Controle CNPJ", Componente: TelaControleCnpj },
  { id: "investimentos", rotulo: "📈 Investimentos", Componente: TelaInvestimentos },
  { id: "empresas_b3", rotulo: "🏢 Empresas B3", Componente: TelaEmpresasB3 },
  { id: "empresas_americanas", rotulo: "🌎 Empresas Americanas", Componente: TelaEmpresasAmericanas },
  { id: "fiis", rotulo: "🏬 Seleção de FIIs", Componente: TelaFiis },
  { id: "portfolio_global", rotulo: "🌐 Portfólio Global", Componente: TelaPortfolioGlobal },
  { id: "configuracoes", rotulo: "⚙️ Configurações", Componente: TelaConfiguracoes },
]

export const TELA_PADRAO = TELAS[0].id
