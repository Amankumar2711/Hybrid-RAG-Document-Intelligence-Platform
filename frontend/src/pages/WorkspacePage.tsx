import React, { useCallback, useEffect, useRef, useState } from "react";
import { LogOut, Sparkles, Zap } from "lucide-react";
import { ChatWindow } from "../components/ChatWindow";
import { DocumentTable } from "../components/DocumentTable";
import { SourceDrawer } from "../components/SourceDrawer";
import { api, ApiError } from "../services/api";
import {
  ConversationSummary,
  DocumentItem,
  HealthInfo,
  MessageItem,
  SourceReference,
  UserProfile,
} from "../types/api";

interface Props {
  token: string | null;
  user: UserProfile;
  authRequired: boolean;
  initialHealth: HealthInfo | null;
  onLogout: () => void;
}

export const WorkspacePage: React.FC<Props> = ({
  token,
  authRequired,
  initialHealth,
  onLogout,
}) => {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [activeSource, setActiveSource] = useState<SourceReference | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(initialHealth);

  const [uploading, setUploading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [useHybrid, setUseHybrid] = useState(true);
  const [useReranker, setUseReranker] = useState(false);
  const [useStream, setUseStream] = useState(true);

  const chatSectionRef = useRef<HTMLDivElement>(null);
  const chatInputRef = useRef<HTMLTextAreaElement>(null);

  const refreshData = useCallback(async () => {
    try {
      const [docRes, convRes, healthRes] = await Promise.all([
        api.listDocuments(token),
        api.listConversations(token),
        api.health(),
      ]);
      setDocuments(docRes.documents);
      setConversations(convRes);
      setHealth(healthRes);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && authRequired) {
        onLogout();
      }
    }
  }, [token, authRequired, onLogout]);

  useEffect(() => {
    void refreshData();
  }, [refreshData]);

  useEffect(() => {
    const hasPending = documents.some(
      (d) => d.status === "queued" || d.status === "processing"
    );
    if (!hasPending) return;
    const timer = setInterval(() => {
      void refreshData();
    }, 1500);
    return () => clearInterval(timer);
  }, [documents, refreshData]);

  const handleUploadFiles = async (files: FileList) => {
    setError(null);
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        await api.uploadDocument(token, file);
      }
      await refreshData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to upload file");
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    setError(null);
    try {
      await api.deleteDocument(token, docId);
      setSelectedDocIds((prev) => prev.filter((id) => id !== docId));
      await refreshData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete document");
    }
  };

  const handleReindexDoc = async (docId: string) => {
    setError(null);
    try {
      await api.reindexDocument(token, docId);
      await refreshData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to re-index document");
    }
  };

  const handleAskAboutDoc = (docId: string) => {
    setSelectedDocIds([docId]);
    chatSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => chatInputRef.current?.focus(), 350);
  };

  const handleSelectConversation = async (conversationId: string) => {
    setError(null);
    try {
      const hist = await api.getConversationHistory(token, conversationId);
      setActiveConversationId(hist.conversation_id);
      setMessages(hist.messages);
      setActiveSource(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load conversation");
    }
  };

  const handleNewConversation = () => {
    setActiveConversationId(null);
    setMessages([]);
    setActiveSource(null);
    setError(null);
  };

  const handleSend = async (question: string) => {
    setError(null);
    setSending(true);
    const userMsg: MessageItem = {
      message_id: `tmp_user_${Date.now()}`,
      role: "user",
      content: question,
      sources: [],
      created_at: new Date().toISOString(),
    };
    const assistantMsgId = `tmp_asst_${Date.now()}`;

    setMessages((prev) => [...prev, userMsg]);

    try {
      if (useStream) {
        setMessages((prev) => [
          ...prev,
          {
            message_id: assistantMsgId,
            role: "assistant",
            content: "",
            sources: [],
            created_at: new Date().toISOString(),
          },
        ]);

        await api.chatStream(
          token,
          {
            question,
            document_ids: selectedDocIds,
            conversation_id: activeConversationId,
            use_hybrid: useHybrid,
            use_reranker: useReranker,
          },
          (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.message_id === assistantMsgId
                  ? {
                      ...m,
                      content: (m.content + delta).replace(/^INSUFFICIENT_EVIDENCE:\s*/i, ""),
                    }
                  : m
              )
            );
          },
          (finalRes) => {
            setActiveConversationId(finalRes.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.message_id === assistantMsgId
                  ? {
                      ...m,
                      content: finalRes.answer,
                      status: finalRes.status,
                      sources: finalRes.sources,
                      retrieval_count: finalRes.retrieval_count,
                      latency_ms: finalRes.latency_ms,
                    }
                  : m
              )
            );
          }
        );
      } else {
        const res = await api.chat(token, {
          question,
          document_ids: selectedDocIds,
          conversation_id: activeConversationId,
          use_hybrid: useHybrid,
          use_reranker: useReranker,
        });
        setActiveConversationId(res.conversation_id);
        setMessages((prev) => [
          ...prev,
          {
            message_id: assistantMsgId,
            role: "assistant",
            content: res.answer,
            status: res.status,
            sources: res.sources,
            retrieval_count: res.retrieval_count,
            latency_ms: res.latency_ms,
            created_at: new Date().toISOString(),
          },
        ]);
      }
      await refreshData();
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.message_id !== assistantMsgId));
      setError(err instanceof ApiError ? err.message : "Query failed");
    } finally {
      setSending(false);
    }
  };

  const hasIndexedDocs = documents.some((d) => d.status === "completed");

  return (
    <div className={`dashboard-shell ${activeSource ? "with-drawer" : ""}`}>
      <div className="dashboard-main">
        {/* Main Hero Header */}
        <header className="hero-banner">
          <div className="hero-text">
            <div className="hero-eyebrow">
              <Sparkles size={14} />
              <span>Intelligent Document Workspace</span>
            </div>
            <h1 className="hero-title">Document se Vartalaap</h1>
            <p className="hero-subtitle">
              Upload, inspect, filter, and converse with your documents using Hybrid RAG &amp; Groq AI with verified citations.
            </p>
          </div>

          <div className="hero-right">
            <div className="engine-pill">
              <Zap size={14} />
              <span>
                {health?.llm_model
                  ? `Groq · ${health.llm_model}`
                  : health?.llm_provider || "Connecting..."}
              </span>
            </div>
            {authRequired && (
              <button type="button" className="ghost-btn" onClick={onLogout}>
                <LogOut size={14} /> Sign Out
              </button>
            )}
          </div>
        </header>

        {error && <div className="error-banner">{error}</div>}

        {/* Colorful Interactive KPI Cards + Document Table */}
        <DocumentTable
          documents={documents}
          selectedDocIds={selectedDocIds}
          health={health}
          uploading={uploading}
          onToggleDoc={(id) =>
            setSelectedDocIds((prev) =>
              prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
            )
          }
          onSelectAllReady={() =>
            setSelectedDocIds(
              documents.filter((d) => d.status === "completed").map((d) => d.document_id)
            )
          }
          onClearSelection={() => setSelectedDocIds([])}
          onUploadFiles={handleUploadFiles}
          onDeleteDoc={handleDeleteDoc}
          onReindexDoc={handleReindexDoc}
          onAskAboutDoc={handleAskAboutDoc}
        />

        {/* Interactive Vartalaap Chat Panel */}
        <div ref={chatSectionRef}>
          <ChatWindow
            health={health}
            messages={messages}
            conversations={conversations}
            activeConversationId={activeConversationId}
            sending={sending}
            hasIndexedDocs={hasIndexedDocs}
            selectedCount={selectedDocIds.length}
            useHybrid={useHybrid}
            setUseHybrid={setUseHybrid}
            useReranker={useReranker}
            setUseReranker={setUseReranker}
            useStream={useStream}
            setUseStream={setUseStream}
            error={null}
            inputRef={chatInputRef}
            onSend={handleSend}
            onSelectSource={setActiveSource}
            onSelectConversation={handleSelectConversation}
            onNewConversation={handleNewConversation}
          />
        </div>
      </div>

      {activeSource && (
        <SourceDrawer source={activeSource} onClose={() => setActiveSource(null)} />
      )}
    </div>
  );
};
