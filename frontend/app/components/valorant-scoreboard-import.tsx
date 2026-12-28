"use client";

import Image from "next/image";
import { useEffect, useId, useRef, useState } from "react";
import { apiFetch } from "../../lib/api";
import { SavedScoreboardsPanel } from "./scoreboard-analysis";

type ScoreboardPlayer = {
  player_name: string;
  team: "team_a" | "team_b";
  agent: string | null;
  acs: number | null;
  performance_score: number | null;
  kills: number | null;
  deaths: number | null;
  assists: number | null;
  adr: number | null;
  headshot_pct: number | null;
  kast_pct: number | null;
  first_kills: number | null;
  first_deaths: number | null;
  trades: number | null;
  plants: number | null;
  defuses: number | null;
  multi_kills: number | null;
};

type ScoreboardDraft = {
  source_format: "ingame" | "tracker_gg";
  map_name: string | null;
  queue: string | null;
  played_at: string | null;
  team_a_rounds: number | null;
  team_b_rounds: number | null;
  tracked_player_index: number | null;
  players: ScoreboardPlayer[];
  validation_errors: string[];
};

type SavedScoreboardEdit = Omit<ScoreboardDraft, "validation_errors"> & {
  match_id: string;
};

type Confirmation = Omit<ScoreboardDraft, "validation_errors" | "map_name" | "queue"> & {
  map_name: string;
  queue: string;
  played_at: string | null;
};

type ScoreboardConfirmationResponse = {
  match_id: string;
  source: string;
  player_name: string;
  rating_overall: number | null;
  image_retained: boolean;
  saved_at: string;
};

type Props = {
  accountId: string;
  onImported: () => void;
};

const playerFields: Record<ScoreboardDraft["source_format"], { key: keyof ScoreboardPlayer; label: string }[]> = {
  ingame: [
    { key: "player_name", label: "Player" },
    { key: "team", label: "Team" },
    { key: "agent", label: "Agent" },
    { key: "kills", label: "K" },
    { key: "deaths", label: "D" },
    { key: "assists", label: "A" },
    { key: "performance_score", label: "Perf. score" },
    { key: "trades", label: "Trades" },
    { key: "first_kills", label: "First bloods" },
    { key: "plants", label: "Plants" },
    { key: "defuses", label: "Defuses" },
  ],
  tracker_gg: [
    { key: "player_name", label: "Player" },
    { key: "team", label: "Team" },
    { key: "agent", label: "Agent" },
    { key: "kills", label: "K" },
    { key: "deaths", label: "D" },
    { key: "assists", label: "A" },
    { key: "acs", label: "ACS" },
    { key: "adr", label: "ADR" },
    { key: "headshot_pct", label: "HS %" },
    { key: "kast_pct", label: "KAST %" },
    { key: "first_kills", label: "FK" },
    { key: "first_deaths", label: "FD" },
    { key: "multi_kills", label: "Multikills" },
  ],
};

const agentThumbnails = [
  { name: "Astra", slug: "astra" },
  { name: "Breach", slug: "breach" },
  { name: "Brimstone", slug: "brimstone" },
  { name: "Chamber", slug: "chamber" },
  { name: "Clove", slug: "clove" },
  { name: "Cypher", slug: "cypher" },
  { name: "Deadlock", slug: "deadlock" },
  { name: "Fade", slug: "fade" },
  { name: "Gekko", slug: "gekko" },
  { name: "Harbor", slug: "harbor" },
  { name: "Hush", slug: "hush" },
  { name: "Iso", slug: "iso" },
  { name: "Jett", slug: "jett" },
  { name: "KAY/O", slug: "kay-o" },
  { name: "Killjoy", slug: "killjoy" },
  { name: "Miks", slug: "miks" },
  { name: "Neon", slug: "neon" },
  { name: "Omen", slug: "omen" },
  { name: "Phoenix", slug: "phoenix" },
  { name: "Raze", slug: "raze" },
  { name: "Reyna", slug: "reyna" },
  { name: "Sage", slug: "sage" },
  { name: "Skye", slug: "skye" },
  { name: "Sova", slug: "sova" },
  { name: "Tejo", slug: "tejo" },
  { name: "Veto", slug: "veto" },
  { name: "Viper", slug: "viper" },
  { name: "Vyse", slug: "vyse" },
  { name: "Waylay", slug: "waylay" },
  { name: "Yoru", slug: "yoru" },
] as const;

function getAgentThumbnail(agent: string | null) {
  if (!agent) return null;
  const slug = agent.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return agentThumbnails.find((thumbnail) => thumbnail.slug === slug) ?? null;
}

function localDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

export default function ValorantScoreboardImport({ accountId, onImported }: Props) {
  const agentPickerId = useId();
  const agentSearchRef = useRef<HTMLInputElement>(null);
  const agentPickerTriggerRefs = useRef(new Map<number, HTMLButtonElement>());
  const fileInput = useRef<HTMLInputElement>(null);
  const scoreboardEditorRef = useRef<HTMLDivElement>(null);
  const [format, setFormat] = useState<"ingame" | "tracker_gg">("ingame");
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState<ScoreboardDraft | null>(null);
  const [agentPickerRow, setAgentPickerRow] = useState<number | null>(null);
  const [agentSearch, setAgentSearch] = useState("");
  const [playedAt, setPlayedAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [validated, setValidated] = useState(false);
  const [editingMatchId, setEditingMatchId] = useState<string | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);
  const visiblePlayerFields = draft ? playerFields[draft.source_format] : playerFields.ingame;
  const agentPickerPlayer =
    agentPickerRow !== null && draft ? draft.players[agentPickerRow] ?? null : null;
  const filteredAgentThumbnails = agentThumbnails.filter((thumbnail) =>
    thumbnail.name.toLowerCase().includes(agentSearch.trim().toLowerCase()),
  );

  useEffect(() => {
    if (agentPickerRow !== null) agentSearchRef.current?.focus();
  }, [agentPickerRow]);

  useEffect(() => {
    if (editingMatchId) {
      scoreboardEditorRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [editingMatchId]);

  useEffect(() => {
    const rowIndex = agentPickerRow;
    if (rowIndex === null) return;

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        if (rowIndex !== null) agentPickerTriggerRefs.current.get(rowIndex)?.focus();
        setAgentPickerRow(null);
        setAgentSearch("");
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [agentPickerRow]);

  function updateDraft(update: (current: ScoreboardDraft) => ScoreboardDraft) {
    setDraft((current) => current && update(current));
    setValidated(false);
    setErrors([]);
    setMessage("");
  }

  function chooseAgent(index: number, agent: string | null) {
    updateDraft((current) => ({
      ...current,
      players: current.players.map((player, row) => (row === index ? { ...player, agent } : player)),
    }));
    setAgentPickerRow(null);
    setAgentSearch("");
    agentPickerTriggerRefs.current.get(index)?.focus();
  }

  async function extract(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setErrors(["Choose a screenshot first."]);
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setErrors(["Screenshot exceeds the 5 MB limit."]);
      return;
    }
    setBusy(true);
    setErrors([]);
    setMessage("");
    try {
      const body = new FormData();
      body.set("screenshot", file);
      body.set("source_format", format);
      const result = await apiFetch<ScoreboardDraft>(
        `/valorant/accounts/${accountId}/scoreboard/extract`,
        { method: "POST", body },
      );
      setDraft(result);
      setAgentPickerRow(null);
      setAgentSearch("");
      setPlayedAt(localDateTime(result.played_at));
      setValidated(false);
      setErrors(result.validation_errors);
      setMessage("Review and correct the extracted scoreboard before saving.");
    } catch (error) {
      setErrors([error instanceof Error ? error.message : "Could not read the screenshot."]);
    } finally {
      setBusy(false);
    }
  }

  async function editSavedMatch(matchId: string) {
    setBusy(true);
    setErrors([]);
    setMessage("");
    try {
      const saved = await apiFetch<SavedScoreboardEdit>(
        `/valorant/accounts/${accountId}/scoreboard/${matchId}`,
      );
      const { match_id: savedMatchId, ...scoreboard } = saved;
      setEditingMatchId(savedMatchId);
      setDraft({ ...scoreboard, validation_errors: [] });
      setFormat(scoreboard.source_format);
      setPlayedAt(localDateTime(scoreboard.played_at));
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setAgentPickerRow(null);
      setAgentSearch("");
      setValidated(false);
      setMessage("Edit the saved scoreboard, then validate before saving changes.");
    } catch (error) {
      setErrors([error instanceof Error ? error.message : "Could not load the saved scoreboard for editing."]);
    } finally {
      setBusy(false);
    }
  }

  function makePayload(current: ScoreboardDraft): Confirmation {
    return {
      source_format: current.source_format,
      map_name: current.map_name?.trim() ?? "",
      queue: current.queue?.trim() ?? "",
      played_at: playedAt ? new Date(playedAt).toISOString() : null,
      team_a_rounds: current.team_a_rounds,
      team_b_rounds: current.team_b_rounds,
      tracked_player_index: current.tracked_player_index,
      players: current.players,
    };
  }

  async function validateDraft() {
    if (!draft) return;
    setBusy(true);
    setErrors([]);
    setMessage("");
    try {
      const result = await apiFetch<{ validation_errors: string[] }>(
        `/valorant/accounts/${accountId}/scoreboard/validate`,
        { method: "POST", body: JSON.stringify(makePayload(draft)) },
      );
      setErrors(result.validation_errors);
      setValidated(result.validation_errors.length === 0);
      setMessage(
        result.validation_errors.length === 0
          ? `Scoreboard is valid. You can save ${editingMatchId ? "the changes" : "the match"}.`
          : "Correct the listed issues, then validate again.",
      );
    } catch (error) {
      setErrors([error instanceof Error ? error.message : "Could not validate the scoreboard."]);
    } finally {
      setBusy(false);
    }
  }

  async function confirmDraft() {
    if (!draft || !validated) return;
    setBusy(true);
    setErrors([]);
    setMessage("");
    try {
      const isEditing = editingMatchId !== null;
      await apiFetch<ScoreboardConfirmationResponse>(
        isEditing
          ? `/valorant/accounts/${accountId}/scoreboard/${editingMatchId}`
          : `/valorant/accounts/${accountId}/scoreboard/confirm`,
        {
          method: isEditing ? "PUT" : "POST",
          body: JSON.stringify(makePayload(draft)),
        },
      );
      setHistoryRefreshKey((value) => value + 1);
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setDraft(null);
      setEditingMatchId(null);
      setAgentPickerRow(null);
      setAgentSearch("");
      setPlayedAt("");
      setValidated(false);
      setMessage(
        isEditing
          ? "Saved match updated."
          : "Match saved. The screenshot was discarded; you can analyze it from Saved scoreboard matches.",
      );
      onImported();
    } catch (error) {
      setErrors([error instanceof Error ? error.message : "Could not save the scoreboard."]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel scoreboard-import" aria-labelledby="scoreboard-import-heading">
      <div className="panel-heading">
        <div>
          <p className="panel-kicker">
            {editingMatchId ? "EDIT SAVED MATCH" : "LOCAL OCR · NO IMAGE STORAGE"}
          </p>
          <h3 id="scoreboard-import-heading">
            {editingMatchId ? "Edit saved scoreboard" : "Import a scoreboard screenshot"}
          </h3>
        </div>
      </div>
      {!editingMatchId && (
        <p className="panel-footnote">
          PaddleOCR reads the screenshot on this API server. Edit the roster and verify the values before saving;
          only the confirmed match table is stored.
        </p>
      )}
      <p className="panel-footnote">
        AI analysis is optional. When requested, only numeric match stats and anonymous team averages are sent
        to OpenRouter; player names and screenshots are never sent.
      </p>
      {!editingMatchId && (
        <form className="link-form scoreboard-upload" onSubmit={extract}>
          <label className="form-field">
            <span>Screenshot type</span>
            <select
              value={format}
              disabled={Boolean(draft) || busy}
              onChange={(event) => setFormat(event.target.value as "ingame" | "tracker_gg")}
            >
              <option value="ingame">In-game scoreboard</option>
              <option value="tracker_gg">Tracker.gg scoreboard</option>
            </select>
          </label>
          <label className="form-field">
            <span>Screenshot file · PNG, JPEG, or WebP · max 5 MB</span>
            <span className={`scoreboard-file-picker${busy ? " is-disabled" : ""}`}>
              <input
                className="scoreboard-file-input"
                type="file"
                ref={fileInput}
                accept="image/png,image/jpeg,image/webp"
                aria-label="Choose a scoreboard screenshot"
                disabled={busy}
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setDraft(null);
                  setAgentPickerRow(null);
                  setAgentSearch("");
                  setErrors([]);
                  setMessage("");
                }}
              />
              <span className="scoreboard-file-button">Choose file</span>
              <span className={`scoreboard-file-name${file ? " has-file" : ""}`} aria-live="polite">
                {file?.name ?? "No screenshot selected"}
              </span>
            </span>
          </label>
          <button className="button button-purple" type="submit" disabled={busy || !file || Boolean(draft)}>
            {busy ? "Working…" : "Read screenshot"}
          </button>
        </form>
      )}

      {draft && (
        <div className="scoreboard-editor" ref={scoreboardEditorRef}>
          <div className="scoreboard-meta">
            <label className="form-field">
              <span>Map</span>
              <input
                value={draft.map_name ?? ""}
                onChange={(event) => updateDraft((current) => ({ ...current, map_name: event.target.value }))}
                maxLength={100}
              />
            </label>
            <label className="form-field">
              <span>Queue</span>
              <select
                value={draft.queue ?? ""}
                onChange={(event) => updateDraft((current) => ({ ...current, queue: event.target.value }))}
              >
                <option value="">Select queue</option>
                <option value="competitive">Competitive</option>
                <option value="unrated">Unrated</option>
                <option value="swiftplay">Swiftplay</option>
                <option value="deathmatch">Deathmatch</option>
                <option value="spike_rush">Spike Rush</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="form-field">
              <span>Played at</span>
              <input
                type="datetime-local"
                value={playedAt}
                onChange={(event) => {
                  setPlayedAt(event.target.value);
                  setValidated(false);
                  setErrors([]);
                }}
              />
            </label>
            <label className="form-field">
              <span>Team A rounds</span>
              <input
                type="number"
                min={0}
                max={50}
                value={draft.team_a_rounds ?? ""}
                onChange={(event) =>
                  updateDraft((current) => ({
                    ...current,
                    team_a_rounds: event.target.value === "" ? null : Number(event.target.value),
                  }))
                }
              />
            </label>
            <label className="form-field">
              <span>Team B rounds</span>
              <input
                type="number"
                min={0}
                max={50}
                value={draft.team_b_rounds ?? ""}
                onChange={(event) =>
                  updateDraft((current) => ({
                    ...current,
                    team_b_rounds: event.target.value === "" ? null : Number(event.target.value),
                  }))
                }
              />
            </label>
            <label className="form-field">
              <span>Your scoreboard row</span>
              <select
                value={draft.tracked_player_index ?? ""}
                onChange={(event) =>
                  updateDraft((current) => ({
                    ...current,
                    tracked_player_index: event.target.value === "" ? null : Number(event.target.value),
                  }))
                }
              >
                <option value="">Select your row</option>
                {draft.players.map((player, index) => (
                  <option key={`${index}-${player.player_name}`} value={index}>
                    {player.player_name || `Player ${index + 1}`}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="scoreboard-table-hint">
            Scroll horizontally to review the full table. Choose each agent by its local portrait and verify it
            against the screenshot; correct any unreadable values before validating.
          </p>
          <div
            className="table-scroll scoreboard-table-scroll"
            role="region"
            aria-label="Editable scoreboard player statistics"
            tabIndex={0}
          >
            <table className={`data-table scoreboard-table scoreboard-table--${draft.source_format}`}>
              <thead>
                <tr>
                  <th>Tracked</th>
                  {visiblePlayerFields.map((field) => <th key={field.key}>{field.label}</th>)}
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {draft.players.map((player, index) => (
                  <tr key={`${index}-${player.player_name}`}>
                    <td>
                      <input
                        aria-label={`Select ${player.player_name || `player ${index + 1}`} as your row`}
                        type="radio"
                        name="tracked-player"
                        checked={draft.tracked_player_index === index}
                        onChange={() =>
                          updateDraft((current) => ({ ...current, tracked_player_index: index }))
                        }
                      />
                    </td>
                    {visiblePlayerFields.map((field) => {
                      const value = player[field.key];
                      const isTeam = field.key === "team";
                      const isName = field.key === "player_name";
                      const isAgent = field.key === "agent";
                      const agentThumbnail = isAgent ? getAgentThumbnail(player.agent) : null;
                      return (
                        <td key={field.key} className={isAgent ? "scoreboard-agent-cell" : undefined}>
                          {isTeam ? (
                            <select
                              aria-label={`Team for ${player.player_name || `player ${index + 1}`}`}
                              value={player.team}
                              onChange={(event) =>
                                updateDraft((current) => ({
                                  ...current,
                                  players: current.players.map((item, row) =>
                                    row === index
                                      ? { ...item, team: event.target.value as ScoreboardPlayer["team"] }
                                      : item,
                                  ),
                                }))
                              }
                            >
                              <option value="team_a">Team A</option>
                              <option value="team_b">Team B</option>
                            </select>
                          ) : isAgent ? (
                            <button
                              ref={(element) => {
                                if (element) agentPickerTriggerRefs.current.set(index, element);
                                else agentPickerTriggerRefs.current.delete(index);
                              }}
                              className="scoreboard-agent-trigger"
                              type="button"
                              aria-label={`Choose agent for ${player.player_name || `player ${index + 1}`}`}
                              aria-expanded={agentPickerRow === index}
                              aria-controls={agentPickerId}
                              disabled={busy}
                              onClick={() => {
                                setAgentSearch("");
                                setAgentPickerRow((current) => (current === index ? null : index));
                              }}
                            >
                              {agentThumbnail ? (
                                <Image
                                  src={`/valorant/agents/${agentThumbnail.slug}.png`}
                                  alt=""
                                  className="scoreboard-agent-thumbnail"
                                  width={34}
                                  height={34}
                                />
                              ) : (
                                <span className="scoreboard-agent-placeholder" aria-hidden="true">?</span>
                              )}
                              <span className="scoreboard-agent-trigger-name">
                                {player.agent || "Choose agent"}
                              </span>
                              <svg viewBox="0 0 16 16" aria-hidden="true" focusable="false">
                                <path
                                  d="m3.5 6 4.5 4.5L12.5 6"
                                  fill="none"
                                  stroke="currentColor"
                                  strokeWidth="1.8"
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                />
                              </svg>
                            </button>
                          ) : (
                            <input
                              aria-label={`${field.label} for ${player.player_name || `player ${index + 1}`}`}
                              type={isName ? "text" : "number"}
                              step={isName ? undefined : "any"}
                              min={isName ? undefined : 0}
                              max={
                                ["headshot_pct", "kast_pct"].includes(field.key)
                                  ? 100
                                  : undefined
                              }
                              value={value ?? ""}
                              onChange={(event) =>
                                updateDraft((current) => ({
                                  ...current,
                                  players: current.players.map((item, row) => {
                                    if (row !== index) return item;
                                    const updated = { ...item };
                                    if (field.key === "player_name") {
                                      updated.player_name = event.target.value;
                                    } else {
                                      const number = event.target.value === "" ? null : Number(event.target.value);
                                      switch (field.key) {
                                        case "kills":
                                          updated.kills = number;
                                          break;
                                        case "deaths":
                                          updated.deaths = number;
                                          break;
                                        case "assists":
                                          updated.assists = number;
                                          break;
                                        case "acs":
                                          updated.acs = number;
                                          break;
                                        case "performance_score":
                                          updated.performance_score = number;
                                          break;
                                        case "adr":
                                          updated.adr = number;
                                          break;
                                        case "headshot_pct":
                                          updated.headshot_pct = number;
                                          break;
                                        case "kast_pct":
                                          updated.kast_pct = number;
                                          break;
                                        case "first_kills":
                                          updated.first_kills = number;
                                          break;
                                        case "first_deaths":
                                          updated.first_deaths = number;
                                          break;
                                        case "trades":
                                          updated.trades = number;
                                          break;
                                        case "plants":
                                          updated.plants = number;
                                          break;
                                        case "defuses":
                                          updated.defuses = number;
                                          break;
                                        case "multi_kills":
                                          updated.multi_kills = number;
                                          break;
                                      }
                                    }
                                    return updated;
                                  }),
                                }))
                              }
                            />
                          )}
                        </td>
                      );
                    })}
                    <td>
                      <button
                        className="text-button danger-button"
                        type="button"
                        disabled={busy}
                        onClick={() => {
                          updateDraft((current) => ({
                            ...current,
                            players: current.players.filter((_, row) => row !== index),
                            tracked_player_index:
                              current.tracked_player_index === index
                                ? null
                                : current.tracked_player_index !== null &&
                                    current.tracked_player_index > index
                                  ? current.tracked_player_index - 1
                                  : current.tracked_player_index,
                          }));
                          setAgentPickerRow(null);
                          setAgentSearch("");
                        }}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {agentPickerRow !== null && agentPickerPlayer && (
            <section
              className="scoreboard-agent-picker"
              id={agentPickerId}
              aria-labelledby={`${agentPickerId}-title`}
            >
              <div className="scoreboard-agent-picker-heading">
                <div>
                  <p className="scoreboard-agent-picker-kicker">AGENT SELECTION</p>
                  <h4 id={`${agentPickerId}-title`}>
                    Choose for {agentPickerPlayer.player_name || `Player ${agentPickerRow + 1}`}
                  </h4>
                  <p>Compare the local portraits with the uploaded scoreboard.</p>
                </div>
                <button
                  className="text-button"
                  type="button"
                  onClick={() => {
                    if (agentPickerRow !== null) {
                      agentPickerTriggerRefs.current.get(agentPickerRow)?.focus();
                    }
                    setAgentPickerRow(null);
                    setAgentSearch("");
                  }}
                >
                  Close
                </button>
              </div>
              <label className="scoreboard-agent-search">
                <span>Find an agent</span>
                <input
                  ref={agentSearchRef}
                  type="search"
                  value={agentSearch}
                  onChange={(event) => setAgentSearch(event.target.value)}
                  placeholder="Search agents"
                />
              </label>
              <div className="scoreboard-agent-picker-grid">
                <button
                  className={`scoreboard-agent-choice scoreboard-agent-choice--empty${agentPickerPlayer.agent ? "" : " selected"}`}
                  type="button"
                  aria-pressed={!agentPickerPlayer.agent}
                  onClick={() => chooseAgent(agentPickerRow, null)}
                >
                  <span className="scoreboard-agent-placeholder" aria-hidden="true">?</span>
                  <span>Unknown / unassigned</span>
                </button>
                {filteredAgentThumbnails.map((thumbnail) => (
                  <button
                    className={`scoreboard-agent-choice${agentPickerPlayer.agent === thumbnail.name ? " selected" : ""}`}
                    key={thumbnail.slug}
                    type="button"
                    aria-pressed={agentPickerPlayer.agent === thumbnail.name}
                    onClick={() => chooseAgent(agentPickerRow, thumbnail.name)}
                  >
                    <Image
                      src={`/valorant/agents/${thumbnail.slug}.png`}
                      alt=""
                      width={42}
                      height={42}
                    />
                    <span>{thumbnail.name}</span>
                  </button>
                ))}
                {filteredAgentThumbnails.length === 0 && (
                  <p className="scoreboard-agent-empty">No matching agents.</p>
                )}
              </div>
            </section>
          )}
          <div className="scoreboard-actions">
            <button
              className="text-button"
              type="button"
              disabled={busy || draft.players.length >= 20}
              onClick={() => {
                updateDraft((current) => ({
                  ...current,
                  players: [
                    ...current.players,
                    {
                      player_name: "",
                      team:
                        current.players.filter((player) => player.team === "team_a").length < 5
                          ? "team_a"
                          : "team_b",
                      agent: null,
                      acs: null,
                      performance_score: null,
                      kills: null,
                      deaths: null,
                      assists: null,
                      adr: null,
                      headshot_pct: null,
                      kast_pct: null,
                      first_kills: null,
                      first_deaths: null,
                      trades: null,
                      plants: null,
                      defuses: null,
                      multi_kills: null,
                    },
                  ],
                }));
                setAgentPickerRow(null);
                setAgentSearch("");
              }}
            >
              Add player row
            </button>
            <button className="button button-green" type="button" disabled={busy} onClick={validateDraft}>
              Validate table
            </button>
            <button
              className="button button-purple"
              type="button"
              disabled={busy || !validated}
              onClick={confirmDraft}
            >
              {editingMatchId ? "Save changes" : "Save match and discard screenshot"}
            </button>
            <button
              className="text-button"
              type="button"
              disabled={busy}
              onClick={() => {
                const wasEditing = editingMatchId !== null;
                setDraft(null);
                setEditingMatchId(null);
                setFile(null);
                setAgentPickerRow(null);
                setAgentSearch("");
                if (fileInput.current) fileInput.current.value = "";
                setPlayedAt("");
                setValidated(false);
                setErrors([]);
                setMessage(wasEditing ? "Edit canceled." : "Screenshot discarded.");
              }}
            >
              {editingMatchId ? "Cancel edit" : "Discard"}
            </button>
          </div>
        </div>
      )}
      {errors.length > 0 && (
        <ul className="form-error" role="alert">
          {errors.map((error) => <li key={error}>{error}</li>)}
        </ul>
      )}
      {message && <p className="sync-note" role="status">{message}</p>}
      <SavedScoreboardsPanel
        key={`${accountId}:${historyRefreshKey}`}
        accountId={accountId}
        onEdit={editSavedMatch}
        disabled={busy || Boolean(draft) || Boolean(file)}
      />
    </section>
  );
}
