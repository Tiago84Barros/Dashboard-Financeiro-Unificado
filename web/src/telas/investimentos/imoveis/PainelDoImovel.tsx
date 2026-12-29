import { Cartao } from "@/kit/Cartao"
import { mesAno, moedaInteira } from "@/lib/format"
import { ListaDeAnuncios } from "./Anuncios"
import { Anel, CustoDoMes, DinheiroDaDivida, PagoPorMes, ParcelasPorAno, plural, SaldoNoTempo, Secao, SeVender } from "./Graficos"
import { BlocoNumero } from "./Numeros"
import type { Imovel, Quitacao } from "./tipos"

export function tempo(meses: number): string {
  const anos = Math.floor(meses / 12)
  const resto = meses % 12
  return [anos > 0 && plural(anos, "ano", "anos"), (resto > 0 || anos === 0) && plural(resto, "mês", "meses")]
    .filter(Boolean).join(" e ")
}

function TempoQueFalta({ q }: { q: Quitacao }) {
  if (q.quitada) return <BlocoNumero n={q} valor="Quitada" />
  if (q.baixo === null) return <BlocoNumero n={q} />
  return (
    <BlocoNumero n={q} valor={tempo(q.baixo)}
                 legenda={`${plural(q.baixo, "parcela", "parcelas")}${q.fim === null ? "" : ` · última em ${mesAno(q.fim)}`}`} />
  )
}

/** O anel e os quatro números que respondem quase tudo. */
function Resumo({ imovel }: { imovel: Imovel }) {
  const { quitacao: q, saldo, custo, custo_partes, liquido } = imovel
  const desconto = saldo.detalhes[0]?.baixo ?? null
  const anel = q && !q.quitada && q.pagas !== null && q.total !== null
  return (
    <Cartao>
      <div className={`grid items-center gap-6 ${anel ? "md:grid-cols-[14rem_1fr]" : ""}`}>
        {anel && <Anel pagas={q.pagas!} total={q.total!} />}
        <div className="grid items-start gap-x-6 gap-y-5 sm:grid-cols-2">
          <BlocoNumero n={saldo} legenda={saldo.baixo && desconto !== null ? `${moedaInteira(desconto)} com desconto para quitar` : undefined} />
          {q && <TempoQueFalta q={q} />}
          <BlocoNumero n={custo} legenda={custo_partes.map((p) => p.nome).join(" + ") || undefined} />
          <BlocoNumero n={liquido} titulo="Sobra, se vender hoje" legenda="Estimativa, depois da dívida e da taxa de venda" />
        </div>
      </div>
    </Cartao>
  )
}

/** Os números e gráficos de um imóvel. Gráfico sem dado não aparece: o número no alto diz o que falta. */
export function PainelDoImovel({ imovel }: { imovel: Imovel }) {
  return (
    <div className="grid gap-5">
      <Resumo imovel={imovel} />
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <DinheiroDaDivida imovel={imovel} />
        <CustoDoMes imovel={imovel} />
        <SaldoNoTempo saldos={imovel.saldos} quitacao={imovel.quitacao} />
        <ParcelasPorAno anos={imovel.por_ano} quitacao={imovel.quitacao} />
        <SeVender imovel={imovel} />
        <PagoPorMes pagos={imovel.pagos} />
      </div>
      {imovel.anuncios && (
        <Secao titulo="Lotes parecidos à venda: preço pedido por m²"><ListaDeAnuncios anuncios={imovel.anuncios} /></Secao>
      )}
    </div>
  )
}
