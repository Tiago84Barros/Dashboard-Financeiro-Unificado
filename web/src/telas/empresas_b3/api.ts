import { buscarJson } from "@/lib/api"
import type { SetoresB3 } from "./tipos"

/** Empresas B3 por setor; `limite` só vai na URL quando não é o padrão, como na API. */
export const buscarSetoresB3 = (limite?: number) =>
  buscarJson<SetoresB3>(`/api/empresas-b3/setores${limite !== undefined ? `?limite=${limite}` : ""}`)
