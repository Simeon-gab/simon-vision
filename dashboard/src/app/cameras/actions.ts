"use server";

import { revalidatePath } from "next/cache";
import { insertCamera, updateCamera } from "@/lib/data/cameras";
import { zonesLive } from "@/lib/data/zones";

export type CameraActionResult = { ok: true } | { ok: false; error: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function validate(label: string, rtsp: string): string | null {
  if (!label.trim() || label.length > 60) return "label must be 1-60 characters";
  if (!/^[a-z0-9][a-z0-9-]*$/i.test(label.trim())) return "label: letters, digits and dashes only";
  if (!/^rtsps?:\/\/\S+$/i.test(rtsp.trim())) return "stream URL must start with rtsp://";
  return null;
}

export async function addCameraAction(_prev: CameraActionResult | null, form: FormData): Promise<CameraActionResult> {
  if (!zonesLive()) return { ok: false, error: "Supabase is not configured on the server" };
  const label = String(form.get("label") ?? "").trim();
  const rtsp = String(form.get("rtsp_url") ?? "").trim();
  const problem = validate(label, rtsp);
  if (problem) return { ok: false, error: problem };
  try {
    await insertCamera(label, rtsp);
    revalidatePath("/cameras");
    return { ok: true };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}

export async function saveCameraAction(_prev: CameraActionResult | null, form: FormData): Promise<CameraActionResult> {
  if (!zonesLive()) return { ok: false, error: "Supabase is not configured on the server" };
  const id = String(form.get("camera_id") ?? "");
  if (!UUID.test(id)) return { ok: false, error: "bad camera id" };
  const label = String(form.get("label") ?? "").trim();
  const rtsp = String(form.get("rtsp_url") ?? "").trim();
  const patch: { label: string; rtsp_url?: string } = { label };
  // Leave the URL alone when the masked value comes back unchanged.
  if (rtsp && !rtsp.includes(":***@")) patch.rtsp_url = rtsp;
  const problem = validate(label, patch.rtsp_url ?? "rtsp://unchanged");
  if (problem) return { ok: false, error: problem };
  try {
    await updateCamera(id, patch);
    revalidatePath("/cameras");
    return { ok: true };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) };
  }
}

export async function setCameraActiveAction(cameraId: string, active: boolean): Promise<void> {
  if (!zonesLive() || !UUID.test(cameraId)) return;
  await updateCamera(cameraId, { active });
  revalidatePath("/cameras");
  revalidatePath("/");
}
