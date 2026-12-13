/** Leitura de arquivo no navegador para as importações de Configurações. */
import type { ArquivoLido } from "./api"

/** Lê o arquivo escolhido e devolve o nome e o conteúdo em base64 (sem o prefixo `data:`). */
export function lerArquivo(arquivo: File): Promise<ArquivoLido> {
  return new Promise((resolver, falhar) => {
    const leitor = new FileReader()
    leitor.onload = () => {
      const url = String(leitor.result ?? "")
      resolver({ nome: arquivo.name, conteudo: url.slice(url.indexOf(",") + 1) })
    }
    leitor.onerror = () => falhar(new Error("Não foi possível ler o arquivo escolhido."))
    leitor.readAsDataURL(arquivo)
  })
}

/** Megabytes inteiros para o recado de limite ("5 MB"). */
export const emMb = (bytes: number) => `${Math.round(bytes / (1024 * 1024))} MB`
