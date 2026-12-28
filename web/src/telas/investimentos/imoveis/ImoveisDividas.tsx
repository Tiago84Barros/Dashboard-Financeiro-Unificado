import { useState, type ComponentType } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados, Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { areaM2 } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import { useTravaGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { buscarChatImoveis, buscarImoveis, enviarChatImoveis, limparChatImoveis } from "./api"
import { FormularioPagamento, FormularioSaldo, FormularioValor, LinhaSugestao, type PropsFormulario } from "./Formularios"
import { Secao as Quadro } from "./Graficos"
import { PainelDoImovel } from "./PainelDoImovel"
import type { ImoveisDividas as Dados, Imovel } from "./tipos"

const TITULO = "Imóveis e dívidas"

const FORMULARIOS: { rotulo: string; Tela: ComponentType<PropsFormulario>; soComDivida?: boolean }[] = [
  { rotulo: "Pagamento do mês", Tela: FormularioPagamento },
  { rotulo: "Nova faixa de mercado", Tela: FormularioValor },
  { rotulo: "Novo saldo devedor", Tela: FormularioSaldo, soComDivida: true },
]

function BlocoImovel({ imovel, dados, aoGravar }: { imovel: Imovel; dados: Dados; aoGravar: (m: string) => void }) {
  const trava = useTravaGravacao()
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
            <div className="mt-5">
              <Quadro titulo="Registrar">
                <div className="grid items-start gap-4 lg:grid-cols-3">
                  {FORMULARIOS.filter((f) => !f.soComDivida || imovel.tem_divida).map(({ rotulo, Tela }) => (
                    <div key={rotulo} role="group" aria-label={rotulo} className="min-w-0">
                      <Cartao titulo={rotulo}><Tela imovel={imovel} dados={dados} trava={trava} aoGravar={aoGravar} /></Cartao>
                    </div>
                  ))}
                </div>
              </Quadro>
            </div>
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
