"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, ErrorState, Input, SectionTitle } from "./ui";

interface Break {
  severity: string;
  reason: string;
  symbol: string;
  referenced_by: string[];
}

export function PrImpactPanel({ repositoryId, workspaceId }: { repositoryId: string; workspaceId: string }) {
  const [prNumber, setPrNumber] = useState("1");
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setReport(await api.prImpact(repositoryId, workspaceId, Number(prNumber)));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not analyze this PR.");
    } finally {
      setBusy(false);
    }
  }

  const breaks = (report?.potential_breaks as Break[] | undefined) ?? [];
  const affectedFiles = (report?.affected_files as string[] | undefined) ?? [];
  const changedFiles = (report?.changed_files as string[] | undefined) ?? [];
  const symbols = (report?.changed_symbols as { added: string[]; removed: string[] } | undefined);

  return (
    <div>
      <SectionTitle aside={<span className="font-mono text-[10px] text-muted-foreground">diff → symbols → reverse dependencies</span>}>
        PR blast radius
      </SectionTitle>
      <p className="mb-3 text-xs leading-6 text-muted-foreground">
        See which files, symbols and API routes could be affected before or after a pull request merges.
      </p>
      <div className="flex max-w-md gap-2">
        <Input
          type="number"
          min={1}
          value={prNumber}
          onChange={(event) => setPrNumber(event.target.value)}
          placeholder="PR number"
        />
        <Button onClick={() => void run()} disabled={busy || !Number(prNumber)}>
          {busy ? "Analyzing…" : "Analyze"}
        </Button>
      </div>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}

      {report && (
        <div className="mt-5 space-y-5">
          <div className="flex items-center justify-between border border-border px-3 py-2">
            <span className="font-mono text-xs text-foreground">
              #{String(report.pr_number)} · {String(report.title)}
            </span>
            <Badge tone={breaks.some((item) => item.severity === "high") ? "bad" : "good"}>
              {breaks.length} potential breaks
            </Badge>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="border border-border">
              <p className="border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Changed files ({changedFiles.length})
              </p>
              {changedFiles.map((path) => (
                <p key={path} className="border-b border-border px-3 py-1.5 font-mono text-[11px] text-foreground last:border-0">
                  {path}
                </p>
              ))}
              <p className="border-t border-border px-3 py-2 font-mono text-[10px] text-muted-foreground">
                +{symbols?.added.length ?? 0} / -{symbols?.removed.length ?? 0} declared symbols
              </p>
            </div>

            <div className="border border-border">
              <p className="border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                Potential breaks ({breaks.length})
              </p>
              {breaks.length === 0 && (
                <p className="px-3 py-3 text-xs text-muted-foreground">No dangling references detected.</p>
              )}
              {breaks.map((item, index) => (
                <div key={index} className="border-b border-border px-3 py-2 last:border-0">
                  <Badge tone={item.severity === "high" ? "bad" : "warn"}>{item.severity}</Badge>
                  <p className="mt-1 text-xs text-foreground">{item.reason}: {item.symbol}</p>
                  <p className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground">
                    referenced by {item.referenced_by.join(", ")}
                  </p>
                </div>
              ))}
            </div>
          </div>

          <div className="border border-border">
            <p className="border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              Affected files ({affectedFiles.length})
            </p>
            <div className="flex flex-wrap gap-1.5 px-3 py-2">
              {affectedFiles.map((path) => (
                <span key={path} className="border border-border px-2 py-0.5 font-mono text-[10px] text-foreground">
                  {path}
                </span>
              ))}
            </div>
          </div>

          <p className="font-mono text-[10px] text-muted-foreground">{String(report.method)}</p>
        </div>
      )}
    </div>
  );
}
