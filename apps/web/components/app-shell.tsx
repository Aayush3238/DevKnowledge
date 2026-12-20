"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { useAuth } from "./providers";
import { useWorkspace } from "./workspace";
import { Button } from "./ui";

const NAV = [
  { href: "/dashboard", label: "Repositories" },
  { href: "/settings", label: "Workspace" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, refresh } = useAuth();
  const { workspaces, current, select } = useWorkspace();

  return (
    <div className="min-h-screen bg-background">
      <header className="flex h-12 items-center justify-between border-b border-border px-5">
        <div className="flex h-full items-center gap-7">
          <Link href="/dashboard" className="text-sm font-semibold tracking-tight text-foreground">
            Dev<span className="text-primary">Knowledge</span>
          </Link>
          <nav className="flex h-full items-center gap-5">
            {NAV.map((item) => {
              const active = pathname === item.href || (item.href === "/dashboard" && pathname.startsWith("/repositories"));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex h-full items-center border-b-2 text-xs transition-colors ${
                    active
                      ? "border-primary text-foreground"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
        <div className="flex items-center gap-3">
          {workspaces.length > 0 && (
            <select
              aria-label="Workspace"
              value={current?.id ?? ""}
              onChange={(event) => select(event.target.value)}
              className="h-7 border border-border bg-card px-2 font-mono text-[11px] text-foreground outline-none focus:border-primary"
            >
              {workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>
                  {workspace.slug}
                </option>
              ))}
            </select>
          )}
          <span className="font-mono text-[11px] text-muted-foreground">{user?.email}</span>
          <Button
            variant="ghost"
            className="h-7"
            onClick={async () => {
              await api.logout();
              refresh();
              router.push("/auth");
            }}
          >
            Sign out
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[1440px] px-5 py-6">{children}</main>
    </div>
  );
}
