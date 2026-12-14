import { useState } from "react"
import { moeda } from "@/lib/format"
import type { TomGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"

/** Avisa a tela que algo foi gravado (ela relê os dados e mostra `msg`). */
export type AoGravar = (msg: string, tom: TomGravacao) => void

/**
 * Recarga depois de gravar: `versao` entra na chave do CarregaDados da tela, e o recado fica fora
 * dele (o formulário some durante a releitura e levaria a mensagem junto).
 */
export function useRecarga(aoGravarFora?: () => void) {
  const [versao, setVersao] = useState(0)
  const [recado, setRecado] = useState<{ tom: TomGravacao; texto: string } | null>(null)
  const aoGravar: AoGravar = (texto, tom) => {
    setRecado({ tom, texto })
    setVersao((v) => v + 1)
    aoGravarFora?.()
  }
  return { versao, recado, aoGravar }
}

/** Recusa de valor antes de ir à API (a API recusa de novo). */
export function erroDoValor(valor: number | null, maximo: number): string | null {
  if (valor === null || valor <= 0) return "Informe um valor maior que zero."
  if (valor > maximo) return `Valor acima do teto de ${moeda(maximo)}: confira a digitação.`
  return null
}

export const SEM_CATEGORIA = ""
