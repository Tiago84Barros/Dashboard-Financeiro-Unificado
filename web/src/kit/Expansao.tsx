/** Um botão só: "Expandir todos" enquanto falta algum aberto; "Recolher todos" quando todos estão. */
export function ExpandirTodos({ todosAbertos, definirTodos, rotulo }:
  { todosAbertos: boolean; definirTodos: (abrir: boolean) => void; rotulo: string }) {
  return (
    <button type="button" data-testid="expandir-todos" aria-label={`${todosAbertos ? "Recolher" : "Expandir"} todos: ${rotulo}`}
            onClick={() => definirTodos(!todosAbertos)}
            className="rounded-full border px-3 py-1 text-xs font-semibold transition-colors hover:border-[var(--cor-info)]"
            style={{ borderColor: "var(--borda)", color: "var(--cor-info)" }}>
      {todosAbertos ? "Recolher todos" : "Expandir todos"}
    </button>
  )
}
