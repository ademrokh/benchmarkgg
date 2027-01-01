export type GameKey = "valorant" | "league";
export type OrganizationRole = "owner" | "manager" | "coach" | "player";
export type InvitableRole = "manager" | "coach" | "player";
export type MembershipStatus = "active" | "removed";
export type InvitationStatus = "pending" | "expired" | "accepted" | "revoked";

export type Organization = {
  id: string;
  name: string;
  slug: string;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
  membership_id: string;
  role: OrganizationRole;
};

export type OrganizationGameAccount = {
  id: string;
  game: GameKey;
  game_name: string;
  tag_line: string;
  region: string;
  platform: string;
  verified: boolean;
  riot_id: string;
};

export type OrganizationMember = {
  id: string;
  organization_id: string;
  user_id: string;
  email: string;
  display_name: string | null;
  role: OrganizationRole;
  status: MembershipStatus;
  joined_at: string;
  created_at: string;
  game_accounts: OrganizationGameAccount[];
};

export type OwnGameAccount = OrganizationGameAccount & {
  created_at: string;
};

export type OrganizationInvitation = {
  id: string;
  organization_id: string;
  email: string;
  role: InvitableRole;
  invited_by_membership_id: string;
  expires_at: string;
  created_at: string;
  accepted_at: string | null;
  accepted_by_user_id: string | null;
  revoked_at: string | null;
  status: InvitationStatus;
  accept_url: string | null;
};

export type InvitationAcceptResponse = {
  membership: OrganizationMember;
  organization_id: string;
  already_accepted: boolean;
};

export type EventType = "scrim" | "practice" | "rest" | "other";
export type EventStatus = "scheduled" | "cancelled";
export type ParticipantResponse = "invited" | "accepted" | "declined";
export type AvailabilityKind = "available" | "unavailable";

export type EventConflict = {
  type: "event" | "unavailable";
  membership_id: string;
  member_name: string | null;
  starts_at: string;
  ends_at: string;
  event_id: string | null;
  availability_id: string | null;
  title: string | null;
  note: string | null;
  message: string;
};

export type EventParticipant = {
  id: string;
  membership_id: string;
  user_id: string;
  email: string;
  display_name: string | null;
  role: OrganizationRole;
  response: ParticipantResponse;
  responded_at: string | null;
};

export type OrganizationEvent = {
  id: string;
  organization_id: string;
  title: string;
  description: string | null;
  event_type: EventType;
  game: GameKey | null;
  starts_at_utc: string;
  ends_at_utc: string;
  timezone: string;
  status: EventStatus;
  created_by_membership_id: string;
  created_at: string;
  updated_at: string;
  participants: EventParticipant[];
  conflicts: EventConflict[];
};

export type OrganizationEventList = {
  items: OrganizationEvent[];
  total: number;
  page: number;
  page_size: number;
};

export type MemberAvailability = {
  id: string;
  organization_id: string;
  membership_id: string;
  starts_at_utc: string;
  ends_at_utc: string;
  timezone: string;
  kind: AvailabilityKind;
  note: string | null;
  created_at: string;
  updated_at: string;
};

export type VODReviewStatus = "pending" | "in_review" | "completed";
export type VODCommentTag =
  | "mechanics"
  | "decision_making"
  | "positioning"
  | "communication"
  | "objective_play"
  | "other";

export type VODReview = {
  id: string;
  organization_id: string;
  subject_membership_id: string;
  subject_display_name: string | null;
  created_by_membership_id: string;
  created_by_display_name: string | null;
  game: GameKey;
  video_url: string;
  title: string | null;
  duration_ms: number | null;
  status: VODReviewStatus;
  created_at: string;
  updated_at: string;
};

export type VODComment = {
  id: string;
  review_id: string;
  created_by_membership_id: string;
  created_by_display_name: string | null;
  timestamp_ms: number;
  tag: VODCommentTag;
  body: string;
  created_at: string;
  updated_at: string;
};

export type VODReviewDetail = VODReview & {
  comments: VODComment[];
};

export type VODReviewList = {
  items: VODReview[];
  total: number;
  page: number;
  page_size: number;
};

export const GAME_LABELS: Record<GameKey, string> = {
  valorant: "Valorant",
  league: "League of Legends",
};

export const ROLE_LABELS: Record<OrganizationRole, string> = {
  owner: "Owner",
  manager: "Manager",
  coach: "Coach",
  player: "Player",
};

export const EVENT_TYPE_LABELS: Record<EventType, string> = {
  scrim: "Scrim",
  practice: "Practice",
  rest: "Rest block",
  other: "Other",
};

export const EVENT_STATUS_LABELS: Record<EventStatus, string> = {
  scheduled: "Scheduled",
  cancelled: "Cancelled",
};

export const PARTICIPANT_RESPONSE_LABELS: Record<ParticipantResponse, string> = {
  invited: "Invited",
  accepted: "Accepted",
  declined: "Declined",
};

export const AVAILABILITY_KIND_LABELS: Record<AvailabilityKind, string> = {
  available: "Available",
  unavailable: "Unavailable",
};

export const VOD_STATUS_LABELS: Record<VODReviewStatus, string> = {
  pending: "Pending",
  in_review: "In review",
  completed: "Completed",
};

export const VOD_TAG_LABELS: Record<VODCommentTag, string> = {
  mechanics: "Mechanics",
  decision_making: "Decision making",
  positioning: "Positioning",
  communication: "Communication",
  objective_play: "Objective play",
  other: "Other",
};

export const VOD_TAGS: VODCommentTag[] = [
  "mechanics",
  "decision_making",
  "positioning",
  "communication",
  "objective_play",
  "other",
];

export const STAFF_ROLES: OrganizationRole[] = ["owner", "manager", "coach"];

export function isStaffRole(role: OrganizationRole | undefined | null): boolean {
  return role === "owner" || role === "manager" || role === "coach";
}

export function isManagementRole(role: OrganizationRole | undefined | null): boolean {
  return role === "owner" || role === "manager";
}

export function memberLabel(member: Pick<OrganizationMember, "display_name" | "email"> | undefined): string {
  if (!member) return "Unknown member";
  return member.display_name?.trim() || member.email;
}

export function browserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

const FALLBACK_TIMEZONES = [
  "UTC",
  "Europe/London",
  "Europe/Paris",
  "Europe/Berlin",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "Asia/Tokyo",
  "Asia/Seoul",
  "Australia/Sydney",
];

export function timezoneOptions(current?: string): string[] {
  const values = new Set<string>();
  if (current) values.add(current);
  values.add(browserTimezone());
  values.add("UTC");
  try {
    const intl = Intl as typeof Intl & { supportedValuesOf?: (key: string) => string[] };
    const supported = intl.supportedValuesOf?.("timeZone");
    if (supported && supported.length > 0) {
      supported.forEach((zone) => values.add(zone));
    } else {
      FALLBACK_TIMEZONES.forEach((zone) => values.add(zone));
    }
  } catch {
    FALLBACK_TIMEZONES.forEach((zone) => values.add(zone));
  }
  return Array.from(values).sort((a, b) => a.localeCompare(b));
}

function zonedParts(date: Date, timeZone: string) {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).formatToParts(date);
  const values: Record<string, number> = {};
  for (const part of parts) {
    if (part.type !== "literal") values[part.type] = Number(part.value);
  }
  return {
    year: values.year,
    month: values.month,
    day: values.day,
    hour: values.hour % 24,
    minute: values.minute,
    second: values.second,
  };
}

export function localInputToUtcIso(localValue: string, timeZone: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(localValue);
  if (!match) throw new Error("Enter a valid date and time.");
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6] ?? "0");
  const targetAsUtc = Date.UTC(year, month - 1, day, hour, minute, second);
  let guess = targetAsUtc;
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const formatted = zonedParts(new Date(guess), timeZone);
    const actualAsUtc = Date.UTC(
      formatted.year,
      formatted.month - 1,
      formatted.day,
      formatted.hour,
      formatted.minute,
      formatted.second,
    );
    const difference = targetAsUtc - actualAsUtc;
    if (difference === 0) break;
    guess += difference;
  }
  const verified = zonedParts(new Date(guess), timeZone);
  if (
    verified.year !== year ||
    verified.month !== month ||
    verified.day !== day ||
    verified.hour !== hour ||
    verified.minute !== minute
  ) {
    throw new Error(
      `That local time does not exist in ${timeZone} because of a daylight-saving transition.`,
    );
  }
  return new Date(guess).toISOString();
}

export function utcIsoToLocalInput(isoValue: string, timeZone: string): string {
  const parts = zonedParts(new Date(isoValue), timeZone);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${parts.year}-${pad(parts.month)}-${pad(parts.day)}T${pad(parts.hour)}:${pad(parts.minute)}`;
}

export function formatDateTime(value: string, timeZone?: string): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone,
    }).format(new Date(value));
  } catch {
    return value;
  }
}

export function formatDate(value: string, timeZone?: string): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeZone,
    }).format(new Date(value));
  } catch {
    return value;
  }
}

export function formatTime(value: string, timeZone?: string): string {
  try {
    return new Intl.DateTimeFormat(undefined, {
      timeStyle: "short",
      timeZone,
    }).format(new Date(value));
  } catch {
    return value;
  }
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "Unknown duration";
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (value: number) => String(value).padStart(2, "0");
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${minutes}:${pad(seconds)}`;
}

export function formatTimestamp(ms: number): string {
  return formatDuration(ms);
}

export function parseDurationSeconds(value: string): number | null {
  const cleaned = value.trim();
  if (!cleaned) return null;
  if (/^\d+(\.\d+)?$/.test(cleaned)) {
    const seconds = Number(cleaned);
    if (!Number.isFinite(seconds) || seconds < 0) throw new Error("Duration must be zero or greater.");
    return Math.round(seconds * 1000);
  }
  const parts = cleaned.split(":");
  if (parts.length === 2 || parts.length === 3) {
    const numbers = parts.map((part) => Number(part));
    if (numbers.some((part) => !Number.isFinite(part) || part < 0)) {
      throw new Error("Duration must look like mm:ss or h:mm:ss.");
    }
    const seconds =
      parts.length === 2
        ? numbers[0] * 60 + numbers[1]
        : numbers[0] * 3600 + numbers[1] * 60 + numbers[2];
    return Math.round(seconds * 1000);
  }
  throw new Error("Duration must be seconds or mm:ss / h:mm:ss.");
}

export function parseTimestampInput(value: string): number {
  const cleaned = value.trim();
  if (!cleaned) throw new Error("Enter a timestamp.");
  if (/^\d+$/.test(cleaned)) {
    return Number(cleaned) * 1000;
  }
  const match = /^(\d+):([0-5]?\d)$/.exec(cleaned);
  if (match) {
    return (Number(match[1]) * 60 + Number(match[2])) * 1000;
  }
  const longMatch = /^(\d+):([0-5]?\d):([0-5]?\d)$/.exec(cleaned);
  if (longMatch) {
    return (
      (Number(longMatch[1]) * 3600 + Number(longMatch[2]) * 60 + Number(longMatch[3])) * 1000
    );
  }
  throw new Error("Timestamp must be seconds or mm:ss / h:mm:ss.");
}

export function embedUrlForVideo(
  videoUrl: string,
  parentHost: string | undefined,
  startSeconds = 0,
): { provider: "youtube" | "twitch"; src: string } | null {
  let parsed: URL;
  try {
    parsed = new URL(videoUrl);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:") return null;
  const host = parsed.hostname.toLowerCase();
  const start = Math.max(0, Math.floor(startSeconds));

  let youtubeId: string | null = null;
  if (host === "youtu.be") {
    youtubeId = parsed.pathname.split("/").filter(Boolean)[0] ?? null;
  } else if (host === "youtube.com" || host.endsWith(".youtube.com")) {
    if (parsed.pathname === "/watch") {
      youtubeId = parsed.searchParams.get("v");
    } else {
      const segments = parsed.pathname.split("/").filter(Boolean);
      if (["embed", "shorts", "live"].includes(segments[0] ?? "")) {
        youtubeId = segments[1] ?? null;
      }
    }
  }
  if (youtubeId && /^[A-Za-z0-9_-]{6,20}$/.test(youtubeId)) {
    const params = new URLSearchParams({ rel: "0" });
    if (start > 0) {
      params.set("start", String(start));
      params.set("autoplay", "1");
    }
    return {
      provider: "youtube",
      src: `https://www.youtube.com/embed/${encodeURIComponent(youtubeId)}?${params.toString()}`,
    };
  }

  if (!parentHost) return null;
  const parent = encodeURIComponent(parentHost);
  let twitchSrc: string | null = null;
  if (host === "clips.twitch.tv") {
    const slug = parsed.pathname.split("/").filter(Boolean)[0];
    if (slug && /^[A-Za-z0-9_-]+$/.test(slug)) {
      twitchSrc = `https://clips.twitch.tv/embed?clip=${encodeURIComponent(slug)}&parent=${parent}`;
    }
  } else if (host === "twitch.tv" || host.endsWith(".twitch.tv")) {
    if (host === "player.twitch.tv" || host === "www.twitch.tv" || host === "m.twitch.tv" || host === "twitch.tv") {
      const segments = parsed.pathname.split("/").filter(Boolean);
      const videoId =
        segments[0] === "videos" && /^\d+$/.test(segments[1] ?? "")
          ? segments[1]
          : parsed.searchParams.get("video")?.replace(/^v/, "");
      const channel = parsed.searchParams.get("channel") ??
        (segments[0] && segments[0] !== "videos" ? segments[0] : null);
      if (videoId && /^\d+$/.test(videoId)) {
        const params = new URLSearchParams({ video: videoId, parent: parentHost });
        if (start > 0) {
          const hours = Math.floor(start / 3600);
          const minutes = Math.floor((start % 3600) / 60);
          const seconds = start % 60;
          params.set("time", `${hours}h${minutes}m${seconds}s`);
          params.set("autoplay", "true");
        }
        twitchSrc = `https://player.twitch.tv/?${params.toString()}`;
      } else if (channel && /^[A-Za-z0-9_]+$/.test(channel)) {
        twitchSrc = `https://player.twitch.tv/?channel=${encodeURIComponent(channel)}&parent=${parent}`;
      }
    }
  }
  if (twitchSrc) return { provider: "twitch", src: twitchSrc };
  return null;
}
