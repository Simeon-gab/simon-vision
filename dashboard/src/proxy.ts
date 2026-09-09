// Request gate (Next 16 "proxy", formerly middleware). Every page except
// /login requires a valid session cookie when DASHBOARD_PASSWORD is set.

import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, gateEnabled, isValidSession } from "@/lib/auth";

export default async function proxy(request: NextRequest) {
  if (!gateEnabled()) return NextResponse.next();
  const { pathname, search } = request.nextUrl;
  if (pathname === "/login" || pathname === "/logout") return NextResponse.next();
  if (await isValidSession(request.cookies.get(SESSION_COOKIE)?.value)) return NextResponse.next();

  const url = request.nextUrl.clone();
  url.pathname = "/login";
  url.search = "";
  url.searchParams.set("next", pathname + search);
  return NextResponse.redirect(url);
}

export const config = {
  // Everything except Next internals and static files.
  matcher: ["/((?!_next/|favicon.ico|.*\\.(?:png|jpg|svg|ico|css|js|map)$).*)"],
};
