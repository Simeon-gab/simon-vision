// Shared-password gate for the dashboard (Phase 4 v1).
// Enabled only when DASHBOARD_PASSWORD is set; without it the app is open,
// which is fine on localhost and wrong anywhere public. The session cookie
// holds a SHA-256 of the password with a fixed prefix, so rotating the
// password logs everyone out. Web Crypto only: this runs in both the Node
// server actions and the edge-runtime proxy.

export const SESSION_COOKIE = "simon_session";
export const SESSION_MAX_AGE_S = 60 * 60 * 24 * 30;

export function gateEnabled(): boolean {
  return Boolean(process.env.DASHBOARD_PASSWORD);
}

export async function sessionToken(password: string): Promise<string> {
  const bytes = new TextEncoder().encode(`simon-vision-dashboard:${password}`);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function timingSafeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

export async function isValidSession(cookieValue: string | undefined): Promise<boolean> {
  const pw = process.env.DASHBOARD_PASSWORD;
  if (!pw) return true;
  if (!cookieValue) return false;
  return timingSafeEqual(cookieValue, await sessionToken(pw));
}
