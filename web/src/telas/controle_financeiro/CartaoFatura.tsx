import { Cartao as Bloco } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { KpiCard } from "@/kit/KpiCard"
import { moeda, percentual, valido } from "@/lib/format"
import type { Cartao, CategoriaCartao, ComparativoCartao, CompromissoCartao } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const
type Kpis = NonNullable<Cartao["kpis"]>

/** Gastar mais que a base pesa contra (vermelho); gastar menos, a favor (verde). */
const corDaDiferenca = (pct: number): string =>
  pct > 0 ? "var(--cor-negativo)" : pct < 0 ? "var(--cor-positivo)" : "var(--texto-suave)"

function Selo({ pct, texto }: { pct: number; texto: string }) {
  const seta = pct > 0 ? "▲" : pct < 0 ? "▼" : "="
  return (
    <span data-sinal={pct > 0 ? "alta" : pct < 0 ? "baixa" : "igual"}
          className="rounded-full border px-2.5 py-0.5 text-xs font-medium"
          style={{ color: corDaDiferenca(pct), borderColor: corDaDiferenca(pct) }}>
      {seta} {percentual(Math.abs(pct))} {texto}
    </span>
  )
}

function SeloAusente({ texto }: { texto: string }) {
  return <span className="rounded-full border px-2.5 py-0.5 text-xs" style={{ ...mudo, borderColor: "var(--borda)" }}>{texto}</span>
}

function Comparacoes({ c }: { c: ComparativoCartao }) {
  const anterior = c.variacao_anterior_pct
  const media = c.dif_media_pct
  return (
    <div aria-label="Comparação com meses anteriores" className="flex flex-wrap gap-2">
      {valido(anterior)
        ? <Selo pct={anterior} texto={anterior >= 0 ? `sobre ${c.anterior_rotulo}` : `abaixo de ${c.anterior_rotulo}`} />
        : <SeloAusente texto={c.anterior === null ? `Sem fatura de ${c.anterior_rotulo} para comparar` : `Sem compras em ${c.anterior_rotulo} para comparar`} />}
      {valido(media)
        ? <Selo pct={media} texto={media >= 0 ? `acima da média de ${c.janela} meses` : `abaixo da média de ${c.janela} meses`} />
        : <SeloAusente texto={c.media === null ? `Sem faturas nos ${c.janela} meses anteriores para a média` : `Sem compras nos ${c.janela} meses anteriores para comparar com a média`} />}
    </div>
  )
}

/** Topo da aba: o total de compras do mês, como ele se compara aos meses anteriores e de onde ele vem. */
export function CartaoCabecalho({ kpis, comparativo }: { kpis: Kpis; comparativo: ComparativoCartao | null }) {
  const titulo = comparativo ? `Compras reais da fatura de ${comparativo.rotulo}` : "Compras reais no filtro"
  return (
    <section aria-label="Fatura em foco" className="entrada grid gap-4 rounded-lg border p-4"
             style={{ background: "var(--cartao)", borderColor: "var(--borda)" }}>
      <div className="grid gap-2">
        <p className="text-sm" style={mudo}>{titulo}</p>
        <p className="text-3xl font-semibold tabular-nums">{moeda(kpis.total_compras.valor)}</p>
        <p className="text-xs" style={mudo}>
          Total líquido da fatura: {moeda(kpis.total_liquido.valor)} ({kpis.total_liquido.descricao})
        </p>
        {comparativo && <Comparacoes c={comparativo} />}
        {comparativo && valido(comparativo.media) && (
          <p className="text-xs" style={mudo}>
            Média: {moeda(comparativo.media)} por fatura, em {comparativo.meses_media} fatura(s) importada(s) dos {comparativo.janela} meses anteriores.
          </p>
        )}
      </div>
      <div role="group" aria-label="De onde vem a fatura" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {comparativo ? (
          <>
            <KpiCard id="compras-novas" titulo="Compras do mês" valor={moeda(comparativo.compras_novas)}
                     detalhe="À vista e primeiras parcelas." tom="info" />
            <KpiCard id="parcelas-antigas" titulo="Parcelas de compras antigas" valor={moeda(comparativo.parcelas_antigas)}
                     detalhe="Parcela 2 em diante de compras feitas antes." tom="alerta" />
          </>
        ) : (
          <KpiCard id="parceladas" titulo="Compras parceladas" valor={moeda(kpis.parceladas.valor)}
                   detalhe={kpis.parceladas.descricao} tom={kpis.parceladas.tom} />
        )}
        <KpiCard id="tarifas" titulo="Tarifas e encargos" valor={moeda(kpis.tarifas.valor)}
                 detalhe={kpis.tarifas.descricao} tom={kpis.tarifas.tom} />
        <KpiCard id="estornos" titulo="Estornos" valor={moeda(kpis.estornos.valor)}
                 detalhe={kpis.estornos.descricao} tom={kpis.estornos.tom} />
      </div>
    </section>
  )
}

const VISIVEIS = 5

function LinhaCategoria({ c, escala }: { c: CategoriaCartao; escala: number }) {
  const largura = valido(c.total) && escala > 0 ? Math.max(0, (c.total / escala) * 100) : 0
  const marca = valido(c.media_12m) && escala > 0 ? (c.media_12m / escala) * 100 : null
  return (
    <li className="grid grid-cols-[minmax(7rem,10rem)_1fr_auto_4.5rem] items-center gap-3 text-sm">
      <span className="truncate" title={c.categoria}>{c.categoria}</span>
      <span className="relative h-3 rounded" style={{ background: "var(--borda)" }} aria-hidden="true">
        <span className="absolute inset-y-0 left-0 rounded" style={{ width: `${largura}%`, background: "var(--cor-info)" }} />
        {marca !== null && (
          <span data-marca-media className="absolute -inset-y-1 w-0.5" style={{ left: `${marca}%`, background: "var(--cor-alerta)" }} />
        )}
      </span>
      <span className="text-right tabular-nums">
        {moeda(c.total)}
        <span className="ml-1 text-xs" style={mudo}>({percentual(c.pct)})</span>
      </span>
      <span className="text-right text-xs tabular-nums"
            style={{ color: valido(c.dif_pct) ? corDaDiferenca(c.dif_pct) : "var(--texto-suave)" }}>
        {valido(c.dif_pct) ? percentual(c.dif_pct, true) : "—"}
      </span>
    </li>
  )
}

/** Categorias do mês: barra do valor, traço da média de 12 meses e a diferença. As 5 maiores à vista. */
export function CartaoCategorias({ categorias }: { categorias: CategoriaCartao[] }) {
  if (categorias.length === 0) return <p className="text-sm" style={mudo}>Sem compras reais no filtro atual.</p>
  const escala = Math.max(0, ...categorias.flatMap((c) => [c.total, c.media_12m].filter(valido)))
  const visiveis = categorias.slice(0, VISIVEIS)
  const resto = categorias.slice(VISIVEIS)
  const temMedia = categorias.some((c) => valido(c.media_12m))
  return (
    <div className="grid gap-3">
      <ul aria-label="Categorias da fatura" className="grid gap-2">
        {visiveis.map((c) => <LinhaCategoria key={c.categoria} c={c} escala={escala} />)}
      </ul>
      {resto.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm" style={mudo}>Outras ({resto.length})</summary>
          <ul aria-label="Outras categorias" className="mt-2 grid gap-2">
            {resto.map((c) => <LinhaCategoria key={c.categoria} c={c} escala={escala} />)}
          </ul>
        </details>
      )}
      <p className="text-xs" style={mudo}>
        {temMedia
          ? "Barra azul: este mês (entre parênteses, a fatia das compras). Traço amarelo: média dos últimos 12 meses. Última coluna: diferença para a média."
          : "Barra azul: este mês (entre parênteses, a fatia das compras). Escolha um mês para comparar com a média dos últimos 12 meses."}
      </p>
    </div>
  )
}

/** Parcelas que já vão cair nas próximas faturas: barras da projeção e o total pendente. */
export function CartaoComprometido({ projecao, compromisso }: {
  projecao: Cartao["parcelas"]["projecao"]; compromisso: CompromissoCartao | null
}) {
  return (
    <Bloco titulo="O que já está comprometido">
      {projecao.length === 0
        ? <p className="text-sm" style={mudo}>Não há parcelas futuras a projetar no filtro atual.</p>
        : <GraficoBarras rotulo="Projeção de faturas futuras" dados={projecao.map((p) => ({ mes: p.mes, valor: p.valor }))} categoria="mes"
                         series={[{ chave: "valor", nome: "Valor projetado", cor: "var(--cor-alerta)" }]} altura={220} />}
      {compromisso && compromisso.compras > 0 && (
        <p className="mt-2 text-xs" style={mudo}>
          Parcelas que já vão cair nas próximas faturas. Total pendente: {moeda(compromisso.pendente)} em {compromisso.compras} compra(s).
        </p>
      )}
    </Bloco>
  )
}
