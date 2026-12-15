import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { buscarAnaliseAlertas } from "./api"
import { caixa, suave } from "./estilosClasse"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { AnaliseAlertasPayload, NivelAlerta } from "./tipos"

const COR_NIVEL: Record<NivelAlerta, string> = {
  red: "var(--cor-negativo)", yellow: "var(--cor-alerta)", green: "var(--cor-positivo)", blue: "var(--cor-info)",
}

function Conteudo({ p }: { p: AnaliseAlertasPayload }) {
  return (
    <>
      {p.alertas.length === 0 ? (
        // "Dentro dos parâmetros" só quando todo ativo teve fundamentos; senão, avaliação incompleta.
        <p role="status" className="rounded-md border px-3 py-2 text-sm"
           style={{ ...caixa, borderLeft: `3px solid ${p.cobertura_completa ? "var(--cor-positivo)" : "var(--cor-alerta)"}` }}>
          {p.cobertura_completa ? "✅ " : ""}{p.mensagem_vazia}
        </p>
      ) : (
        <ul className="space-y-2">
          {p.alertas.map((a, i) => (
            <li key={`${a.rotulo}-${i}`} data-testid={`alerta-${a.nivel}`} className="rounded-md border px-3 py-2 text-sm"
                style={{ ...caixa, borderLeft: `3px solid ${COR_NIVEL[a.nivel]}` }}>
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="text-[0.6rem] font-bold uppercase tracking-wide" style={{ color: COR_NIVEL[a.nivel] }}>
                  {p.titulos_nivel[a.nivel]}
                </span>
                <span className="font-bold">{a.rotulo}</span>
              </div>
              <div style={suave}>{a.mensagem}</div>
            </li>
          ))}
        </ul>
      )}
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
    </>
  )
}

/** Análise › Alertas: os alertas de ações e FIIs, de risco a informação, com os fundamentos dos cards. */
export function AnaliseAlertas() {
  return <CarregaDados buscar={buscarAnaliseAlertas}>{(p) => <Conteudo p={p} />}</CarregaDados>
}
