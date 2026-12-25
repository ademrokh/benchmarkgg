"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";

export type GameKey = "valorant" | "league";

const GAME_OPTIONS: Array<{
  key: GameKey;
  label: string;
  shortLabel: string;
  description: string;
}> = [
  {
    key: "valorant",
    label: "Valorant",
    shortLabel: "Valorant",
    description: "Tactical shooter performance",
  },
  {
    key: "league",
    label: "League of Legends",
    shortLabel: "League",
    description: "MOBA laning, farming & matchups",
  },
];

function FallbackGameLogo({ game }: { game: GameKey }) {
  if (game === "valorant") {
    return (
      <svg viewBox="0 0 32 32" focusable="false">
        <path d="M4.2 6.2h8.1l8.2 16.5V27L4.2 11.8V6.2Z" fill="currentColor" />
        <path d="M27.8 6.2h-7.2l-4.9 9.9 4.8 5.7 7.3-10.4V6.2Z" fill="currentColor" opacity="0.86" />
      </svg>
    );
  }

  return (
    <svg viewBox="0 0 32 32" focusable="false">
      <path d="M6.6 4.8h7.2v15.1h11.6v7.3H6.6V4.8Z" fill="currentColor" />
      <path d="M19.4 4.8h6v7.1h-6z" fill="currentColor" opacity="0.65" />
    </svg>
  );
}

export function GameLogo({ game }: { game: GameKey }) {
  const [unavailableGame, setUnavailableGame] = useState<GameKey | null>(null);

  return (
    <span className={`game-logo game-logo-${game}`} aria-hidden="true">
      {unavailableGame === game ? (
        <FallbackGameLogo game={game} />
      ) : (
        <Image
          src={`/game-logos/${game}.png`}
          alt=""
          width={24}
          height={24}
          onError={() => setUnavailableGame(game)}
        />
      )}
    </span>
  );
}

function ChevronIcon() {
  return (
    <svg className="game-switcher-chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="m3.5 6 4.5 4.5L12.5 6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg className="game-switcher-check" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="m3.2 8.4 3.1 3.1 6.5-7" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function GameSwitcher({
  game,
  onChange,
}: {
  game: GameKey;
  onChange: (game: GameKey) => void;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const active = GAME_OPTIONS.find((option) => option.key === game) ?? GAME_OPTIONS[0];

  useEffect(() => {
    if (!open) return;

    function handlePointerDown(event: PointerEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  return (
    <div className="game-switcher" ref={rootRef}>
      <button
        className="game-switcher-trigger"
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Switch game. Current game: ${active.label}`}
        onClick={() => setOpen((value) => !value)}
      >
        <GameLogo game={active.key} />
        <span className="game-switcher-copy">
          <small>GAME</small>
          <strong>{active.shortLabel}</strong>
        </span>
        <ChevronIcon />
      </button>
      {open && (
        <div className="game-switcher-menu" role="menu" aria-label="Choose a game">
          <p className="game-switcher-menu-label">ANALYSIS WORKSPACE</p>
          {GAME_OPTIONS.map((option) => {
            const selected = option.key === game;
            return (
              <button
                key={option.key}
                className={selected ? "game-switcher-option active" : "game-switcher-option"}
                type="button"
                role="menuitemradio"
                aria-checked={selected}
                onClick={() => {
                  onChange(option.key);
                  setOpen(false);
                }}
              >
                <GameLogo game={option.key} />
                <span className="game-switcher-option-copy">
                  <strong>{option.label}</strong>
                  <small>{option.description}</small>
                </span>
                {selected && <CheckIcon />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
