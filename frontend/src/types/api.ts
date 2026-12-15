export interface UserProfile {
  user_id: string;
  username: string;
  email?: string | null;
  tenant_id: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export type DocumentStatus = "queued" | "processing" | "completed" | "failed";

export interface DocumentItem {
  document_id: string;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: DocumentStatus;
  checksum: string;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentUploadResponse {
  document_id: string;
  job_id: string;
  file_name: string;
  status: string;
  deduplicated: boolean;
}

export interface SourceReference {
  source_id: string;
  document_id: string;
  file_name: string;
  page?: number | null;
  chunk_id: string;
  section?: string | null;
  excerpt: string;
}

export interface ChatResponse {
  status: "answered" | "insufficient_evidence";
  answer: string;
  sources: SourceReference[];
  conversation_id: string;
  retrieval_count: number;
  latency_ms?: number | null;
}

export interface MessageItem {
  message_id: string;
  role: "user" | "assistant";
  content: string;
  status?: "answered" | "insufficient_evidence" | null;
  sources: SourceReference[];
  retrieval_count?: number;
  latency_ms?: number | null;
  created_at: string;
}

export interface ConversationSummary {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationHistory {
  conversation_id: string;
  title: string;
  messages: MessageItem[];
}

export interface HealthInfo {
  status: string;
  app: string;
  environment: string;
  auth_required: boolean;
  llm_provider: string;
  llm_model?: string;
  embedding_model: string;
  indexed_vectors: number;
}
