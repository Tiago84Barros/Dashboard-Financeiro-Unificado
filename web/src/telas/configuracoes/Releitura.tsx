import { type ReactNode, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { Carregando } from "@/kit/CarregaDados"
import { classeBotao, estiloBotao } from "./estilos"

/**
 * Como `CarregaDados`, mas uma releitura (nova `versao`) segue mostrando a
 * leitura anterior até a nova chegar: o resultado de uma ação, ao lado do
 * botão, não some no "Carregando…".
 */
export function Releitura<T>({ buscar, versao, discreto, children }: {
  buscar: () => Promise<T>; versao: number; discreto?: boolean; children: (dados: T) => ReactNode
}) {
  const { estado, recarregar } = useDados(buscar, String(versao))
  const [ultima, setUltima] = useState<T | null>(null)
  // Guarda a última leitura boa (ajuste de estado no render, sem efeito).
  if (estado.tipo === "ok" && ultima !== estado.dados) setUltima(estado.dados)
  if (estado.tipo === "ok") return <>{children(estado.dados)}</>
  if (estado.tipo === "carregando") {
    return ultima !== null ? <>{children(ultima)}</> : <Carregando discreto={discreto} />
  }
  return (
    <div role="alert" style={{ color: "var(--cor-negativo)" }}>
      <p>Não foi possível carregar: {estado.mensagem}</p>
      <button type="button" onClick={recarregar} className={`mt-2 ${classeBotao}`} style={estiloBotao}>Tentar de novo</button>
    </div>
  )
}
