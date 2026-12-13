import { buscarJson } from "@/lib/api"
import type { Confianca, Mapa } from "./tipos"

export const buscarMapa = () => buscarJson<Mapa>("/api/configuracoes/mapa")
export const buscarConfianca = () => buscarJson<Confianca>("/api/configuracoes/confianca")
