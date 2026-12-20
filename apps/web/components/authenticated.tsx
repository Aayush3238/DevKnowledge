"use client";

import type { ReactNode } from "react";
import { AppShell } from "./app-shell";
import { AuthGuard } from "./auth-guard";
import { WorkspaceProvider } from "./workspace";

export function Authenticated({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <WorkspaceProvider>
        <AppShell>{children}</AppShell>
      </WorkspaceProvider>
    </AuthGuard>
  );
}
