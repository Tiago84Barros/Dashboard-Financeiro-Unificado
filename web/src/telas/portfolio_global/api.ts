import { buscarJson } from "@/lib/api"
import type { PortfolioGlobal } from "./tipos"

export const buscarPortfolioGlobal = () => buscarJson<PortfolioGlobal>("/api/portfolio-global")
