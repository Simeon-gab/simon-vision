// Edge/camera health chips. Status color never carries meaning alone —
// icon + label always accompany it (dataviz status rules).

import type { CameraHeartbeat, HeartbeatStatus } from "@/lib/types";

const STATUS: Record<HeartbeatStatus, { color: string; icon: string; label: string }> = {
  ok: { color: "var(--status-good)", icon: "●", label: "Online" },
  degraded: { color: "var(--status-warning)", icon: "◐", label: "Degraded" },
  sync_lag: { color: "var(--status-serious)", icon: "◔", label: "Sync lag" },
  camera_down: { color: "var(--status-critical)", icon: "✕", label: "Camera down" },
  offline: { color: "var(--status-critical)", icon: "✕", label: "Edge silent" },
  no_heartbeat: { color: "var(--ink-muted)", icon: "○", label: "No heartbeat" },
};

function ago(s: number): string {
  if (s < 90) return `${s}s ago`;
  if (s < 5400) return `${Math.round(s / 60)}m ago`;
  if (s < 172800) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export function StatusStrip({ heartbeats }: { heartbeats: CameraHeartbeat[] }) {
  if (heartbeats.length === 0) {
    return <div className="text-sm text-ink-muted">No cameras configured.</div>;
  }
  return (
    <div className="flex flex-wrap gap-2">
      {heartbeats.map((hb) => {
        const s = STATUS[hb.status];
        return (
          <div
            key={hb.camera_id}
            className="card px-3 py-1.5 flex items-center gap-2 text-sm"
            title={hb.ts ? `last heartbeat ${new Date(hb.ts).toLocaleString()}` : "never reported"}
          >
            <span aria-hidden style={{ color: s.color }}>
              {s.icon}
            </span>
            <span className="font-medium text-ink-1">{hb.label}</span>
            <span className="text-ink-2">{s.label}</span>
            {hb.age_s != null && hb.age_s >= 90 && (
              <span className="text-ink-muted text-xs">{ago(hb.age_s)}</span>
            )}
            {hb.status === "ok" && hb.fps != null && <span className="text-ink-muted text-xs">{hb.fps} fps</span>}
            {hb.buffer_depth > 0 && (
              <span className="text-ink-muted text-xs">{hb.buffer_depth} buffered</span>
            )}
          </div>
        );
      })}
    </div>
  );
}
