// Edge/camera health chips. Status color never carries meaning alone —
// icon + label always accompany it (dataviz status rules).

import type { CameraHeartbeat, HeartbeatStatus } from "@/lib/types";

const STATUS: Record<HeartbeatStatus, { color: string; icon: string; label: string }> = {
  ok: { color: "var(--status-good)", icon: "●", label: "Online" },
  degraded: { color: "var(--status-warning)", icon: "◐", label: "Degraded" },
  sync_lag: { color: "var(--status-serious)", icon: "◔", label: "Sync lag" },
  camera_down: { color: "var(--status-critical)", icon: "✕", label: "Camera down" },
};

export function StatusStrip({ heartbeats }: { heartbeats: CameraHeartbeat[] }) {
  if (heartbeats.length === 0) {
    return <div className="text-sm text-ink-muted">No edge heartbeats yet.</div>;
  }
  return (
    <div className="flex flex-wrap gap-2">
      {heartbeats.map((hb) => {
        const s = STATUS[hb.status];
        return (
          <div
            key={hb.camera_id}
            className="card px-3 py-1.5 flex items-center gap-2 text-sm"
            title={`last heartbeat ${new Date(hb.ts).toLocaleTimeString()}`}
          >
            <span aria-hidden style={{ color: s.color }}>
              {s.icon}
            </span>
            <span className="font-medium text-ink-1">{hb.label}</span>
            <span className="text-ink-2">{s.label}</span>
            {hb.fps != null && <span className="text-ink-muted text-xs">{hb.fps} fps</span>}
            {hb.buffer_depth > 0 && (
              <span className="text-ink-muted text-xs">{hb.buffer_depth} buffered</span>
            )}
          </div>
        );
      })}
    </div>
  );
}
