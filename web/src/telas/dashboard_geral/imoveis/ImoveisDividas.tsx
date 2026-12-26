import { useState, type ComponentType } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { moeda } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { classeBotao, estiloBotao, estiloSuave } from "@/telas/configuracoes/estilos"
import { useTravaGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { buscarImoveis } from "./api"
import { FormularioPagamento, FormularioSaldo, FormularioValor, LinhaSugestao, type PropsFormulario } from "./Formularios"
import type { ImoveisDividas as Dados, Imovel, Numero } from "./tipos"

const TITULO = "Imóveis e dívidas"

function valorNaTela(n: Numero): string {
  if (n.baixo === null) return "faltando"
  return n.alto === null ? moeda(n.baixo) : `${moeda(n.baixo)} a ${moeda(n.alto)}`
}

function Selos({ n }: { n: Numero }) {
  return (
    <div className="mt-1 flex flex-wrap gap-1 [&>*]:h-auto [&>*]:max-w-full [&>*]:whitespace-normal">
      <SeloFonte rotulo={n.selo.rotulo} tom={n.selo.tom} />
      {n.desatualizado && <SeloFonte rotulo="desatualizado" tom="alerta" />}
    </div>
  )
}

function CartaoNumero({ n, detalhes }: { n: Numero; detalhes: Numero[] }) {
  return (
    <Cartao>
      <div role="group" aria-label={n.rotulo} className="min-w-0">
        <div className="text-xs uppercase tracking-wide" style={estiloSuave}>{n.rotulo}</div>
        <div className="mt-1 break-words text-xl font-bold" style={{ color: corDoTom(n.baixo === null ? "alerta" : n.tom) }}>
          {valorNaTela(n)}
        </div>
        <Selos n={n} />
        {[n.falta, n.nota, n.aviso].filter(Boolean).map((t) => (
          <p key={t} className="mt-1 break-words text-xs" style={estiloSuave}>{t}</p>
        ))}
        {detalhes.map((d) => (
          <div key={d.rotulo} className="mt-2 border-t pt-2 text-sm" style={{ borderColor: "var(--borda)" }}>
            {d.rotulo}: <strong>{valorNaTela(d)}</strong>
            <Selos n={d} />
            {d.falta && <p className="mt-1 text-xs" style={estiloSuave}>{d.falta}</p>}
          </div>
        ))}
      </div>
    </Cartao>
  )
}

const FORMULARIOS: { id: string; rotulo: string; Tela: ComponentType<PropsFormulario>; soComDivida?: boolean }[] = [
  { id: "pagamento", rotulo: "Confirmar outro pagamento", Tela: FormularioPagamento },
  { id: "valor", rotulo: "Informar valor de mercado", Tela: FormularioValor },
  { id: "saldo", rotulo: "Informar saldo devedor", Tela: FormularioSaldo, soComDivida: true },
]

function BlocoImovel({ imovel, dados, aoGravar }: { imovel: Imovel; dados: Dados; aoGravar: (m: string) => void }) {
  const [aberto, setAberto] = useState<string | null>(null)
  const trava = useTravaGravacao()
  const Aberto = FORMULARIOS.find((f) => f.id === aberto)?.Tela
  return (
    <article className="mt-4" aria-label={imovel.nome}>
      <h3 className="mb-2 font-semibold">{imovel.nome}</h3>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {imovel.numeros.map(({ detalhes, ...n }) => <CartaoNumero key={n.rotulo} n={n} detalhes={detalhes} />)}
      </div>
      {dados.gravacao_desligada
        ? <p className="mt-3 text-sm" style={estiloSuave}>{dados.gravacao_desligada}</p>
        : (
          <>
            {imovel.sugestoes.length > 0 && (
              <ul className="mt-4 grid gap-2" aria-label="Pagamentos a confirmar">
                {imovel.sugestoes.map((s) => (
                  <LinhaSugestao key={`${s.lancamento_id}-${s.papel}`} sugestao={s} imovel={imovel} trava={trava} aoGravar={aoGravar} />
                ))}
              </ul>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              {FORMULARIOS.filter((f) => !f.soComDivida || imovel.tem_divida).map((f) => (
                <button key={f.id} type="button" className={classeBotao} style={estiloBotao} disabled={trava.ocupado}
                        aria-expanded={aberto === f.id} onClick={() => setAberto(aberto === f.id ? null : f.id)}>
                  {f.rotulo}
                </button>
              ))}
            </div>
            {Aberto && <Aberto imovel={imovel} dados={dados} trava={trava} aoGravar={aoGravar} />}
          </>
        )}
    </article>
  )
}

/** Busca própria: se ela falhar, só este bloco mostra o erro. Sem imóvel cadastrado, nada aparece. */
export function ImoveisDividas() {
  const { estado, recarregar } = useDados(buscarImoveis)
  const [gravado, setGravado] = useState<string | null>(null)
  if (estado.tipo === "carregando" && gravado === null) return null
  if (estado.tipo === "ok" && estado.dados.imoveis.length === 0) return null
  const aoGravar = (mensagem: string) => { setGravado(mensagem); recarregar() }
  return (
    <Secao titulo={TITULO} subtitulo={estado.tipo === "ok" ? estado.dados.aviso : undefined}>
      <RecadoDoEditor recado={gravado === null ? null : { tom: "ok", texto: gravado }} />
      {estado.tipo === "carregando" && <Carregando />}
      {estado.tipo === "erro" && <FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} />}
      {estado.tipo === "ok" && (
        <>
          <Avisos avisos={estado.dados.avisos} />
          {estado.dados.imoveis.map((i) => <BlocoImovel key={i.id} imovel={i} dados={estado.dados} aoGravar={aoGravar} />)}
        </>
      )}
    </Secao>
  )
}
