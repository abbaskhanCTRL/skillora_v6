import { NextRequest, NextResponse } from "next/server";

const protectedRoots = [
  "/dashboard",
  "/resume",
  "/profile",
  "/jobs",
  "/analyzer",
  "/gaps",
  "/workspace",
  "/roles",
  "/simulator",
  "/assessment",
  "/roadmap",
  "/market",
  "/reports",
  "/copilot",
  "/outcomes",
  "/settings",
  "/admin",
];
export function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (
    !protectedRoots.some(
      (root) => pathname === root || pathname.startsWith(`${root}/`),
    )
  )
    return NextResponse.next();
  // The client-set role cookie is deliberately mock-only when NEXT_PUBLIC_USE_MOCKS=true.
  // Live authentication and every authorization decision belong to the FastAPI backend.
  if (process.env.NEXT_PUBLIC_USE_MOCKS !== "true") return NextResponse.next();
  const role = request.cookies.get("skillora-demo")?.value;
  if (role !== "candidate" && role !== "admin") {
    const signIn = new URL("/signin", request.url);
    signIn.searchParams.set("next", `${pathname}${search}`);
    return NextResponse.redirect(signIn);
  }
  if (pathname.startsWith("/admin") && role !== "admin")
    return NextResponse.redirect(new URL("/403", request.url));
  return NextResponse.next();
}
export const config = {
  matcher: [
    "/dashboard/:path*",
    "/resume/:path*",
    "/profile/:path*",
    "/jobs/:path*",
    "/analyzer/:path*",
    "/gaps/:path*",
    "/workspace/:path*",
    "/roles/:path*",
    "/simulator/:path*",
    "/assessment/:path*",
    "/roadmap/:path*",
    "/market/:path*",
    "/reports/:path*",
    "/copilot/:path*",
    "/outcomes/:path*",
    "/settings/:path*",
    "/admin/:path*",
  ],
};
