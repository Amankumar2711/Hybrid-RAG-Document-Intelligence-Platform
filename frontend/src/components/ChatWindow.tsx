import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, LogOut, Send, Sparkles } from "lucide-react";
import { HealthInfo, MessageItem, SourceReference, UserProfile } from "../types/api";

interface Props {
  user: UserProfile;
  health: HealthInfo | null;
  messages: MessageItem[];
  sending: boolean;
  hasIndexedDocs: boolean;
  selectedCount: number;
  useHybrid: boolean;
  setUseHybrid: (val: boolean) => void;
  useReranker: boolean;
  setUseReranker: (val: boolean) => void;
  useStream: boolean;
  setUseStream: (val: boolean) => void;
  error: string | null;
  onSend: (question: string) => Promise<void>;
  onSelectSource: (source: SourceReference) => void;
  onLogout: () => void;
}

const CITE_TOKEN_RE = /(\[S\d+\])/g;

export const ChatWindow: React.FC<Props> = ({
  user,
  health,
  messages,
  sending,
  hasIndexedDocs,
  selectedCount,
  useHybrid,
  setUseHybrid,
  useReranker,
  setUseReranker,
  useStream,
  setUseStream,
  error,
  onSend,
  onSelectSource,
  onLogout,
}) => {
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const submit = async () => {
    const trimmed = input.trim();
    if (!trimmed || sending) return;
    setInput("");
    await onSend(trimmed);
  };

  const renderContentWithCitations = (text: string, sources: SourceReference[]) => {
    const byId = new Map(sources.map((s) => [s.source_id, s]));
    const parts = text.split(CITE_TOKEN_RE);
    return parts.map((part, idx) => {
      const m = part.match(/^\[(S\d+)\]$/);
      if (m && byId.has(m[1])) {
        const src = byId.get(m[1])!;
        return (
          <button
            key={idx}
            type="button"
            className="cite-pill"
            onClick={() => onSelectSource(src)}
            title={`${src.file_name}${src.page ? ` (p.${src.page})` : ""}`}
          >
            {part}
          </button>
        );
      }
      return <span key={idx}>{part}</span>;
    });
  };

  return (
    <main className="main-area">
      <header className="topbar">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Sparkles size={16} color="#4f8cff" />
          <strong style={{ fontSize: 14 }}>
            {selectedCount > 0
              ? `Scoped to ${selectedCount} selected document(s)`
              : "Searching all completed documents"}
          </strong>
          {health && (
            <span className="badge completed" title={`Embedding: ${health.embedding_model}`}>
              {health.llm_provider} · {health.indexed_vectors} vectors
            </span>
          )}
        </div>

        <div className="topbar-controls">
          <label className="toggle-label">
            <input
              type="checkbox"
              checked={useHybrid}
              onChange={(e) => setUseHybrid(e.target.checked)}
            />
            Hybrid (Vector+BM25)
          </label>
          <label className="toggle-label">
            <input
              type="checkbox"
              checked={useReranker}
              onChange={(e) => setUseReranker(e.target.checked)}
            />
            Reranker
          </label>
          <label className="toggle-label">
            <input
              type="checkbox"
              checked={useStream}
              onChange={(e) => setUseStream(e.target.checked)}
            />
            Stream (SSE)
          </label>
          <span>@{user.username}</span>
          <button className="icon-btn" onClick={onLogout} title="Sign out">
            <LogOut size={16} />
          </button>
        </div>
      </header>

      <div className="messages-scroll">
        {error && <div className="error-banner">{error}</div>}

        {messages.length === 0 ? (
          <div className="empty-state">
            <h2>Chat With Your Documents</h2>
            <p>
              {hasIndexedDocs
                ? "Ask any question about your uploaded files. Answers are strictly grounded in retrieved passages with clickable [S1] citations."
                : "Upload a PDF, Word, Markdown, HTML, CSV, or Excel file on the left to get started."}
            </p>
          </div>
        ) : (
          messages.map((m) => (
            <div key={m.message_id} className={`msg ${m.role}`}>
              <div className="msg-header">
                <span>{m.role === "user" ? user.username : "DocMind Assistant"}</span>
                {m.status === "insufficient_evidence" && (
                  <span className="badge insufficient_evidence">
                    <AlertTriangle size={11} /> Insufficient Evidence
                  </span>
                )}
              </div>
              <div style={{ whiteSpace: "pre-wrap" }}>
                {m.role === "assistant"
                  ? renderContentWithCitations(m.content, m.sources)
                  : m.content}
              </div>

              {m.role === "assistant" && m.sources.length > 0 && (
                <div className="sources-row">
                  {m.sources.map((src) => (
                    <button
                      key={`${m.message_id}_${src.source_id}`}
                      type="button"
                      className="source-chip"
                      onClick={() => onSelectSource(src)}
                    >
                      <strong>[{src.source_id}]</strong>
                      <span>{src.file_name}</span>
                      {src.page ? <span>p.{src.page}</span> : src.section ? <span>{src.section}</span> : null}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
        <div ref={endRef} />
      </div>

      <div className="composer">
        <textarea
          rows={1}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void submit();
            }
          }}
          placeholder={
            hasIndexedDocs
              ? "Ask a question about your documents... (Enter to send)"
              : "Upload and wait for a document to finish indexing..."
          }
          disabled={!hasIndexedDocs || sending}
        />
        <button
          className="primary-btn"
          onClick={() => void submit()}
          disabled={!hasIndexedDocs || sending || !input.trim()}
        >
          <Send size={15} />
          {sending ? "Thinking..." : "Ask"}
        </button>
      </div>
    </main>
  );
};
