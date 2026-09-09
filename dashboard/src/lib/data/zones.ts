// Zone config I/O against Supabase `cameras` + `zones`.
// Server-side only (service key). The zones table is the source of truth
// the edge box pulls from (edge/pipeline/config_sync.py) — this is the
// "zones are config, pushed from the dashboard" path.

import { createClient } from "@supabase/supabase-js";
import type { ZoneDraft, ZoneType } from "../types";

export interface CameraOption {
  camera_id: string;
  label: string;
}

export function zonesLive(): boolean {
  return Boolean(
    process.env.NEXT_PUBLIC_SUPABASE_URL &&
      process.env.SUPABASE_SERVICE_KEY &&
      process.env.SIMON_SITE_ID,
  );
}

function client() {
  return createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_KEY!);
}

export async function listCameras(): Promise<CameraOption[]> {
  const { data, error } = await client()
    .from("cameras")
    .select("camera_id,label")
    .eq("site_id", process.env.SIMON_SITE_ID!)
    .order("created_at");
  if (error) throw error;
  return (data ?? []).map((c) => ({ camera_id: c.camera_id, label: c.label ?? c.camera_id.slice(0, 8) }));
}

export async function loadZones(cameraId: string): Promise<ZoneDraft[]> {
  const { data, error } = await client()
    .from("zones")
    .select("zone_id,name,zone_type,polygon")
    .eq("camera_id", cameraId)
    .eq("active", true)
    .order("created_at");
  if (error) throw error;
  return (data ?? []).map((z) => ({
    zone_id: z.zone_id,
    name: z.name,
    type: z.zone_type as ZoneType,
    polygon: (z.polygon as [number, number][]).map(([x, y]) => [Number(x), Number(y)]),
  }));
}

export interface SaveResult {
  saved: number;
  removed: number;
  /** Zones with event history: retired (active=false) instead of deleted. */
  retired: string[];
}

export async function saveZones(cameraId: string, zones: ZoneDraft[], removedIds: string[]): Promise<SaveResult> {
  const db = client();
  const siteId = process.env.SIMON_SITE_ID!;

  if (zones.length) {
    const { error } = await db.from("zones").upsert(
      zones.map((z) => ({
        zone_id: z.zone_id,
        camera_id: cameraId,
        site_id: siteId,
        name: z.name,
        zone_type: z.type,
        polygon: z.polygon.map(([x, y]) => [round3(x), round3(y)]),
        active: true,
      })),
      { onConflict: "zone_id" },
    );
    if (error) throw error;
  }

  // A zone that vision_events reference cannot be deleted (FK, and rollups
  // need its name forever). Try a hard delete for never-used zones; on FK
  // failure retire it instead so the edge box stops loading it.
  const retired: string[] = [];
  let removed = 0;
  for (const id of removedIds) {
    const { error } = await db.from("zones").delete().eq("zone_id", id).eq("camera_id", cameraId);
    if (!error) {
      removed += 1;
      continue;
    }
    const { error: retireErr } = await db
      .from("zones")
      .update({ active: false })
      .eq("zone_id", id)
      .eq("camera_id", cameraId);
    if (retireErr) throw retireErr;
    retired.push(id);
  }
  return { saved: zones.length, removed, retired };
}

const round3 = (v: number) => Math.round(v * 1000) / 1000;
