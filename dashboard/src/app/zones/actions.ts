"use server";

import { revalidatePath } from "next/cache";
import { ZONE_TYPES, type ZoneDraft } from "@/lib/types";
import { saveZones, zonesLive, type SaveResult } from "@/lib/data/zones";

export type SaveZonesResponse = { ok: true; result: SaveResult } | { ok: false; error: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function validate(zones: ZoneDraft[]): string | null {
  for (const z of zones) {
    if (!UUID.test(z.zone_id)) return `bad zone id: ${z.zone_id}`;
    if (!z.name.trim()) return "every zone needs a name";
    if (!(ZONE_TYPES as readonly string[]).includes(z.type)) return `bad zone type: ${z.type}`;
    if (z.polygon.length < 3) return `${z.name}: polygon needs at least 3 points`;
    for (const [x, y] of z.polygon) {
      if (!(x >= 0 && x <= 1 && y >= 0 && y <= 1)) return `${z.name}: coordinates must be 0..1`;
    }
  }
  const names = zones.map((z) => z.name.trim());
  if (new Set(names).size !== names.length) return "zone names must be unique per camera";
  return null;
}

export async function saveZonesAction(
  cameraId: string,
  zones: ZoneDraft[],
  removedIds: string[],
): Promise<SaveZonesResponse> {
  if (!zonesLive()) return { ok: false, error: "Supabase is not configured on the server" };
  if (!UUID.test(cameraId)) return { ok: false, error: "bad camera id" };
  const problem = validate(zones);
  if (problem) return { ok: false, error: problem };
  try {
    const result = await saveZones(cameraId, zones, removedIds.filter((id) => UUID.test(id)));
    revalidatePath("/zones");
    return { ok: true, result };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}
