import { Cartao } from "@/kit/Cartao"
import { areaM2, dataCompleta, moedaInteira } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import type { Anuncio, Anuncios } from "./tipos"

const corDoAnuncio = (proprio: boolean) => (proprio ? "var(--cat-5)" : "var(--cat-3)")

function LinhaDoAnuncio({ a }: { a: Anuncio }) {
  const detalhes = [
    a.area_m2 === null ? "área não informada" : areaM2(a.area_m2),
    `${moedaInteira(a.preco)}${a.parcelado ? " parcelado" : ""}${a.estimado ? " (preço estimado)" : ""}`,
  ]
  return (
    <li>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
        <span className="min-w-0">
          {a.proprio ? <strong>{a.nome}</strong> : a.nome}{" "}
          <span className="text-xs tabular-nums" style={estiloSuave}>{detalhes.join(" · ")}</span>
        </span>
        <span className="font-semibold tabular-nums">
          {a.preco_m2 === null ? "sem preço por m²" : `${moedaInteira(a.preco_m2)}/m²`}
        </span>
      </div>
      {a.largura !== null && (
        <div aria-hidden className="mt-1 h-3 rounded-r-sm"
             style={{ width: `${a.largura}%`, background: corDoAnuncio(a.proprio) }} />
      )}
      <div className="mt-1 text-xs" style={estiloSuave}>
        {a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer" className="underline" aria-label={`Abrir anúncio: ${a.nome}, ${moedaInteira(a.preco)}`}>{a.fonte}</a> : a.fonte}
        {` · visto em ${dataCompleta(a.visto_em)} · ${a.data_da_fonte ? `anúncio de ${dataCompleta(a.data_da_fonte)}` : "anúncio sem data"}`}
        {a.desatualizado && " · desatualizado"}
        {a.observacao && ` · ${a.observacao}`}
      </div>
    </li>
  )
}

export function ListaDeAnuncios({ anuncios }: { anuncios: Anuncios }) {
  return (
    <Cartao>
      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        {anuncios.faixas.map((f) => (
          <div key={f.rotulo} className="border-l-4 pl-3" style={{ borderColor: corDoAnuncio(f.proprio) }}>
            <div className="text-xs" style={estiloSuave}>{f.rotulo}{f.estimado && " · inclui preço estimado"}</div>
            <div className="text-lg font-semibold tabular-nums">
              {moedaInteira(f.baixo)}{f.alto !== f.baixo && ` a ${moedaInteira(f.alto)}`}<span className="text-sm font-normal">/m²</span>
            </div>
          </div>
        ))}
      </div>
      <ul className="grid gap-3">
        {anuncios.itens.map((a) => <LinhaDoAnuncio key={a.chave} a={a} />)}
      </ul>
      <p className="mt-4 text-xs" style={estiloSuave}>{anuncios.aviso}</p>
    </Cartao>
  )
}
