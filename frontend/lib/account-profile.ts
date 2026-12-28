export type SelfSelectableRole = "casual" | "pro";
export type AccountRole = SelfSelectableRole | "coach" | "org";
export type GamePreference = "league" | "valorant";
export type ThemePreference = "dark" | "light";
export type DashboardDensity = "comfortable" | "compact";

export type AccountProfile = {
  id: string;
  email: string;
  role: AccountRole;
  email_verified: boolean;
  created_at: string;
  display_name: string | null;
  bio: string | null;
  avatar_url: string | null;
  preferred_game: GamePreference;
  theme: ThemePreference;
  dashboard_density: DashboardDensity;
  email_product_updates: boolean;
};

const PENDING_ROLE_KEY_PREFIX = "benchmarkgg:pending-signup-role:";

function pendingRoleKey(email: string): string {
  return `${PENDING_ROLE_KEY_PREFIX}${email.trim().toLowerCase()}`;
}

export function savePendingSignupRole(email: string, role: SelfSelectableRole): void {
  window.localStorage.setItem(pendingRoleKey(email), role);
}

export function readPendingSignupRole(email: string): SelfSelectableRole | null {
  const key = pendingRoleKey(email);
  const role = window.localStorage.getItem(key);
  if (role === null) return null;
  if (role === "casual" || role === "pro") return role;
  window.localStorage.removeItem(key);
  throw new Error("The saved signup role is invalid. Choose your role again in Profile settings.");
}

export function clearPendingSignupRole(email: string): void {
  window.localStorage.removeItem(pendingRoleKey(email));
}

export function accountRoleLabel(role: AccountRole | undefined): string {
  switch (role) {
    case "pro":
      return "Pro";
    case "coach":
      return "Coach";
    case "org":
      return "Organization";
    case "casual":
    default:
      return "Player";
  }
}
