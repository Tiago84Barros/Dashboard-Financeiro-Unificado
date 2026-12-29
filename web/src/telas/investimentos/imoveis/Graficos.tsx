import type { ReactNode } from "react"
import { Cartao } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { mesAno, moeda, moedaInteira } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import { BlocoNumero } from "./Numeros"
import type { Imovel, Pagos, Papel, PontoDaDivida, Quitacao } from "./tipos"

/** A cor segue o assunto em toda a aba: verde é pago ou seu, terracota é dívida, azul é mercado. */
export const COR = {
  pago: "var(--cor-positivo)", porVir: "color-mix(in srgb, var(--cor-positivo) 38%, var(--cartao))",
  divida: "var(--cat-10)", mercado: "var(--cat-1)", previsto: "var(--texto-suave)", negativo: "var(--cor-negativo)",
}
export const COR_PAPEL: Record<Papel, string> = {
  parcela: COR.pago, condominio: "var(--cat-1)", iptu: "var(--cat-2)", manutencao: "var(--cat-5)",
}

export const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`

/** Título curto fora do cartão: uma pergunta por quadro. */
export function Secao({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section aria-label={titulo} className="grid min-w-0 content-start gap-2 [&_.recharts-legend-item-text]:text-(--texto)!">
      <h4 className="text-sm font-semibold">{titulo}</h4>
      {children}
    </section>
  )
}

export function Nota({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-xs" style={estiloSuave}>{children}</p>
}

export function Tabela({ colunas, linhas }: { colunas: string[]; linhas: string[][] }) {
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

interface Item { nome: string; valor: number; cor: string }

export function Legenda({ itens, total }: { itens: Item[]; total?: { nome: string; valor: number } }) {
  return (
    <dl className="grid gap-2 text-sm">
      {itens.map((i) => (
        <div key={i.nome} className="flex items-baseline justify-between gap-3">
          <dt><span aria-hidden className="mr-2 inline-block size-2.5 rounded-sm" style={{ background: i.cor }} />{i.nome}</dt>
          <dd className="font-semibold tabular-nums">{moeda(i.valor)}</dd>
        </div>
      ))}
      {total && (
        <div className="flex items-baseline justify-between gap-3 border-t pt-2" style={{ borderColor: "var(--borda)" }}>
          <dt>{total.nome}</dt><dd className="font-bold tabular-nums">{moeda(total.valor)}</dd>
        </div>
      )}
    </dl>
  )
}

/** Anel com as parcelas pagas no centro. */
export function Anel({ pagas, total }: { pagas: number; total: number }) {
  const parte = total > 0 ? Math.min(pagas / total, 1) : 0
  const volta = 2 * Math.PI * 52
  return (
    <div role="progressbar" aria-label="Parcelas pagas" aria-valuenow={pagas} aria-valuemin={0} aria-valuemax={total}
         aria-valuetext={`${pagas} de ${total} parcelas pagas`} className="relative mx-auto size-44">
      <svg viewBox="0 0 120 120" className="size-full -rotate-90" aria-hidden>
        <circle cx="60" cy="60" r="52" fill="none" strokeWidth="10" stroke="var(--borda)" />
        {parte > 0 && <circle cx="60" cy="60" r="52" fill="none" strokeWidth="10" stroke={COR.pago} strokeLinecap="round"
                strokeDasharray={`${volta * parte} ${volta}`} />}
      </svg>
      <div className="absolute inset-0 grid content-center text-center">
        <span className="text-4xl font-bold tabular-nums">{pagas}</span>
        <span className="text-xs" style={estiloSuave}>de {total} parcelas</span>
        <span className="text-xs font-semibold">{Math.floor(parte * 100)}% pago</span>
      </div>
    </div>
  )
}

/** Quanto já saiu em parcelas e quanto ainda se deve. */
export function DinheiroDaDivida({ imovel }: { imovel: Imovel }) {
  const { ja_pago: pago, saldo, quitacao } = imovel
  if (!pago || pago.valor <= 0 || !saldo.baixo) return null
  const itens: Item[] = [
    { nome: "Parcelas pagas", valor: pago.valor, cor: COR.pago },
    { nome: "Saldo devedor", valor: saldo.baixo, cor: COR.divida },
  ]
  const soma = pago.valor + saldo.baixo
  const faltam = quitacao?.pagas != null && quitacao.pagas > pago.parcelas
  return (
    <Secao titulo="Para onde vai o dinheiro">
      <Cartao>
        <div role="img" aria-label={`Para onde vai o dinheiro: ${itens.map((i) => `${i.nome}, ${moeda(i.valor)}`).join("; ")}`}
             className="mb-4 flex h-9 gap-0.5 overflow-hidden rounded-md">
          {itens.map((i) => <div key={i.nome} className="min-w-1" title={`${i.nome}: ${moeda(i.valor)}`}
                                 style={{ width: `${(i.valor / soma) * 100}%`, background: i.cor }} />)}
        </div>
        <Legenda itens={itens} />
        <Nota>
          {faltam
            ? `Soma de ${pago.parcelas} das ${quitacao!.pagas} parcelas pagas: as outras não estão ligadas a este imóvel.`
            : `Soma de ${plural(pago.parcelas, "parcela ligada", "parcelas ligadas")} a este imóvel.`}
          {" "}A entrada não está registrada.{imovel.pagos.aviso && ` ${imovel.pagos.aviso}`}
        </Nota>
      </Cartao>
    </Secao>
  )
}

/** O custo do mês aberto por tipo. Sem parcela ou condomínio não há rosca; sem IPTU ou
 *  manutenção ela mostra só o registrado e diz o que ficou de fora. */
export function CustoDoMes({ imovel }: { imovel: Pick<Imovel, "custo" | "custo_partes" | "destino"> }) {
  const { custo, custo_partes, destino } = imovel
  if (custo.baixo === null || custo_partes.length === 0) return null
  const itens = custo_partes.map((p) => ({ nome: p.nome, valor: p.valor, cor: COR_PAPEL[p.chave] }))
  return (
    <Secao titulo={custo.rotulo}>
      <Cartao>
        <div className="grid items-center gap-4 sm:grid-cols-2">
          <GraficoPizza rotulo={`${custo.rotulo}, por tipo`} dados={itens} altura={200} legenda={false} />
          <Legenda itens={itens} total={{ nome: custo.falta ? "Soma do registrado" : "Total no mês", valor: custo.baixo }} />
        </div>
        {custo.falta && <Nota>{custo.falta}</Nota>}
        {destino.length > 0 && <Nota>Deste valor: {destino.map((p) => `${p.rotulo.toLowerCase()} ${moeda(p.valor)}`).join("; ")}.</Nota>}
      </Cartao>
    </Secao>
  )
}

/** Um mês por ponto do eixo, para a distância entre dois saldos ser a do calendário. */
function mesesDoSaldo(saldos: Imovel["saldos"], caminho: PontoDaDivida[]) {
  const informado = new Map(saldos.map((s) => [s.em.slice(0, 7), s.valor]))
  const previsto = new Map(caminho.map((p) => [p.mes.slice(0, 7), p.hoje]))
  const chaves = [...informado.keys(), ...previsto.keys()].sort()
  const linhas: { mes: string; informado: number | null; previsto: number | null }[] = []
  if (chaves.length === 0) return linhas
  let [ano, mes] = chaves[0].split("-").map(Number)
  for (let k = ""; k !== chaves[chaves.length - 1];) {
    k = `${ano}-${String(mes).padStart(2, "0")}`
    linhas.push({ mes: mesAno(`${k}-01`), informado: informado.get(k) ?? null, previsto: previsto.get(k) ?? null })
    if (++mes > 12) { mes = 1; ano++ }
  }
  return linhas
}

export function SaldoNoTempo({ saldos, quitacao }: { saldos: Imovel["saldos"]; quitacao: Quitacao | null }) {
  const caminho = quitacao?.caminho ?? []
  if (caminho.length === 0 && saldos.length < 2) return null
  const comJuros = caminho.some((p) => p.juros !== null)
  // Na tabela, só o começo, cada dezembro e o fim.
  const marcos = caminho.filter((p, i) => i === 0 || i === caminho.length - 1 || p.mes.slice(5, 7) === "12")
  return (
    <Secao titulo="Saldo devedor no tempo">
      <Cartao>
        <GraficoLinha
          rotulo="Saldo devedor mês a mês, do primeiro registro até a quitação" categoria="mes" altura={260} larguraEixo={84}
          dados={mesesDoSaldo(saldos, caminho)}
          series={[
            ...(saldos.length > 0 ? [{ chave: "informado", nome: "Registrado", cor: COR.divida, area: true, pontos: true, ligar: true }] : []),
            ...(caminho.length > 0 ? [{ chave: "previsto", nome: "Previsto com a parcela de hoje", cor: COR.previsto }] : []),
          ]} />
        {caminho.length > 0 && (
          <>
            <Nota>{quitacao!.aviso_caminho}</Nota>
            <Tabela colunas={["Mês", "Com a parcela de hoje", ...(comJuros ? ["Só com os juros"] : [])]}
                    linhas={marcos.map((p) => [mesAno(p.mes), moeda(p.hoje), ...(comJuros ? [moeda(p.juros)] : [])])} />
          </>
        )}
      </Cartao>
    </Secao>
  )
}

export function ParcelasPorAno({ anos, quitacao }: { anos: Imovel["por_ano"]; quitacao: Quitacao | null }) {
  if (anos.length === 0) return null
  const soma = (chave: "pagas" | "restantes") => anos.reduce((s, a) => s + a[chave], 0)
  return (
    <Secao titulo="Parcelas por ano">
      <Cartao>
        <GraficoBarras
          rotulo="Parcelas do contrato por ano, pagas e restantes" categoria="ano" altura={260} empilhado
          formatar={(v) => (v === null ? "—" : plural(v, "parcela", "parcelas"))} formatarEixo={(v) => String(v)}
          dados={anos.map((a) => ({ ...a, ano: String(a.ano) }))}
          series={[{ chave: "pagas", nome: "Pagas", cor: COR.pago }, { chave: "restantes", nome: "Restantes", cor: COR.porVir }]} />
        <Nota>
          {plural(soma("pagas"), "paga", "pagas")} · {plural(soma("restantes"), "restante", "restantes")}
          {quitacao?.fim && ` · termina em ${mesAno(quitacao.fim)}`}
        </Nota>
        <Tabela colunas={["Ano", "Pagas", "Restantes"]} linhas={anos.map((a) => [String(a.ano), String(a.pagas), String(a.restantes)])} />
      </Cartao>
    </Secao>
  )
}

/** Mercado, dívida e sobra na mesma régua. A conta de cada ponta fica na tabela. */
export function SeVender({ imovel }: { imovel: Imovel }) {
  const { valor, saldo, liquido, precos } = imovel
  const pontas = (nome: string, n: { baixo: number | null; alto: number | null }, cor: string) =>
    n.alto === null ? [{ nome, valor: n.baixo, cor }]
      : [{ nome: `${nome}, mínimo`, valor: n.baixo, cor }, { nome: `${nome}, máximo`, valor: n.alto, cor }]
  const desconto = saldo.detalhes[0]
  const linhas = liquido.baixo === null ? [] : [
    ...pontas("Mercado", valor, COR.mercado),
    ...(saldo.baixo ? [{ nome: "Saldo cheio", valor: saldo.baixo, cor: COR.divida }] : []),
    ...(saldo.baixo && desconto?.baixo ? [{ nome: "Saldo com desconto", valor: desconto.baixo, cor: COR.divida }] : []),
    ...pontas("Sobra", liquido, COR.pago),
  ].filter((l): l is Item => l.valor !== null)
  const maior = Math.max(...linhas.map((l) => Math.abs(l.valor)), 1)
  const partes = [...new Set(precos.flatMap((p) => p.partes.map((x) => x.rotulo)))]
  return (
    <Secao titulo="Se vender hoje">
      <Cartao>
        {linhas.length > 0 && (
          <ul aria-label="Mercado, dívida e sobra" className="mb-4 grid gap-2 text-sm">
            {linhas.map((l) => (
              <li key={l.nome} className="grid grid-cols-[8.5rem_1fr_6rem] items-center gap-2">
                <span>{l.nome}</span>
                <span aria-hidden className="h-4">
                  <span className="block h-full min-w-0.5 rounded-r" style={{ width: `${(Math.abs(l.valor) / maior) * 100}%`, background: l.valor < 0 ? COR.negativo : l.cor }} />
                </span>
                <strong className="text-right tabular-nums">{moedaInteira(l.valor)}</strong>
              </li>
            ))}
          </ul>
        )}
        <BlocoNumero n={valor} />
        {precos.length > 0 && (
          <Tabela colunas={["Conta", ...precos.map((_, i) => (precos.length === 1 ? "No valor de mercado" : i === 0 ? "No valor mais baixo" : "No valor mais alto"))]}
                  linhas={[["Preço de venda", ...precos.map((p) => moeda(p.preco))],
                           ...partes.map((r) => [r, ...precos.map((p) => moeda(p.partes.find((x) => x.rotulo === r)?.valor ?? 0))])]} />
        )}
        {liquido.aviso && <Nota>{liquido.aviso}</Nota>}
      </Cartao>
    </Secao>
  )
}

export function PagoPorMes({ pagos }: { pagos: Pagos }) {
  if (pagos.meses.length === 0) return null
  return (
    <Secao titulo="Quanto você pagou por mês">
      <Cartao>
        <GraficoBarras
          rotulo="Pagamentos por mês, por tipo" categoria="mes" altura={260} empilhado sinal larguraEixo={84}
          dados={pagos.meses.map((m) => ({ ...m, mes: mesAno(m.mes) }))}
          series={pagos.series.map((s) => ({ ...s, cor: COR_PAPEL[s.chave] }))} />
        {pagos.aviso && <Nota>{pagos.aviso}</Nota>}
        {pagos.sem_registro.length > 0 && <Nota>Sem pagamento ligado a este imóvel. {pagos.sem_registro.join(". ")}.</Nota>}
        <Tabela colunas={["Mês", ...pagos.series.map((s) => s.nome)]}
                linhas={pagos.meses.map((m) => [mesAno(m.mes), ...pagos.series.map((s) => {
                  const v = m[s.chave]
                  return v === null || v === undefined ? "sem registro" : moeda(v)
                })])} />
      </Cartao>
    </Secao>
  )
}
