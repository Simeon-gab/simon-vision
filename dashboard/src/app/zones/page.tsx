import { ZoneEditor } from "@/components/ZoneEditor";
import { listCameras, loadZones, zonesLive, type CameraOption } from "@/lib/data/zones";
import type { ZoneDraft } from "@/lib/types";

export const metadata = { title: "Zone editor — SIMON Vision" };
export const dynamic = "force-dynamic";

export default async function ZonesPage({
  searchParams,
}: {
  searchParams: Promise<{ camera?: string }>;
}) {
  const live = zonesLive();
  let cameras: CameraOption[] = [];
  let cameraId: string | null = null;
  let initialZones: ZoneDraft[] = [];
  let loadError: string | null = null;

  if (live) {
    try {
      cameras = await listCameras();
      const requested = (await searchParams).camera;
      cameraId = cameras.find((c) => c.camera_id === requested)?.camera_id ?? cameras[0]?.camera_id ?? null;
      if (cameraId) initialZones = await loadZones(cameraId);
    } catch (e) {
      loadError = e instanceof Error ? e.message : String(e);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-xl font-semibold text-ink-1">Zone editor</h1>
        <p className="text-sm text-ink-2">
          Draw zone polygons over a camera frame. Coordinates are normalized 0..1 —
          resolution-independent, ready for the edge pipeline.
          {live
            ? " Saving pushes zones to Supabase; the edge box picks them up within 5 minutes."
            : " Supabase not configured: export YAML for edge/config.yaml."}
        </p>
        {loadError && (
          <p className="text-sm mt-1" style={{ color: "var(--critical)" }}>
            Could not load zones: {loadError}
          </p>
        )}
      </div>
      <ZoneEditor
        key={cameraId ?? "local"}
        live={live && !loadError}
        cameras={cameras}
        cameraId={cameraId}
        initialZones={initialZones}
      />
    </div>
  );
}
