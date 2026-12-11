import { buscarJson } from "@/lib/api"
import type { AlvoMotor, PortfolioGlobal } from "./tipos"

/** `alvo_motor` só vai na URL quando não é o padrão (tilt), como na API. */
export const buscarPortfolioGlobal = (alvo: AlvoMotor = "tilt") =>
  buscarJson<PortfolioGlobal>(alvo === "tilt" ? "/api/portfolio-global" : `/api/portfolio-global?alvo_motor=${alvo}`)
