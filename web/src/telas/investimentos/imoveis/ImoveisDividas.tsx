import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados, Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Cartao } from "@/kit/Cartao"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { areaM2, dataCompleta, moeda } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import { buscarChatImoveis, buscarImoveis, enviarChatImoveis, limparChatImoveis } from "./api"
import { PainelDoImovel } from "./PainelDoImovel"
import type { Imovel } from "./tipos"

const TITULO = "Imóveis e dívidas"

/** Só o que está no cadastro: preço ou data que falta não é inventado. */
export function textoDaCompra({ preco, data }: NonNullable<Imovel["compra"]>): string {
  return ["Comprado", preco !== null && `por ${moeda(preco)}`, data && `em ${dataCompleta(data)}`].filter(Boolean).join(" ")
}

function BlocoImovel({ imovel }: { imovel: Imovel }) {
  return (
    <article className="mt-4" aria-label={imovel.nome}>
      <h3 className="text-base font-semibold">{imovel.nome}</h3>
      <p className="text-sm" style={estiloSuave}>
        {imovel.tipo}{imovel.area_m2 !== null && ` · ${areaM2(imovel.area_m2)}`}
      </p>
      {imovel.compra && <p className="text-sm">{textoDaCompra(imovel.compra)}</p>}
      <div className="mt-3"><PainelDoImovel imovel={imovel} /></div>
    </article>
  )
}

/** Busca própria: chat fora do ar não esconde os imóveis. */
function ChatImoveis() {
  return (
    <div className="mt-6">
      <CarregaDados discreto buscar={buscarChatImoveis} chave="chat-imoveis">
        {(info) => <Chat info={info} rotulo="Conversa sobre imóveis e dívidas" enviar={enviarChatImoveis} limpar={limparChatImoveis} />}
      </CarregaDados>
    </div>
  )
}

/** Só leitura: os números saem do banco a cada abertura. Se a busca falhar, só esta aba mostra o erro. */
export function ImoveisDividas() {
  const { estado, recarregar } = useDados(buscarImoveis)
  return (
    <Secao titulo={TITULO} subtitulo={estado.tipo === "ok" ? estado.dados.aviso : undefined}>
      {estado.tipo === "carregando" && <Carregando />}
      {estado.tipo === "erro" && <FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} />}
      {estado.tipo === "ok" && (
        <>
          <Avisos avisos={estado.dados.avisos} />
          {estado.dados.imoveis.length === 0 && <Cartao><p className="text-sm" style={estiloSuave}>Nenhum imóvel cadastrado.</p></Cartao>}
          {estado.dados.imoveis.map((i) => <BlocoImovel key={i.id} imovel={i} />)}
          {estado.dados.imoveis.length > 0 && <ChatImoveis />}
        </>
      )}
    </Secao>
  )
}
