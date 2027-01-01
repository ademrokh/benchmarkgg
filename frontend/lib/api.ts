"use client";

import { authClient } from "./auth/client";

export const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

type ApiErrorBody = { detail?: unknown };

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

let cachedBearer: { token: string; expiresAt: number } | null = null;

function detailMessage(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: unknown };
    if (typeof first.msg === "string") return first.msg;
  }
  if (typeof detail === "object" && detail !== null) {
    const message = (detail as { message?: unknown }).message;
    if (typeof message === "string") return message;
  }
  return null;
}

function extractDetail(body: unknown, fallback: string): string {
  if (typeof body !== "object" || body === null) return fallback;
  const detail = (body as ApiErrorBody).detail;
  return detailMessage(detail) ?? fallback;
}

function looksLikeJwt(value: string | undefined): value is string {
  return Boolean(value && value.split(".").length === 3);
}

function jwtExpiry(token: string): number {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(part)) as { exp?: unknown };
    return typeof payload.exp === "number" ? payload.exp * 1000 : 0;
  } catch {
    return 0;
  }
}

export function clearBearerToken(): void {
  cachedBearer = null;
}

export async function getBearerToken(): Promise<string | undefined> {
  if (cachedBearer && cachedBearer.expiresAt > Date.now() + 30_000) {
    return cachedBearer.token;
  }

  try {
    const response = await fetch("/api/auth/token", {
      credentials: "include",
      cache: "no-store",
    });
    if (response.ok) {
      const data = (await response.json()) as { token?: string };
      if (looksLikeJwt(data.token)) {
        const expiresAt = jwtExpiry(data.token) || Date.now() + 5 * 60_000;
        cachedBearer = { token: data.token, expiresAt };
        return data.token;
      }
    }
  } catch {
    cachedBearer = null;
  }

  try {
    const result = await authClient.getSession();
    const session = result.data?.session as { token?: string; access_token?: string } | undefined;
    const fallback = session?.token ?? session?.access_token;
    if (looksLikeJwt(fallback)) return fallback;
  } catch {
    return undefined;
  }
  return undefined;
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const accessToken = await getBearerToken();

  const headers = new Headers(options.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (
    options.body &&
    !(typeof FormData !== "undefined" && options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...options,
      headers,
      credentials: "include",
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    const origin = typeof window === "undefined" ? "the frontend origin" : window.location.origin;
    throw new Error(
      `Could not reach the Benchmark.gg API at ${apiBaseUrl}. Check that the API server is running and that ` +
        `CORS_ORIGINS includes ${origin}.`,
    );
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    const detail = typeof body === "object" && body !== null ? (body as ApiErrorBody).detail : null;
    throw new ApiError(
      extractDetail(body, `Request failed with status ${response.status}.`),
      response.status,
      detail,
    );
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
