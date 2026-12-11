import { buscarJson } from "@/lib/api"
import type { AlvoMotor, PlanoAportePg, PortfolioGlobal } from "./tipos"

/** `alvo_motor` só vai na URL quando não é o padrão (tilt), como na API. */
export const buscarPortfolioGlobal = (alvo: AlvoMotor = "tilt") =>
  buscarJson<PortfolioGlobal>(alvo === "tilt" ? "/api/portfolio-global" : `/api/portfolio-global?alvo_motor=${alvo}`)

/** Plano de aporte para `aporte` reais; a API valida o valor (0 a um trilhão). */
export const buscarAporte = (aporte: number) =>
  buscarJson<PlanoAportePg>(`/api/portfolio-global/aporte?aporte=${encodeURIComponent(String(aporte))}`)
