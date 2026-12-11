// Plano de aporte (etapa 4h3c). Base, cards, alerta e tabela vêm prontos de
// core.portfolio_global_aporte via API; aqui só se exibe. O valor digitado só
// vale quando confirmado (Enter ou sair do campo): cada valor é uma busca.
import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { buscarAporte } from "./api"
import { lerAporte } from "./lerAporte"
import type { CampoAporte, CardAporte, LinhaAporte, PlanoAportePg } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

function Campo({ c, aoConfirmar }: { c: CampoAporte; aoConfirmar: (v: number) => void }) {
  const [texto, setTexto] = useState(String(c.valor))
  const confirmar = () => {
    const n = lerAporte(texto, c.maximo)
    if (n === null) { setTexto(String(c.valor)); return }
    if (n !== c.valor) aoConfirmar(n)
  }
  return (
    <label className="flex max-w-xs flex-col gap-1 text-xs" style={suave} title={c.ajuda}>
      {c.rotulo}
      <input type="number" inputMode="decimal" min={c.minimo} max={c.maximo} step={c.passo} value={texto}
             className="rounded-md border px-2 py-1.5 text-sm"
             style={{ ...borda, background: "var(--cartao)", color: "var(--texto)" }}
             onChange={(e) => setTexto(e.target.value)} onBlur={confirmar}
             onKeyDown={(e) => { if (e.key === "Enter") confirmar() }} />
    </label>
  )
}

const tomDoCard = (c: CardAporte) => (c.positivo === null ? "texto" : c.positivo ? "positivo" : "negativo")

function colunas(p: PlanoAportePg): Coluna<LinhaAporte>[] {
  const texto = (k: keyof LinhaAporte["textos"]) => (_: unknown, l: LinhaAporte | null) => (l ? l.textos[k] : "")
  return [
    { chave: "classe", rotulo: p.colunas.classe, valor: (l) => l.classe, alinhar: "esq" },
    { chave: "peso_atual", rotulo: p.colunas.peso_atual, valor: (l) => l.peso_atual, formatar: texto("peso_atual") },
    { chave: "alvo", rotulo: p.colunas.alvo, valor: (l) => l.alvo, formatar: texto("alvo") },
    { chave: "diferenca", rotulo: p.colunas.diferenca, valor: (l) => l.diferenca, formatar: texto("diferenca") },
    { chave: "aportar", rotulo: p.colunas.aportar, valor: (l) => l.aportar, formatar: texto("aportar") },
    { chave: "peso_depois", rotulo: p.colunas.peso_depois, valor: (l) => l.peso_depois, formatar: texto("peso_depois") },
  ]
}

export function PainelAporte({ p, aoMudarAporte }: { p: PlanoAportePg; aoMudarAporte: (v: number) => void }) {
  return (
    <Secao titulo={p.titulo} subtitulo={p.caption}>
      <div data-testid="aporte" className="space-y-3">
        {p.avisos.length > 0 && <Avisos avisos={p.avisos} />}
        {p.info && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{p.info}</p>}
        {p.captions.map((t) => <p key={t} className="text-xs" style={suave}>{t}</p>)}
        {p.campo && <Campo key={p.campo.valor} c={p.campo} aoConfirmar={aoMudarAporte} />}
        {p.cards.length > 0 && (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {p.cards.map((c, i) => (
              <div key={c.id} title={c.ajuda ?? undefined}>
                <KpiCard id={`aporte-${c.id}`} titulo={c.titulo} valor={c.valor} detalhe="" tom={tomDoCard(c)} atrasoMs={i * 40} />
              </div>
            ))}
          </div>
        )}
        {p.alerta && (
          <p role={p.alerta.nivel === "warning" ? "alert" : "status"} className="rounded-lg border px-3 py-2 text-sm"
             style={{ ...borda, color: p.alerta.nivel === "warning" ? "var(--cor-alerta)" : "var(--texto)" }}>
            {p.alerta.texto}
          </p>
        )}
        {p.linhas.length > 0 && (
          <Tabela rotulo={p.titulo} colunas={colunas(p)} linhas={p.linhas} idLinha={(l) => l.classe} />
        )}
        {p.nota && <p className="text-xs" style={suave}>{p.nota}</p>}
        <DetalhesTecnicos detalhes={p.detalhes} />
      </div>
    </Secao>
  )
}

/** Busca o plano para o valor guardado na tela (que sobrevive à troca do alvo do motor). */
export function Aporte({ aporte, aoMudarAporte }: { aporte: number; aoMudarAporte: (v: number) => void }) {
  return (
    <CarregaDados buscar={() => buscarAporte(aporte)} chave={String(aporte)}>
      {(p) => <PainelAporte p={p} aoMudarAporte={aoMudarAporte} />}
    </CarregaDados>
  )
}
