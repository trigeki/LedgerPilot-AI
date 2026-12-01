import { timingSafeEqual } from "node:crypto";

import { type NextRequest, NextResponse } from "next/server";

// Optional single-user sign-in gate for deployments reachable from a network.
//
// * APP_USERNAME + APP_PASSWORD set  -> every page and API call requires HTTP Basic auth.
//   Basic auth sends credentials on every request: serve over HTTPS only.
// * API_TOKEN set                    -> /api/* requests are forwarded to the backend with
//   "Authorization: Bearer <API_TOKEN>". The token never reaches the browser, and any
//   Authorization header supplied by the client is replaced.
//
// Read at request time, so values can be supplied at container start-up.

function safeEqual(a: string, b: string): boolean {
  const ab = Buffer.from(a);
  const bb = Buffer.from(b);
  return ab.length === bb.length && timingSafeEqual(ab, bb);
}

function basicAuthOk(header: string | null, user: string, pass: string): boolean {
  if (!header?.toLowerCase().startsWith("basic ")) return false;
  let decoded = "";
  try {
    decoded = Buffer.from(header.slice(6).trim(), "base64").toString("utf8");
  } catch {
    return false;
  }
  const sep = decoded.indexOf(":");
  if (sep < 0) return false;
  // Evaluate both comparisons to avoid leaking which part was wrong through timing.
  const userOk = safeEqual(decoded.slice(0, sep), user);
  const passOk = safeEqual(decoded.slice(sep + 1), pass);
  return userOk && passOk;
}

export function proxy(request: NextRequest) {
  const user = process.env.APP_USERNAME ?? "";
  const pass = process.env.APP_PASSWORD ?? "";
  const token = process.env.API_TOKEN ?? "";
  const isApi = request.nextUrl.pathname.startsWith("/api/");
  const isHealth = request.nextUrl.pathname === "/api/health";

  if (user && pass && !isHealth && !basicAuthOk(request.headers.get("authorization"), user, pass)) {
    return new NextResponse("Authentication required", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="LedgerPilot AI", charset="UTF-8"', "Cache-Control": "no-store" },
    });
  }

  if (isApi) {
    const headers = new Headers(request.headers);
    headers.delete("authorization");
    if (token) headers.set("authorization", `Bearer ${token}`);
    return NextResponse.next({ request: { headers } });
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
