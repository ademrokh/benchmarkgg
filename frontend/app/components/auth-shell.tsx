import Link from "next/link";
import BrandMark from "./brand-mark";

type AuthShellProps = {
  children: React.ReactNode;
  mode: "login" | "register" | "verify";
  nextPath?: string;
};

export default function AuthShell({ children, mode, nextPath }: AuthShellProps) {
  const isLogin = mode === "login";
  const isRegister = mode === "register";
  const safeNext =
    nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//") && !nextPath.includes("\\")
      ? nextPath
      : null;
  const switchHref = `${isLogin ? "/register" : "/login"}${
    safeNext ? `?next=${encodeURIComponent(safeNext)}` : ""
  }`;

  return (
    <main className="auth-page">
      <header className="auth-header">
        <Link className="wordmark" href="/" aria-label="Benchmark home">
          <BrandMark />
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <Link className="auth-back-link" href="/">Back to home <span aria-hidden="true">↗</span></Link>
      </header>
      <div className="auth-layout">
        <section className="auth-aside">
          <p className="eyebrow"><span className="status-dot" /> YOUR GAME, IN FOCUS</p>
          <h1>
            {isLogin
              ? "Welcome back to your next level."
              : isRegister
                ? "Make every match part of your progress."
                : "One quick step to activate your account."}
          </h1>
          <p>
            {isLogin
              ? "Pick up where you left off. Your progress is waiting."
              : isRegister
                ? "Start with a player profile built around the way you want to grow."
                : "Confirm your email so your progress stays tied to you."}
          </p>
          <div className="aside-accent">
            <span className="aside-accent-number">B.</span>
            <span>PLAY WITH<br />PURPOSE</span>
          </div>
        </section>
        <section className="auth-panel" aria-labelledby="auth-title">
          <div className="auth-panel-heading">
            <span className="panel-step">
              {isLogin ? "GOOD TO SEE YOU" : isRegister ? "YOUR FIRST STEP" : "ONE LAST STEP"}
            </span>
            <h2 id="auth-title">
              {isLogin ? "Log in" : isRegister ? "Create your account" : "Verify your email"}
            </h2>
            <p>
              {isLogin
                ? "Enter your details to continue."
                : isRegister
                  ? "A few details, then you’re on your way."
                  : "Enter the code from your inbox or open the verification link."}
            </p>
          </div>
          {children}
          <p className="auth-switch">
            {isLogin ? "New to Benchmark?" : "Already have an account?"}{" "}
            <Link href={switchHref}>{isLogin ? "Create an account" : "Log in"}</Link>
          </p>
        </section>
      </div>
    </main>
  );
}
