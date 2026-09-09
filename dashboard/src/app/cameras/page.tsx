import { CameraAdmin } from "@/components/CameraAdmin";
import { listCameraRows, maskRtsp } from "@/lib/data/cameras";
import { zonesLive } from "@/lib/data/zones";

export const metadata = { title: "Cameras — SIMON Vision" };
export const dynamic = "force-dynamic";

export default async function CamerasPage() {
  const live = zonesLive();
  let cameras: Awaited<ReturnType<typeof listCameraRows>> = [];
  let loadError: string | null = null;
  if (live) {
    try {
      cameras = await listCameraRows();
    } catch (e) {
      loadError = e instanceof Error ? e.message : String(e);
    }
  }
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-xl font-semibold text-ink-1">Cameras</h1>
        <p className="text-sm text-ink-2">
          Cameras on this site. Label, stream URL and whether the edge box should run it.
          {!live && " Supabase not configured: nothing to manage in demo mode."}
        </p>
        {loadError && (
          <p className="text-sm mt-1" style={{ color: "var(--status-critical)" }}>
            Could not load cameras: {loadError}
          </p>
        )}
      </div>
      {live && !loadError && (
        <CameraAdmin cameras={cameras.map((c) => ({ ...c, rtsp_masked: maskRtsp(c.rtsp_url) }))} />
      )}
    </div>
  );
}
