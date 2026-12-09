import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroSelecao, useFiltroUrl } from "@/kit/Filtros"
import { buscarDre } from "./api"
import { TabelaValores } from "./TabelaValores"
import type { Periodo } from "./tipos"
import { lerPeriodo, opcoesPeriodos } from "./util"

const TIPOS = [
  { valor: "mes", rotulo: "Mês" },
  { valor: "ano", rotulo: "Ano" },
  { valor: "12m", rotulo: "Últimos 12 meses" },
]

export function Dre({ periodos }: { periodos: Periodo[] }) {
  const opcoes = opcoesPeriodos(periodos)
  const padrao = opcoes[0]?.valor ?? ""
  const [mes] = useFiltroUrl("dre_mes", padrao, opcoes.map((o) => o.valor))
  const [tipo] = useFiltroUrl("periodo", "mes", TIPOS.map((t) => t.valor))

  return (
    <>
      <div className="mb-4 flex flex-wrap items-end gap-4">
        {opcoes.length > 0 && <FiltroSelecao nome="dre_mes" rotulo="Mês" opcoes={opcoes} padrao={padrao} />}
        <FiltroSelecao nome="periodo" rotulo="Período" opcoes={TIPOS} padrao="mes" />
      </div>
      <CarregaDados chave={`${mes}|${tipo}`} buscar={() => buscarDre(lerPeriodo(mes), tipo)}>
        {(d) => (
          <>
            <TabelaValores rotulo="DRE" cabecalho={["Linha", "Valor"]} prefixo="dre"
                           linhas={d.linhas.map((l) => ({ chave: l.chave, rotulo: l.rotulo, valor: l.valor,
                                                          destaque: l.tipo === "total", recuo: l.tipo === "categoria" }))} />
            {d.nota_regime && <p className="mt-2 text-xs" style={{ color: "var(--texto-suave)" }}>{d.nota_regime}</p>}
            {d.fora_do_resultado.length > 0 && (
              <div className="mt-6">
                <h4 className="font-semibold">Fora do resultado</h4>
                {d.nota_fora_do_resultado && <p className="mb-2 text-xs" style={{ color: "var(--texto-suave)" }}>{d.nota_fora_do_resultado}</p>}
                <TabelaValores rotulo="Fora do resultado" cabecalho={["Categoria", "Valor"]} prefixo="fora"
                               linhas={d.fora_do_resultado.map((f, i) => ({ chave: String(i), rotulo: f.rotulo, valor: f.valor, recuo: true }))} />
              </div>
            )}
            {d.aviso_sem_categoria && (
              <p className="mt-4 rounded-md border p-3 text-sm" style={{ borderColor: "var(--cor-alerta)", color: "var(--cor-alerta)" }}>
                {d.aviso_sem_categoria}
              </p>
            )}
            <Avisos avisos={d.avisos} />
          </>
        )}
      </CarregaDados>
    </>
  )
}
