import { buscarJson, postarJson } from "@/lib/api"

// Histórico, restauração e gravação da carteira-modelo (api/carteira_padrao.py). A API lista as
// versões arquivadas e restaura com as mesmas funções do Streamlit (core.*_portfolio_model);
// rótulos, textos e o log do portão já chegam prontos. Nenhuma regra mora aqui.

export type ClasseCarteira = "b3" | "fii" | "us"

export interface PortaoDaVersao {
  titulo: string
  aberto: boolean
  nota: string | null
  legenda: string | null
  linhas: { tipo: string; texto: string }[]
}

export interface VersaoArquivada { id: string; rotulo: string; portao: PortaoDaVersao | null }

export interface HistoricoCarteiraPayload {
  titulo: string
  versoes: VersaoArquivada[]
  textos: { versao: string; confirmar: string; botao: string }
}

export interface RespostaRestaurar { id: string; mensagem: string }

const BASE = "/api/configuracoes/carteira-padrao"

export const buscarHistoricoCarteira = (classe: ClasseCarteira) =>
  buscarJson<HistoricoCarteiraPayload>(`${BASE}/${classe}/versoes`)
export const restaurarVersaoCarteira = (classe: ClasseCarteira, model_id: string) =>
  postarJson<RespostaRestaurar>(`${BASE}/${classe}/restaurar`, { model_id, confirmar: true })

/** 💾 Salvar como carteira padrão (EUA): os controles da execução, como texto. A API
 *  grava o resultado que ela mesma guardou do Rodar; nada da carteira sai daqui. */
export const salvarCarteiraPadraoUS = (controles: Record<string, string>) =>
  postarJson<RespostaRestaurar>(`${BASE}/us/salvar`, { controles })

/** Muda quando a releitura traz outra lista: a escolha e a confirmação voltam ao início. */
export const chaveDoHistorico = (d: HistoricoCarteiraPayload) => d.versoes.map((v) => v.id).join(",")
