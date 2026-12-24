/** Logo do ativo; as letras do código ficam no lugar quando a imagem falta ou não carrega. */
export function LogoAtivo({ symbol, logo }: { symbol: string; logo?: string | null }) {
  return (
    <span aria-hidden
          className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg text-[0.6rem] font-bold"
          style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
      {symbol.slice(0, 4)}
      {logo && (
        <img src={logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
             onError={(e) => { e.currentTarget.style.display = "none" }} />
      )}
    </span>
  )
}
