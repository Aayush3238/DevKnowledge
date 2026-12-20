"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Authenticated } from "@/components/authenticated";
import { RepoConnect } from "@/components/repo-connect";
import { useWorkspace } from "@/components/workspace";
import { Badge, Button, EmptyState, ErrorState, SectionTitle, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type { Repository } from "@/lib/types";

function Status({ status }: { status: string }) {
  const color =
    status === "indexed" ? "bg-[#84d6a7]" : status === "failed" ? "bg-[#ff9a9a]" : "bg-[#e8c877]";
  return (
    <span className="inline-flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
      <span className={`h-1.5 w-1.5 ${color}`} />
      {status}
    </span>
  );
}

function DashboardContent() {
  const { current } = useWorkspace();
  const workspaceId = current?.id ?? "";
  const { data: repositories, isLoading, error, refetch } = useQuery({
    queryKey: ["repositories", workspaceId],
    queryFn: () => api.repositories(workspaceId),
    enabled: Boolean(workspaceId),
  });

  const conversationQueries = useQueries({
    queries: (repositories ?? []).map((repository) => ({
      queryKey: ["conversations", repository.id],
      queryFn: () => api.conversations(repository.id, workspaceId),
      enabled: Boolean(workspaceId),
    })),
  });

  const recentConversations = conversationQueries
    .flatMap((query, index) =>
      (query.data ?? []).map((conversation) => ({
        ...conversation,
        repo: repositories?.[index]?.full_name ?? "",
        repositoryId: repositories?.[index]?.id ?? "",
      })),
    )
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    .slice(0, 6);

  const indexed = (repositories ?? []).filter((item) => item.status === "indexed").length;

  return (
    <div>
      <div className="flex items-end justify-between border-b border-border pb-5">
        <div>
          <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-primary">workspace / {current?.slug}</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{current?.name}</h1>
        </div>
        {current && <RepoConnect workspaceId={workspaceId} />}
      </div>

      <div className="grid grid-cols-3 border-b border-border">
        {[
          { label: "Connected repositories", value: repositories?.length ?? "—" },
          { label: "Indexed", value: indexed },
          { label: "Conversations", value: recentConversations.length },
        ].map((metric, index) => (
          <div key={metric.label} className={`py-4 ${index > 0 ? "border-l border-border pl-5" : ""}`}>
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
              {metric.label}
            </p>
            <p className="mt-1 font-mono text-xl tabular-nums text-foreground">{metric.value}</p>
          </div>
        ))}
      </div>

      <section className="mt-7">
        <SectionTitle aside={<span className="font-mono text-[11px] text-muted-foreground">public repositories</span>}>
          Repositories
        </SectionTitle>
        {isLoading && <Spinner label="Loading repositories" />}
        {error && (
          <ErrorState
            message={error instanceof Error ? error.message : "Failed to load repositories"}
            retry={() => refetch()}
          />
        )}
        {!isLoading && !error && (repositories?.length ?? 0) === 0 && (
          <EmptyState
            title="No repositories connected"
            detail="Connect a public GitHub repository to parse its symbols, dependencies and code chunks."
          />
        )}
        {(repositories?.length ?? 0) > 0 && (
          <div className="border border-border">
            <div className="grid grid-cols-[1fr_120px_150px_190px] border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              <span>Repository</span>
              <span>Branch</span>
              <span>Status</span>
              <span className="text-right">Actions</span>
            </div>
            {(repositories ?? []).map((repository: Repository) => (
              <div
                key={repository.id}
                className="grid grid-cols-[1fr_120px_150px_190px] items-center border-b border-border px-3 py-2.5 text-xs last:border-0 hover:bg-secondary/30"
              >
                <div className="min-w-0">
                  <p className="truncate font-mono text-foreground">{repository.full_name}</p>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {repository.indexed_at
                      ? `indexed ${new Date(repository.indexed_at).toLocaleString()}`
                      : "awaiting first index"}
                  </p>
                </div>
                <span className="font-mono text-[11px] text-muted-foreground">{repository.default_branch}</span>
                <Status status={repository.status} />
                <div className="flex justify-end gap-2">
                  <Link href={`/repositories/${repository.id}?workspace_id=${workspaceId}`}>
                    <Button className="h-7">Open</Button>
                  </Link>
                  <a href={repository.html_url} target="_blank" rel="noreferrer">
                    <Button variant="ghost" className="h-7">GitHub</Button>
                  </a>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="mt-8 grid gap-8 lg:grid-cols-2">
        <div>
          <SectionTitle>Recent conversations</SectionTitle>
          {recentConversations.length === 0 ? (
            <p className="border border-dashed border-border px-4 py-6 text-xs text-muted-foreground">
              No conversations yet. Open a repository and ask a question to begin.
            </p>
          ) : (
            <div className="border border-border">
              {recentConversations.map((conversation) => (
                <Link
                  key={conversation.id}
                  href={`/repositories/${conversation.repositoryId}?workspace_id=${workspaceId}&tab=chat&conversation=${conversation.id}`}
                  className="flex items-center justify-between border-b border-border px-3 py-2.5 text-xs last:border-0 hover:bg-secondary/30"
                >
                  <div className="min-w-0">
                    <p className="truncate text-foreground">{conversation.title}</p>
                    <p className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground">
                      {conversation.repo}
                    </p>
                  </div>
                  <Badge>{new Date(conversation.updated_at).toLocaleDateString()}</Badge>
                </Link>
              ))}
            </div>
          )}
        </div>
        <div>
          <SectionTitle>Getting started</SectionTitle>
          <ol className="border border-border">
            {[
              "Connect a public GitHub repository from the account with OAuth.",
              "Full indexing extracts symbols, imports, chunks and embeddings.",
              "Search with hybrid retrieval or ask grounded questions with citations.",
              "Explore dependencies, trace execution flows and check impact.",
            ].map((step, index) => (
              <li key={step} className="flex gap-3 border-b border-border px-3 py-2.5 text-xs last:border-0">
                <span className="font-mono text-[11px] text-primary">0{index + 1}</span>
                <span className="text-muted-foreground">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <Authenticated>
      <DashboardContent />
    </Authenticated>
  );
}
