import { useState, type ComponentType } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados, Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { areaM2, moeda } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { classeBotao, estiloBotao, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { useTravaGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { buscarChatImoveis, buscarImoveis, enviarChatImoveis, limparChatImoveis } from "./api"
import { FormularioPagamento, FormularioSaldo, FormularioValor, LinhaSugestao, type PropsFormulario } from "./Formularios"
import type { ImoveisDividas as Dados, Imovel, Numero, NumeroComDetalhes, Parte } from "./tipos"

const TITULO = "Imóveis e dívidas"

function valorNaTela(n: Numero): string {
  if (n.baixo === null) return "faltando"
  return n.alto === null ? moeda(n.baixo) : `${moeda(n.baixo)} a ${moeda(n.alto)}`
}

const corDoValor = (n: Numero) => corDoTom(n.baixo === null ? "alerta" : n.tom)

/** Grau de certeza, fonte e data. O ponto colorido só repete o que o texto já diz. */
function Origem({ n }: { n: Numero }) {
  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs" style={estiloSuave}>
      <span className="min-w-0 break-words">
        <span aria-hidden className="mr-1.5 inline-block size-1.5 rounded-full align-middle" style={{ background: corDoTom(n.selo.tom) }} />
        {n.selo.rotulo}
      </span>
      {n.desatualizado && <SeloFonte rotulo="desatualizado" tom="alerta" />}
    </div>
  )
}

function Observacoes({ textos }: { textos: (string | null)[] }) {
  return textos.filter(Boolean).map((t) => (
    <p key={t} className="mt-1 break-words text-xs" style={estiloSuave}>{t}</p>
  ))
}

function Detalhes({ detalhes }: { detalhes: Numero[] }) {
  return detalhes.map((d) => (
    <div key={d.rotulo} role="group" aria-label={d.rotulo} className="mt-3 border-t pt-3 text-sm" style={{ borderColor: "var(--borda)" }}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span style={estiloSuave}>{d.rotulo}</span>
        <strong className="tabular-nums" style={{ color: corDoValor(d) }}>{valorNaTela(d)}</strong>
      </div>
      <Origem n={d} />
      <Observacoes textos={[d.falta, d.nota]} />
    </div>
  ))
}

function CartaoNumero({ n }: { n: NumeroComDetalhes }) {
  return (
    <Cartao>
      <div role="group" aria-label={n.rotulo} className="min-w-0">
        <div className="text-sm" style={estiloSuave}>{n.rotulo}</div>
        <div className="mt-1 break-words text-xl font-bold tabular-nums" style={{ color: corDoValor(n) }}>{valorNaTela(n)}</div>
        <Origem n={n} />
        <Observacoes textos={[n.falta, n.nota, n.aviso]} />
        <Detalhes detalhes={n.detalhes} />
      </div>
    </Cartao>
  )
}

/** Para onde vai o valor do imóvel, na ponta mais baixa da faixa. */
function BarraDoValor({ partes }: { partes: Parte[] }) {
  if (partes.length === 0) return null
  return (
    <div className="mt-4">
      <div role="img" aria-label={`No valor mais baixo: ${partes.map((p) => `${p.rotulo}, ${moeda(p.valor)}`).join("; ")}`}
           className="flex h-3 gap-0.5 overflow-hidden rounded-full">
        {partes.map((p) => <div key={p.rotulo} className="min-w-1" style={{ width: `${p.pct}%`, background: corDoTom(p.tom) }} />)}
      </div>
      <div aria-hidden className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {partes.map((p) => (
          <span key={p.rotulo}>
            <span className="mr-1.5 inline-block size-2 rounded-sm" style={{ background: corDoTom(p.tom) }} />
            <span style={estiloSuave}>{p.rotulo}</span> <span className="tabular-nums">{moeda(p.valor)}</span>
          </span>
        ))}
      </div>
      <p className="mt-1 text-xs" style={estiloSuave}>Barra no valor mais baixo.</p>
    </div>
  )
}

function CartaoLiquido({ n, partes }: { n: NumeroComDetalhes; partes: Parte[] }) {
  return (
    <Cartao>
      <div role="group" aria-label={n.rotulo} className="min-w-0">
        <div className="text-sm" style={estiloSuave}>{n.rotulo}, já sem a dívida e a taxa de venda</div>
        <div className="mt-1 break-words text-2xl font-bold tabular-nums sm:text-3xl" style={{ color: corDoValor(n) }}>{valorNaTela(n)}</div>
        <BarraDoValor partes={partes} />
        <div className="mt-3">
          <Origem n={n} />
          <Observacoes textos={[n.falta, n.nota, n.aviso]} />
        </div>
        <Detalhes detalhes={n.detalhes} />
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
      <h3 className="text-base font-semibold">{imovel.nome}</h3>
      <p className="mb-3 text-sm" style={estiloSuave}>
        {imovel.tipo}{imovel.area_m2 !== null && ` · ${areaM2(imovel.area_m2)}`}
      </p>
      <div className="grid gap-4">
        <CartaoLiquido n={imovel.liquido} partes={imovel.barra} />
        <div className="grid gap-4 md:grid-cols-3">
          {imovel.numeros.map((n) => <CartaoNumero key={n.rotulo} n={n} />)}
        </div>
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
              {FORMULARIOS.filter((f) => !f.soComDivida || imovel.tem_divida).map((f, i) => (
                <button key={f.id} type="button" className={classeBotao} style={i === 0 ? estiloPrimario : estiloBotao} disabled={trava.ocupado}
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

/** Busca própria: chat fora do ar não esconde os imóveis. */
function ChatImoveis() {
  return (
    <div className="mt-6">
      <CarregaDados buscar={buscarChatImoveis} chave="chat-imoveis">
        {(info) => <Chat info={info} rotulo="Conversa sobre imóveis e dívidas" enviar={enviarChatImoveis} limpar={limparChatImoveis} />}
      </CarregaDados>
    </div>
  )
}

/** Busca própria: se ela falhar, só esta aba mostra o erro. Sem imóvel cadastrado, a aba diz isso. */
export function ImoveisDividas() {
  const { estado, recarregar } = useDados(buscarImoveis)
  const [gravado, setGravado] = useState<string | null>(null)
  const aoGravar = (mensagem: string) => { setGravado(mensagem); recarregar() }
  // Gravar um valor recarrega a aba; a conversa aberta continua na tela.
  const [comChat, setComChat] = useState(false)
  if (!comChat && estado.tipo === "ok" && estado.dados.imoveis.length > 0) setComChat(true)
  return (
    <Secao titulo={TITULO} subtitulo={estado.tipo === "ok" ? estado.dados.aviso : undefined}>
      <RecadoDoEditor recado={gravado === null ? null : { tom: "ok", texto: gravado }} />
      {estado.tipo === "carregando" && <Carregando />}
      {estado.tipo === "erro" && <FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} />}
      {estado.tipo === "ok" && (
        <>
          <Avisos avisos={estado.dados.avisos} />
          {estado.dados.imoveis.length === 0 && <Cartao><p className="text-sm" style={estiloSuave}>Nenhum imóvel cadastrado.</p></Cartao>}
          {estado.dados.imoveis.map((i) => <BlocoImovel key={i.id} imovel={i} dados={estado.dados} aoGravar={aoGravar} />)}
        </>
      )}
      {comChat && <ChatImoveis />}
    </Secao>
  )
}
