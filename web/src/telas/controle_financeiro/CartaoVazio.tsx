import { Button } from "@/components/ui/button"
import { useRota } from "@/lib/rota"
import { CHAVES_FILTROS_CARTAO } from "./cartaoParams"

function Caixa({ titulo, texto, children }: { titulo: string; texto: string; children?: React.ReactNode }) {
  return (
    <div role="status" className="rounded-lg border border-dashed px-4 py-8 text-center" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <p className="text-sm font-semibold">{titulo}</p>
      <p className="mt-1 text-sm" style={{ color: "var(--texto-suave)" }}>{texto}</p>
      {children}
    </div>
  )
}

/** Nenhuma fatura importada: não há o que filtrar, então a tela só diz como importar. */
export function CartaoSemFatura() {
  return (
    <Caixa titulo="Nenhuma fatura importada"
           texto="Importe uma fatura em Configurações > Fatura do Cartão para visualizar os indicadores e gráficos do cartão." />
  )
}

/** Filtros sem resultado: mensagem e um atalho para limpar só os filtros do cartão (o mês do topo e a aba ficam). */
export function CartaoSemResultado() {
  const { mudarParams } = useRota()
  return (
    <Caixa titulo="Nada com estes filtros" texto="Nenhum lançamento encontrado para os filtros selecionados.">
      <Button type="button" variant="outline" size="sm" className="mt-3"
              onClick={() => mudarParams(Object.fromEntries(CHAVES_FILTROS_CARTAO.map((f) => [f, null])))}>
        Limpar filtros
      </Button>
    </Caixa>
  )
}
