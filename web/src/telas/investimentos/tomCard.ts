import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"
import type { TomCard } from "./tipos"

/** Tom do card → cor. `suave`/`sem_base` apagam; `muted` é o texto normal. */
export function corDoTomCard(t: TomCard): string {
  if (t === "suave" || t === "sem_base") return "var(--texto-suave)"
  if (t === "muted") return "var(--texto)"
  return corDoTom(t as Tom)
}
