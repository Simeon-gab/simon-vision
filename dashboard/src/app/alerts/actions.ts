"use server";

import { revalidatePath } from "next/cache";
import { createClient } from "@supabase/supabase-js";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Acknowledge an alert. Anomaly alerts (a point event) are also resolved;
 *  camera alerts stay open until the health check sees the camera back. */
export async function acknowledgeAlertAction(alertId: string): Promise<void> {
  if (!UUID.test(alertId)) return;
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.SUPABASE_SERVICE_KEY;
  const siteId = process.env.SIMON_SITE_ID;
  if (!url || !key || !siteId) return;
  const db = createClient(url, key);
  const now = new Date().toISOString();
  await db
    .from("alerts")
    .update({ acknowledged_at: now })
    .eq("alert_id", alertId)
    .eq("site_id", siteId);
  await db
    .from("alerts")
    .update({ resolved_at: now })
    .eq("alert_id", alertId)
    .eq("site_id", siteId)
    .in("kind", ["after_hours", "restricted_zone"])
    .is("resolved_at", null);
  revalidatePath("/");
}
