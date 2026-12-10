import { buscarJson } from "@/lib/api"
import type { BaseInvest, CorrelacaoDados, DashboardInvest, DependenciasInvest, MacroInvest } from "./tipos"

const RAIZ = "/api/investimentos"

export const buscarBase = () => buscarJson<BaseInvest>(`${RAIZ}/base`)
export const buscarDashboard = () => buscarJson<DashboardInvest>(`${RAIZ}/dashboard`)
export const buscarMacro = () => buscarJson<MacroInvest>(`${RAIZ}/macro`)
export const buscarDependencias = () => buscarJson<DependenciasInvest>(`${RAIZ}/dependencias`)
export const buscarCorrelacao = () => buscarJson<CorrelacaoDados>(`${RAIZ}/correlacao`)
