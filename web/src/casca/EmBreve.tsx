export function EmBreve({ rotulo }: { rotulo: string }) {
  return (
    <section className="entrada mt-8 rounded-md border p-6" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <h1 className="text-2xl font-bold">{rotulo}</h1>
      <p className="mt-2 text-sm" style={{ color: "var(--texto-suave)" }}>
        Em breve nesta versão. Por enquanto, esta tela continua no modo legado (Streamlit).
      </p>
    </section>
  )
}
