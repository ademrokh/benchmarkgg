import Link from "next/link";

type AuthShellProps = {
  children: React.ReactNode;
  mode: "login" | "register";
};

export default function AuthShell({ children, mode }: AuthShellProps) {
  const isLogin = mode === "login";

  return (
    <main className="auth-page">
      <header className="auth-header">
        <Link className="wordmark" href="/" aria-label="Benchmark home">
          <span className="wordmark-mark" aria-hidden="true">B</span>
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <Link className="auth-back-link" href="/">Back to home <span aria-hidden="true">↗</span></Link>
      </header>
      <div className="auth-layout">
        <section className="auth-aside">
          <p className="eyebrow"><span className="status-dot" /> YOUR GAME, IN FOCUS</p>
          <h1>{isLogin ? "Welcome back to your next level." : "Make every match part of your progress."}</h1>
          <p>
            {isLogin
              ? "Pick up where you left off. Your progress is waiting."
              : "Start with a player profile built around the way you want to grow."}
          </p>
          <div className="aside-accent">
            <span className="aside-accent-number">B.</span>
            <span>PLAY WITH<br />PURPOSE</span>
          </div>
        </section>
        <section className="auth-panel" aria-labelledby="auth-title">
          <div className="auth-panel-heading">
            <span className="panel-step">{isLogin ? "GOOD TO SEE YOU" : "YOUR FIRST STEP"}</span>
            <h2 id="auth-title">{isLogin ? "Log in" : "Create your account"}</h2>
            <p>{isLogin ? "Enter your details to continue." : "A few details, then you’re on your way."}</p>
          </div>
          {children}
          <p className="auth-switch">
            {isLogin ? "New to Benchmark?" : "Already have an account?"}{" "}
            <Link href={isLogin ? "/register" : "/login"}>{isLogin ? "Create an account" : "Log in"}</Link>
          </p>
        </section>
      </div>
      <footer className="auth-footer"><span>BENCHMARK.GG</span><span>BUILT FOR THE NEXT ROUND.</span></footer>
    </main>
  );
}
