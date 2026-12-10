import { buscarJson } from "@/lib/api"
import type { BaseInvest, DashboardInvest } from "./tipos"

const RAIZ = "/api/investimentos"

export const buscarBase = () => buscarJson<BaseInvest>(`${RAIZ}/base`)
export const buscarDashboard = () => buscarJson<DashboardInvest>(`${RAIZ}/dashboard`)
