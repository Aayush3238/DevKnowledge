"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Card, ErrorState, Input, Spinner } from "./ui";

export function RepoConnect({ workspaceId }: { workspaceId: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { data, isLoading, error: loadError } = useQuery({
    queryKey: ["github-repos"],
    queryFn: () => api.githubRepos(),
    enabled: open,
    retry: false,
  });

  const repos = (data ?? []).filter((repo) =>
    repo.full_name.toLowerCase().includes(query.toLowerCase()),
  );

  async function connect(githubRepoId: number) {
    setBusy(githubRepoId);
    setError(null);
    try {
      const result = await api.connect(workspaceId, githubRepoId);
      router.push(`/repositories/${result.repository.id}?workspace_id=${workspaceId}`);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not connect repository.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}>Connect repository</Button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 p-8">
          <Card className="mt-16 w-full max-w-2xl p-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-medium text-[#e6e9ee]">Select a public repository</h2>
                <p className="mt-1 text-xs text-[#8b95a5]">Private repositories are not supported yet.</p>
              </div>
              <Button variant="ghost" onClick={() => setOpen(false)}>
                Close
              </Button>
            </div>
            <div className="mt-5">
              <Input
                placeholder="Filter repositories…"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
            <div className="mt-4 max-h-[50vh] overflow-y-auto border-t border-[#222831]">
              {isLoading && <Spinner label="Loading GitHub repositories" />}
              {loadError &&
                (loadError instanceof ApiError && loadError.code === "GITHUB_NOT_CONNECTED" ? (
                  <div className="py-8 text-xs text-[#8b95a5]">
                    Connect your GitHub account first.{" "}
                    <button
                      className="text-[#7aa2f7] underline"
                      onClick={() => {
                        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
                        window.location.href = "/api/v1/auth/github/start";
                      }}
                    >
                      Start GitHub OAuth
                    </button>
                  </div>
                ) : (
                  <ErrorState message={loadError instanceof Error ? loadError.message : "GitHub error"} />
                ))}
              {!isLoading && !loadError && repos.length === 0 && (
                <p className="py-8 text-xs text-[#8b95a5]">No repositories match this filter.</p>
              )}
              {repos.map((repo) => (
                <div
                  key={repo.github_id}
                  className="flex items-center justify-between border-b border-[#222831] py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs text-[#e6e9ee]">{repo.full_name}</p>
                    <p className="mt-1 truncate text-[11px] text-[#8b95a5]">
                      {repo.description ?? "No description"} · {repo.default_branch}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <Badge tone="good">public</Badge>
                    <Button
                      disabled={busy === repo.github_id}
                      onClick={() => connect(repo.github_id)}
                    >
                      {busy === repo.github_id ? "Connecting…" : "Connect"}
                    </Button>
                  </div>
                </div>
              ))}
            </div>
            {error && <div className="mt-4"><ErrorState message={error} /></div>}
          </Card>
        </div>
      )}
    </>
  );
}
