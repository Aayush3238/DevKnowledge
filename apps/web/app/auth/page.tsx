"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/components/providers";
import { Button, Input } from "@/components/ui";

export default function AuthPage() {
  const router = useRouter();
  const { refresh } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await api.login(email, password);
      else await api.register(email, password, displayName || email.split("@")[0]);
      refresh();
      router.push("/dashboard");
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  async function github() {
    // Full-page navigation is required: OAuth is handled by the API.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.href = "/api/v1/auth/github/start";
  }

  return (
    <main className="grid min-h-screen lg:grid-cols-[1fr_420px]">
      <section className="hidden flex-col justify-between border-r border-border p-10 lg:flex">
        <div>
          <p className="text-sm font-semibold tracking-tight">
            Dev<span className="text-primary">Knowledge</span>
          </p>
          <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground">
            codebase intelligence
          </p>
        </div>
        <div className="max-w-md">
          <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-primary">01 / WORKSPACE</p>
          <h1 className="mt-4 text-3xl leading-tight font-semibold tracking-tight text-foreground">
            Index once. Ask anything about the code.
          </h1>
          <p className="mt-4 text-xs leading-6 text-muted-foreground">
            Symbols, imports, call paths and source citations in one workspace. Repository content
            stays tenant-scoped and is never executed.
          </p>
          <div className="mt-8 border-t border-border pt-4 font-mono text-[10px] text-muted-foreground">
            <p>ARGON2ID · HMAC WEBHOOKS · PGVECTOR · CITED ANSWERS</p>
          </div>
        </div>
        <p className="font-mono text-[10px] text-muted-foreground">public repositories · v1</p>
      </section>

      <section className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-primary">
            {mode === "login" ? "sign in" : "create account"}
          </p>
          <h2 className="mt-3 text-xl font-semibold text-foreground">
            {mode === "login" ? "Welcome back" : "New workspace"}
          </h2>
          <div className="mt-5 flex gap-5 border-b border-border text-xs">
            {(["login", "register"] as const).map((item) => (
              <button
                key={item}
                onClick={() => setMode(item)}
                className={`border-b-2 pb-2 ${
                  mode === item
                    ? "border-primary text-foreground"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                }`}
              >
                {item === "login" ? "Sign in" : "Register"}
              </button>
            ))}
          </div>

          <form className="mt-6 space-y-4" onSubmit={submit}>
            {mode === "register" && (
              <label className="block">
                <span className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  Display name
                </span>
                <Input value={displayName} onChange={(event) => setDisplayName(event.target.value)} required />
              </label>
            )}
            <label className="block">
              <span className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Email
              </span>
              <Input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
            </label>
            <label className="block">
              <span className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Password {mode === "register" && "· min 12 chars"}
              </span>
              <Input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                minLength={mode === "register" ? 12 : 1}
                required
              />
            </label>
            {error && <p className="text-xs text-[#ff9a9a]">{error}</p>}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? "Working…" : mode === "login" ? "Sign in" : "Create account"}
            </Button>
          </form>

          <div className="mt-6 border-t border-border pt-5">
            <Button variant="ghost" onClick={github} className="w-full">
              Continue with GitHub
            </Button>
            <p className="mt-3 font-mono text-[10px] leading-5 text-muted-foreground">
              Tokens stay server-side. Public repositories only.
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}
