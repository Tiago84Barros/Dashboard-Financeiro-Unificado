export function Avisos({ avisos }: { avisos: string[] }) {
  if (avisos.length === 0) return null
  return (
    <ul className="mt-4 space-y-1 text-sm" aria-label="Avisos" style={{ color: "var(--cor-alerta)" }}>
      {avisos.map((a) => <li key={a}>⚠️ {a}</li>)}
    </ul>
  )
}
