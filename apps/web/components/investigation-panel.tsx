"use client";

import { useState } from "react";
import { ApiError, getCsrfToken } from "@/lib/api";
import type { Citation } from "@/lib/types";
import { Badge, Button, ErrorState, Input, SectionTitle } from "./ui";

interface Step {
  n: number;
  tool: string;
  input: Record<string, unknown>;
}

export function InvestigationPanel({
  repositoryId,
  workspaceId,
  onSelectCitation,
}: {
  repositoryId: string;
  workspaceId: string;
  onSelectCitation?: (citation: Citation) => void;
}) {
  const [question, setQuestion] = useState("What happens when a user logs in?");
  const [steps, setSteps] = useState<Step[]>([]);
  const [claims, setClaims] = useState<Array<{ kind: string; text: string; citations: Citation[] }>>([]);
  const [budget, setBudget] = useState<Record<string, number> | null>(null);
  const [fallback, setFallback] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    setError(null);
    setSteps([]);
    setClaims([]);
    setBudget(null);
    setFallback(false);
    try {
      const response = await fetch(
        `/api/v1/repositories/${repositoryId}/investigations?workspace_id=${workspaceId}`,
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": getCsrfToken() ?? "" },
          body: JSON.stringify({ question }),
        },
      );
      if (!response.ok || !response.body) throw new ApiError(response.status, "INVESTIGATION_FAILED", "Investigation failed");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() ?? "";
        for (const part of parts) {
          const event = part.split("\n").find((line) => line.startsWith("event:"))?.slice(6).trim();
          const dataLine = part.split("\n").find((line) => line.startsWith("data:"))?.slice(5).trim();
          if (!event || !dataLine) continue;
          const data = JSON.parse(dataLine);
          if (event === "step") setSteps((current) => [...current, data as Step]);
          if (event === "fallback") setFallback(true);
          if (event === "answer") setClaims(data?.claims ?? []);
          if (event === "done") setBudget(data as Record<string, number>);
        }
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Investigation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <SectionTitle
        aside={
          budget ? (
            <span className="font-mono text-[10px] tabular-nums text-muted-foreground">
              {budget.steps ?? 0}/{budget.max_steps} steps · {budget.tool_calls ?? 0}/{budget.max_tool_calls} tools · {budget.elapsed_ms} ms
            </span>
          ) : (
            <span className="font-mono text-[10px] text-muted-foreground">read-only tools · bounded loop</span>
          )
        }
      >
        Investigation
      </SectionTitle>
      <p className="mb-3 text-xs leading-6 text-muted-foreground">
        Controlled multi-step search and code inspection. Repository text is treated as untrusted data.
      </p>
      <div className="flex gap-2">
        <Input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void run();
          }}
        />
        <Button onClick={() => void run()} disabled={busy || !question.trim()}>
          {busy ? "Investigating…" : "Run"}
        </Button>
      </div>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {fallback && <p className="mt-3 font-mono text-[10px] text-[#e8c877]">Fell back to plain hybrid RAG.</p>}

      {(steps.length > 0 || claims.length > 0) && (
        <div className="mt-5 grid gap-4 lg:grid-cols-[minmax(260px,340px)_1fr]">
          <div className="border border-border">
            <p className="border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              Tool trace
            </p>
            {steps.map((step) => (
              <div key={step.n} className="border-b border-border px-3 py-2.5 last:border-0">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] text-primary">{step.tool}</span>
                  <span className="font-mono text-[10px] text-muted-foreground">#{step.n}</span>
                </div>
                <p className="mt-1 truncate font-mono text-[10px] text-muted-foreground">
                  {JSON.stringify(step.input)}
                </p>
              </div>
            ))}
          </div>
          <div className="border border-border p-4">
            <p className="border-b border-border pb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              Grounded answer
            </p>
            {claims.map((claim, index) => (
              <div key={index} className="mt-3">
                <Badge tone={claim.kind === "source" ? "good" : claim.kind === "unknown" ? "warn" : "neutral"}>
                  {claim.kind}
                </Badge>
                <p className="mt-2 text-xs leading-6 text-foreground">{claim.text}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(claim.citations ?? []).map((citation) => (
                    <button
                      key={`${citation.chunk_id}-${citation.start_line}`}
                      onClick={() => onSelectCitation?.(citation)}
                      className="border border-border px-2 py-0.5 font-mono text-[10px] text-primary hover:border-primary"
                    >
                      {citation.path}:{citation.start_line}-{citation.end_line}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
