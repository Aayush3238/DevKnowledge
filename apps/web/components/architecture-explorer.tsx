"use client";

import { useQuery } from "@tanstack/react-query";
import dagre from "@dagrejs/dagre";
import { useCallback, useMemo, useState } from "react";
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from "@xyflow/react";
import { api } from "@/lib/api";
import type { ArchitectureEdge, ArchitectureNode, Citation } from "@/lib/types";
import { CodeView } from "./code-view";
import { Badge, Button, ErrorState, Input, SectionTitle, Spinner } from "./ui";

const EDGE_TYPES = ["imports", "calls", "defines", "contains", "exports", "inherits"];

function layout(nodes: ArchitectureNode[], edges: ArchitectureEdge[]): Node[] {
  const subset = nodes.slice(0, 120);
  const visibleIds = new Set(subset.map((node) => node.id));
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ rankdir: "LR", nodesep: 28, ranksep: 120, marginx: 20, marginy: 20 });
  for (const node of subset) graph.setNode(node.id, { width: 170, height: 42 });
  for (const edge of edges) {
    if (visibleIds.has(edge.source) && visibleIds.has(edge.target)) {
      graph.setEdge(edge.source, edge.target);
    }
  }
  dagre.layout(graph);
  return subset.map((node) => {
    const point = graph.node(node.id);
    return {
      id: node.id,
      position: { x: point.x - 85, y: point.y - 21 },
      data: { label: node.label },
      style: {
        background: node.type === "file" ? "#181f28" : "#111418",
        border: `1px solid ${node.type === "file" ? "#3b4655" : "#2b3340"}`,
        color: "#e6e9ee",
        fontFamily: "var(--font-mono), monospace",
        fontSize: 11,
        width: 170,
        textAlign: "center",
      },
    };
  });
}

function toEdges(edges: ArchitectureEdge[]): Edge[] {
  return edges.slice(0, 300).map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.type,
    animated: edge.type === "calls",
    style: { stroke: edge.type === "calls" ? "#7aa2f7" : "#3b4655", strokeWidth: 1 },
    labelStyle: { fill: "#8b95a5", fontSize: 9, fontFamily: "var(--font-mono), monospace" },
  }));
}

export function ArchitectureExplorer({
  repositoryId,
  workspaceId,
  onSelectCitation,
}: {
  repositoryId: string;
  workspaceId: string;
  onSelectCitation?: (citation: Citation) => void;
}) {
  const [root, setRoot] = useState("");
  const [appliedRoot, setAppliedRoot] = useState<string | undefined>(undefined);
  const [types, setTypes] = useState<string[]>(["imports", "calls", "defines", "contains"]);
  const [selected, setSelected] = useState<ArchitectureNode | null>(null);
  const [code, setCode] = useState<{ content: string; citation: Citation } | null>(null);
  const [impact, setImpact] = useState<{ affected_symbols: string[]; affected_files: string[] } | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["graph", repositoryId, appliedRoot],
    queryFn: () => api.graph(repositoryId, workspaceId, appliedRoot),
  });

  const filteredEdges = useMemo(
    () => (data?.edges ?? []).filter((edge) => types.includes(edge.type)),
    [data, types],
  );
  const nodes = useMemo(() => layout(data?.nodes ?? [], filteredEdges), [data, filteredEdges]);
  const edges = useMemo(() => toEdges(filteredEdges), [filteredEdges]);

  const onNodeClick = useCallback(
    async (_event: React.MouseEvent, node: Node) => {
      const details = data?.nodes.find((item) => item.id === node.id) ?? null;
      setSelected(details);
      setImpact(null);
      setCode(null);
      if (!details) return;
      const term = details.type === "symbol" ? details.label : details.path?.split("/").pop() ?? details.label;
      try {
        const result = await api.search(repositoryId, workspaceId, term);
        const hit =
          result.results.find((item) => item.path === details.path) ?? result.results[0];
        if (hit) {
          setCode({
            content: hit.content,
            citation: {
              chunk_id: hit.chunk_id,
              path: hit.path,
              start_line: hit.start_line,
              end_line: hit.end_line,
              symbol_name: hit.symbol_name,
            },
          });
        }
        if (details.id.startsWith("symbol:")) {
          const symbolId = details.id.slice("symbol:".length);
          setImpact(await api.impact(repositoryId, workspaceId, symbolId));
        }
      } catch {
        /* keep selection without evidence */
      }
    },
    [data, repositoryId, workspaceId],
  );

  return (
    <div>
      <SectionTitle
        aside={
          <span className="font-mono text-[10px] tabular-nums text-muted-foreground">
            {nodes.length} nodes · {edges.length} edges · layered dagre
          </span>
        }
      >
        Dependency graph
      </SectionTitle>

      <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3">
        <Input
          className="max-w-xs"
          value={root}
          onChange={(event) => setRoot(event.target.value)}
          placeholder="Focus node id (e.g. file:src/app.py)"
        />
        <Button className="h-9" variant="ghost" onClick={() => setAppliedRoot(root || undefined)}>
          Focus
        </Button>
        <Button
          className="h-9"
          variant="ghost"
          onClick={() => {
            setRoot("");
            setAppliedRoot(undefined);
          }}
        >
          Reset
        </Button>
        <div className="ml-auto flex flex-wrap gap-1.5">
          {EDGE_TYPES.map((type) => (
            <button
              key={type}
              onClick={() =>
                setTypes((current) =>
                  current.includes(type) ? current.filter((item) => item !== type) : [...current, type],
                )
              }
              className={`border px-2 py-1 font-mono text-[10px] uppercase ${
                types.includes(type)
                  ? "border-primary text-primary"
                  : "border-border text-muted-foreground"
              }`}
            >
              {type}
            </button>
          ))}
        </div>
      </div>

      {isLoading && <Spinner label="Building dependency graph" />}
      {error && <ErrorState message={error instanceof Error ? error.message : "Graph failed to load"} />}
      <div className="mt-4 h-[520px] border border-border bg-background">
        {!isLoading && !error && (
          <ReactFlow nodes={nodes} edges={edges} onNodeClick={onNodeClick} fitView>
            <Background color="#222831" gap={20} />
            <Controls showInteractive={false} />
            <MiniMap nodeColor={() => "#7aa2f7"} maskColor="rgba(11,13,16,0.85)" />
          </ReactFlow>
        )}
      </div>

      {selected && (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div className="border border-border p-4">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <p className="font-mono text-xs text-foreground">{selected.label}</p>
              <Badge>{selected.type}</Badge>
            </div>
            <p className="mt-2 truncate font-mono text-[10px] text-muted-foreground">{selected.path}</p>
            {impact && (
              <div className="mt-4">
                <p className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  Impact (depth 3)
                </p>
                <p className="mt-2 text-[11px] text-foreground">
                  Callers: {impact.affected_symbols.length ? impact.affected_symbols.join(", ") : "none detected"}
                </p>
                <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                  Files: {impact.affected_files.join(", ") || "none"}
                </p>
              </div>
            )}
            {code && (
              <Button
                className="mt-4"
                variant="ghost"
                onClick={() => onSelectCitation?.(code.citation)}
              >
                Open source reference
              </Button>
            )}
          </div>
          {code && (
            <div>
              <p className="mb-2 truncate font-mono text-[10px] text-muted-foreground">
                {code.citation.path}:{code.citation.start_line}-{code.citation.end_line}
              </p>
              <CodeView code={code.content} language={undefined} height={260} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
