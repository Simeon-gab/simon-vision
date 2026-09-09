"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { SESSION_COOKIE, SESSION_MAX_AGE_S, sessionToken, timingSafeEqual } from "@/lib/auth";

export async function loginAction(_prev: { error: string } | null, formData: FormData): Promise<{ error: string }> {
  const expected = process.env.DASHBOARD_PASSWORD;
  if (!expected) redirect("/");
  const given = String(formData.get("password") ?? "");
  const next = String(formData.get("next") ?? "/");
  // Compare hashes so length never leaks and the compare is constant-time.
  if (!timingSafeEqual(await sessionToken(given), await sessionToken(expected))) {
    return { error: "Wrong password" };
  }
  (await cookies()).set(SESSION_COOKIE, await sessionToken(expected), {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: SESSION_MAX_AGE_S,
  });
  // Only allow same-origin relative targets.
  redirect(next.startsWith("/") && !next.startsWith("//") ? next : "/");
}
