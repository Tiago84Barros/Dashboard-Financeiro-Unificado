import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados, Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { areaM2 } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import { textoDaCompra } from "@/telas/investimentos/imoveis/ImoveisDividas"
import { buscarCasa, buscarChatCasa, enviarChatCasa, limparChatCasa } from "./api"
import { PainelDaCasa } from "./PainelDaCasa"
import type { Casa } from "./tipos"

function BlocoCasa({ casa }: { casa: Casa }) {
  return (
    <article className="mt-4" aria-label={casa.nome}>
      <h3 className="text-base font-semibold">{casa.nome}</h3>
      <p className="text-sm" style={estiloSuave}>{casa.tipo}{casa.area_m2 !== null && ` · ${areaM2(casa.area_m2)}`}</p>
      {casa.compra && <p className="text-sm">{textoDaCompra(casa.compra)}</p>}
      <div className="mt-3"><PainelDaCasa casa={casa} /></div>
    </article>
  )
}

/** Busca própria: chat fora do ar não esconde a casa. */
function ChatCasa() {
  return (
    <div className="mt-6">
      <CarregaDados discreto buscar={buscarChatCasa} chave="chat-casa">
        {(info) => <Chat info={info} rotulo="Conversa sobre o financiamento da casa" enviar={enviarChatCasa} limpar={limparChatCasa} />}
      </CarregaDados>
    </div>
  )
}

/** Só leitura: os números saem do banco a cada abertura. */
export function CasaFinanciada() {
  const { estado, recarregar } = useDados(buscarCasa)
  return (
    <Secao titulo="Casa financiada" subtitulo={estado.tipo === "ok" ? estado.dados.aviso : undefined}>
      {estado.tipo === "carregando" && <Carregando />}
      {estado.tipo === "erro" && <FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} />}
      {estado.tipo === "ok" && (
        <>
          <Avisos avisos={estado.dados.avisos} />
          {estado.dados.casas.length === 0 && <Cartao><p className="text-sm" style={estiloSuave}>Nenhuma casa cadastrada como moradia.</p></Cartao>}
          {estado.dados.casas.map((c) => <BlocoCasa key={c.id} casa={c} />)}
          {estado.dados.casas.length > 0 && <ChatCasa />}
        </>
      )}
    </Secao>
  )
}
