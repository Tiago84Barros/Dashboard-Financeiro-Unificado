import { Badge } from "@/components/ui/badge"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

/** Selo da fonte ou do frescor de um dado. Sem tom, fica neutro. */
export function SeloFonte({ rotulo, tom }: { rotulo: string; tom?: Tom }) {
  const cor = tom ? corDoTom(tom) : undefined
  return <Badge variant="outline" style={cor ? { color: cor, borderColor: cor } : undefined}>{rotulo}</Badge>
}
