"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { ChatMessage, Claim, Citation } from "@/lib/types";
import { Badge, Button, ErrorState, Input } from "./ui";

function csrf(): string | null {
  const found = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith("dk_csrf="));
  return found ? decodeURIComponent(found.slice("dk_csrf=".length)) : null;
}

export function ChatPanel({
  repositoryId,
  workspaceId,
  initialConversationId,
  onSelectCitation,
}: {
  repositoryId: string;
  workspaceId: string;
  initialConversationId?: string | null;
  onSelectCitation?: (citation: Citation) => void;
}) {
  const [conversationId, setConversationId] = useState<string | null>(initialConversationId ?? null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [streaming, setStreaming] = useState("");
  const [claims, setClaims] = useState<Claim[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const { data: conversations, refetch } = useQuery({
    queryKey: ["conversations", repositoryId],
    queryFn: () => api.conversations(repositoryId, workspaceId),
  });

  const activeId = conversationId ?? initialConversationId ?? conversations?.[0]?.id ?? null;

  useEffect(() => {
    if (!activeId) return;
    api
      .messages(activeId, repositoryId, workspaceId)
      .then(setMessages)
      .catch((cause) => setError(cause instanceof Error ? cause.message : "Could not load messages"));
  }, [activeId, repositoryId, workspaceId]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  async function startConversation() {
    const created = await api.createConversation(repositoryId, workspaceId, "New conversation");
    setConversationId(created.id);
    setMessages([]);
    await refetch();
    return created.id;
  }

  async function send() {
    if (!question.trim() || busy) return;
    setBusy(true);
    setError(null);
    setStreaming("");
    setClaims([]);
    const prompt = question.trim();
    setQuestion("");
    try {
      const id = activeId ?? (await startConversation());
      setMessages((current) => [
        ...current,
        { id: `local-${Date.now()}`, role: "user", content: prompt, created_at: new Date().toISOString() },
      ]);
      const response = await fetch(
        `/api/v1/conversations/${id}/messages?repository_id=${repositoryId}&workspace_id=${workspaceId}`,
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() ?? "" },
          body: JSON.stringify({ content: prompt, mode: "hybrid", top_k: 8 }),
        },
      );
      if (!response.ok || !response.body) {
        throw new ApiError(response.status, "STREAM_FAILED", "Answer stream failed");
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let currentEvent = "";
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
          currentEvent = event;
          const data = JSON.parse(dataLine) as { text?: string; claims?: Claim[] };
          if (event === "delta" && data.text) setStreaming((current) => current + data.text);
          if (event === "answer" && data.claims) setClaims(data.claims);
        }
      }
      if (currentEvent === "done") {
        setMessages(await api.messages(id, repositoryId, workspaceId));
        setStreaming("");
        await refetch();
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not answer this question.");
    } finally {
      setBusy(false);
    }
  }

  function citationsRow(citations: Citation[] | null | undefined) {
    if (!citations?.length) return null;
    return (
      <div className="mt-3 flex flex-wrap gap-1.5">
        {citations.map((citation) => (
          <button
            key={`${citation.chunk_id}-${citation.start_line}`}
            onClick={() => onSelectCitation?.(citation)}
            title="Open source reference"
            className="border border-border bg-secondary/40 px-2 py-0.5 font-mono text-[10px] text-primary hover:border-primary"
          >
            {citation.path}:{citation.start_line}-{citation.end_line}
          </button>
        ))}
      </div>
    );
  }

  return (
    <div className="flex flex-col">
      <div className="flex items-center justify-between border-b border-border pb-2">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
            conversation
          </span>
          <select
            aria-label="Conversation"
            value={activeId ?? ""}
            onChange={(event) => {
              setConversationId(event.target.value);
              setClaims([]);
            }}
            className="h-7 max-w-[260px] border border-border bg-card px-2 font-mono text-[11px] text-foreground outline-none focus:border-primary"
          >
            {(conversations ?? []).map((conversation) => (
              <option key={conversation.id} value={conversation.id}>
                {conversation.title}
              </option>
            ))}
            {!conversations?.length && <option value="">No conversations</option>}
          </select>
        </div>
        <Button variant="ghost" className="h-7" onClick={() => void startConversation()}>
          New
        </Button>
      </div>

      {error && <div className="mt-4"><ErrorState message={error} /></div>}

      <div className="min-h-[420px] max-h-[60vh] space-y-5 overflow-y-auto py-5">
        {messages.length === 0 && !streaming && (
          <div className="border border-dashed border-border p-4">
            <p className="text-xs text-foreground">Ask a question grounded in this repository.</p>
            <p className="mt-2 text-[11px] text-muted-foreground">
              Answers distinguish source facts from inference and cite exact file/line ranges.
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {[
                "Summarize the architecture",
                "Where is authentication implemented?",
                "List API endpoints",
              ].map((suggestion) => (
                <button
                  key={suggestion}
                  onClick={() => setQuestion(suggestion)}
                  className="border border-border px-2 py-1 font-mono text-[10px] text-muted-foreground hover:border-primary hover:text-foreground"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((message) => (
          <div key={message.id} className="border-l border-border pl-4">
            <p className="font-mono text-[10px] uppercase tracking-wider text-primary">{message.role}</p>
            <p className="mt-2 whitespace-pre-wrap text-xs leading-6 text-foreground">{message.content}</p>
            {citationsRow(message.citations)}
          </div>
        ))}
        {streaming && (
          <div className="border-l border-primary pl-4">
            <p className="font-mono text-[10px] uppercase tracking-wider text-primary">assistant</p>
            <p className="mt-2 whitespace-pre-wrap text-xs leading-6 text-foreground">{streaming}</p>
          </div>
        )}
        {claims.length > 0 && (
          <div className="flex flex-col gap-1.5 border-t border-border pt-3">
            {claims.map((claim, index) => (
              <div key={index} className="flex items-center gap-2">
                <Badge tone={claim.kind === "source" ? "good" : claim.kind === "unknown" ? "warn" : "neutral"}>
                  {claim.kind}
                </Badge>
                <span className="truncate text-[11px] text-muted-foreground">{claim.text}</span>
              </div>
            ))}
          </div>
        )}
        <div ref={bottom} />
      </div>

      <div className="flex gap-2 border-t border-border pt-3">
        <Input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) void send();
          }}
          placeholder="Ask about architecture, flows, endpoints…"
          disabled={busy}
        />
        <Button onClick={() => void send()} disabled={busy || !question.trim()}>
          {busy ? "Running…" : "Ask"}
        </Button>
      </div>
    </div>
  );
}
