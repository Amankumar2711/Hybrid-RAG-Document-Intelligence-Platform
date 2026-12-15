import React, { useCallback, useEffect, useState } from "react";
import { ChatWindow } from "../components/ChatWindow";
import { DocumentSidebar } from "../components/DocumentSidebar";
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
  token: string;
  user: UserProfile;
  onLogout: () => void;
}

export const WorkspacePage: React.FC<Props> = ({ token, user, onLogout }) => {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [activeSource, setActiveSource] = useState<SourceReference | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);

  const [uploading, setUploading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [useHybrid, setUseHybrid] = useState(true);
  const [useReranker, setUseReranker] = useState(false);
  const [useStream, setUseStream] = useState(true);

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
      if (err instanceof ApiError && err.status === 401) onLogout();
    }
  }, [token, onLogout]);

  useEffect(() => {
    void refreshData();
  }, [refreshData]);

  // Poll document status while any document is queued or processing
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
                m.message_id === assistantMsgId ? { ...m, content: m.content + delta } : m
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
    <div className={`app-shell ${activeSource ? "with-drawer" : ""}`}>
      <DocumentSidebar
        documents={documents}
        selectedDocIds={selectedDocIds}
        onToggleDoc={(id) =>
          setSelectedDocIds((prev) =>
            prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
          )
        }
        onUploadFiles={handleUploadFiles}
        onDeleteDoc={handleDeleteDoc}
        onReindexDoc={handleReindexDoc}
        conversations={conversations}
        activeConversationId={activeConversationId}
        onSelectConversation={handleSelectConversation}
        onNewConversation={handleNewConversation}
        uploading={uploading}
      />

      <ChatWindow
        user={user}
        health={health}
        messages={messages}
        sending={sending}
        hasIndexedDocs={hasIndexedDocs}
        selectedCount={selectedDocIds.length}
        useHybrid={useHybrid}
        setUseHybrid={setUseHybrid}
        useReranker={useReranker}
        setUseReranker={setUseReranker}
        useStream={useStream}
        setUseStream={setUseStream}
        error={error}
        onSend={handleSend}
        onSelectSource={setActiveSource}
        onLogout={onLogout}
      />

      <SourceDrawer source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
};
