// Camera admin I/O (Phase 3 exit criterion: non-developers configure
// cameras). Server-side only. RTSP URLs carry credentials, so the list
// view masks the password and only the edit form sees it.

import { createClient } from "@supabase/supabase-js";

export interface CameraRow {
  camera_id: string;
  label: string;
  rtsp_url: string;
  active: boolean;
  created_at: string;
}

function client() {
  return createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_KEY!);
}

export async function listCameraRows(): Promise<CameraRow[]> {
  const { data, error } = await client()
    .from("cameras")
    .select("camera_id,label,rtsp_url,active,created_at")
    .eq("site_id", process.env.SIMON_SITE_ID!)
    .order("created_at");
  if (error) throw error;
  return data ?? [];
}

export async function insertCamera(label: string, rtspUrl: string): Promise<string> {
  const { data, error } = await client()
    .from("cameras")
    .insert({ site_id: process.env.SIMON_SITE_ID!, label, rtsp_url: rtspUrl, active: true })
    .select("camera_id")
    .single();
  if (error) throw error;
  return data.camera_id;
}

export async function updateCamera(
  cameraId: string,
  patch: { label?: string; rtsp_url?: string; active?: boolean },
): Promise<void> {
  const { error } = await client()
    .from("cameras")
    .update(patch)
    .eq("camera_id", cameraId)
    .eq("site_id", process.env.SIMON_SITE_ID!);
  if (error) throw error;
}

/** rtsp://user:secret@host/path -> rtsp://user:***@host/path */
export function maskRtsp(url: string): string {
  return url.replace(/^(rtsps?:\/\/[^:@\/]+:)[^@]*@/i, "$1***@");
}
