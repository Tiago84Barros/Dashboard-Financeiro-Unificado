import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { pontosPercentuais } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarAtribuicao } from "./api"
import { DetalhesTecnicos } from "./Risco"
import type { AtribuicaoDisponivel, LinhaAtribuicao, MesAtribuicao } from "./tipos"

const suave = { color: "var(--texto-suave)" }

// Cabeçalhos do st.dataframe do Streamlit. Os valores chegam formatados (texto).
const col = (chave: keyof LinhaAtribuicao, rotulo: string): Coluna<LinhaAtribuicao> => ({
  chave, rotulo, valor: (l) => l[chave] ?? null, alinhar: chave === "classe" ? "esq" : "dir",
})
const EFEITOS: Coluna<LinhaAtribuicao>[] = [
  col("alocacao", "Alocação"), col("selecao", "Seleção"), col("interacao", "Interação"), col("total", "Total"),
]
const COLUNAS_ACUMULADO: Coluna<LinhaAtribuicao>[] = [col("classe", "Classe"), ...EFEITOS]
const COLUNAS_MES: Coluna<LinhaAtribuicao>[] = [
  col("classe", "Classe"), col("peso_real", "Peso real"), col("meta", "Meta"), col("retorno", "Retorno"),
  col("referencia", "Referência"), col("medido", "Medido"), ...EFEITOS,
]

function Mes({ m }: { m: MesAtribuicao }) {
  if (!m.completo) return <p className="mt-2 text-sm"><strong>{m.rotulo}</strong> — {m.texto}</p>
  return (
    <details className="mt-2 text-sm">
      <summary className="cursor-pointer">{m.titulo}</summary>
      <div className="mt-2">
        <Tabela rotulo={`Atribuição de ${m.rotulo}`} colunas={COLUNAS_MES} linhas={m.linhas} idLinha={(l) => l.classe} />
        {m.notas.map((n) => <p key={n} className="mt-1 text-xs" style={suave}>{n}</p>)}
      </div>
    </details>
  )
}

function Conteudo({ a }: { a: AtribuicaoDisponivel }) {
  return (
    <>
      {/* A legenda e os três efeitos ficam recolhidos: a tela abre no resumo. */}
      <details className="text-sm">
        <summary className="cursor-pointer font-semibold">📖 Como ler a atribuição</summary>
        <p className="mt-2 text-xs" style={suave}>{a.legenda}</p>
        <ul aria-label="Os três efeitos" className="mt-2 list-disc space-y-1 pl-5 text-sm">
          {a.efeitos.map((e) => <li key={e.nome}><strong>{e.nome}</strong> — {e.texto}</li>)}
        </ul>
      </details>
      {a.resumo && (
        <div role="note" aria-label="Resumo da atribuição" className="mt-3 rounded-r-md border-l-4 px-3 py-2 text-sm"
             style={{ borderColor: corDoTom("positivo"), background: "var(--cartao)" }}>
          {a.resumo}
        </div>
      )}
      <Avisos avisos={a.avisos} />
      {a.info && <p className="mt-3 text-sm" style={suave}>{a.info}</p>}
      {a.grafico.length > 0 && (
        <div className="mt-3">
          <GraficoBarras rotulo="Efeitos da atribuição por mês" dados={a.grafico.map((p) => ({ ...p }))} categoria="mes"
                         series={[{ chave: "alocacao", nome: "Alocação" }, { chave: "selecao", nome: "Seleção" }, { chave: "interacao", nome: "Interação" }]}
                         empilhado sinal formatar={pontosPercentuais} formatarEixo={pontosPercentuais} altura={260}
                         extrasTooltip={[{ chave: "excesso", nome: "Excesso sobre a meta" }]} />
        </div>
      )}
      {a.acumulado.length > 0 && (
        <>
          <h3 className="mt-4 text-sm font-semibold">Acumulado por classe</h3>
          <div className="mt-2">
            <Tabela rotulo="Acumulado por classe" colunas={COLUNAS_ACUMULADO} linhas={a.acumulado} idLinha={(l) => l.classe} />
          </div>
        </>
      )}
      <h3 className="mt-4 text-sm font-semibold">Mês a mês</h3>
      {a.meses.map((m) => <Mes key={m.rotulo} m={m} />)}
      <DetalhesTecnicos detalhes={a.detalhes} />
    </>
  )
}

/** Atribuição contra a meta (fim da aba Histórico): textos e tabelas prontos da API; aqui só o desenho. */
export function Atribuicao() {
  return (
    <Secao titulo="Atribuição contra a meta">
      <CarregaDados buscar={buscarAtribuicao}>
        {(a) => a.disponivel ? <Conteudo a={a} /> : (
          <>
            <Avisos avisos={a.avisos} />
            <p className="mt-3 text-sm" style={suave}>{a.texto}</p>
          </>
        )}
      </CarregaDados>
    </Secao>
  )
}
