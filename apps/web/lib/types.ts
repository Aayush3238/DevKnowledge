export interface User {
  id: string;
  email: string;
  display_name: string;
  avatar_url: string | null;
  has_github_connection: boolean;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: string;
  created_at: string;
}

export interface Repository {
  id: string;
  github_repo_id: number;
  full_name: string;
  default_branch: string;
  html_url: string;
  is_private: boolean;
  status: string;
  indexed_at: string | null;
  created_at: string;
}

export interface GitHubRepo {
  github_id: number;
  owner_login: string;
  name: string;
  full_name: string;
  default_branch: string;
  description: string | null;
  html_url: string;
  is_private: boolean;
}

export interface IndexingJob {
  id: string;
  kind: string;
  status: string;
  stage: string | null;
  files_added: number;
  files_modified: number;
  files_deleted: number;
  chunks_written: number;
  attempts: number;
  error: { type: string; message: string } | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface SearchResult {
  chunk_id: string;
  path: string;
  symbol_name: string | null;
  symbol_type: string | null;
  start_line: number;
  end_line: number;
  content: string;
  scores: Record<string, number | null>;
}

export interface SearchResponse {
  results: SearchResult[];
  trace: Record<string, unknown>;
  latency_ms: number;
  token_count: number;
}

export interface Citation {
  chunk_id: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol_name?: string | null;
}

export interface Claim {
  kind: "source" | "inference" | "unknown";
  text: string;
  citations: Citation[];
}

export interface Conversation {
  id: string;
  repository_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  claims?: { claims: Claim[] } | null;
  citations?: Citation[] | null;
  retrieval_trace?: Record<string, unknown> | null;
  created_at: string;
}

export interface ArchitectureNode {
  id: string;
  type: string;
  label: string;
  path?: string;
  symbol_type?: string;
}

export interface ArchitectureEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  confidence: number;
}

export interface ApiEndpoint {
  id: string;
  method: string;
  path: string;
  handler: string;
  framework: string | null;
}
