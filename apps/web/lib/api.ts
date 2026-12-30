import type {
  ArchitectureEdge,
  ArchitectureNode,
  ChatMessage,
  Conversation,
  GitHubRepo,
  IndexingJob,
  Repository,
  SearchResponse,
  User,
  Workspace,
} from "./types";

const BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function cookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const found = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`));
  return found ? decodeURIComponent(found.slice(name.length + 1)) : null;
}

export function getCsrfToken(): string | null {
  return cookie("dk_csrf");
}

async function ensureCsrf(): Promise<string | null> {
  let token = getCsrfToken();
  if (!token) {
    await fetch(`${BASE}/auth/csrf`, { credentials: "same-origin" });
    token = getCsrfToken();
  }
  return token;
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const token = await ensureCsrf();
    if (token) headers.set("X-CSRF-Token", token);
  }
  const response = await fetch(`${BASE}${path}`, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    let detail: { error?: { code?: string; message?: string } } = {};
    try {
      detail = (await response.json()) as typeof detail;
    } catch {
      /* response was not JSON */
    }
    throw new ApiError(
      response.status,
      detail.error?.code ?? "REQUEST_FAILED",
      detail.error?.message ?? `Request failed (${response.status})`,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });

export const api = {
  me: () => apiFetch<User>("/auth/me"),
  register: (email: string, password: string, display_name: string) =>
    apiFetch<User>("/auth/register", { method: "POST", ...json({ email, password, display_name }) }),
  login: (email: string, password: string) =>
    apiFetch<User>("/auth/login", { method: "POST", ...json({ email, password }) }),
  logout: () => apiFetch<void>("/auth/logout", { method: "POST" }),

  workspaces: () => apiFetch<Workspace[]>("/workspaces"),
  createWorkspace: (name: string, slug: string) =>
    apiFetch<Workspace>("/workspaces", { method: "POST", ...json({ name, slug }) }),
  members: (workspaceId: string) =>
    apiFetch<Array<{ user_id: string; email: string; display_name: string; role: string }>>(
      `/workspaces/${workspaceId}/members`,
    ),
  addMember: (workspaceId: string, email: string, role: string) =>
    apiFetch<{ user_id: string; email: string; display_name: string; role: string }>(
      `/workspaces/${workspaceId}/members`,
      { method: "POST", ...json({ email, role }) },
    ),
  updateMember: (workspaceId: string, userId: string, role: string) =>
    apiFetch<{ user_id: string; role: string }>(
      `/workspaces/${workspaceId}/members/${userId}`,
      { method: "PATCH", ...json({ role }) },
    ),
  removeMember: (workspaceId: string, userId: string) =>
    apiFetch<void>(`/workspaces/${workspaceId}/members/${userId}`, { method: "DELETE" }),

  githubRepos: () => apiFetch<GitHubRepo[]>("/github/repositories"),
  repositories: (workspaceId: string) =>
    apiFetch<Repository[]>(`/workspaces/${workspaceId}/repositories`),
  connect: (workspaceId: string, githubRepoId: number) =>
    apiFetch<{ repository: Repository; job_id: string }>(`/workspaces/${workspaceId}/repositories`, {
      method: "POST",
      ...json({ github_repo_id: githubRepoId }),
    }),
  disconnect: (repositoryId: string, workspaceId: string) =>
    apiFetch<void>(`/repositories/${repositoryId}?workspace_id=${workspaceId}`, { method: "DELETE" }),

  jobs: (repositoryId: string, workspaceId: string) =>
    apiFetch<IndexingJob[]>(`/repositories/${repositoryId}/indexing/jobs?workspace_id=${workspaceId}`),
  retryJob: (repositoryId: string, jobId: string, workspaceId: string) =>
    apiFetch<{ job_id: string }>(
      `/repositories/${repositoryId}/indexing/jobs/${jobId}/retry?workspace_id=${workspaceId}`,
      { method: "POST" },
    ),

  conversations: (repositoryId: string, workspaceId: string) =>
    apiFetch<Conversation[]>(`/repositories/${repositoryId}/conversations?workspace_id=${workspaceId}`),
  createConversation: (repositoryId: string, workspaceId: string, title: string) =>
    apiFetch<Conversation>(`/repositories/${repositoryId}/conversations?workspace_id=${workspaceId}`, {
      method: "POST",
      ...json({ title }),
    }),
  messages: (conversationId: string, repositoryId: string, workspaceId: string) =>
    apiFetch<ChatMessage[]>(
      `/conversations/${conversationId}?repository_id=${repositoryId}&workspace_id=${workspaceId}`,
    ),
  answerSync: (
    conversationId: string,
    repositoryId: string,
    workspaceId: string,
    content: string,
    mode = "hybrid",
  ) =>
    apiFetch<{ answer: { content: string; claims: Array<{ kind: string; text: string; citations: unknown[] }> }; trace: unknown }>(
      `/conversations/${conversationId}/messages/sync?repository_id=${repositoryId}&workspace_id=${workspaceId}`,
      { method: "POST", ...json({ content, mode, top_k: 8 }) },
    ),

  search: (repositoryId: string, workspaceId: string, query: string, mode = "hybrid") =>
    apiFetch<SearchResponse>(`/repositories/${repositoryId}/search?workspace_id=${workspaceId}`, {
      method: "POST",
      ...json({ query, mode, top_k: 8, rerank: true }),
    }),

  overview: (repositoryId: string, workspaceId: string) =>
    apiFetch<Record<string, unknown>>(
      `/repositories/${repositoryId}/architecture/overview?workspace_id=${workspaceId}`,
    ),
  tree: (repositoryId: string, workspaceId: string) =>
    apiFetch<{ nodes: Array<{ path: string; name: string; directory: string; language: string | null; symbols: number }> }>(
      `/repositories/${repositoryId}/architecture/tree?workspace_id=${workspaceId}`,
    ),
  graph: (repositoryId: string, workspaceId: string, root?: string) =>
    apiFetch<{ nodes: ArchitectureNode[]; edges: ArchitectureEdge[] }>(
      `/repositories/${repositoryId}/architecture/graph?workspace_id=${workspaceId}${root ? `&root=${encodeURIComponent(root)}` : ""}`,
    ),
  endpoints: (repositoryId: string, workspaceId: string) =>
    apiFetch<{ items: Array<{ id: string; method: string; path: string; handler: string; framework: string | null }> }>(
      `/repositories/${repositoryId}/tools/find-endpoints?workspace_id=${workspaceId}`,
    ),
  prImpact: (repositoryId: string, workspaceId: string, prNumber: number) =>
    apiFetch<Record<string, unknown>>(
      `/repositories/${repositoryId}/architecture/pr-impact?workspace_id=${workspaceId}&pr_number=${prNumber}`,
    ),
  impact: (repositoryId: string, workspaceId: string, symbolId: string) =>
    apiFetch<{ symbol: string; affected_symbols: string[]; affected_files: string[] }>(
      `/repositories/${repositoryId}/architecture/impact?workspace_id=${workspaceId}&symbol_id=${symbolId}`,
    ),

  investigate: (repositoryId: string, workspaceId: string, question: string) =>
    apiFetch<Record<string, unknown>>(
      `/repositories/${repositoryId}/investigations/sync?workspace_id=${workspaceId}`,
      { method: "POST", ...json({ question }) },
    ),
};
