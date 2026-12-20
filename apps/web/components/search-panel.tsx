"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Citation, SearchResult, SearchResponse } from "@/lib/types";
import { Badge, Button, EmptyState, ErrorState, Input, SectionTitle } from "./ui";
import { CodeView } from "./code-view";

export function SearchPanel({
  repositoryId,
  workspaceId,
  onSelectCitation,
}: {
  repositoryId: string;
  workspaceId: string;
  onSelectCitation?: (citation: Citation) => void;
}) {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"hybrid" | "semantic" | "keyword">("hybrid");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [selected, setSelected] = useState<SearchResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function search() {
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const response = await api.search(repositoryId, workspaceId, query, mode);
      setResult(response);
      setSelected(response.results[0] ?? null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <SectionTitle
        aside={
          result ? (
            <span className="font-mono text-[10px] tabular-nums text-muted-foreground">
              {result.latency_ms} ms · {result.token_count} context tokens · {result.results.length} hits
            </span>
          ) : (
            <span className="font-mono text-[10px] text-muted-foreground">keyword + vector + rerank</span>
          )
        }
      >
        Search
      </SectionTitle>
      <div className="flex gap-2">
        <Input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void search();
          }}
          placeholder="Where is the database connection initialized?"
        />
        <select
          aria-label="Retrieval mode"
          value={mode}
          onChange={(event) => setMode(event.target.value as typeof mode)}
          className="h-9 border border-border bg-card px-2 font-mono text-[11px] text-foreground outline-none focus:border-primary"
        >
          <option value="hybrid">hybrid</option>
          <option value="semantic">semantic</option>
          <option value="keyword">keyword</option>
        </select>
        <Button onClick={() => void search()} disabled={busy || !query.trim()}>
          {busy ? "Searching…" : "Run"}
        </Button>
      </div>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}

      {result && result.results.length === 0 && (
        <div className="mt-6">
          <EmptyState title="No relevant code found" detail="Try a different query or retrieval mode." />
        </div>
      )}

      <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(280px,360px)_1fr]">
        <div className="border border-border">
          <div className="grid grid-cols-[1fr_84px] border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            <span>Symbol / path</span>
            <span className="text-right">Score</span>
          </div>
          <div className="max-h-[540px] overflow-y-auto">
            {(result?.results ?? []).map((item) => (
              <button
                key={item.chunk_id}
                onClick={() => setSelected(item)}
                className={`block w-full border-b border-border px-3 py-2.5 text-left last:border-0 ${
                  selected?.chunk_id === item.chunk_id ? "bg-secondary/60" : "hover:bg-secondary/25"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-mono text-xs text-foreground">
                    {item.symbol_name ?? item.path.split("/").pop()}
                  </span>
                  <span className="font-mono text-[11px] tabular-nums text-primary">
                    {item.scores.rerank !== null ? Number(item.scores.rerank).toFixed(2) : Number(item.scores.rrf ?? 0).toFixed(3)}
                  </span>
                </div>
                <p className="mt-1 truncate font-mono text-[10px] text-muted-foreground">
                  {item.path}:{item.start_line}-{item.end_line}
                </p>
                <div className="mt-1.5 flex gap-1.5 font-mono text-[9px] text-muted-foreground">
                  <span>K:{item.scores.keyword_rank ?? "-"}</span>
                  <span>V:{item.scores.vector_rank ?? "-"}</span>
                  <span>RRF:{Number(item.scores.rrf ?? 0).toFixed(3)}</span>
                </div>
              </button>
            ))}
          </div>
        </div>
        <div>
          {selected ? (
            <>
              <div className="mb-2 flex items-center justify-between border-b border-border pb-2">
                <p className="truncate font-mono text-xs text-foreground">
                  {selected.path}:{selected.start_line}-{selected.end_line}
                </p>
                <div className="flex items-center gap-2">
                  {selected.symbol_type && <Badge>{selected.symbol_type}</Badge>}
                  <Button
                    variant="ghost"
                    className="h-6"
                    onClick={() =>
                      onSelectCitation?.({
                        chunk_id: selected.chunk_id,
                        path: selected.path,
                        start_line: selected.start_line,
                        end_line: selected.end_line,
                        symbol_name: selected.symbol_name,
                      })
                    }
                  >
                    Expand
                  </Button>
                </div>
              </div>
              <CodeView code={selected.content} language={undefined} height={480} />
            </>
          ) : (
            <div className="border border-dashed border-border px-6 py-16 text-center text-xs text-muted-foreground">
              Run a search to inspect matching source chunks.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
