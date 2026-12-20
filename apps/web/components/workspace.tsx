"use client";

import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import type { Workspace } from "@/lib/types";
import { Spinner } from "./ui";

interface WorkspaceState {
  workspaces: Workspace[];
  current: Workspace | null;
  select: (id: string) => void;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

const WorkspaceContext = createContext<WorkspaceState | null>(null);

export function useWorkspace() {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return value;
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [selected, setSelected] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const { data, isLoading, error } = useQuery({
    queryKey: ["workspaces", version],
    queryFn: () => api.workspaces(),
    retry: false,
  });
  const workspaces = data ?? [];

  const current = workspaces.find((item) => item.id === selected) ?? workspaces[0] ?? null;

  const value: WorkspaceState = {
    workspaces,
    current,
    select: setSelected,
    loading: isLoading,
    error: error instanceof Error ? error.message : null,
    refresh: () => setVersion((value) => value + 1),
  };

  if (isLoading) return <Spinner label="Loading workspaces" />;
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
