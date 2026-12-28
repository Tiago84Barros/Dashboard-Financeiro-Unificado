import { useState, type ComponentType } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados, Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { areaM2 } from "@/lib/format"
import { classeBotao, estiloBotao, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { useTravaGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { buscarChatImoveis, buscarImoveis, enviarChatImoveis, limparChatImoveis } from "./api"
import { FormularioPagamento, FormularioSaldo, FormularioValor, LinhaSugestao, type PropsFormulario } from "./Formularios"
import { PainelDoImovel } from "./PainelDoImovel"
import type { ImoveisDividas as Dados, Imovel } from "./tipos"

const TITULO = "Imóveis e dívidas"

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
      <PainelDoImovel imovel={imovel} />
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
