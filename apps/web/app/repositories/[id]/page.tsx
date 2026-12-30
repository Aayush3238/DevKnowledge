"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { use, useState } from "react";
import { ArchitectureExplorer } from "@/components/architecture-explorer";
import { Authenticated } from "@/components/authenticated";
import { ChatPanel } from "@/components/chat-panel";
import { CodeDrawer } from "@/components/code-drawer";
import { IndexProgress } from "@/components/index-progress";
import { InvestigationPanel } from "@/components/investigation-panel";
import { PrImpactPanel } from "@/components/pr-impact-panel";
import { SearchPanel } from "@/components/search-panel";
import { Badge, Button, ErrorState, SectionTitle, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type { Citation } from "@/lib/types";

const TABS = ["Overview", "Chat", "Search", "Architecture", "PR Impact", "Investigate", "Indexing"] as const;
type Tab = (typeof TABS)[number];

function RepositoryView({ id, workspaceId, initialTab, initialConversation }: {
  id: string;
  workspaceId: string;
  initialTab: string | null;
  initialConversation: string | null;
}) {
  const router = useRouter();
  const [tab, setTab] = useState<Tab>(
    TABS.includes(initialTab as Tab) ? (initialTab as Tab) : "Overview",
  );
  const [citation, setCitation] = useState<Citation | null>(null);

  const { data: repositories, isLoading, error } = useQuery({
    queryKey: ["repositories", workspaceId],
    queryFn: () => api.repositories(workspaceId),
  });
  const repository = repositories?.find((item) => item.id === id);

  const { data: tree } = useQuery({
    queryKey: ["tree", id],
    queryFn: () => api.tree(id, workspaceId),
  });
  const { data: endpoints } = useQuery({
    queryKey: ["endpoints", id],
    queryFn: () => api.endpoints(id, workspaceId),
  });
  const { data: overview } = useQuery({
    queryKey: ["overview", id],
    queryFn: () => api.overview(id, workspaceId),
    enabled: tab === "Overview",
  });

  if (isLoading) return <Spinner label="Loading repository" />;
  if (error) return <ErrorState message={error instanceof Error ? error.message : "Repository unavailable"} />;
  if (!repository) return <ErrorState message="Repository not found in this workspace." />;

  return (
    <div>
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div>
          <Link href="/dashboard" className="font-mono text-[10px] text-muted-foreground hover:text-primary">
            ← repositories
          </Link>
          <h1 className="mt-1 font-mono text-base font-semibold text-foreground">{repository.full_name}</h1>
          <p className="mt-0.5 font-mono text-[10px] text-muted-foreground">
            branch {repository.default_branch} · {repository.html_url}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={repository.status === "indexed" ? "good" : "warn"}>{repository.status}</Badge>
          <Button
            variant="ghost"
            className="h-7"
            onClick={async () => {
              await api.disconnect(id, workspaceId);
              router.push("/dashboard");
            }}
          >
            Disconnect
          </Button>
        </div>
      </div>

      <div className="mt-4 grid gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className="border border-border bg-card">
          <div className="flex items-center justify-between border-b border-border px-3 py-2">
            <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              Explorer
            </span>
            <span className="font-mono text-[10px] text-muted-foreground">
              {tree?.nodes.length ?? 0}
            </span>
          </div>
          <div className="max-h-[280px] overflow-y-auto border-b border-border py-1">
            {(tree?.nodes ?? []).map((file) => (
              <button
                key={file.path}
                onClick={() =>
                  setCitation({
                    chunk_id: file.path,
                    path: file.path,
                    start_line: 1,
                    end_line: 1,
                  })
                }
                className="block w-full truncate px-3 py-1 text-left font-mono text-[10px] text-muted-foreground hover:bg-secondary/40 hover:text-foreground"
                title={file.path}
              >
                {file.path}
              </button>
            ))}
            {!tree?.nodes.length && (
              <p className="px-3 py-3 text-[10px] text-muted-foreground">No indexed files yet.</p>
            )}
          </div>

          <div className="border-b border-border px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            Endpoints
          </div>
          <div className="max-h-[180px] overflow-y-auto border-b border-border py-1">
            {(endpoints?.items ?? []).map((endpoint) => (
              <div key={endpoint.id} className="flex items-center gap-2 px-3 py-1 font-mono text-[10px]">
                <span className="text-primary">{endpoint.method}</span>
                <span className="truncate text-muted-foreground" title={endpoint.path}>
                  {endpoint.path}
                </span>
              </div>
            ))}
            {!endpoints?.items.length && (
              <p className="px-3 py-2 text-[10px] text-muted-foreground">None detected.</p>
            )}
          </div>

          <div className="px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            Statistics
          </div>
          <div className="space-y-1 px-3 pb-3 font-mono text-[10px] text-muted-foreground">
            <p className="flex justify-between"><span>files</span><span className="text-foreground">{String(overview?.files ?? "—")}</span></p>
            <p className="flex justify-between"><span>symbols</span><span className="text-foreground">{String(overview?.symbols ?? "—")}</span></p>
            <p className="flex justify-between"><span>edges</span><span className="text-foreground">{String(overview?.relationships ?? "—")}</span></p>
          </div>
        </aside>

        <section className="min-w-0">
          <div className="flex gap-1 border-b border-border">
            {TABS.map((item) => (
              <button
                key={item}
                onClick={() => setTab(item)}
                className={`px-3 py-2 font-mono text-[11px] transition-colors ${
                  tab === item
                    ? "border-b border-primary text-foreground"
                    : "border-b border-transparent text-muted-foreground hover:text-foreground"
                }`}
              >
                {item}
              </button>
            ))}
          </div>

          <div className="pt-5">
            {tab === "Overview" && <OverviewTab repositoryId={id} workspaceId={workspaceId} />}
            {tab === "Chat" && (
              <ChatPanel
                repositoryId={id}
                workspaceId={workspaceId}
                initialConversationId={initialConversation}
                onSelectCitation={setCitation}
              />
            )}
            {tab === "Search" && (
              <SearchPanel repositoryId={id} workspaceId={workspaceId} onSelectCitation={setCitation} />
            )}
            {tab === "Architecture" && (
              <ArchitectureExplorer
                repositoryId={id}
                workspaceId={workspaceId}
                onSelectCitation={setCitation}
              />
            )}
            {tab === "PR Impact" && <PrImpactPanel repositoryId={id} workspaceId={workspaceId} />}
            {tab === "Investigate" && (
              <InvestigationPanel
                repositoryId={id}
                workspaceId={workspaceId}
                onSelectCitation={setCitation}
              />
            )}
            {tab === "Indexing" && (
              <div className="border border-border p-4">
                <SectionTitle>Indexing jobs</SectionTitle>
                <IndexProgress repositoryId={id} workspaceId={workspaceId} />
              </div>
            )}
          </div>
        </section>
      </div>

      <CodeDrawer
        citation={citation}
        repositoryId={id}
        workspaceId={workspaceId}
        onClose={() => setCitation(null)}
      />
    </div>
  );
}

function OverviewTab({ repositoryId, workspaceId }: { repositoryId: string; workspaceId: string }) {
  const { data: overview } = useQuery({
    queryKey: ["overview", repositoryId],
    queryFn: () => api.overview(repositoryId, workspaceId),
  });
  const { data: jobs } = useQuery({
    queryKey: ["jobs", repositoryId],
    queryFn: () => api.jobs(repositoryId, workspaceId),
  });
  const languages = (overview?.languages ?? {}) as Record<string, number>;

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="border border-border">
        <div className="border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
          Languages
        </div>
        <div className="divide-y divide-border">
          {Object.entries(languages).map(([language, count]) => (
            <div key={language} className="flex justify-between px-3 py-2 font-mono text-xs">
              <span className="text-foreground">{language}</span>
              <span className="tabular-nums text-muted-foreground">{count} files</span>
            </div>
          ))}
          {!Object.keys(languages).length && (
            <p className="px-3 py-3 text-xs text-muted-foreground">No language data yet.</p>
          )}
        </div>
      </div>
      <div className="border border-border">
        <div className="border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
          Key modules
        </div>
        <div className="divide-y divide-border">
          {((overview?.key_files ?? []) as Array<{ path: string; symbols: number }>).map((file) => (
            <div key={file.path} className="flex justify-between px-3 py-2 font-mono text-xs">
              <span className="truncate text-foreground">{file.path}</span>
              <span className="tabular-nums text-muted-foreground">{file.symbols} symbols</span>
            </div>
          ))}
        </div>
      </div>
      <div className="border border-border lg:col-span-2">
        <div className="flex items-center justify-between border-b border-border bg-secondary/40 px-3 py-2">
          <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            Latest indexing job
          </span>
          {jobs?.[0] && <Badge tone={jobs[0].status === "succeeded" ? "good" : "warn"}>{jobs[0].status}</Badge>}
        </div>
        <div className="p-4">
          <IndexProgress repositoryId={repositoryId} workspaceId={workspaceId} />
        </div>
      </div>
    </div>
  );
}

export default function RepositoryPage({ params }: { params: Promise<{ id: string }> }) {
  const searchParams = useSearchParams();
  const workspaceId = searchParams.get("workspace_id") ?? "";
  const initialTab = searchParams.get("tab");
  const initialConversation = searchParams.get("conversation");
  const { id } = use(params);
  return (
    <Authenticated>
      <RepositoryView
        id={id}
        workspaceId={workspaceId}
        initialTab={initialTab}
        initialConversation={initialConversation}
      />
    </Authenticated>
  );
}
