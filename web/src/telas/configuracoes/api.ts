import { buscarJson } from "@/lib/api"
import type { Mapa } from "./tipos"

export const buscarMapa = () => buscarJson<Mapa>("/api/configuracoes/mapa")
