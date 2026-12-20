"use client";

import Link from "next/link";
import { useAuth } from "@/components/providers";
import { Button } from "@/components/ui";

const TREE = [
  "src/auth/session.ts",
  "src/auth/oauth.ts",
  "src/db/connection.ts",
  "src/api/routes.ts",
  "src/workers/indexer.ts",
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <main className="min-h-screen bg-background">
      <header className="flex h-12 items-center justify-between border-b border-border px-6">
        <div className="flex items-center gap-6">
          <span className="text-sm font-semibold tracking-tight">
            Dev<span className="text-primary">Knowledge</span>
          </span>
          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
            repository intelligence
          </span>
        </div>
        <Link href={user ? "/dashboard" : "/auth"}>
          <Button variant="ghost">{user ? "Open dashboard" : "Sign in"}</Button>
        </Link>
      </header>

      <section className="mx-auto grid max-w-[1280px] gap-12 px-6 py-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:items-center">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-primary">01 / WHY</p>
          <h1 className="mt-5 text-4xl leading-[1.12] font-semibold tracking-tight text-foreground lg:text-5xl">
            Understand a codebase before you change it.
          </h1>
          <p className="mt-6 max-w-xl text-sm leading-7 text-muted-foreground">
            Connect a public GitHub repository. DevKnowledge parses its symbols and dependencies,
            then answers questions with citations to the exact files and lines it read.
          </p>
          <div className="mt-9 flex items-center gap-3">
            <Link href={user ? "/dashboard" : "/auth"}>
              <Button>{user ? "Open dashboard" : "Create workspace"}</Button>
            </Link>
            <Link href="/auth">
              <Button variant="ghost">Connect GitHub</Button>
            </Link>
          </div>
          <div className="mt-12 grid grid-cols-3 border-t border-border pt-5">
            <div>
              <p className="font-mono text-xs text-foreground">AST</p>
              <p className="mt-1 text-[11px] text-muted-foreground">symbol-aware parsing</p>
            </div>
            <div>
              <p className="font-mono text-xs text-foreground">RRF</p>
              <p className="mt-1 text-[11px] text-muted-foreground">hybrid retrieval</p>
            </div>
            <div>
              <p className="font-mono text-xs text-foreground">HMAC</p>
              <p className="mt-1 text-[11px] text-muted-foreground">incremental webhooks</p>
            </div>
          </div>
        </div>

        <div className="border border-border bg-card font-mono text-xs">
          <div className="flex items-center justify-between border-b border-border px-3 py-2 text-[10px] uppercase tracking-wider text-muted-foreground">
            <span>octo/service · indexed</span>
            <span className="text-primary">● ready</span>
          </div>
          <div className="grid grid-cols-[190px_1fr]">
            <div className="border-r border-border py-2">
              <p className="px-3 py-1 text-[10px] uppercase tracking-wider text-muted-foreground">files</p>
              {TREE.map((path, index) => (
                <div
                  key={path}
                  className={`truncate px-3 py-1.5 text-[11px] ${index === 0 ? "bg-secondary text-foreground" : "text-muted-foreground"}`}
                >
                  {path}
                </div>
              ))}
            </div>
            <div className="p-4">
              <p className="text-[10px] uppercase tracking-wider text-muted-foreground">query</p>
              <p className="mt-2 text-foreground">Where is the session initialized?</p>
              <div className="mt-5 border-l-2 border-primary pl-3">
                <p className="text-[10px] text-primary">src/auth/session.ts:18-42</p>
                <p className="mt-2 leading-5 text-muted-foreground">
                  <span className="text-foreground">export function createSession(user)</span>
                  <br />
                  {"  const token = sign(user.id, TTL);"}
                  <br />
                  {"  return store.set(hash(token), user);"}
                </p>
              </div>
              <div className="mt-5 flex gap-2 text-[10px] text-muted-foreground">
                <span className="border border-border px-2 py-0.5">keyword 1</span>
                <span className="border border-border px-2 py-0.5">vector 0.84</span>
                <span className="border border-border px-2 py-0.5">rerank 0.91</span>
              </div>
            </div>
          </div>
          <div className="flex items-center justify-between border-t border-border px-3 py-2 text-[10px] text-muted-foreground">
            <span>3 symbols · 2 imports · 1 call path</span>
            <span className="text-primary">cited</span>
          </div>
        </div>
      </section>

      <footer className="border-t border-border px-6 py-4 text-[11px] text-muted-foreground">
        <div className="mx-auto flex max-w-[1280px] justify-between">
          <span>DevKnowledge · public repositories</span>
          <span>source-grounded answers · no fabricated references</span>
        </div>
      </footer>
    </main>
  );
}
