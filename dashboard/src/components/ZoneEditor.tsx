"use client";

// Polygon zone editor — draw zones over a camera reference frame.
// Coordinates are normalized 0..1 (resolution-independent), exactly the
// format the edge config consumes ("zones are config, not code").
// When Supabase is configured the editor loads the camera's zones and
// "Save" pushes them to the zones table; the edge box pulls them within
// ZONE_REFRESH_EVERY_S (edge/pipeline/config_sync.py). The YAML export
// stays available for boxes without a key yet.

import { useCallback, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { ZONE_TYPES, type ZoneDraft, type ZoneType } from "@/lib/types";
import { saveZonesAction } from "@/app/zones/actions";
import type { CameraOption } from "@/lib/data/zones";

// Categorical palette, fixed slot order (dataviz reference palette).
// Zones are identity → hues assigned by slot, never cycled or re-ranked.
const SLOT_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"];

type Pt = [number, number];

const round3 = (v: number) => Math.round(v * 1000) / 1000;

function toYaml(zones: ZoneDraft[]): string {
  if (zones.length === 0) return "# no zones yet";
  const lines = ["  zones:"];
  for (const z of zones) {
    const poly = z.polygon.map(([x, y]) => `[${round3(x)}, ${round3(y)}]`).join(", ");
    lines.push(
      `    - zone_id: "${z.zone_id}"`,
      `      name: "${z.name}"`,
      `      type: "${z.type}"`,
      `      polygon: [${poly}]`,
    );
  }
  return lines.join("\n");
}

interface ZoneEditorProps {
  live?: boolean;
  cameras?: CameraOption[];
  cameraId?: string | null;
  initialZones?: ZoneDraft[];
}

export function ZoneEditor({ live = false, cameras = [], cameraId = null, initialZones = [] }: ZoneEditorProps) {
  const router = useRouter();
  const [image, setImage] = useState<string | null>(null);
  const [zones, setZones] = useState<ZoneDraft[]>(initialZones);
  const [savedIds, setSavedIds] = useState<Set<string>>(() => new Set(initialZones.map((z) => z.zone_id)));
  const [draft, setDraft] = useState<Pt[]>([]);
  const [drag, setDrag] = useState<{ zi: number; pi: number } | null>(null);
  const [copied, setCopied] = useState(false);
  const [saving, startSave] = useTransition();
  const [saveMsg, setSaveMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const boardRef = useRef<HTMLDivElement>(null);

  function save() {
    if (!cameraId) return;
    const removed = [...savedIds].filter((id) => !zones.some((z) => z.zone_id === id));
    startSave(async () => {
      const res = await saveZonesAction(cameraId, zones, removed);
      if (res.ok) {
        const { saved, removed: gone, retired } = res.result;
        setSavedIds(new Set(zones.map((z) => z.zone_id)));
        setSaveMsg({
          ok: true,
          text:
            `Saved ${saved} zone${saved === 1 ? "" : "s"}` +
            (gone ? `, deleted ${gone}` : "") +
            (retired.length ? `, retired ${retired.length} (has event history; name kept for rollups)` : "") +
            ". Edge box picks this up within 5 min.",
        });
      } else {
        setSaveMsg({ ok: false, text: res.error });
      }
    });
  }

  const norm = useCallback((e: { clientX: number; clientY: number }): Pt => {
    const r = boardRef.current!.getBoundingClientRect();
    const clamp = (v: number) => Math.min(1, Math.max(0, v));
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
  }, []);

  function loadImage(file: File | undefined) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setImage(reader.result as string);
    reader.readAsDataURL(file);
  }

  function closeDraft() {
    if (draft.length < 3) return;
    const n = zones.length;
    setZones([
      ...zones,
      {
        zone_id: crypto.randomUUID(),
        name: `zone-${n + 1}`,
        type: "display",
        polygon: draft,
      },
    ]);
    setDraft([]);
  }

  function onBoardClick(e: React.MouseEvent) {
    if (drag) return;
    setDraft([...draft, norm(e)]);
  }

  function onMove(e: React.PointerEvent) {
    if (!drag) return;
    const p = norm(e);
    setZones((zs) =>
      zs.map((z, zi) =>
        zi === drag.zi
          ? { ...z, polygon: z.polygon.map((q, pi) => (pi === drag.pi ? p : q)) }
          : z,
      ),
    );
  }

  function updateZone(zi: number, patch: Partial<ZoneDraft>) {
    setZones((zs) => zs.map((z, i) => (i === zi ? { ...z, ...patch } : z)));
  }

  const yaml = toYaml(zones);

  return (
    <div className="grid lg:grid-cols-5 gap-4">
      {/* drawing board */}
      <div className="lg:col-span-3 flex flex-col gap-3">
        <div className="flex items-center gap-3 flex-wrap">
          {cameras.length > 0 && (
            <select
              className="card px-2 py-1.5 text-sm text-ink-1"
              value={cameraId ?? ""}
              onChange={(e) => router.push(`/zones?camera=${e.target.value}`)}
              aria-label="Camera"
            >
              {cameras.map((c) => (
                <option key={c.camera_id} value={c.camera_id}>
                  {c.label}
                </option>
              ))}
            </select>
          )}
          <label className="card px-3 py-1.5 text-sm cursor-pointer text-ink-2 hover:text-ink-1">
            Load reference frame…
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => loadImage(e.target.files?.[0])}
            />
          </label>
          {draft.length > 0 && (
            <>
              <button
                className="card px-3 py-1.5 text-sm text-ink-1 disabled:opacity-40"
                disabled={draft.length < 3}
                onClick={closeDraft}
              >
                Close polygon ({draft.length} pts)
              </button>
              <button
                className="card px-3 py-1.5 text-sm text-ink-2"
                onClick={() => setDraft([])}
              >
                Discard
              </button>
            </>
          )}
          {draft.length === 0 && (
            <span className="text-xs text-ink-muted">
              Click on the frame to place vertices, then close the polygon.
            </span>
          )}
        </div>

        <div
          ref={boardRef}
          className="relative w-full aspect-video card overflow-hidden cursor-crosshair touch-none"
          onClick={onBoardClick}
          onPointerMove={onMove}
          onPointerUp={() => setDrag(null)}
        >
          {image ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={image}
              alt="Camera reference frame"
              className="absolute inset-0 w-full h-full object-fill select-none pointer-events-none"
            />
          ) : (
            <div className="absolute inset-0 grid place-items-center text-sm text-ink-muted">
              No frame loaded — you can still draw on the blank canvas
            </div>
          )}

          <svg
            className="absolute inset-0 w-full h-full pointer-events-none"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
          >
            {zones.map((z, zi) => (
              <polygon
                key={z.zone_id}
                points={z.polygon.map(([x, y]) => `${x * 100},${y * 100}`).join(" ")}
                fill={SLOT_COLORS[zi % 8]}
                fillOpacity={0.18}
                stroke={SLOT_COLORS[zi % 8]}
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {draft.length > 0 && (
              <polyline
                points={draft.map(([x, y]) => `${x * 100},${y * 100}`).join(" ")}
                fill="none"
                stroke={SLOT_COLORS[zones.length % 8]}
                strokeWidth={2}
                strokeDasharray="4 3"
                vectorEffect="non-scaling-stroke"
              />
            )}
          </svg>

          {/* vertex handles (divs: no aspect distortion) */}
          {zones.map((z, zi) =>
            z.polygon.map(([x, y], pi) => (
              <div
                key={`${z.zone_id}-${pi}`}
                className="absolute w-3 h-3 rounded-full -translate-x-1/2 -translate-y-1/2 cursor-grab active:cursor-grabbing"
                style={{
                  left: `${x * 100}%`,
                  top: `${y * 100}%`,
                  background: SLOT_COLORS[zi % 8],
                  border: "2px solid var(--surface-1)",
                }}
                onClick={(e) => e.stopPropagation()}
                onPointerDown={(e) => {
                  e.stopPropagation();
                  setDrag({ zi, pi });
                }}
              />
            )),
          )}
          {draft.map(([x, y], pi) => (
            <div
              key={`draft-${pi}`}
              className="absolute w-3 h-3 rounded-full -translate-x-1/2 -translate-y-1/2"
              style={{
                left: `${x * 100}%`,
                top: `${y * 100}%`,
                background: SLOT_COLORS[zones.length % 8],
                border: "2px solid var(--surface-1)",
              }}
            />
          ))}
        </div>
      </div>

      {/* zone list + export */}
      <div className="lg:col-span-2 flex flex-col gap-3">
        <section className="card p-4">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-medium text-ink-1">Zones</h2>
            {live && (
              <button
                className="px-3 py-1 text-sm rounded-md text-white disabled:opacity-40"
                style={{ background: SLOT_COLORS[0] }}
                disabled={saving || !cameraId}
                onClick={save}
              >
                {saving ? "Saving…" : "Save to Supabase"}
              </button>
            )}
          </div>
          {saveMsg && (
            <p
              className="text-xs mb-2"
              style={{ color: saveMsg.ok ? "var(--delta-good)" : "var(--status-critical)" }}
            >
              {saveMsg.text}
            </p>
          )}
          {zones.length === 0 && (
            <p className="text-sm text-ink-muted">Nothing drawn yet.</p>
          )}
          <div className="flex flex-col gap-2">
            {zones.map((z, zi) => (
              <div key={z.zone_id} className="flex items-center gap-2">
                <span
                  className="w-3 h-3 rounded-sm shrink-0"
                  style={{ background: SLOT_COLORS[zi % 8] }}
                  aria-hidden
                />
                <input
                  className="card px-2 py-1 text-sm text-ink-1 w-32 min-w-0"
                  value={z.name}
                  onChange={(e) => updateZone(zi, { name: e.target.value })}
                  aria-label="Zone name"
                />
                <select
                  className="card px-2 py-1 text-sm text-ink-2"
                  value={z.type}
                  onChange={(e) => updateZone(zi, { type: e.target.value as ZoneType })}
                  aria-label="Zone type"
                >
                  {ZONE_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
                <button
                  className="text-xs text-ink-muted hover:text-ink-1 ml-auto"
                  onClick={() => setZones(zones.filter((_, i) => i !== zi))}
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        </section>

        <section className="card p-4">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-sm font-medium text-ink-1">Edge config (YAML)</h2>
            <button
              className="text-xs text-ink-2 hover:text-ink-1"
              onClick={async () => {
                await navigator.clipboard.writeText(yaml);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
            >
              {copied ? "Copied ✓" : "Copy"}
            </button>
          </div>
          <pre className="text-xs text-ink-2 overflow-x-auto font-mono leading-5">{yaml}</pre>
          <p className="text-xs text-ink-muted mt-2">
            {live
              ? "Fallback for boxes without a Supabase key: paste under camera: in edge/config.yaml."
              : "Paste under camera: in edge/config.yaml, or configure Supabase to push directly."}
          </p>
        </section>
      </div>
    </div>
  );
}
