"use client";

// Camera list + add/edit forms. RTSP passwords arrive masked; submitting
// the masked value leaves the stored URL untouched.

import { useActionState, useTransition } from "react";
import type { CameraRow } from "@/lib/data/cameras";
import { addCameraAction, saveCameraAction, setCameraActiveAction, type CameraActionResult } from "@/app/cameras/actions";

const BLUE = "#2a78d6";

function Msg({ state }: { state: CameraActionResult | null }) {
  if (!state) return null;
  return (
    <p className="text-xs" style={{ color: state.ok ? "var(--delta-good)" : "var(--status-critical)" }} role="status">
      {state.ok ? "Saved" : state.error}
    </p>
  );
}

function CameraForm({ cam }: { cam: CameraRow & { rtsp_masked: string } }) {
  const [state, action, pending] = useActionState(saveCameraAction, null);
  const [toggling, startToggle] = useTransition();
  return (
    <form action={action} className="card p-4 flex flex-col gap-2">
      <input type="hidden" name="camera_id" value={cam.camera_id} />
      <div className="flex items-center gap-3 flex-wrap">
        <input
          name="label"
          defaultValue={cam.label}
          className="card px-2 py-1 text-sm text-ink-1 w-40"
          aria-label="Camera label"
        />
        <span className="text-xs text-ink-muted font-mono">{cam.camera_id.slice(0, 8)}</span>
        <span
          className="text-xs ml-auto"
          style={{ color: cam.active ? "var(--status-good)" : "var(--ink-muted)" }}
        >
          {cam.active ? "● active" : "○ inactive"}
        </span>
        <button
          type="button"
          className="text-xs text-ink-2 hover:text-ink-1 disabled:opacity-40"
          disabled={toggling}
          onClick={() => startToggle(() => setCameraActiveAction(cam.camera_id, !cam.active))}
        >
          {cam.active ? "Deactivate" : "Activate"}
        </button>
      </div>
      <input
        name="rtsp_url"
        defaultValue={cam.rtsp_masked}
        className="card px-2 py-1 text-sm text-ink-1 font-mono"
        aria-label="RTSP URL"
        spellCheck={false}
      />
      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={pending}
          className="px-3 py-1 text-sm rounded-md text-white disabled:opacity-40"
          style={{ background: BLUE }}
        >
          {pending ? "Saving…" : "Save"}
        </button>
        <Msg state={state} />
      </div>
    </form>
  );
}

function AddForm() {
  const [state, action, pending] = useActionState(addCameraAction, null);
  return (
    <form action={action} className="card p-4 flex flex-col gap-2">
      <h2 className="text-sm font-medium text-ink-1">Add a camera</h2>
      <input
        name="label"
        placeholder="label, e.g. showroom-left"
        className="card px-2 py-1 text-sm text-ink-1"
        required
      />
      <input
        name="rtsp_url"
        placeholder="rtsp://user:password@192.168.1.64:554/stream1"
        className="card px-2 py-1 text-sm text-ink-1 font-mono"
        required
        spellCheck={false}
      />
      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={pending}
          className="px-3 py-1 text-sm rounded-md text-white disabled:opacity-40"
          style={{ background: BLUE }}
        >
          {pending ? "Adding…" : "Add camera"}
        </button>
        <Msg state={state} />
      </div>
      <p className="text-xs text-ink-muted">
        The edge box picks new cameras up from its config; add the camera id to <code>cameras:</code> in
        /etc/simon-vision/config.yaml and restart the service. Zones are drawn in the zone editor.
      </p>
    </form>
  );
}

export function CameraAdmin({ cameras }: { cameras: (CameraRow & { rtsp_masked: string })[] }) {
  return (
    <div className="grid lg:grid-cols-2 gap-4">
      <div className="flex flex-col gap-3">
        {cameras.length === 0 && <p className="text-sm text-ink-muted">No cameras yet.</p>}
        {cameras.map((c) => (
          <CameraForm key={c.camera_id} cam={c} />
        ))}
      </div>
      <AddForm />
    </div>
  );
}
