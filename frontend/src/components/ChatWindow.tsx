import React, { useEffect, useRef, useState } from "react";
import { AlertTriangle, MessageSquarePlus, Send, Sparkles } from "lucide-react";
import {
  ConversationSummary,
  HealthInfo,
  MessageItem,
  SourceReference,
} from "../types/api";

interface Props {
  health: HealthInfo | null;
  messages: MessageItem[];
  conversations: ConversationSummary[];
  activeConversationId: string | null;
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
  inputRef?: React.RefObject<HTMLTextAreaElement>;
  onSend: (question: string) => Promise<void>;
  onSelectSource: (source: SourceReference) => void;
  onSelectConversation: (conversationId: string) => Promise<void>;
  onNewConversation: () => void;
}

const INLINE_TOKEN_RE = /(\[S\d+\]|\*\*[^*]+\*\*|`[^`]+`)/g;

export const ChatWindow: React.FC<Props> = ({
  health,
  messages,
  conversations,
  activeConversationId,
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
  inputRef,
  onSend,
  onSelectSource,
  onSelectConversation,
  onNewConversation,
}) => {
  const [input, setInput] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (messages.length > 0) {
      endRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, sending]);

  const submit = async () => {
    const trimmed = input.trim();
    if (!trimmed || sending) return;
    setInput("");
    await onSend(trimmed);
  };

  const renderInlineTokens = (line: string, sources: SourceReference[], keyPrefix: string) => {
    const byId = new Map(sources.map((s) => [s.source_id, s]));
    const parts = line.split(INLINE_TOKEN_RE);
    return parts.map((part, idx) => {
      const citeMatch = part.match(/^\[(S\d+)\]$/);
      if (citeMatch && byId.has(citeMatch[1])) {
        const src = byId.get(citeMatch[1])!;
        return (
          <button
            key={`${keyPrefix}_${idx}`}
            type="button"
            className="cite-pill"
            onClick={() => onSelectSource(src)}
            title={`${src.file_name}${src.page ? ` (p.${src.page})` : ""}`}
          >
            {part}
          </button>
        );
      }
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={`${keyPrefix}_${idx}`}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        return (
          <code key={`${keyPrefix}_${idx}`} className="inline-code">
            {part.slice(1, -1)}
          </code>
        );
      }
      return <span key={`${keyPrefix}_${idx}`}>{part}</span>;
    });
  };

  const renderFormattedAnswer = (text: string, sources: SourceReference[]) => {
    const lines = text.split("\n");
    const blocks: React.ReactNode[] = [];
    let listItems: string[] = [];

    const flushList = (keyBase: number) => {
      if (!listItems.length) return;
      blocks.push(
        <ul key={`ul_${keyBase}`} className="answer-list">
          {listItems.map((item, idx) => (
            <li key={`li_${keyBase}_${idx}`}>
              {renderInlineTokens(item, sources, `li_${keyBase}_${idx}`)}
            </li>
          ))}
        </ul>
      );
      listItems = [];
    };

    lines.forEach((rawLine, idx) => {
      const trimmed = rawLine.trim();
      const bulletMatch = trimmed.match(/^[-*•]\s+(.+)$/);
      const numMatch = trimmed.match(/^\d+\.\s+(.+)$/);
      if (bulletMatch || numMatch) {
        listItems.push((bulletMatch || numMatch)![1]);
        return;
      }
      flushList(idx);
      if (!trimmed) return;
      if (trimmed.startsWith("### ") || trimmed.startsWith("## ")) {
        const headingText = trimmed.replace(/^#{2,3}\s+/, "");
        blocks.push(
          <h4 key={`h_${idx}`} className="answer-heading">
            {renderInlineTokens(headingText, sources, `h_${idx}`)}
          </h4>
        );
      } else {
        blocks.push(
          <p key={`p_${idx}`} className="answer-paragraph">
            {renderInlineTokens(trimmed, sources, `p_${idx}`)}
          </p>
        );
      }
    });
    flushList(lines.length);
    return blocks;
  };

  return (
    <section className="chat-panel">
      <div className="chat-panel-header">
        <div className="chat-title-group">
          <div className="chat-badge-icon">
            <Sparkles size={16} />
          </div>
          <div>
            <h2>Vartalaap AI Studio</h2>
            <span className="chat-subtitle">
              {selectedCount > 0
                ? `Scoped to ${selectedCount} selected document(s)`
                : "Searching across all ready documents"}
              {health?.llm_model ? ` · ${health.llm_model}` : ""}
            </span>
          </div>
        </div>

        <div className="chat-controls">
          {conversations.length > 0 && (
            <select
              className="conv-select"
              value={activeConversationId || ""}
              onChange={(e) => {
                if (e.target.value) {
                  void onSelectConversation(e.target.value);
                } else {
                  onNewConversation();
                }
              }}
              aria-label="Conversation history"
            >
              <option value="">New Vartalaap</option>
              {conversations.map((c) => (
                <option key={c.conversation_id} value={c.conversation_id}>
                  {c.title}
                </option>
              ))}
            </select>
          )}

          <label className="toggle-label">
            <input
              type="checkbox"
              checked={useHybrid}
              onChange={(e) => setUseHybrid(e.target.checked)}
            />
            Hybrid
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
            Stream
          </label>

          <button
            type="button"
            className="ghost-btn"
            onClick={onNewConversation}
            title="Start a new chat"
          >
            <MessageSquarePlus size={14} /> New Chat
          </button>
        </div>
      </div>

      <div className="chat-messages">
        {error && <div className="error-banner">{error}</div>}

        {messages.length === 0 ? (
          <div className="chat-empty-state">
            <Sparkles size={28} color="#a78bfa" />
            <h3>Start your Document se Vartalaap</h3>
            <p>
              {hasIndexedDocs
                ? "Ask anything about your indexed documents below. Answers are grounded in retrieved chunks with clickable [S1] source citations."
                : "Upload a document in the colorful table above to begin chatting."}
            </p>
          </div>
        ) : (
          messages.map((m) => (
            <div key={m.message_id} className={`msg ${m.role}`}>
              <div className="msg-header">
                <span>
                  {m.role === "user"
                    ? "You"
                    : `Vartalaap Assistant${
                        m.retrieval_count ? ` · ${m.retrieval_count} chunks` : ""
                      }${m.latency_ms ? ` · ${Math.round(m.latency_ms)} ms` : ""}`}
                </span>
                {m.status === "insufficient_evidence" && (
                  <span className="status-pill status-failed">
                    <AlertTriangle size={11} /> Insufficient Evidence
                  </span>
                )}
              </div>
              <div>
                {m.role === "assistant"
                  ? renderFormattedAnswer(m.content, m.sources)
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
                      {src.page ? (
                        <span>p.{src.page}</span>
                      ) : src.section ? (
                        <span>{src.section}</span>
                      ) : null}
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
          ref={inputRef}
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
              : "Upload a document above and wait for Ready status..."
          }
          disabled={!hasIndexedDocs || sending}
        />
        <button
          type="button"
          className="gradient-send-btn"
          onClick={() => void submit()}
          disabled={!hasIndexedDocs || sending || !input.trim()}
        >
          <Send size={15} />
          {sending ? "Thinking..." : "Ask AI"}
        </button>
      </div>
    </section>
  );
};
