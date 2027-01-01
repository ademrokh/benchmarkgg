import { auth } from "./lib/auth/server";

export default auth.middleware({
  loginUrl: "/login",
  publicRoutes: [
    "/",
    "/login",
    "/register",
    "/verify-email",
    "/invitations/accept",
    "/api/auth",
    "/brand-logo.png",
    "/game-logos",
    "/valorant",
  ],
});

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
