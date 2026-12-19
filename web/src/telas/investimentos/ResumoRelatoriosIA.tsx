import { useState } from "react"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { resumirRelatoriosIA } from "./api"
import { COR_TOM_IA as COR } from "./coresIA"
import type { BotaoRelatoriosIA, ResumoRelatoriosIA as Resumo } from "./tipos"

// 🤖 "10 · O que os relatórios mostram (IA)" (etapa 4g5), como
// views/inteligencia_ativos_relatorios.py. O botão chama a LLM paga pela API, um
// ativo por vez; a API devolve o cartão pronto (core.inteligencia_ativos_detalhe
// .resumo_relatorios) e a tela só desenha. O resultado fica nesta tela, por ativo,
// como na sessão do Streamlit: nada é gravado no servidor.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const

interface Props {
  ticker: string
  versao: string
  b: BotaoRelatoriosIA
  resumo: Resumo | undefined
  aoResumir: (r: Resumo) => void
}

export function ResumoRelatoriosIA({ ticker, versao, b, resumo, aoResumir }: Props) {
  const [rodando, setRodando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const resumir = async () => {
    setRodando(true)
    setErro(null)
    try {
      aoResumir(await resumirRelatoriosIA(ticker, versao))
    } catch (e) {
      setErro(e instanceof Error ? e.message : String(e))
    } finally {
      setRodando(false)
    }
  }

  return (
    <section aria-label={b.titulo} className="space-y-2">
      {!b.disponivel
        ? <p className="text-xs" style={suave}>{b.indisponivel}</p>
        : (
          <button type="button" disabled={rodando} onClick={resumir}
                  className="rounded-lg border px-3 py-1.5 text-sm font-semibold disabled:opacity-60"
                  style={{ ...borda, background: "var(--cartao)" }}>
            {resumo ? b.botao_de_novo : b.botao}
          </button>
        )}
      {rodando && <p role="status" className="text-sm" style={suave}>⏳ {b.espera}</p>}
      {erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>{erro}</p>}
      {resumo && <Cartao r={resumo} />}
    </section>
  )
}

function Cartao({ r }: { r: Resumo }) {
  return (
    <div className="rounded-lg border p-3" style={{ ...borda, borderLeft: `4px solid ${COR[r.tom]}`, background: "var(--cartao)" }}>
      <h5 className="text-xs font-bold uppercase tracking-wide" style={suave}>{r.titulo}</h5>
      {r.sintese && (
        <p className={r.rejeitado ? "text-sm font-bold" : "text-sm"} style={r.rejeitado ? { color: COR[r.tom] } : undefined}>
          {r.sintese}
        </p>
      )}
      {r.grupos.map((g, i) => (
        <div key={`${g.tema}-${i}`} className="mt-2">
          <div className="text-xs font-bold" style={suave}>{g.rotulo}</div>
          <ul className="list-disc pl-5 text-sm">{g.itens.map((t, j) => <li key={j}>{t}</li>)}</ul>
        </div>
      ))}
      {r.atencao.length > 0 && (
        <div className="mt-2">
          <div className="text-xs font-bold" style={suave}>Acompanhar</div>
          <ul className="list-disc pl-5 text-sm">{r.atencao.map((t, j) => <li key={j}>{t}</li>)}</ul>
        </div>
      )}
      {r.lacunas.length > 0 && (
        <div className="mt-2">
          <div className="text-xs font-bold" style={suave}>O que os documentos não dizem</div>
          <ul className="list-disc pl-5 text-sm">{r.lacunas.map((t, j) => <li key={j}>{t}</li>)}</ul>
        </div>
      )}
      {r.validacao && <p className="mt-2 text-xs" style={{ color: COR[r.tom] }}>{r.validacao}</p>}
      {r.rodape && <p className="text-xs" style={suave}>{r.rodape}</p>}
      <DetalhesTecnicos detalhes={r.detalhes} />
    </div>
  )
}
