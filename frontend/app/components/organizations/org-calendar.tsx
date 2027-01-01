"use client";

import { FormEvent, useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../../lib/api";
import {
  AVAILABILITY_KIND_LABELS,
  EVENT_STATUS_LABELS,
  EVENT_TYPE_LABELS,
  GAME_LABELS,
  PARTICIPANT_RESPONSE_LABELS,
  browserTimezone,
  formatDateTime,
  formatTime,
  isManagementRole,
  isStaffRole,
  localInputToUtcIso,
  memberLabel,
  timezoneOptions,
  utcIsoToLocalInput,
  type AvailabilityKind,
  type EventConflict,
  type EventType,
  type GameKey,
  type MemberAvailability,
  type Organization,
  type OrganizationEvent,
  type OrganizationEventList,
  type OrganizationMember,
} from "../../../lib/organizations";
import { ErrorBanner, SuccessBanner } from "./org-common";

const EVENT_TYPES: EventType[] = ["scrim", "practice", "rest", "other"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function monthStart(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

function monthBounds(date: Date): { start: Date; end: Date } {
  return {
    start: new Date(date.getFullYear(), date.getMonth(), 1),
    end: new Date(date.getFullYear(), date.getMonth() + 1, 1),
  };
}

function dateKeyInTimezone(isoValue: string, timeZone: string): string {
  try {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(new Date(isoValue));
    let year = "";
    let month = "";
    let day = "";
    for (const part of parts) {
      if (part.type === "year") year = part.value;
      if (part.type === "month") month = part.value;
      if (part.type === "day") day = part.value;
    }
    return `${year}-${month}-${day}`;
  } catch {
    return isoValue.slice(0, 10);
  }
}

function localDateKey(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function calendarCells(month: Date): Date[] {
  const first = monthStart(month);
  const startOffset = first.getDay();
  const cellStart = new Date(first.getFullYear(), first.getMonth(), 1 - startOffset);
  return Array.from({ length: 42 }, (_, index) => {
    return new Date(cellStart.getFullYear(), cellStart.getMonth(), cellStart.getDate() + index);
  });
}

function extractConflictDetail(detail: unknown): EventConflict[] | null {
  if (typeof detail !== "object" || detail === null) return null;
  const conflicts = (detail as { conflicts?: unknown }).conflicts;
  if (!Array.isArray(conflicts)) return null;
  return conflicts as EventConflict[];
}

type EventFormState = {
  id: string | null;
  title: string;
  description: string;
  eventType: EventType;
  game: "" | GameKey;
  timezone: string;
  startsLocal: string;
  endsLocal: string;
  participantIds: string[];
};

function defaultEventForm(timezone: string, currentMembershipId: string): EventFormState {
  const now = new Date();
  const start = new Date(now.getTime() + 60 * 60 * 1000);
  start.setMinutes(0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  return {
    id: null,
    title: "",
    description: "",
    eventType: "practice",
    game: "",
    timezone,
    startsLocal: utcIsoToLocalInput(start.toISOString(), timezone),
    endsLocal: utcIsoToLocalInput(end.toISOString(), timezone),
    participantIds: [currentMembershipId],
  };
}

function eventToForm(event: OrganizationEvent): EventFormState {
  return {
    id: event.id,
    title: event.title,
    description: event.description ?? "",
    eventType: event.event_type,
    game: event.game ?? "",
    timezone: event.timezone,
    startsLocal: utcIsoToLocalInput(event.starts_at_utc, event.timezone),
    endsLocal: utcIsoToLocalInput(event.ends_at_utc, event.timezone),
    participantIds: event.participants.map((participant) => participant.membership_id),
  };
}

export default function OrgCalendar({
  organization,
  members,
}: {
  organization: Organization;
  members: OrganizationMember[];
}) {
  const currentMembershipId = organization.membership_id;
  const canManageEvents = isStaffRole(organization.role);
  const canManageAllAvailability = isManagementRole(organization.role);

  const [viewerTimezone, setViewerTimezone] = useState("UTC");
  const [month, setMonth] = useState(() => monthStart(new Date()));
  const [view, setView] = useState<"agenda" | "calendar">("agenda");
  const [events, setEvents] = useState<OrganizationEvent[]>([]);
  const [eventTotal, setEventTotal] = useState(0);
  const [eventsLoading, setEventsLoading] = useState(true);
  const [eventsError, setEventsError] = useState("");
  const [eventsVersion, setEventsVersion] = useState(0);
  const [savedConflictMap, setSavedConflictMap] = useState<Record<string, EventConflict[]>>({});
  const [success, setSuccess] = useState("");

  const [gameFilter, setGameFilter] = useState<"all" | GameKey>("all");
  const [typeFilter, setTypeFilter] = useState<"all" | EventType>("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "scheduled" | "cancelled">("all");
  const [memberFilter, setMemberFilter] = useState<string>("all");
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);

  const [availability, setAvailability] = useState<MemberAvailability[]>([]);
  const [availabilityLoading, setAvailabilityLoading] = useState(true);
  const [availabilityError, setAvailabilityError] = useState("");
  const [availabilityVersion, setAvailabilityVersion] = useState(0);

  const [showEventForm, setShowEventForm] = useState(false);
  const [eventForm, setEventForm] = useState<EventFormState>(() =>
    defaultEventForm("UTC", currentMembershipId),
  );
  const [eventFormError, setEventFormError] = useState("");
  const [eventSaving, setEventSaving] = useState(false);
  const [conflicts, setConflicts] = useState<EventConflict[]>([]);

  const [availabilityKind, setAvailabilityKind] = useState<AvailabilityKind>("unavailable");
  const [availabilityTimezone, setAvailabilityTimezone] = useState("UTC");
  const [availabilityStart, setAvailabilityStart] = useState("");
  const [availabilityEnd, setAvailabilityEnd] = useState("");
  const [availabilityNote, setAvailabilityNote] = useState("");
  const [availabilityFormError, setAvailabilityFormError] = useState("");
  const [availabilitySaving, setAvailabilitySaving] = useState(false);

  const activeMembers = members.filter((member) => member.status === "active");
  const memberById = new Map(members.map((member) => [member.id, member]));
  const zones = timezoneOptions(eventForm.timezone);
  const availabilityZones = timezoneOptions(availabilityTimezone);

  useEffect(() => {
    const detected = browserTimezone();
    if (detected === "UTC") return;
    queueMicrotask(() => {
      setViewerTimezone(detected);
      setAvailabilityTimezone(detected);
      setEventForm((current) => ({ ...current, timezone: detected }));
    });
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function loadEvents() {
      setEventsLoading(true);
      setEventsError("");
      const bounds = monthBounds(month);
      const params = new URLSearchParams({
        start: bounds.start.toISOString(),
        end: bounds.end.toISOString(),
        page: "1",
        page_size: "100",
      });
      try {
        const result = await apiFetch<OrganizationEventList>(
          `/organizations/${organization.id}/events?${params.toString()}`,
        );
        if (!cancelled) {
          setEvents(result.items);
          setEventTotal(result.total);
        }
      } catch (caughtError) {
        if (!cancelled) {
          setEventsError(
            caughtError instanceof Error ? caughtError.message : "Could not load team events.",
          );
        }
      } finally {
        if (!cancelled) setEventsLoading(false);
      }
    }
    void loadEvents();
    return () => {
      cancelled = true;
    };
  }, [organization.id, month, eventsVersion]);

  useEffect(() => {
    let cancelled = false;
    async function loadAvailability() {
      setAvailabilityLoading(true);
      setAvailabilityError("");
      try {
        const result = await apiFetch<MemberAvailability[]>(
          `/organizations/${organization.id}/availability`,
        );
        if (!cancelled) setAvailability(result);
      } catch (caughtError) {
        if (!cancelled) {
          setAvailabilityError(
            caughtError instanceof Error
              ? caughtError.message
              : "Could not load availability blocks.",
          );
        }
      } finally {
        if (!cancelled) setAvailabilityLoading(false);
      }
    }
    void loadAvailability();
    return () => {
      cancelled = true;
    };
  }, [organization.id, availabilityVersion]);

  const filteredEvents = events.filter((event) => {
    if (gameFilter !== "all" && event.game !== gameFilter) return false;
    if (typeFilter !== "all" && event.event_type !== typeFilter) return false;
    if (statusFilter !== "all" && event.status !== statusFilter) return false;
    if (
      memberFilter !== "all" &&
      !event.participants.some((participant) => participant.membership_id === memberFilter)
    ) {
      return false;
    }
    return true;
  });

  const selectedEvent = events.find((event) => event.id === selectedEventId) ?? null;

  const filteredAvailability = availability.filter((entry) => {
    if (memberFilter === "all") return true;
    return entry.membership_id === memberFilter;
  });

  function openCreateForm() {
    setEventForm(defaultEventForm(viewerTimezone, currentMembershipId));
    setEventFormError("");
    setConflicts([]);
    setShowEventForm(true);
    setSuccess("");
  }

  function openEditForm(event: OrganizationEvent) {
    setEventForm(eventToForm(event));
    setEventFormError("");
    setConflicts([]);
    setShowEventForm(true);
    setSuccess("");
  }

  async function saveEvent(forceConflicts: boolean) {
    let startsAt: string;
    let endsAt: string;
    try {
      startsAt = localInputToUtcIso(eventForm.startsLocal, eventForm.timezone);
      endsAt = localInputToUtcIso(eventForm.endsLocal, eventForm.timezone);
    } catch (caughtError) {
      setEventFormError(
        caughtError instanceof Error ? caughtError.message : "Enter valid start and end times.",
      );
      return;
    }
    if (new Date(endsAt).getTime() <= new Date(startsAt).getTime()) {
      setEventFormError("End time must be after start time.");
      return;
    }
    setEventSaving(true);
    setEventFormError("");
    setSuccess("");
    const isEdit = eventForm.id !== null;
    const payload = {
      title: eventForm.title.trim(),
      description: eventForm.description.trim() || null,
      event_type: eventForm.eventType,
      game: eventForm.game || null,
      starts_at: startsAt,
      ends_at: endsAt,
      timezone: eventForm.timezone,
      participant_membership_ids: eventForm.participantIds,
      confirm_conflicts: forceConflicts,
    };
    try {
      const saved = await apiFetch<OrganizationEvent>(
        `/organizations/${organization.id}/events${isEdit ? `/${eventForm.id}` : ""}${
          forceConflicts ? "?confirm_conflicts=true" : ""
        }`,
        {
          method: isEdit ? "PATCH" : "POST",
          body: JSON.stringify(payload),
        },
      );
      setConflicts([]);
      if (saved.conflicts.length > 0) {
        setSavedConflictMap((current) => ({ ...current, [saved.id]: saved.conflicts }));
      } else if (savedConflictMap[saved.id]) {
        setSavedConflictMap((current) => {
          const next = { ...current };
          delete next[saved.id];
          return next;
        });
      }
      const message =
        saved.conflicts.length > 0
          ? `Saved "${saved.title}" with an explicit conflict override. The conflicts are shown on the event.`
          : isEdit
            ? `Updated "${saved.title}".`
            : `Created "${saved.title}".`;
      setShowEventForm(false);
      setSelectedEventId(saved.id);
      setEventsVersion((value) => value + 1);
      setSuccess(message);
    } catch (caughtError) {
      if (caughtError instanceof ApiError && caughtError.status === 409) {
        const conflictList = extractConflictDetail(caughtError.detail);
        if (conflictList && conflictList.length > 0) {
          setConflicts(conflictList);
          setEventFormError(
            "Scheduling conflict detected. Review the conflicts below before explicitly overriding them.",
          );
          return;
        }
      }
      setEventFormError(
        caughtError instanceof Error ? caughtError.message : "Could not save the event.",
      );
    } finally {
      setEventSaving(false);
    }
  }

  function handleEventSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void saveEvent(false).catch((caughtError) => {
      setEventFormError(
        caughtError instanceof Error ? caughtError.message : "Could not save the event.",
      );
    });
  }

  async function deleteEvent(event: OrganizationEvent) {
    if (
      !window.confirm(
        "Delete this event? Events with attendee responses are cancelled instead of deleted.",
      )
    ) {
      return;
    }
    setSuccess("");
    setEventsError("");
    try {
      await apiFetch<void>(`/organizations/${organization.id}/events/${event.id}`, {
        method: "DELETE",
      });
      if (selectedEventId === event.id) setSelectedEventId(null);
      setEventsVersion((value) => value + 1);
      setSuccess("Event removed.");
    } catch (caughtError) {
      setEventsError(caughtError instanceof Error ? caughtError.message : "Could not delete event.");
    }
  }

  async function respondToEvent(event: OrganizationEvent, response: "accepted" | "declined") {
    setEventsError("");
    setSuccess("");
    try {
      const updated = await apiFetch<OrganizationEvent>(
        `/organizations/${organization.id}/events/${event.id}/response`,
        {
          method: "PUT",
          body: JSON.stringify({ response }),
        },
      );
      setEvents((current) =>
        current.map((item) => (item.id === updated.id ? updated : item)),
      );
      setSuccess(`Your response to "${event.title}" was saved.`);
    } catch (caughtError) {
      setEventsError(
        caughtError instanceof Error ? caughtError.message : "Could not save your response.",
      );
    }
  }

  async function createAvailability(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAvailabilityFormError("");
    setAvailabilitySaving(true);
    try {
      let startsAt: string;
      let endsAt: string;
      try {
        startsAt = localInputToUtcIso(availabilityStart, availabilityTimezone);
        endsAt = localInputToUtcIso(availabilityEnd, availabilityTimezone);
      } catch (caughtError) {
        setAvailabilityFormError(
          caughtError instanceof Error ? caughtError.message : "Enter valid start and end times.",
        );
        return;
      }
      if (new Date(endsAt).getTime() <= new Date(startsAt).getTime()) {
        setAvailabilityFormError("End time must be after start time.");
        return;
      }
      await apiFetch<MemberAvailability>(`/organizations/${organization.id}/availability`, {
        method: "POST",
        body: JSON.stringify({
          starts_at: startsAt,
          ends_at: endsAt,
          timezone: availabilityTimezone,
          kind: availabilityKind,
          note: availabilityNote.trim() || null,
        }),
      });
      setAvailabilityStart("");
      setAvailabilityEnd("");
      setAvailabilityNote("");
      setAvailabilityVersion((value) => value + 1);
      setSuccess("Availability block added.");
    } catch (caughtError) {
      setAvailabilityFormError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not create the availability block.",
      );
    } finally {
      setAvailabilitySaving(false);
    }
  }

  async function deleteAvailability(entry: MemberAvailability) {
    const ownEntry = entry.membership_id === currentMembershipId;
    if (!ownEntry && !canManageAllAvailability) return;
    let query = "";
    if (!ownEntry) {
      const reason = window.prompt(
        `Reason for removing ${memberLabel(memberById.get(entry.membership_id))}'s availability entry:`,
      );
      if (reason === null) return;
      if (!reason.trim()) {
        setAvailabilityError("A documented reason is required to remove another member's availability.");
        return;
      }
      query = `?reason=${encodeURIComponent(reason.trim())}`;
    } else if (!window.confirm("Remove this availability block?")) {
      return;
    }
    setAvailabilityError("");
    setSuccess("");
    try {
      await apiFetch<void>(
        `/organizations/${organization.id}/availability/${entry.id}${query}`,
        { method: "DELETE" },
      );
      setAvailabilityVersion((value) => value + 1);
      setSuccess("Availability block removed.");
    } catch (caughtError) {
      setAvailabilityError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not remove the availability block.",
      );
    }
  }

  const cells = calendarCells(month);
  const monthLabel = new Intl.DateTimeFormat(undefined, {
    month: "long",
    year: "numeric",
  }).format(month);
  const currentDateKey = localDateKey(new Date());

  return (
    <div className="org-stack">
      <section className="dashboard-card org-panel" aria-labelledby="events-heading">
        <div className="org-panel-heading">
          <div>
            <p className="panel-kicker">TEAM CALENDAR</p>
            <h2 id="events-heading">Events &amp; conflicts</h2>
            <p className="org-muted">
              Plan scrims, practice sessions, and rest blocks. Conflict checks use accepted events
              and explicit unavailable blocks only.
            </p>
          </div>
          {canManageEvents && (
            <button className="button button-purple org-small-button" onClick={openCreateForm} type="button">
              New event
            </button>
          )}
        </div>

        <ErrorBanner message={eventsError} />
        <SuccessBanner message={success} />

        {!canManageEvents && (
          <p className="form-info">
            Only owners, managers, and coaches can create or edit team events. You can respond to
            invitations and manage your own availability.
          </p>
        )}

        <div className="org-toolbar">
          <div className="org-view-toggle" role="group" aria-label="Calendar view">
            <button
              className={view === "agenda" ? "active" : ""}
              onClick={() => setView("agenda")}
              type="button"
            >
              Agenda / list
            </button>
            <button
              className={view === "calendar" ? "active" : ""}
              onClick={() => setView("calendar")}
              type="button"
            >
              Calendar
            </button>
          </div>
          <div className="org-month-nav">
            <button
              className="button button-outline org-small-button"
              onClick={() =>
                setMonth((current) => new Date(current.getFullYear(), current.getMonth() - 1, 1))
              }
              type="button"
            >
              ← Prev
            </button>
            <strong>{monthLabel}</strong>
            <button
              className="button button-outline org-small-button"
              onClick={() =>
                setMonth((current) => new Date(current.getFullYear(), current.getMonth() + 1, 1))
              }
              type="button"
            >
              Next →
            </button>
            <button
              className="button button-outline org-small-button"
              onClick={() => setMonth(monthStart(new Date()))}
              type="button"
            >
              Today
            </button>
          </div>
        </div>

        <div className="org-filter-grid">
          <label className="form-field">
            <span>Display timezone</span>
            <select
              onChange={(event) => setViewerTimezone(event.target.value)}
              value={viewerTimezone}
            >
              {timezoneOptions(viewerTimezone).map((zone) => (
                <option key={zone} value={zone}>
                  {zone}
                </option>
              ))}
            </select>
          </label>
          <label className="form-field">
            <span>Game</span>
            <select
              onChange={(event) => setGameFilter(event.target.value as "all" | GameKey)}
              value={gameFilter}
            >
              <option value="all">All games</option>
              <option value="valorant">Valorant</option>
              <option value="league">League of Legends</option>
            </select>
          </label>
          <label className="form-field">
            <span>Event type</span>
            <select
              onChange={(event) => setTypeFilter(event.target.value as "all" | EventType)}
              value={typeFilter}
            >
              <option value="all">All types</option>
              {EVENT_TYPES.map((type) => (
                <option key={type} value={type}>
                  {EVENT_TYPE_LABELS[type]}
                </option>
              ))}
            </select>
          </label>
          <label className="form-field">
            <span>Participant</span>
            <select
              onChange={(event) => setMemberFilter(event.target.value)}
              value={memberFilter}
            >
              <option value="all">All members</option>
              {members.map((member) => (
                <option key={member.id} value={member.id}>
                  {memberLabel(member)}
                  {member.status === "removed" ? " (removed)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label className="form-field">
            <span>Status</span>
            <select
              onChange={(event) =>
                setStatusFilter(event.target.value as "all" | "scheduled" | "cancelled")
              }
              value={statusFilter}
            >
              <option value="all">All statuses</option>
              <option value="scheduled">Scheduled</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </label>
        </div>

        {eventsLoading ? (
          <p className="org-muted">Loading events…</p>
        ) : (
          <>
            {eventTotal > events.length && (
              <p className="form-info">
                Showing the first {events.length} of {eventTotal} events in this month. Narrow the
                filters to find a specific event.
              </p>
            )}
            {view === "calendar" ? (
              <div className="org-calendar-wrap">
                <div className="org-calendar-grid" aria-label={`Calendar for ${monthLabel}`}>
                  {WEEKDAYS.map((day) => (
                    <div className="org-calendar-weekday" key={day}>
                      {day}
                    </div>
                  ))}
                  {cells.map((cell) => {
                    const inMonth = cell.getMonth() === month.getMonth();
                    const key = localDateKey(cell);
                    const dayEvents = filteredEvents.filter(
                      (event) => dateKeyInTimezone(event.starts_at_utc, viewerTimezone) === key,
                    );
                    return (
                      <div
                        className={`org-calendar-cell${inMonth ? "" : " outside-month"}${
                          key === currentDateKey ? " today" : ""
                        }`}
                        key={key}
                      >
                        <span className="org-calendar-day">{cell.getDate()}</span>
                        {dayEvents.map((event) => (
                          <button
                            className={`org-calendar-event event-type-${event.event_type}${
                              event.status === "cancelled" ? " cancelled" : ""
                            }`}
                            key={event.id}
                            onClick={() => setSelectedEventId(event.id)}
                            title={event.title}
                            type="button"
                          >
                            {formatTime(event.starts_at_utc, viewerTimezone)} {event.title}
                          </button>
                        ))}
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : filteredEvents.length === 0 ? (
              <p className="org-muted">No events match these filters for {monthLabel}.</p>
            ) : (
              <ul className="org-event-list">
                {filteredEvents.map((event) => (
                  <li
                    className={`org-event-card${event.status === "cancelled" ? " cancelled" : ""}${
                      selectedEventId === event.id ? " selected" : ""
                    }`}
                    key={event.id}
                  >
                    <div className="org-event-card-main">
                      <div>
                        <div className="org-badges">
                          <span className={`org-pill event-type-pill-${event.event_type}`}>
                            {EVENT_TYPE_LABELS[event.event_type]}
                          </span>
                          {event.game && (
                            <span className="org-pill org-pill-soft">
                              {GAME_LABELS[event.game]}
                            </span>
                          )}
                          <span
                            className={`org-pill ${
                              event.status === "cancelled"
                                ? "org-pill-danger"
                                : "org-pill-good"
                            }`}
                          >
                            {EVENT_STATUS_LABELS[event.status]}
                          </span>
                        </div>
                        <strong>{event.title}</strong>
                        <p className="org-meta-line">
                          {formatDateTime(event.starts_at_utc, viewerTimezone)} –{" "}
                          {formatDateTime(event.ends_at_utc, viewerTimezone)} ({viewerTimezone})
                        </p>
                      </div>
                      <button
                        className="button button-outline org-small-button"
                        onClick={() => setSelectedEventId(event.id)}
                        type="button"
                      >
                        Details
                      </button>
                    </div>
                    <p className="org-muted org-small-text">
                      {event.participants.length === 0
                        ? "No participants invited."
                        : event.participants
                            .map(
                              (participant) =>
                                `${memberLabel(memberById.get(participant.membership_id))}: ${
                                  PARTICIPANT_RESPONSE_LABELS[participant.response]
                                }`,
                            )
                            .join(" · ")}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}

        {canManageEvents && showEventForm && (
          <div className="org-subsection org-form-card">
            <div className="org-panel-heading">
              <h3>{eventForm.id ? "Edit event" : "Create team event"}</h3>
              <button
                className="button button-outline org-small-button"
                onClick={() => setShowEventForm(false)}
                type="button"
              >
                Close
              </button>
            </div>
            <ErrorBanner message={eventFormError} />
            {conflicts.length > 0 && (
              <div className="org-conflict-box" role="alert">
                <h4>Scheduling conflicts</h4>
                <ul>
                  {conflicts.map((conflict, index) => (
                    <li key={`${conflict.type}-${conflict.membership_id}-${conflict.starts_at}-${index}`}>
                      <strong>{conflict.member_name || "Member"}</strong>: {conflict.message}
                      <span>
                        {" "}
                        ({formatDateTime(conflict.starts_at, viewerTimezone)} –{" "}
                        {formatDateTime(conflict.ends_at, viewerTimezone)} in {viewerTimezone})
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="org-small-text">
                  Nothing has been saved yet. Explicitly override to schedule despite these
                  conflicts; the saved event will keep the warning for participants.
                </p>
                <button
                  className="button button-danger org-small-button"
                  disabled={eventSaving}
                  onClick={() => void saveEvent(true)}
                  type="button"
                >
                  {eventSaving ? "Saving…" : "Confirm and save despite conflicts"}
                </button>
              </div>
            )}
            <form className="org-form" onSubmit={handleEventSubmit}>
              <div className="org-form-grid-two">
                <label className="form-field">
                  <span>Title</span>
                  <input
                    maxLength={160}
                    onChange={(event) =>
                      setEventForm((current) => ({ ...current, title: event.target.value }))
                    }
                    required
                    type="text"
                    value={eventForm.title}
                  />
                </label>
                <label className="form-field">
                  <span>Event type</span>
                  <select
                    onChange={(event) =>
                      setEventForm((current) => ({
                        ...current,
                        eventType: event.target.value as EventType,
                      }))
                    }
                    value={eventForm.eventType}
                  >
                    {EVENT_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {EVENT_TYPE_LABELS[type]}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="form-field">
                  <span>Game (optional)</span>
                  <select
                    onChange={(event) =>
                      setEventForm((current) => ({
                        ...current,
                        game: event.target.value as "" | GameKey,
                      }))
                    }
                    value={eventForm.game}
                  >
                    <option value="">No specific game</option>
                    <option value="valorant">Valorant</option>
                    <option value="league">League of Legends</option>
                  </select>
                </label>
                <label className="form-field">
                  <span>Timezone (IANA)</span>
                  <select
                    onChange={(event) => {
                      const nextTimezone = event.target.value;
                      setEventForm((current) => ({ ...current, timezone: nextTimezone }));
                    }}
                    value={eventForm.timezone}
                  >
                    {zones.map((zone) => (
                      <option key={zone} value={zone}>
                        {zone}
                      </option>
                    ))}
                  </select>
                  <small>
                    Start and end times are entered in this timezone and stored as UTC.
                  </small>
                </label>
                <label className="form-field">
                  <span>Starts at ({eventForm.timezone})</span>
                  <input
                    onChange={(event) =>
                      setEventForm((current) => ({ ...current, startsLocal: event.target.value }))
                    }
                    required
                    type="datetime-local"
                    value={eventForm.startsLocal}
                  />
                </label>
                <label className="form-field">
                  <span>Ends at ({eventForm.timezone})</span>
                  <input
                    onChange={(event) =>
                      setEventForm((current) => ({ ...current, endsLocal: event.target.value }))
                    }
                    required
                    type="datetime-local"
                    value={eventForm.endsLocal}
                  />
                </label>
              </div>
              <label className="form-field">
                <span>Description (optional)</span>
                <textarea
                  maxLength={2000}
                  onChange={(event) =>
                    setEventForm((current) => ({ ...current, description: event.target.value }))
                  }
                  rows={3}
                  value={eventForm.description}
                />
              </label>
              <fieldset className="org-fieldset">
                <legend>Participants</legend>
                {activeMembers.length === 0 ? (
                  <p className="org-muted">No active members available.</p>
                ) : (
                  <div className="org-checkbox-list">
                    {activeMembers.map((member) => (
                      <label className="org-checkbox-row" key={member.id}>
                        <input
                          checked={eventForm.participantIds.includes(member.id)}
                          onChange={(event) =>
                            setEventForm((current) => ({
                              ...current,
                              participantIds: event.target.checked
                                ? [...current.participantIds, member.id]
                                : current.participantIds.filter((id) => id !== member.id),
                            }))
                          }
                          type="checkbox"
                        />
                        <span>
                          {memberLabel(member)}{" "}
                          <small>({member.role})</small>
                        </span>
                      </label>
                    ))}
                  </div>
                )}
              </fieldset>
              <div className="org-actions">
                <button className="button button-purple" disabled={eventSaving} type="submit">
                  {eventSaving ? "Saving…" : eventForm.id ? "Save changes" : "Create event"}
                </button>
                <button
                  className="button button-outline"
                  onClick={() => setShowEventForm(false)}
                  type="button"
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        )}

        {selectedEvent && (
          <div className="org-subsection org-event-detail">
            <div className="org-panel-heading">
              <div>
                <p className="panel-kicker">EVENT DETAILS</p>
                <h3>{selectedEvent.title}</h3>
              </div>
              <button
                className="button button-outline org-small-button"
                onClick={() => setSelectedEventId(null)}
                type="button"
              >
                Close
              </button>
            </div>
            <div className="org-badges">
              <span className="org-pill org-pill-soft">
                {EVENT_TYPE_LABELS[selectedEvent.event_type]}
              </span>
              {selectedEvent.game && (
                <span className="org-pill org-pill-soft">{GAME_LABELS[selectedEvent.game]}</span>
              )}
              <span
                className={`org-pill ${
                  selectedEvent.status === "cancelled" ? "org-pill-danger" : "org-pill-good"
                }`}
              >
                {EVENT_STATUS_LABELS[selectedEvent.status]}
              </span>
            </div>
            <dl className="profile-details org-detail-list">
              <div>
                <dt>YOUR TIMEZONE</dt>
                <dd>
                  {formatDateTime(selectedEvent.starts_at_utc, viewerTimezone)} –{" "}
                  {formatDateTime(selectedEvent.ends_at_utc, viewerTimezone)} ({viewerTimezone})
                </dd>
              </div>
              <div>
                <dt>SOURCE TIMEZONE</dt>
                <dd>
                  {formatDateTime(selectedEvent.starts_at_utc, selectedEvent.timezone)} –{" "}
                  {formatDateTime(selectedEvent.ends_at_utc, selectedEvent.timezone)} (
                  {selectedEvent.timezone})
                </dd>
              </div>
              {selectedEvent.description && (
                <div>
                  <dt>DESCRIPTION</dt>
                  <dd>{selectedEvent.description}</dd>
                </div>
              )}
            </dl>
            {savedConflictMap[selectedEvent.id] && (
              <div className="org-conflict-box">
                <h4>Conflict override recorded</h4>
                <ul>
                  {savedConflictMap[selectedEvent.id].map((conflict, index) => (
                    <li key={`${conflict.type}-${conflict.membership_id}-${index}`}>
                      {conflict.member_name || "Member"}: {conflict.message} (
                      {formatDateTime(conflict.starts_at, viewerTimezone)} –{" "}
                      {formatDateTime(conflict.ends_at, viewerTimezone)})
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <h4>Participants</h4>
            {selectedEvent.participants.length === 0 ? (
              <p className="org-muted">No participants were added to this event.</p>
            ) : (
              <ul className="org-participant-list">
                {selectedEvent.participants.map((participant) => {
                  const isCurrentUser = participant.membership_id === currentMembershipId;
                  return (
                    <li key={participant.id}>
                      <span>
                        <strong>{memberLabel(memberById.get(participant.membership_id))}</strong>{" "}
                        <span
                          className={`org-pill ${
                            participant.response === "accepted"
                              ? "org-pill-good"
                              : participant.response === "declined"
                                ? "org-pill-danger"
                                : "org-pill-muted"
                          }`}
                        >
                          {PARTICIPANT_RESPONSE_LABELS[participant.response]}
                        </span>
                      </span>
                      {isCurrentUser && selectedEvent.status === "scheduled" && (
                        <span className="org-actions">
                          <button
                            className="button button-green org-small-button"
                            onClick={() => void respondToEvent(selectedEvent, "accepted")}
                            type="button"
                          >
                            Accept
                          </button>
                          <button
                            className="button button-outline org-small-button"
                            onClick={() => void respondToEvent(selectedEvent, "declined")}
                            type="button"
                          >
                            Decline
                          </button>
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            {canManageEvents && selectedEvent.status === "scheduled" && (
              <div className="org-actions">
                <button
                  className="button button-outline org-small-button"
                  onClick={() => openEditForm(selectedEvent)}
                  type="button"
                >
                  Edit event
                </button>
                <button
                  className="button button-danger org-small-button"
                  onClick={() => void deleteEvent(selectedEvent)}
                  type="button"
                >
                  Delete / cancel event
                </button>
              </div>
            )}
          </div>
        )}
      </section>

      <section className="dashboard-card org-panel" aria-labelledby="availability-heading">
        <p className="panel-kicker">PERSONAL AVAILABILITY</p>
        <h2 id="availability-heading">Availability &amp; unavailability</h2>
        <p className="org-muted">
          Add intervals when you can or cannot play. Explicit unavailable blocks trigger conflict
          warnings when a team event overlaps them; available blocks are informational.
        </p>
        <ErrorBanner message={availabilityError} />

        <form className="org-form org-form-card" onSubmit={createAvailability}>
          <div className="org-form-grid-three">
            <label className="form-field">
              <span>Kind</span>
              <select
                onChange={(event) => setAvailabilityKind(event.target.value as AvailabilityKind)}
                value={availabilityKind}
              >
                <option value="unavailable">Unavailable</option>
                <option value="available">Available</option>
              </select>
            </label>
            <label className="form-field">
              <span>Start ({availabilityTimezone})</span>
              <input
                onChange={(event) => setAvailabilityStart(event.target.value)}
                required
                type="datetime-local"
                value={availabilityStart}
              />
            </label>
            <label className="form-field">
              <span>End ({availabilityTimezone})</span>
              <input
                onChange={(event) => setAvailabilityEnd(event.target.value)}
                required
                type="datetime-local"
                value={availabilityEnd}
              />
            </label>
            <label className="form-field">
              <span>Timezone (IANA)</span>
              <select
                onChange={(event) => setAvailabilityTimezone(event.target.value)}
                value={availabilityTimezone}
              >
                {availabilityZones.map((zone) => (
                  <option key={zone} value={zone}>
                    {zone}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field org-span-two">
              <span>Note (optional)</span>
              <input
                maxLength={500}
                onChange={(event) => setAvailabilityNote(event.target.value)}
                placeholder="e.g. Work shift, exams, family dinner"
                type="text"
                value={availabilityNote}
              />
            </label>
          </div>
          <ErrorBanner message={availabilityFormError} />
          <button className="button button-purple org-small-button" disabled={availabilitySaving} type="submit">
            {availabilitySaving ? "Adding…" : "Add availability block"}
          </button>
        </form>

        <div className="org-subsection">
          <h3>Availability blocks</h3>
          {availabilityLoading ? (
            <p className="org-muted">Loading availability…</p>
          ) : filteredAvailability.length === 0 ? (
            <p className="org-muted">No availability blocks match these filters.</p>
          ) : (
            <ul className="org-availability-list">
              {filteredAvailability.map((entry) => {
                const ownEntry = entry.membership_id === currentMembershipId;
                const deletable = ownEntry || canManageAllAvailability;
                return (
                  <li className="org-availability-card" key={entry.id}>
                    <div className="org-member-main">
                      <div>
                        <strong>{memberLabel(memberById.get(entry.membership_id))}</strong>
                        <p className="org-meta-line">
                          {formatDateTime(entry.starts_at_utc, viewerTimezone)} –{" "}
                          {formatDateTime(entry.ends_at_utc, viewerTimezone)} ({viewerTimezone})
                        </p>
                        <p className="org-muted org-small-text">
                          Set in {entry.timezone}:{" "}
                          {formatDateTime(entry.starts_at_utc, entry.timezone)} –{" "}
                          {formatDateTime(entry.ends_at_utc, entry.timezone)}
                        </p>
                        {entry.note && <p className="org-small-text">Note: {entry.note}</p>}
                      </div>
                      <div className="org-badges">
                        <span
                          className={`org-pill ${
                            entry.kind === "unavailable" ? "org-pill-danger" : "org-pill-good"
                          }`}
                        >
                          {AVAILABILITY_KIND_LABELS[entry.kind]}
                        </span>
                        {deletable && (
                          <button
                            className="button button-danger org-small-button"
                            onClick={() => void deleteAvailability(entry)}
                            type="button"
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
