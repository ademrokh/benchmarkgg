"use client";

import { FormEvent, useRef, useState } from "react";
import { apiFetch } from "../../lib/api";
import type {
  AccountProfile,
  DashboardDensity,
  GamePreference,
  ThemePreference,
} from "../../lib/account-profile";

type ProfileSettingsProps = {
  profile: AccountProfile;
  onSaved: (profile: AccountProfile) => void;
};

export default function ProfileSettings({ profile, onSaved }: ProfileSettingsProps) {
  const [role, setRole] = useState(profile.role === "pro" ? "pro" : "casual");
  const [displayName, setDisplayName] = useState(profile.display_name ?? "");
  const [bio, setBio] = useState(profile.bio ?? "");
  const [preferredGame, setPreferredGame] = useState<GamePreference>(profile.preferred_game);
  const [theme, setTheme] = useState<ThemePreference>(profile.theme);
  const [density, setDensity] = useState<DashboardDensity>(profile.dashboard_density);
  const [emailProductUpdates, setEmailProductUpdates] = useState(profile.email_product_updates);
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!displayName.trim()) {
      setError("Display name cannot be empty.");
      setMessage("");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const settings = {
        display_name: displayName.trim(),
        bio: bio.trim(),
        preferred_game: preferredGame,
        theme,
        dashboard_density: density,
        email_product_updates: emailProductUpdates,
      };
      const updated = await apiFetch<AccountProfile>("/auth/me/profile", {
        method: "PATCH",
        body: JSON.stringify(roleCanBeChanged ? { ...settings, role } : settings),
      });
      setDisplayName(updated.display_name ?? "");
      setBio(updated.bio ?? "");
      onSaved(updated);
      setMessage("Your profile and preferences were saved.");
    } catch (caughtError) {
      setError(caughtError instanceof Error ? caughtError.message : "Could not save profile settings.");
    } finally {
      setBusy(false);
    }
  }

  async function uploadAvatar() {
    if (!avatarFile) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const formData = new FormData();
      formData.append("file", avatarFile);
      const updated = await apiFetch<AccountProfile>("/auth/me/avatar", {
        method: "POST",
        body: formData,
      });
      onSaved(updated);
      setAvatarFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setMessage("Your avatar was uploaded.");
    } catch (caughtError) {
      setError(caughtError instanceof Error ? caughtError.message : "Could not upload the avatar.");
    } finally {
      setBusy(false);
    }
  }

  async function removeAvatar() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const updated = await apiFetch<AccountProfile>("/auth/me/avatar", { method: "DELETE" });
      onSaved(updated);
      setAvatarFile(null);
      if (fileInput.current) fileInput.current.value = "";
      setMessage("Your avatar was removed.");
    } catch (caughtError) {
      setError(caughtError instanceof Error ? caughtError.message : "Could not remove the avatar.");
    } finally {
      setBusy(false);
    }
  }

  const avatarInitial = (displayName.trim().slice(0, 1) || profile.email.trim().slice(0, 1) || "B").toUpperCase();
  const roleCanBeChanged = profile.role === "casual" || profile.role === "pro";

  return (
    <section className="dashboard-card profile-settings" aria-labelledby="profile-settings-heading">
      <div className="profile-settings-heading">
        <div>
          <p className="panel-kicker">ACCOUNT CUSTOMIZATION</p>
          <h2 id="profile-settings-heading">Profile &amp; preferences</h2>
          <p>Your profile is private. These settings affect your own dashboard.</p>
        </div>
        <div className="profile-avatar" aria-label="Profile avatar">
          {profile.avatar_url ? (
            <img src={profile.avatar_url} alt="" />
          ) : (
            <span aria-hidden="true">{avatarInitial}</span>
          )}
        </div>
      </div>

      <div className="profile-avatar-controls">
        <label className="form-field">
          <span>Avatar image</span>
          <input
            ref={fileInput}
            accept="image/jpeg,image/png,image/webp"
            disabled={busy}
            onChange={(event) => {
              const file = event.target.files?.[0] ?? null;
              setError("");
              setMessage("");
              if (file && file.size > 5 * 1024 * 1024) {
                setAvatarFile(null);
                event.target.value = "";
                setError("Avatar images must be 5 MiB or smaller.");
                return;
              }
              setAvatarFile(file);
            }}
            type="file"
          />
          <small>JPEG, PNG, or WebP; max 5 MiB. Stored privately in Neon Object Storage.</small>
        </label>
        <div className="profile-avatar-actions">
          <button
            className="button button-purple"
            disabled={busy || !avatarFile}
            onClick={() => void uploadAvatar()}
            type="button"
          >
            Upload avatar
          </button>
          {profile.avatar_url && (
            <button className="text-button" disabled={busy} onClick={() => void removeAvatar()} type="button">
              Remove avatar
            </button>
          )}
        </div>
      </div>

      <form className="profile-settings-form" onSubmit={saveProfile}>
        <label className="form-field">
          <span>Display name</span>
          <input
            autoComplete="nickname"
            maxLength={80}
            onChange={(event) => setDisplayName(event.target.value)}
            required
            type="text"
            value={displayName}
          />
        </label>
        {roleCanBeChanged ? (
          <label className="form-field">
            <span>Account role</span>
            <select
              onChange={(event) => {
                if (event.target.value === "casual" || event.target.value === "pro") {
                  setRole(event.target.value);
                }
              }}
              value={role}
            >
              <option value="casual">Player</option>
              <option value="pro">Pro</option>
            </select>
          </label>
        ) : (
          <div className="form-field">
            <span>Account role</span>
            <p className="profile-role-label">{profile.role === "coach" ? "Coach" : "Organization"}</p>
          </div>
        )}
        <label className="form-field profile-bio-field">
          <span>Bio</span>
          <textarea
            maxLength={280}
            onChange={(event) => setBio(event.target.value)}
            rows={3}
            value={bio}
          />
        </label>
        <label className="form-field">
          <span>Default game</span>
          <select
            onChange={(event) => {
              if (event.target.value === "league" || event.target.value === "valorant") {
                setPreferredGame(event.target.value);
              }
            }}
            value={preferredGame}
          >
            <option value="valorant">Valorant</option>
            <option value="league">League of Legends</option>
          </select>
        </label>
        <label className="form-field">
          <span>Theme</span>
          <select
            onChange={(event) => {
              if (event.target.value === "light" || event.target.value === "dark") {
                setTheme(event.target.value);
              }
            }}
            value={theme}
          >
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </label>
        <label className="form-field">
          <span>Dashboard density</span>
          <select
            onChange={(event) => {
              if (event.target.value === "comfortable" || event.target.value === "compact") {
                setDensity(event.target.value);
              }
            }}
            value={density}
          >
            <option value="comfortable">Comfortable</option>
            <option value="compact">Compact</option>
          </select>
        </label>
        <label className="profile-email-preference">
          <input
            checked={emailProductUpdates}
            onChange={(event) => setEmailProductUpdates(event.target.checked)}
            type="checkbox"
          />
          <span>
            <strong>Product updates by email</strong>
            <small>Optional updates only. This preference is saved; email delivery is not configured yet.</small>
          </span>
        </label>
        {error && <p className="form-error" role="alert">{error}</p>}
        {message && <p className="form-success" role="status">{message}</p>}
        <button className="button button-purple" disabled={busy} type="submit">
          {busy ? "Saving…" : "Save profile settings"}
        </button>
      </form>
    </section>
  );
}
