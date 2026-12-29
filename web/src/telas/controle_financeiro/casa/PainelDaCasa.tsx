import { Cartao } from "@/kit/Cartao"
import { mesAno, moedaInteira } from "@/lib/format"
import { Anel, CustoDoMes, PagoPorMes, plural, Secao } from "@/telas/investimentos/imoveis/Graficos"
import { BlocoNumero } from "@/telas/investimentos/imoveis/Numeros"
import { tempo } from "@/telas/investimentos/imoveis/PainelDoImovel"
import { DestinoDasParcelas, JurosPorAno, OQueJaFoiFeito, QuantoJaESeu, SaldoAteOFim } from "./GraficosDaCasa"
import type { Casa } from "./tipos"

function TempoQueFalta({ r }: { r: Casa["restantes"] }) {
  if (r.baixo === null) return <BlocoNumero n={r} />
  if (r.baixo === 0) return <BlocoNumero n={r} valor="Quitada" />
  return (
    <BlocoNumero n={r} valor={tempo(r.baixo)}
                 legenda={`${plural(r.baixo, "parcela", "parcelas")}${r.fim === null ? "" : ` · última em ${mesAno(r.fim)}`}`} />
  )
}

/** O anel e os quatro números que respondem como o financiamento anda. */
function Resumo({ casa }: { casa: Casa }) {
  const { restantes: r, saldo, custo, custo_partes, abatido, financiado } = casa
  const anel = r.pagas !== null && r.total !== null
  return (
    <Cartao>
      <div className={`grid items-center gap-6 ${anel ? "md:grid-cols-[14rem_1fr]" : ""}`}>
        {anel && <Anel pagas={r.pagas!} total={r.total!} />}
        <div className="grid items-start gap-x-6 gap-y-5 sm:grid-cols-2">
          <BlocoNumero n={saldo} legenda={financiado.baixo === null ? undefined : `De ${moedaInteira(financiado.baixo)} financiados`} />
          <TempoQueFalta r={r} />
          <BlocoNumero n={custo} legenda={custo_partes.map((p) => p.nome).join(" + ") || undefined} />
          <BlocoNumero n={abatido} legenda={abatido.pct === null ? undefined : `${Math.floor(abatido.pct)}% do valor financiado`} />
        </div>
      </div>
    </Cartao>
  )
}

/** Gráfico sem dado não aparece: o número no alto diz o que falta. */
export function PainelDaCasa({ casa }: { casa: Casa }) {
  return (
    <div className="grid gap-5">
      <Resumo casa={casa} />
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <SaldoAteOFim saldos={casa.saldos} />
        <DestinoDasParcelas parcelas={casa.parcelas} aviso={casa.aviso_parcelas} />
        <OQueJaFoiFeito feito={casa.ja_feito} />
        <JurosPorAno anos={casa.por_ano} />
        <CustoDoMes imovel={casa} />
        <PagoPorMes pagos={casa.pagos} />
        <QuantoJaESeu valor={casa.valor} partes={casa.partes} />
      </div>
      {casa.lembretes.length > 0 && (
        <Secao titulo="Para conferir">
          <Cartao><ul className="list-disc pl-5 text-sm">{casa.lembretes.map((l) => <li key={l}>{l}</li>)}</ul></Cartao>
        </Secao>
      )}
    </div>
  )
}
