import { ZoneEditor } from "@/components/ZoneEditor";

export const metadata = { title: "Zone editor — SIMON Vision" };

export default function ZonesPage() {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-xl font-semibold text-ink-1">Zone editor</h1>
        <p className="text-sm text-ink-2">
          Draw zone polygons over a camera frame. Coordinates are normalized 0..1 —
          resolution-independent, ready for the edge pipeline.
        </p>
      </div>
      <ZoneEditor />
    </div>
  );
}
