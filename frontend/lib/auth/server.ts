import { createNeonAuth } from "@neon/auth/next/server";

const baseUrl =
  process.env.NEON_AUTH_BASE_URL ??
  "https://ep-falling-frog-bhzb9kbm.neonauth.c-10.eu-central-1.aws.neon.tech/neondb/auth";

const isProductionBuild = process.env.NEXT_PHASE === "phase-production-build";
const cookieSecret =
  process.env.NEON_AUTH_COOKIE_SECRET ??
  (process.env.NODE_ENV === "production" && !isProductionBuild
    ? undefined
    : "local-development-neon-auth-cookie-secret");

if (!cookieSecret) {
  throw new Error("NEON_AUTH_COOKIE_SECRET must contain at least 32 characters.");
}

export const auth = createNeonAuth({
  baseUrl,
  cookies: {
    secret: cookieSecret,
  },
  logLevel: process.env.NODE_ENV === "production" ? "warn" : "debug",
});
