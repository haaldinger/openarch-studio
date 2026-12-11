import type { A2uiMessage } from "./components/a2ui/types";
import type {
  AccessInfo,
  AppConfig,
  Citation,
  DocumentDetail,
  DocumentEmbeddings,
  DocumentEmbeddingsRaw,
  DocumentList,
  GraphData,
  Job,
  Principal,
  RuleInput,
  Persona,
  DocVersion,
  Facet,
  SearchMode,
  SearchResponse,
  SessionInfo,
} from "./types";

/** Error carrying the HTTP status so callers can distinguish 401 from 503. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { credentials: "include", ...init });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function login(username: string, password: string): Promise<SessionInfo> {
  return request<SessionInfo>("/api/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
}

export function logout(): Promise<void> {
  return request<void>("/api/session", { method: "DELETE" });
}

/** Runtime flags the shell reads on load (e.g. baseline mode). Never auth-gated. */
export function getConfig(): Promise<AppConfig> {
  return request<AppConfig>("/api/config");
}

/** Flip baseline mode live (no restart). Requires a signed-in session. */
export function setConfig(baselineMode: boolean): Promise<AppConfig> {
  return request<AppConfig>("/api/config", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ baselineMode }),
  });
}

export async function getSession(): Promise<SessionInfo | null> {
  try {
    return await request<SessionInfo>("/api/session");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null;
    throw err;
  }
}

export function actAs(username: string): Promise<SessionInfo> {
  return request<SessionInfo>("/api/session/act-as", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username }),
  });
}

export function listPersonas(): Promise<Persona[]> {
  return request<Persona[]>("/api/demo/personas");
}

export function checkComicverseAvailable(): Promise<{ available: boolean }> {
  return apiFetch("/api/demo/comicverse/available", { method: "GET" });
}

export function setupDemo(): Promise<{ folders: Record<string, string>; jobs: string[] }> {
  return request("/api/demo/setup", { method: "POST" });
}

export function setupComicverse(): Promise<{ folders: Record<string, string>; documents: number; jobs: string[] }> {
  return request("/api/demo/comicverse", { method: "POST" });
}

export function resetDemo(): Promise<void> {
  return request<void>("/api/demo", { method: "DELETE" });
}

/** Authenticated JSON fetch for feature endpoints; 401 surfaces as ApiError(401). */
export function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  return request<T>(path, init);
}

export interface MCPProperty {
  type: string;
  default?: string | number | boolean;
  minimum?: number;
  maximum?: number;
  description?: string;
}

export interface MCPTool {
  name: string;
  description?: string;
  enabled: boolean;
  schema: { properties: Record<string, MCPProperty>; required?: string[] } | null;
}

export interface MCPConnection {
  status: string;
  caller: string;
  server: string;
  version: string;
  transport: string;
  tools: MCPTool[];
}

export interface MCPResult {
  caller: string;
  tool: string;
  arguments: Record<string, unknown>;
  outcome: string;
  data: unknown;
  text: string;
  documentIds: string[];
  durationMs: number;
  truncated: boolean;
}

export interface MCPComparison {
  results: MCPResult[];
  complete: boolean;
  onlyLeft: string[];
  onlyRight: string[];
  both: string[];
}

export function checkMCPConnection(signal?: AbortSignal): Promise<MCPConnection> {
  return apiFetch("/api/mcp/connection", { method: "POST", signal });
}

export function runMCPTool(tool: string, args: Record<string, unknown>, signal?: AbortSignal, personas?: string[]): Promise<MCPResult | MCPComparison> {
  return apiFetch(personas ? "/api/mcp/compare" : "/api/mcp/run", {
    method: "POST", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tool, arguments: args, ...(personas ? { personas } : {}) }),
  });
}

export function listDocuments(parentId?: string): Promise<DocumentList> {
  const q = parentId ? `?parentId=${encodeURIComponent(parentId)}` : "";
  return apiFetch<DocumentList>(`/api/documents${q}`);
}

export function createFolder(
  title: string,
  parentId?: string,
  access?: RuleInput[],
): Promise<DocumentDetail> {
  const q = parentId ? `?parentId=${encodeURIComponent(parentId)}` : "";
  return apiFetch<DocumentDetail>(`/api/folders${q}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(access?.length ? { title, access } : { title }),
  });
}

export function getDocument(id: string): Promise<DocumentDetail> {
  return apiFetch<DocumentDetail>(`/api/documents/${encodeURIComponent(id)}`);
}

export function getAccess(id: string): Promise<AccessInfo> {
  return apiFetch<AccessInfo>(`/api/documents/${encodeURIComponent(id)}/access`);
}

/** Replaces the document's local rules; returns the refreshed access view. */
export function putAccess(id: string, rules: RuleInput[]): Promise<AccessInfo> {
  return apiFetch<AccessInfo>(`/api/documents/${encodeURIComponent(id)}/access`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rules }),
  });
}

export function searchPrincipals(q: string): Promise<Principal[]> {
  return apiFetch<Principal[]>(`/api/principals?q=${encodeURIComponent(q)}`);
}

export function getDocumentEmbeddings(id: string): Promise<DocumentEmbeddings> {
  return apiFetch<DocumentEmbeddings>(`/api/documents/${encodeURIComponent(id)}/embeddings`);
}

export function getDocumentEmbeddingsRaw(id: string): Promise<DocumentEmbeddingsRaw> {
  return apiFetch<DocumentEmbeddingsRaw>(
    `/api/documents/${encodeURIComponent(id)}/embeddings?raw=true`,
  );
}

export function deleteDocument(id: string): Promise<void> {
  return apiFetch<void>(`/api/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function moveDocument(id: string, targetParentId: string): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(`/api/documents/${encodeURIComponent(id)}/move`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ targetParentId }),
  });
}

export interface ModelType {
  name: string;
  extends: string | null;
  mixins: string[];
  fields: { name: string; type: string }[];
}

export interface ContentModel {
  version: number | null;
  types: ModelType[];
  mixins: { name: string; schemas: string[] }[];
}

export const getContentModel = () => apiFetch<ContentModel>("/api/admin/model");

export const getPolicies = () =>
  apiFetch<{ version: number | null; policies: { name: string }[] }>("/api/admin/policies");

export async function listVocabularies(): Promise<string[]> {
  const r = await apiFetch<{ vocabularies: { id: string }[] }>("/api/admin/vocabularies");
  return r.vocabularies.map((v) => v.id);
}

export function createVocabulary(id: string, label?: string): Promise<{ id: string }> {
  return apiFetch("/api/admin/vocabularies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, label }),
  });
}

export function deleteVocabulary(id: string): Promise<void> {
  return apiFetch(`/api/admin/vocabularies/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export async function listVocabularyEntries(id: string): Promise<{ key: string; label: string | null }[]> {
  const r = await apiFetch<{ entries: { key: string; label: string | null }[] }>(
    `/api/admin/vocabularies/${encodeURIComponent(id)}`,
  );
  return r.entries;
}

export function addVocabularyEntry(id: string, key: string, label: string): Promise<{ key: string }> {
  return apiFetch(`/api/admin/vocabularies/${encodeURIComponent(id)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key, label }),
  });
}

export function deleteVocabularyEntry(id: string, key: string): Promise<void> {
  return apiFetch(`/api/admin/vocabularies/${encodeURIComponent(id)}/${encodeURIComponent(key)}`, { method: "DELETE" });
}

export function copyDocument(
  id: string,
  targetParentId: string,
  name: string,
): Promise<{ document: { id: string; title: string | null } }> {
  return apiFetch(`/api/documents/${encodeURIComponent(id)}/copy`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ targetParentId, name }),
  });
}

export async function listVersions(id: string): Promise<DocVersion[]> {
  const r = await apiFetch<{ versions: DocVersion[] }>(`/api/documents/${encodeURIComponent(id)}/versions`);
  return r.versions;
}

export function saveVersion(id: string, minor = false): Promise<{ version: DocVersion }> {
  return apiFetch(`/api/documents/${encodeURIComponent(id)}/versions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ minor }),
  });
}

export function restoreVersion(
  id: string,
  versionId: string,
): Promise<{ ok: boolean; jobId: string | null }> {
  return apiFetch(
    `/api/documents/${encodeURIComponent(id)}/versions/${encodeURIComponent(versionId)}/restore`,
    { method: "POST" },
  );
}

/** All files the caller can read, for the inline document finder (saved versions are not separate files). */
export async function listFiles(): Promise<{ id: string; title: string | null }[]> {
  const r = await search("hxql", "SELECT * FROM SysFile WHERE sysver_isVersion IS NULL ORDER BY sys_title", 200);
  return r.results
    .filter((x) => Boolean(x.id))
    .map((x) => ({ id: x.id as string, title: x.title ?? null }));
}

/** All folders the caller can read, for the move-target picker. */
export async function listFolders(): Promise<{ id: string; title: string | null }[]> {
  const r = await search("hxql", "SELECT * FROM SysFolder ORDER BY sys_title", 200);
  return r.results
    .filter((x) => Boolean(x.id))
    .map((x) => ({ id: x.id as string, title: x.title ?? null }));
}

/** Files at least this big report upload progress; smaller ones finish too fast to matter. */
export const PROGRESS_FROM_BYTES = 1024 * 1024;

export function uploadDocument(
  file: File,
  parentId?: string,
  access?: RuleInput[],
  onProgress?: (fraction: number) => void,
): Promise<DocumentDetail> {
  const form = new FormData();
  form.append("file", file);
  if (access?.length) form.append("access", JSON.stringify(access));
  const path = `/api/documents${parentId ? `?parentId=${encodeURIComponent(parentId)}` : ""}`;
  if (onProgress && file.size >= PROGRESS_FROM_BYTES) return uploadWithProgress(path, form, onProgress);
  return apiFetch<DocumentDetail>(path, { method: "POST", body: form });
}

// fetch cannot report upload progress, so large files go through XMLHttpRequest.
function uploadWithProgress(
  path: string,
  form: FormData,
  onProgress: (fraction: number) => void,
): Promise<DocumentDetail> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => {
      let body: { detail?: string } | null = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON body */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as DocumentDetail);
      else reject(new ApiError(xhr.status, body?.detail ?? xhr.statusText));
    };
    xhr.onerror = () => reject(new ApiError(0, "Upload failed."));
    xhr.send(form);
  });
}

/** Same-origin URL for streaming a document's binary (used by preview/download). */
export function contentUrl(id: string): string {
  return `/api/documents/${encodeURIComponent(id)}/content`;
}

/** Browser-renderable image URL (TIFF/BMP converted to PNG server-side). */
export function previewUrl(id: string): string {
  return `/api/documents/${encodeURIComponent(id)}/preview`;
}

export function getGraph(scope?: string): Promise<GraphData> {
  const q = scope ? `?scope=${encodeURIComponent(scope)}` : "";
  return apiFetch<GraphData>(`/api/graph${q}`);
}

export function listJobs(): Promise<{ jobs: Job[] }> {
  return apiFetch<{ jobs: Job[] }>("/api/jobs");
}

export function enrichDocument(id: string): Promise<Job> {
  return apiFetch<Job>(`/api/documents/${encodeURIComponent(id)}/enrich`, { method: "POST" });
}

export function retryJob(id: string): Promise<Job> {
  return apiFetch<Job>(`/api/jobs/${encodeURIComponent(id)}/retry`, { method: "POST" });
}

export function search(
  mode: SearchMode,
  query: string,
  limit = 10,
  scope?: string,
): Promise<SearchResponse> {
  return apiFetch<SearchResponse>("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode, query, limit, scope }),
  });
}

export async function searchFacets(query: string): Promise<Facet[]> {
  const r = await apiFetch<{ facets: Facet[] }>("/api/search/facets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  return r.facets;
}

export interface ChatHandlers {
  onRetrievalStart?: (toolName: string) => void;
  onRetrieval?: (count: number, rerank: string | null) => void;
  onToken: (token: string) => void;
  onCitations: (citations: Citation[]) => void;
  onSurface?: (messages: A2uiMessage[]) => void;
  onError?: (message: string) => void;
  onDone?: () => void;
}

/** Stream a grounded answer over SSE. Aborting the signal closes the upstream stream. */
export async function streamChat(
  question: string,
  history: { role: string; content: string }[],
  handlers: ChatHandlers,
  scope?: string,
  signal?: AbortSignal,
  actAs?: string,
): Promise<void> {
  const response = await fetch("/api/chat", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ question, history, scope, ...(actAs ? { actAs } : {}) }),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new ApiError(response.status, "Chat request failed");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const raw = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      let event = "message";
      let data = "";
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data = line.slice(5).trim();
      }
      if (!data) continue;
      const payload = JSON.parse(data);
      const type = payload.type ?? event;
      if (type === "TOOL_CALL_START") handlers.onRetrievalStart?.(payload.toolCallName);
      else if (type === "TOOL_CALL_END")
        handlers.onRetrieval?.(payload.result?.readable ?? 0, payload.result?.rerank ?? null);
      else if (type === "TEXT_MESSAGE_CONTENT") handlers.onToken(payload.delta ?? "");
      else if (type === "STATE_SNAPSHOT") handlers.onCitations(payload.snapshot?.citations ?? []);
      else if (type === "CUSTOM" && payload.name === "a2ui") handlers.onSurface?.(payload.value);
      else if (type === "RUN_ERROR") handlers.onError?.(payload.message);
      else if (type === "RUN_FINISHED") handlers.onDone?.();
    }
  }
}
