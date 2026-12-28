import type { ReactNode } from "react"
import { Cartao } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { areaM2, dataCompleta, mesAno, moeda, moedaInteira } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import { CartaoNumero } from "./Numeros"
import type { Anuncio, Anuncios, ChaveParte, Imovel, Pagos, Papel, Parte, Preco, Quitacao } from "./tipos"

/** A cor segue o assunto, não a posição: a dívida é azul e a sobra é verde em toda a aba. */
const COR_PARTE: Record<ChaveParte, string> = {
  divida: "var(--cat-1)", taxa: "var(--cat-2)", liquido: "var(--cat-4)",
  coberto: "var(--cat-1)", descoberto: "var(--cor-negativo)",
  patrimonio: "var(--cat-4)", custo: "var(--cat-2)",
}
const COR_PAPEL: Record<Papel, string> = {
  parcela: "var(--cat-1)", condominio: "var(--cat-3)", iptu: "var(--cat-2)", manutencao: "var(--cat-5)",
}

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`

function tempo(meses: number): string {
  const anos = Math.floor(meses / 12)
  const resto = meses % 12
  return [anos > 0 && plural(anos, "ano", "anos"), (resto > 0 || anos === 0) && plural(resto, "mês", "meses")]
    .filter(Boolean).join(" e ")
}

function Barra({ rotulo, partes, largura = 100 }: { rotulo: string; partes: Parte[]; largura?: number }) {
  return (
    <>
      <div style={{ width: `${largura}%` }}>
        <div role="img" aria-label={`${rotulo}: ${partes.map((p) => `${p.rotulo}, ${moeda(p.valor)}`).join("; ")}`}
             className="flex h-6 gap-0.5 overflow-hidden rounded-md">
          {partes.map((p) => (
            <div key={p.chave} className="min-w-1" title={`${p.rotulo}: ${moeda(p.valor)}`}
                 style={{ width: `${p.pct}%`, background: COR_PARTE[p.chave] }} />
          ))}
        </div>
      </div>
      <div aria-hidden className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {partes.map((p) => (
          <span key={p.chave}>
            <span className="mr-1.5 inline-block size-2 rounded-sm" style={{ background: COR_PARTE[p.chave] }} />
            <span style={estiloSuave}>{p.rotulo}</span> <span className="tabular-nums">{moeda(p.valor)}</span>
          </span>
        ))}
      </div>
    </>
  )
}

function CartaoPrecos({ precos }: { precos: Preco[] }) {
  return (
    <Cartao titulo="De cada preço de venda, quanto sobra?">
      <div className="grid gap-5">
        {precos.map((p, i) => {
          const ponta = precos.length === 1 ? "No valor de mercado" : i === 0 ? "No valor mais baixo" : "No valor mais alto"
          return (
            <div key={p.preco}>
              <div className="mb-1 text-sm">
                <span style={estiloSuave}>{ponta}:</span> <strong className="tabular-nums">{moeda(p.preco)}</strong>
              </div>
              <Barra rotulo={ponta} partes={p.partes} largura={p.largura} />
            </div>
          )
        })}
      </div>
    </Cartao>
  )
}

function Tabela({ colunas, linhas }: { colunas: string[]; linhas: string[][] }) {
  return (
    <details className="mt-3 text-xs">
      <summary className="cursor-pointer" style={estiloSuave}>Ver em números</summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full tabular-nums">
          <thead>
            <tr>{colunas.map((c, i) => <th key={c} scope="col" className={`py-1 pr-3 font-medium ${i ? "text-right" : "text-left"}`} style={estiloSuave}>{c}</th>)}</tr>
          </thead>
          <tbody>
            {linhas.map((l) => (
              <tr key={l[0]} className="border-t" style={{ borderColor: "var(--borda)" }}>
                {l.map((v, i) => <td key={colunas[i]} className={`whitespace-nowrap py-1 pr-3 ${i ? "text-right" : ""}`}>{v}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function CartaoQuitacao({ q }: { q: Quitacao }) {
  const valor = q.quitada ? "Quitada" : q.baixo === null ? undefined : tempo(q.baixo)
  return (
    <CartaoNumero n={q} valor={valor}>
      {!q.quitada && q.baixo !== null && (
        <p className="mt-1 text-sm">
          {plural(q.baixo, "parcela", "parcelas")}{q.fim !== null && ` · última em ${mesAno(q.fim)}`}
        </p>
      )}
    </CartaoNumero>
  )
}

function Progresso({ pagas, total }: { pagas: number; total: number }) {
  const texto = `${pagas} de ${total} parcelas pagas`
  return (
    <div className="mb-4">
      <div className="mb-1 text-sm">{texto}</div>
      <div role="progressbar" aria-label="Parcelas pagas" aria-valuenow={pagas} aria-valuemin={0} aria-valuemax={total} aria-valuetext={texto}
           className="h-2.5 overflow-hidden rounded-full" style={{ background: "var(--borda)" }}>
        <div className="h-full rounded-full" style={{ width: `${(pagas / total) * 100}%`, background: "var(--cat-4)" }} />
      </div>
    </div>
  )
}

function CartaoCaminho({ q }: { q: Quitacao }) {
  const comJuros = q.caminho.some((p) => p.juros !== null)
  // Na tabela, só o começo, cada dezembro e o fim.
  const marcos = q.caminho.filter((p, i) => i === 0 || i === q.caminho.length - 1 || p.mes.slice(5, 7) === "12")
  return (
    <Cartao titulo="Caminho até a quitação">
      {q.pagas !== null && q.total !== null && <Progresso pagas={q.pagas} total={q.total} />}
      <GraficoLinha
        rotulo="Saldo devedor mês a mês até a quitação" categoria="mes" altura={260} larguraEixo={84}
        dados={q.caminho.map((p) => ({ mes: mesAno(p.mes), hoje: p.hoje, juros: p.juros }))}
        series={[{ chave: "hoje", nome: "Com a parcela de hoje", cor: "var(--cat-1)" },
                 ...(comJuros ? [{ chave: "juros", nome: "Só com os juros do contrato", cor: "var(--cat-3)" }] : [])]} />
      <p className="mt-2 text-xs" style={estiloSuave}>{q.aviso_caminho}</p>
      <Tabela colunas={["Mês", "Com a parcela de hoje", ...(comJuros ? ["Só com os juros"] : [])]}
              linhas={marcos.map((p) => [mesAno(p.mes), moeda(p.hoje), ...(comJuros ? [moeda(p.juros)] : [])])} />
    </Cartao>
  )
}

function CartaoPagos({ pagos }: { pagos: Pagos }) {
  return (
    <Cartao titulo="Quanto você pagou por mês">
      <GraficoBarras
        rotulo="Pagamentos por mês, por tipo" categoria="mes" altura={260} empilhado sinal larguraEixo={84}
        dados={pagos.meses.map((m) => ({ ...m, mes: mesAno(m.mes) }))}
        series={pagos.series.map((s) => ({ ...s, cor: COR_PAPEL[s.chave] }))} />
      {pagos.sem_registro.length > 0 && (
        <p className="mt-2 text-xs" style={estiloSuave}>
          Sem pagamento ligado a este imóvel. {pagos.sem_registro.join(". ")}.
        </p>
      )}
      <Tabela colunas={["Mês", ...pagos.series.map((s) => s.nome)]}
              linhas={pagos.meses.map((m) => [mesAno(m.mes), ...pagos.series.map((s) => {
                const v = m[s.chave]
                return v === null || v === undefined ? "sem registro" : moeda(v)
              })])} />
    </Cartao>
  )
}

const corDoAnuncio = (proprio: boolean) => (proprio ? "var(--cat-5)" : "var(--cat-3)")

function LinhaDoAnuncio({ a }: { a: Anuncio }) {
  const detalhes = [
    a.area_m2 === null ? "área não informada" : areaM2(a.area_m2),
    `${moedaInteira(a.preco)}${a.parcelado ? " parcelado" : ""}${a.estimado ? " (preço estimado)" : ""}`,
  ]
  return (
    <li>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
        <span className="min-w-0">
          {a.proprio ? <strong>{a.nome}</strong> : a.nome}{" "}
          <span className="text-xs tabular-nums" style={estiloSuave}>{detalhes.join(" · ")}</span>
        </span>
        <span className="font-semibold tabular-nums">
          {a.preco_m2 === null ? "sem preço por m²" : `${moedaInteira(a.preco_m2)}/m²`}
        </span>
      </div>
      {a.largura !== null && (
        <div aria-hidden className="mt-1 h-3 rounded-r-sm"
             style={{ width: `${a.largura}%`, background: corDoAnuncio(a.proprio) }} />
      )}
      <div className="mt-1 text-xs" style={estiloSuave}>
        {a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer" className="underline" aria-label={`Abrir anúncio: ${a.nome}, ${moedaInteira(a.preco)}`}>{a.fonte}</a> : a.fonte}
        {` · visto em ${dataCompleta(a.visto_em)} · ${a.data_da_fonte ? `anúncio de ${dataCompleta(a.data_da_fonte)}` : "anúncio sem data"}`}
        {a.desatualizado && " · desatualizado"}
        {a.observacao && ` · ${a.observacao}`}
      </div>
    </li>
  )
}

function CartaoAnuncios({ anuncios }: { anuncios: Anuncios }) {
  return (
    <Cartao titulo="Lotes parecidos à venda: preço pedido por m²">
      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        {anuncios.faixas.map((f) => (
          <div key={f.rotulo} className="border-l-4 pl-3" style={{ borderColor: corDoAnuncio(f.proprio) }}>
            <div className="text-xs" style={estiloSuave}>{f.rotulo}{f.estimado && " · inclui preço estimado"}</div>
            <div className="text-lg font-semibold tabular-nums">
              {moedaInteira(f.baixo)}{f.alto !== f.baixo && ` a ${moedaInteira(f.alto)}`}<span className="text-sm font-normal">/m²</span>
            </div>
          </div>
        ))}
      </div>
      <ul className="grid gap-3">
        {anuncios.itens.map((a) => <LinhaDoAnuncio key={a.chave} a={a} />)}
      </ul>
      <p className="mt-4 text-xs" style={estiloSuave}>{anuncios.aviso}</p>
    </Cartao>
  )
}

/** Um gráfico e o cartão que ele explica. Sem gráfico, o cartão ocupa a linha. */
function Par({ grafico, children }: { grafico: ReactNode; children: ReactNode }) {
  if (!grafico) return children
  return (
    <div className="grid items-start gap-4 lg:grid-cols-3">
      <div className="min-w-0 lg:col-span-2">{grafico}</div>
      {children}
    </div>
  )
}

/** Os números e gráficos de um imóvel. Gráfico sem dado não aparece: o cartão ao lado diz o que falta. */
export function PainelDoImovel({ imovel }: { imovel: Imovel }) {
  const { quitacao, precos, pagos, destino, anuncios } = imovel
  return (
    <div className="grid gap-4">
      <div className={`grid items-start gap-4 ${quitacao ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
        <CartaoNumero n={imovel.liquido} titulo="Sobra para você, se vender" />
        <CartaoNumero n={imovel.saldo} />
        {quitacao && <CartaoQuitacao q={quitacao} />}
      </div>
      <Par grafico={precos.length > 0 && <CartaoPrecos precos={precos} />}>
        <CartaoNumero n={imovel.valor} />
      </Par>
      {anuncios && <CartaoAnuncios anuncios={anuncios} />}
      {quitacao && quitacao.caminho.length > 0 && <CartaoCaminho q={quitacao} />}
      <Par grafico={pagos.meses.length > 0 && <CartaoPagos pagos={pagos} />}>
        <CartaoNumero n={imovel.custo}>
          {destino.length > 0 && <div className="my-3"><Barra rotulo="Para onde foi o dinheiro do mês" partes={destino} /></div>}
        </CartaoNumero>
      </Par>
    </div>
  )
}
