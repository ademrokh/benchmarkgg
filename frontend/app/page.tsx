import Link from "next/link";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";
import BrandMark from "./components/brand-mark";
import { auth } from "../lib/auth/server";

const highlights = [
  {
    number: "01",
    title: "See the whole picture",
    detail: "Bring your match history, performance trends, and standout moments together.",
  },
  {
    number: "02",
    title: "Find your next edge",
    detail: "Turn the numbers behind every match into a clear direction for your next session.",
  },
  {
    number: "03",
    title: "See what drives your score",
    detail: "Explore transparent ratings and game-specific stats from your Valorant and League matches.",
  },
];

export default function Home() {
  return (
    <Suspense
      fallback={
        <main className="landing-page" aria-busy="true">
          <p className="dashboard-status" role="status">Checking your session…</p>
        </main>
      }
    >
      <AuthenticatedHome />
    </Suspense>
  );
}

async function AuthenticatedHome() {
  await connection();
  const { data: session, error } = await auth.getSession();
  if (error) {
    throw new Error("Unable to verify the current sign-in session.", { cause: error });
  }
  if (session?.user) redirect("/dashboard");

  return (
    <main className="landing-page">
      <header className="site-header">
        <Link className="wordmark" href="/" aria-label="Benchmark home">
          <BrandMark />
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <nav className="header-actions" aria-label="Main navigation">
          <Link className="nav-link" href="/login">Log in</Link>
          <Link className="button button-purple header-cta" href="/register">
            Get started <span aria-hidden="true">↗</span>
          </Link>
        </nav>
      </header>

      <section className="hero-section">
        <div className="hero-copy">
          <p className="eyebrow"><span className="status-dot" /> YOUR NEXT LEVEL STARTS HERE</p>
          <h1>Play with purpose.<br /><span>Improve with proof.</span></h1>
          <p className="hero-description">
            A clearer view of your performance, built for players who want to make every match count.
          </p>
          <div className="hero-actions">
            <Link className="button button-green" href="/register">
              Build your player profile <span aria-hidden="true">→</span>
            </Link>
            <Link className="text-link" href="/login">Already have an account?</Link>
          </div>
          <div className="hero-note">
            <span className="note-line" />
            <p>For the work between the wins, too.</p>
          </div>
        </div>

        <div className="hero-art" role="img" aria-label="Illustration of a sample player performance dashboard">
          <div className="art-glow" />
          <div className="art-card art-card-back">
            <div className="art-card-header">
              <span>SAMPLE PERFORMANCE TREND</span><span className="trend-period">ILLUSTRATION</span>
            </div>
            <div className="chart-area">
              <div className="chart-grid"><i /><i /><i /><i /></div>
              <svg className="chart-line" viewBox="0 0 400 170" aria-hidden="true" focusable="false">
                <defs>
                  <linearGradient id="chartFill" x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor="#32cd6b" stopOpacity=".25" />
                    <stop offset="100%" stopColor="#32cd6b" stopOpacity="0" />
                  </linearGradient>
                </defs>
                <path d="M0 145 C40 130 43 112 78 120 S126 109 151 92 S197 104 222 76 S264 86 289 58 S337 63 355 36 S380 42 400 15 V170 H0 Z" fill="url(#chartFill)" />
                <path d="M0 145 C40 130 43 112 78 120 S126 109 151 92 S197 104 222 76 S264 86 289 58 S337 63 355 36 S380 42 400 15" fill="none" stroke="#32cd6b" strokeWidth="3" />
                <circle cx="400" cy="15" r="5" fill="#32cd6b" />
              </svg>
            </div>
            <div className="chart-labels"><span>WEEK 01</span><span>WEEK 02</span><span>WEEK 03</span><span>WEEK 04</span></div>
          </div>
          <div className="art-card art-card-front">
            <div className="player-row">
              <div className="player-avatar">07</div>
              <div><span className="player-label">SAMPLE SNAPSHOT</span><strong>YOUR GAME, IN FOCUS</strong></div>
              <span className="live-indicator" aria-hidden="true" />
            </div>
            <div className="snapshot-metrics">
              <div><span>CONSISTENCY</span><strong>↑</strong></div>
              <div><span>ROUND IMPACT</span><strong>◎</strong></div>
              <div><span>GROWTH PLAN</span><strong>↗</strong></div>
            </div>
          </div>
          <div className="art-stamp">BUILT<br />TO IMPROVE</div>
        </div>
      </section>

      <section className="highlights-section" aria-labelledby="highlights-title">
        <div className="section-heading">
          <p className="eyebrow">A BETTER WAY TO REVIEW</p>
          <h2 id="highlights-title">Your effort deserves more than a scoreboard.</h2>
        </div>
        <div className="highlight-grid">
          {highlights.map((item) => (
            <article className="highlight-card" key={item.number}>
              <span className="highlight-number">{item.number}</span>
              <h3>{item.title}</h3>
              <p>{item.detail}</p>
            </article>
          ))}
        </div>
      </section>

      <footer className="site-footer">
        <Link className="wordmark footer-wordmark" href="/">
          <BrandMark />
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <p>Built for the next round.</p>
        <Link className="footer-link" href="/register">Start your profile <span aria-hidden="true">↗</span></Link>
      </footer>
    </main>
  );
}
