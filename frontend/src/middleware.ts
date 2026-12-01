import { NextResponse, type NextRequest } from "next/server";

// Fast redirect for signed-out visitors. Real authorization is enforced by the backend on
// every API call; the client shell also checks the role.
export function middleware(req: NextRequest) {
  if (!req.cookies.get("tt_session")) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.searchParams.set("next", req.nextUrl.pathname);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = { matcher: ["/admin/:path*", "/partner/:path*", "/agency/:path*"] };
