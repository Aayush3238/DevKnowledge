"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Citation } from "@/lib/types";
import { CodeView } from "./code-view";
import { Badge, Button, Spinner } from "./ui";

export function CodeDrawer({
  citation,
  repositoryId,
  workspaceId,
  onClose,
}: {
  citation: Citation | null;
  repositoryId: string;
  workspaceId: string;
  onClose: () => void;
}) {
  const { data, isLoading } = useQuery({
    queryKey: ["citation-code", citation?.chunk_id],
    queryFn: () => api.search(repositoryId, workspaceId, citation?.path ?? "", "hybrid"),
    enabled: Boolean(citation),
  });

  if (!citation) return null;
  const hit =
    data?.results.find(
      (item) =>
        item.path === citation.path &&
        item.start_line <= citation.start_line &&
        item.end_line >= citation.end_line,
    ) ?? data?.results.find((item) => item.path === citation.path);

  return (
    <div className="fixed inset-y-0 right-0 z-40 flex w-full max-w-2xl flex-col border-l border-border bg-card">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="min-w-0">
          <p className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">source reference</p>
          <p className="mt-1 truncate font-mono text-xs text-foreground">
            {citation.path}:{citation.start_line}-{citation.end_line}
          </p>
        </div>
        <Button variant="ghost" className="h-7" onClick={onClose}>
          Close
        </Button>
      </div>
      <div className="flex-1 overflow-y-auto p-4">
        {isLoading && <Spinner label="Loading source" />}
        {!isLoading && hit ? (
          <>
            <div className="mb-3 flex items-center gap-2">
              <Badge tone="good">cited chunk</Badge>
              {hit.symbol_name && <Badge>{hit.symbol_name}</Badge>}
            </div>
            <CodeView code={hit.content} language={undefined} height={520} />
          </>
        ) : !isLoading ? (
          <p className="text-xs text-muted-foreground">
            The cited chunk is no longer available in the current index.
          </p>
        ) : null}
      </div>
    </div>
  );
}
