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

/** A gravação devolve também o resumo da carteira salva já relido. */
export interface RespostaSalvarUS { id: string; mensagem: string; carteira_salva: string | null }

/** 💾 Salvar como carteira padrão (EUA): os controles da execução, como texto, e o id que o
 *  Rodar devolveu. A API grava o resultado que ela mesma guardou daquela execução e recusa se
 *  ele foi trocado por outro cálculo; nada da carteira sai daqui. */
export const salvarCarteiraPadraoUS = (controles: Record<string, string>, execucao: string) =>
  postarJson<RespostaSalvarUS>(`${BASE}/us/salvar`, { controles, execucao })

/** 💾 Salvar os três fundos de índice do estudo: a composição é fixa e mora na API. */
export const salvarCarteiraEstudoUS = () =>
  postarJson<RespostaSalvarUS>(`${BASE}/us/salvar-estudo`, {})

export interface RespostaSalvarFII { id: string; mensagem: string }

/** 💾 Salvar carteira-modelo (FIIs, os três modos): o id que a montagem devolveu em
 *  `gravacao` e a caixa de ciência dos motivos de publicação. A API grava a carteira que ela
 *  mesma guardou daquela montagem; nada da carteira sai daqui. */
export const salvarCarteiraPadraoFII = (execucao: string, ciente: boolean) =>
  postarJson<RespostaSalvarFII>(`${BASE}/fii/salvar`, { execucao, ciente })

/** 💾 Salvar portfólio padrão (B3, rota de valor): só o id que a geração devolveu em
 *  `rota_valor.salvar`. A API grava a carteira que ela mesma guardou daquela geração e recusa a
 *  inviável ou com limites relaxados; nada da carteira sai daqui. */
export const salvarCarteiraPadraoB3 = (execucao: string) =>
  postarJson<RespostaRestaurar>(`${BASE}/b3/salvar`, { execucao })

/** Muda quando a releitura traz outra lista: a escolha e a confirmação voltam ao início. */
export const chaveDoHistorico = (d: HistoricoCarteiraPayload) => d.versoes.map((v) => v.id).join(",")
