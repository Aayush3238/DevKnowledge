"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { IndexingJob } from "@/lib/types";
import { Badge, Button, ErrorState } from "./ui";

const ACTIVE = new Set(["queued", "running"]);

export function IndexProgress({
  repositoryId,
  workspaceId,
  onFinished,
}: {
  repositoryId: string;
  workspaceId: string;
  onFinished?: () => void;
}) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["jobs", repositoryId],
    queryFn: () => api.jobs(repositoryId, workspaceId),
    refetchInterval: (query) => {
      const jobs = query.state.data as IndexingJob[] | undefined;
      return jobs?.some((job) => ACTIVE.has(job.status)) ? 1500 : false;
    },
  });

  if (isLoading) return <p className="py-4 text-xs text-[#8b95a5]">Loading indexing status…</p>;
  if (error) return <ErrorState message={error instanceof Error ? error.message : "Could not load jobs"} retry={() => refetch()} />;

  const jobs = data ?? [];
  if (jobs.length === 0) {
    return <p className="py-4 text-xs text-[#8b95a5]">This repository has not been indexed yet.</p>;
  }

  return (
    <div>
      {jobs.slice(0, 5).map((job) => (
        <div key={job.id} className="border-b border-[#222831] py-3 last:border-0">
          <div className="flex items-center justify-between">
            <span className="text-xs text-[#e6e9ee]">{job.kind} index</span>
            <Badge
              tone={job.status === "succeeded" ? "good" : job.status === "failed" ? "bad" : "warn"}
            >
              {job.status}
            </Badge>
          </div>
          <p className="mt-2 text-[11px] text-[#8b95a5]">
            stage: {job.stage ?? "—"} · files {job.files_added + job.files_modified} · chunks {job.chunks_written} · attempts {job.attempts}
          </p>
          {job.error && <p className="mt-1 text-[11px] text-[#ff9a9a]">{job.error.message}</p>}
          {!ACTIVE.has(job.status) && job.status === "failed" && (
            <Button
              variant="ghost"
              className="mt-3"
              onClick={async () => {
                await api.retryJob(repositoryId, job.id, workspaceId);
                onFinished?.();
                void refetch();
              }}
            >
              Retry job
            </Button>
          )}
        </div>
      ))}
    </div>
  );
}
