import type { DashboardData } from "../types";
import { getMockDashboardData } from "./mock";

export async function getDashboardData(): Promise<DashboardData> {
  if (process.env.NEXT_PUBLIC_SUPABASE_URL && process.env.SUPABASE_SERVICE_KEY) {
    const { getSupabaseDashboardData } = await import("./supabase");
    return getSupabaseDashboardData();
  }
  return getMockDashboardData();
}
