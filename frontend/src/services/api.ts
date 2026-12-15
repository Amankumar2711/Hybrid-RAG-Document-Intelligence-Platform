import {
  ChatResponse,
  ConversationHistory,
  ConversationSummary,
  DocumentItem,
  DocumentUploadResponse,
  HealthInfo,
  TokenResponse,
  UserProfile,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore non-JSON errors
    }
    throw new ApiError(detail, resp.status);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => request<HealthInfo>("/health"),

  register: (username: string, password: string, email?: string) =>
    request<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, password, email: email || undefined }),
    }),

  login: (username: string, password: string) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  me: (token: string) => request<UserProfile>("/auth/me", {}, token),

  listDocuments: (token?: string | null) =>
    request<{ documents: DocumentItem[]; total: number }>("/documents", {}, token),

  uploadDocument: (token: string | null, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentUploadResponse>(
      "/documents",
      { method: "POST", body: form },
      token
    );
  },

  deleteDocument: (token: string | null, documentId: string) =>
    request<{ status: string; document_id: string }>(
      `/documents/${documentId}`,
      { method: "DELETE" },
      token
    ),

  reindexDocument: (token: string | null, documentId: string) =>
    request<DocumentUploadResponse>(
      `/documents/${documentId}/reindex`,
      { method: "POST" },
      token
    ),

  listConversations: (token?: string | null) =>
    request<ConversationSummary[]>("/chat/conversations", {}, token),

  getConversationHistory: (token: string | null, conversationId: string) =>
    request<ConversationHistory>(`/chat/history/${conversationId}`, {}, token),

  chat: (
    token: string | null,
    payload: {
      question: string;
      document_ids: string[];
      conversation_id?: string | null;
      use_hybrid?: boolean;
      use_reranker?: boolean;
    }
  ) =>
    request<ChatResponse>(
      "/chat",
      { method: "POST", body: JSON.stringify({ ...payload, stream: false }) },
      token
    ),

  chatStream: async (
    token: string | null,
    payload: {
      question: string;
      document_ids: string[];
      conversation_id?: string | null;
      use_hybrid?: boolean;
      use_reranker?: boolean;
    },
    onDelta: (delta: string) => void,
    onDone: (finalPayload: ChatResponse) => void
  ) => {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const resp = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers,
      body: JSON.stringify({ ...payload, stream: true }),
    });
    if (!resp.ok || !resp.body) {
      let detail = `Stream failed (${resp.status})`;
      try {
        const data = await resp.json();
        if (data?.detail) detail = String(data.detail);
      } catch {
        // ignore
      }
      throw new ApiError(detail, resp.status);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";

      for (const rawEvent of events) {
        let eventName = "message";
        let dataLine = "";
        for (const line of rawEvent.split("\n")) {
          if (line.startsWith("event: ")) eventName = line.slice(7).trim();
          if (line.startsWith("data: ")) dataLine = line.slice(6).trim();
        }
        if (!dataLine) continue;
        const parsed = JSON.parse(dataLine);
        if (eventName === "delta" && parsed.delta) {
          onDelta(parsed.delta);
        } else if (eventName === "done") {
          onDone(parsed as ChatResponse);
        }
      }
    }
  },
};
