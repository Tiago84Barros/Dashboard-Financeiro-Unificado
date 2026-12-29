import { Cartao } from "@/kit/Cartao"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { dataCompleta, mesAno, moeda, moedaInteira } from "@/lib/format"
import { COR, Legenda, Nota, Secao, Tabela } from "@/telas/investimentos/imoveis/Graficos"
import { BlocoNumero } from "@/telas/investimentos/imoveis/Numeros"
import type { Casa } from "./tipos"

/** Verde abate a dívida, terracota é juro, azul é seguro e tarifa. */
const COR_JUROS = COR.divida
const COR_OUTROS = COR.mercado

/** O saldo do contrato inteiro. O último mês calculado abre também a linha prevista, para as duas se tocarem. */
export function SaldoAteOFim({ saldos }: Pick<Casa, "saldos">) {
  if (saldos.length < 2) return null
  const hoje = saldos.findLastIndex((s) => !s.previsto)
  const temPrevisto = hoje < saldos.length - 1
  // Na tabela, só o começo, cada dezembro e o fim.
  const marcos = saldos.filter((s, i) => i === 0 || i === saldos.length - 1 || i === hoje || s.em.slice(5, 7) === "12")
  return (
    <Secao titulo="Saldo devedor até a quitação">
      <Cartao>
        <GraficoLinha
          rotulo="Saldo devedor mês a mês, do começo do contrato até a quitação" categoria="mes" altura={260} larguraEixo={84}
          dados={saldos.map((s, i) => ({ mes: mesAno(s.em), ate_hoje: s.previsto ? null : s.valor, previsto: s.previsto || i === hoje ? s.valor : null }))}
          series={[
            ...(hoje >= 0 ? [{ chave: "ate_hoje", nome: "Até hoje", cor: COR.divida, area: true }] : []),
            ...(temPrevisto ? [{ chave: "previsto", nome: "Previsto pelo contrato", cor: COR.previsto }] : []),
          ]} />
        {temPrevisto && <Nota>O previsto não inclui a correção futura da dívida nem pagamento antecipado.</Nota>}
        <Tabela colunas={["Mês", "Saldo"]}
                linhas={marcos.map((s) => [`${mesAno(s.em)}${s.previsto ? " (previsto)" : ""}`, moeda(s.valor)])} />
      </Cartao>
    </Secao>
  )
}

/** As últimas parcelas abertas no que abateu, no que foi juro e no resto. */
export function DestinoDasParcelas({ parcelas, aviso }: { parcelas: Casa["parcelas"]; aviso: string }) {
  if (parcelas.length === 0) return null
  const ultima = parcelas[parcelas.length - 1]
  const comOutros = parcelas.some((p) => p.outros !== null)
  return (
    <Secao titulo="Para onde vai cada parcela">
      <Cartao>
        <p className="mb-3 text-sm">
          Na de {mesAno(ultima.em)}, <strong>{moeda(ultima.amortizacao)}</strong> abateram a dívida
          e <strong>{moeda(ultima.juros)}</strong> foram juros.
        </p>
        <GraficoBarras
          rotulo="Cada parcela dividida em abatimento, juros, seguro e tarifa" categoria="mes" altura={260} empilhado sinal larguraEixo={84}
          dados={parcelas.map((p) => ({ ...p, mes: mesAno(p.em) }))}
          series={[
            { chave: "amortizacao", nome: "Abate a dívida", cor: COR.pago },
            { chave: "juros", nome: "Juros", cor: COR_JUROS },
            ...(comOutros ? [{ chave: "outros", nome: "Seguro e tarifa", cor: COR_OUTROS }] : []),
          ]} />
        <Nota>{aviso}</Nota>
        <Tabela colunas={["Vencimento", "Pago", "Abate", "Juros", "Seguro e tarifa"]}
                linhas={parcelas.map((p) => [dataCompleta(p.em), moeda(p.pago), moeda(p.amortizacao), moeda(p.juros),
                                             p.outros === null ? "faltando" : moeda(p.outros)])} />
      </Cartao>
    </Secao>
  )
}

/** Quanto já foi em juros, quanto abateu e quanto o índice somou de volta. */
export function OQueJaFoiFeito({ feito }: { feito: Casa["ja_feito"] }) {
  if (!feito) return null
  const itens = [
    { nome: "Juros pagos", valor: feito.juros, cor: COR_JUROS },
    { nome: "Dívida abatida", valor: feito.abatido, cor: COR.pago },
    { nome: "Correção somada à dívida", valor: feito.correcao, cor: "var(--cat-2)" },
  ]
  const maior = Math.max(...itens.map((i) => Math.abs(i.valor)), 1)
  return (
    <Secao titulo="O que as parcelas já fizeram">
      <Cartao>
        <ul aria-label="Juros, abatimento e correção" className="grid gap-3 text-sm">
          {itens.map((i) => (
            <li key={i.nome}>
              <span className="flex items-baseline justify-between gap-3">
                <span>{i.nome}</span><strong className="tabular-nums">{moeda(i.valor)}</strong>
              </span>
              <span aria-hidden className="mt-1 block h-3 min-w-0.5 rounded-r" style={{ width: `${(Math.abs(i.valor) / maior) * 100}%`, background: i.cor }} />
            </li>
          ))}
        </ul>
        <Nota>{feito.aviso}</Nota>
      </Cartao>
    </Secao>
  )
}

export function JurosPorAno({ anos }: { anos: Casa["por_ano"] }) {
  if (anos.length === 0) return null
  const previsto = anos.find((a) => a.previsto)
  return (
    <Secao titulo="Juros e abatimento por ano">
      <Cartao>
        <GraficoBarras
          rotulo="Juros e abatimento por ano do contrato" categoria="ano" altura={260} empilhado sinal larguraEixo={84}
          dados={anos.map(({ ano, juros, amortizacao }) => ({ ano: String(ano), juros, amortizacao }))}
          series={[{ chave: "amortizacao", nome: "Abate a dívida", cor: COR.pago }, { chave: "juros", nome: "Juros", cor: COR_JUROS }]} />
        <Nota>Os juros caem junto com a dívida.{previsto && ` De ${previsto.ano} em diante, há parcelas previstas, sem correção futura.`}</Nota>
        <Tabela colunas={["Ano", "Abate a dívida", "Juros"]}
                linhas={anos.map((a) => [`${a.ano}${a.previsto ? " (previsto)" : ""}`, moeda(a.amortizacao), moeda(a.juros)])} />
      </Cartao>
    </Secao>
  )
}

/** O valor da casa dividido em dívida e parte da pessoa, em cada ponta da avaliação. */
export function QuantoJaESeu({ valor, partes }: Pick<Casa, "valor" | "partes">) {
  if (partes.length === 0) return null
  return (
    <Secao titulo="Quanto da casa já é seu">
      <Cartao>
        {partes.map((p, i) => (
          <div key={p.valor} className={i ? "mt-5" : ""}>
            {partes.length > 1 && <p className="mb-1 text-sm">{i ? "No valor mais alto" : "No valor mais baixo"}: {moedaInteira(p.valor)}</p>}
            <div role="img" aria-label={`De ${moeda(p.valor)}, ${moeda(p.sua)} são seus e ${moeda(p.divida)} são dívida`}
                 className="mb-3 flex h-9 gap-0.5 overflow-hidden rounded-md">
              <div className="min-w-1" style={{ width: `${(p.sua / p.valor) * 100}%`, background: COR.pago }} />
              <div className="min-w-1" style={{ width: `${(p.divida / p.valor) * 100}%`, background: COR.divida }} />
            </div>
            <Legenda itens={[{ nome: "Sua parte", valor: p.sua, cor: COR.pago }, { nome: "Dívida", valor: p.divida, cor: COR.divida }]} />
          </div>
        ))}
        <div className="mt-4"><BlocoNumero n={valor} /></div>
      </Cartao>
    </Secao>
  )
}
