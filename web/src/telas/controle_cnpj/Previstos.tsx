import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { moeda } from "@/lib/format"
import { buscarPrevistos } from "./api"
import type { AoGravar } from "./gravacao"
import { DarBaixa, NovaConta } from "./GravacoesPrevistos"
import type { Previsto } from "./tipos"
import { celulaData, celulaMoeda } from "./util"

const base: Coluna<Previsto>[] = [
  { chave: "vencimento", rotulo: "Vencimento", valor: (l) => l.vencimento, formatar: celulaData },
  { chave: "descricao", rotulo: "Descrição", valor: (l) => l.descricao },
  { chave: "categoria", rotulo: "Categoria", valor: (l) => l.categoria_rotulo },
  { chave: "valor", rotulo: "Valor", valor: (l) => l.valor, formatar: celulaMoeda },
  { chave: "situacao", rotulo: "Situação", valor: (l) => l.situacao },
]
const saldoApos: Coluna<Previsto> = { chave: "saldo_apos", rotulo: "Saldo após", valor: (l) => l.saldo_apos, formatar: celulaMoeda }

export function Previstos({ aoGravar }: { aoGravar: AoGravar }) {
  return (
    <CarregaDados buscar={buscarPrevistos}>
      {(d) => {
        const nova = <NovaConta aberta={d.vazio} aoGravar={aoGravar} />
        if (d.vazio) {
          return (
            <>
              {nova}
              <p className="mt-4" style={{ color: "var(--texto-suave)" }}>{d.mensagem_vazio ?? "Nenhuma conta a pagar ou a receber em aberto."}</p>
              <Avisos avisos={d.avisos} />
            </>
          )
        }
        const k = d.kpis
        return (
          <>
            {nova}
            <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard id="vencidos" titulo="Vencidos sem baixa" valor={String(k.vencidos_n)} tom={d.kpis_tom.vencidos ?? "info"}
                       detalhe={k.vencidos_n ? moeda(k.vencidos_total) : "nenhum"} />
              <KpiCard id="a-pagar" titulo="A pagar em 30 dias" valor={moeda(k.a_pagar_30d)} tom="info" detalhe="" />
              <KpiCard id="a-receber" titulo="A receber em 30 dias" valor={moeda(k.a_receber_30d)} tom="info" detalhe="" />
              <KpiCard id="saldo-90d" titulo="Saldo projetado em 90 dias" valor={moeda(k.saldo_90d)} tom={d.kpis_tom.saldo_90d ?? "info"}
                       detalhe={k.saldo_hoje !== null ? `hoje ${moeda(k.saldo_hoje)}` : "importe um extrato com saldo"} />
            </div>
            <div className="mt-4">
              <Tabela rotulo="Contas a pagar e a receber" colunas={d.tem_projecao ? [...base, saldoApos] : base}
                      linhas={d.linhas} idLinha={(l) => String(l.id)} />
            </div>
            {d.tem_projecao && (
              <p className="mt-2 text-xs" style={{ color: "var(--texto-suave)" }}>
                Saldo da conta somado a cada previsto até 90 dias; vencido entra como pago hoje.
              </p>
            )}
            <DarBaixa d={d} aoGravar={aoGravar} />
            <Avisos avisos={d.avisos} />
          </>
        )
      }}
    </CarregaDados>
  )
}
