export type AuthErrorLike = {
  message?: string;
  status?: number;
  code?: string;
  error?: {
    message?: string;
    code?: string;
    status?: number;
  };
};

export function getAuthErrorMessage(error: unknown, fallback: string): string {
  if (error && typeof error === "object") {
    const candidate = error as AuthErrorLike;
    const message = candidate.error?.message ?? candidate.message;
    if (typeof message === "string" && message.trim()) {
      return message;
    }
  }
  return fallback;
}

export function isAuthApiError(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const candidate = error as AuthErrorLike;
  return typeof candidate.status === "number" || typeof candidate.error?.status === "number";
}

export function isEmailNotVerifiedError(error: unknown): boolean {
  if (!error || typeof error !== "object") return false;
  const candidate = error as AuthErrorLike;
  const codes = [candidate.code, candidate.error?.code].filter(Boolean).map((code) => code!.toUpperCase());
  const message = `${candidate.error?.message ?? ""} ${candidate.message ?? ""}`.toLowerCase();
  return (
    codes.includes("EMAIL_NOT_VERIFIED") ||
    codes.includes("EMAIL_NOT_CONFIRMED") ||
    message.includes("not verified") ||
    message.includes("not confirmed") ||
    message.includes("email verification")
  );
}
