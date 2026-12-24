"use client";

import { useRef, useState } from "react";
import { apiFetch } from "../../lib/api";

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

type Confirmation = Omit<ScoreboardDraft, "validation_errors" | "map_name" | "queue"> & {
  map_name: string;
  queue: string;
  played_at: string | null;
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

function localDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

export default function ValorantScoreboardImport({ accountId, onImported }: Props) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [format, setFormat] = useState<"ingame" | "tracker_gg">("ingame");
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState<ScoreboardDraft | null>(null);
  const [playedAt, setPlayedAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [validated, setValidated] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const visiblePlayerFields = draft ? playerFields[draft.source_format] : playerFields.ingame;

  function updateDraft(update: (current: ScoreboardDraft) => ScoreboardDraft) {
    setDraft((current) => current && update(current));
    setValidated(false);
    setErrors([]);
    setMessage("");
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
          ? "Scoreboard is valid. You can save the match."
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
      await apiFetch(`/valorant/accounts/${accountId}/scoreboard/confirm`, {
        method: "POST",
        body: JSON.stringify(makePayload(draft)),
      });
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setDraft(null);
      setPlayedAt("");
      setValidated(false);
      setMessage("Match table saved. The screenshot was discarded.");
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
          <p className="panel-kicker">LOCAL OCR · NO IMAGE STORAGE</p>
          <h3 id="scoreboard-import-heading">Import a scoreboard screenshot</h3>
        </div>
      </div>
      <p className="panel-footnote">
        PaddleOCR reads the screenshot on this API server. Edit the roster and verify the values before saving;
        only the confirmed match table is stored.
      </p>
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

      {draft && (
        <div className="scoreboard-editor">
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
            Scroll horizontally to review the full table. Correct any unreadable values before validating.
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
                      return (
                        <td key={field.key}>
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
                          ) : (
                            <input
                              aria-label={`${field.label} for ${player.player_name || `player ${index + 1}`}`}
                              type={isName || field.key === "agent" ? "text" : "number"}
                              step={isName || field.key === "agent" ? undefined : "any"}
                              min={isName || field.key === "agent" ? undefined : 0}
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
                                    } else if (field.key === "agent") {
                                      updated.agent = event.target.value || null;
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
                        onClick={() =>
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
                          }))
                        }
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="scoreboard-actions">
            <button
              className="text-button"
              type="button"
              disabled={busy || draft.players.length >= 20}
              onClick={() =>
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
                }))
              }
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
              Save match and discard screenshot
            </button>
            <button
              className="text-button"
              type="button"
              disabled={busy}
              onClick={() => {
                setDraft(null);
                setFile(null);
                if (fileInput.current) fileInput.current.value = "";
                setPlayedAt("");
                setErrors([]);
                setMessage("Screenshot discarded.");
              }}
            >
              Discard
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
    </section>
  );
}
