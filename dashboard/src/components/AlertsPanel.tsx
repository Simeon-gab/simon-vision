"use client";

// Open alerts (detected inside Supabase by check_edge_health, every minute).
// Status colour never carries meaning alone: icon + label + text always.

import { useTransition } from "react";
import type { Alert } from "@/lib/types";
import { acknowledgeAlertAction } from "@/app/alerts/actions";

const KIND: Record<Alert["kind"], { label: string; hint: string }> = {
  camera_silent: { label: "Edge silent", hint: "no heartbeat from the edge box" },
  camera_down: { label: "Camera down", hint: "edge box cannot read the stream" },
  sync_lag: { label: "Sync lag", hint: "events piling up unsynced on the box" },
  after_hours: { label: "After-hours presence", hint: "someone on site while closed" },
  restricted_zone: { label: "Restricted zone", hint: "entry into a restricted zone" },
};

function since(iso: string): string {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 90) return `${s}s`;
  if (s < 5400) return `${Math.round(s / 60)}m`;
  if (s < 172800) return `${Math.round(s / 3600)}h`;
  return `${Math.round(s / 86400)}d`;
}

export function AlertsPanel({ alerts, live }: { alerts: Alert[]; live: boolean }) {
  const [pending, start] = useTransition();
  if (alerts.length === 0) return null;
  return (
    <section className="card p-4">
      <h2 className="text-sm font-medium text-ink-1 mb-2">
        Open alerts <span className="text-ink-muted font-normal">({alerts.length})</span>
      </h2>
      <ul className="flex flex-col gap-2">
        {alerts.map((a) => {
          const k = KIND[a.kind];
          const critical = a.severity === "critical";
          return (
            <li
              key={a.alert_id}
              className="flex items-center gap-3 text-sm"
              style={{ opacity: a.acknowledged_at ? 0.55 : 1 }}
            >
              <span
                aria-hidden
                style={{ color: critical ? "var(--status-critical)" : "var(--status-warning)" }}
              >
                {critical ? "✕" : "▲"}
              </span>
              <span className="font-medium text-ink-1">{k.label}</span>
              {a.camera_label && <span className="text-ink-2">{a.camera_label}</span>}
              <span className="text-ink-muted text-xs">{k.hint}</span>
              <span className="text-ink-muted text-xs ml-auto tabular-nums">for {since(a.opened_at)}</span>
              {live && !a.acknowledged_at && (
                <button
                  className="text-xs text-ink-2 hover:text-ink-1 disabled:opacity-40"
                  disabled={pending}
                  onClick={() => start(() => acknowledgeAlertAction(a.alert_id))}
                >
                  Acknowledge
                </button>
              )}
              {a.acknowledged_at && <span className="text-xs text-ink-muted">acknowledged</span>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
