import React, { useRef, useState } from "react";
import {
  FileText,
  MessageSquarePlus,
  RefreshCw,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { ConversationSummary, DocumentItem } from "../types/api";

interface Props {
  documents: DocumentItem[];
  selectedDocIds: string[];
  onToggleDoc: (docId: string) => void;
  onUploadFiles: (files: FileList) => Promise<void>;
  onDeleteDoc: (docId: string) => Promise<void>;
  onReindexDoc: (docId: string) => Promise<void>;
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  onSelectConversation: (conversationId: string) => Promise<void>;
  onNewConversation: () => void;
  uploading: boolean;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export const DocumentSidebar: React.FC<Props> = ({
  documents,
  selectedDocIds,
  onToggleDoc,
  onUploadFiles,
  onDeleteDoc,
  onReindexDoc,
  conversations,
  activeConversationId,
  onSelectConversation,
  onNewConversation,
  uploading,
}) => {
  const [tab, setTab] = useState<"docs" | "chats">("docs");
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.length) {
      await onUploadFiles(e.dataTransfer.files);
    }
  };

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="brand">
          <FileText size={18} color="#4f8cff" />
          <span>DocMind RAG</span>
        </div>
        <button
          className="icon-btn"
          title="New conversation"
          onClick={onNewConversation}
        >
          <MessageSquarePlus size={18} />
        </button>
      </div>

      <div
        className={`upload-zone ${dragging ? "dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        role="button"
        tabIndex={0}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.txt,.md,.html,.htm,.csv,.xlsx"
          style={{ display: "none" }}
          onChange={(e) => {
            if (e.target.files?.length) {
              void onUploadFiles(e.target.files);
              e.target.value = "";
            }
          }}
        />
        <UploadCloud size={22} color="#4f8cff" />
        <p>{uploading ? "Uploading..." : "Drop files or click to upload"}</p>
        <small>PDF, DOCX, TXT, MD, HTML, CSV, XLSX</small>
      </div>

      <div className="sidebar-tabs">
        <button
          className={`tab-btn ${tab === "docs" ? "active" : ""}`}
          onClick={() => setTab("docs")}
        >
          Documents ({documents.length})
        </button>
        <button
          className={`tab-btn ${tab === "chats" ? "active" : ""}`}
          onClick={() => setTab("chats")}
        >
          Chats ({conversations.length})
        </button>
      </div>

      <div className="sidebar-list">
        {tab === "docs" ? (
          documents.length === 0 ? (
            <p style={{ fontSize: 12, color: "var(--text-muted)", textAlign: "center", marginTop: 18 }}>
              No documents uploaded yet. Upload a document to start indexing.
            </p>
          ) : (
            documents.map((doc) => {
              const selected = selectedDocIds.includes(doc.document_id);
              const ready = doc.status === "completed";
              return (
                <div
                  key={doc.document_id}
                  className={`doc-card ${selected ? "selected" : ""}`}
                >
                  <div className="doc-top">
                    <label className="doc-title-row" style={{ cursor: ready ? "pointer" : "default" }}>
                      <input
                        type="checkbox"
                        checked={selected}
                        disabled={!ready}
                        onChange={() => onToggleDoc(doc.document_id)}
                      />
                      <span className="doc-name" title={doc.file_name}>
                        {doc.file_name}
                      </span>
                    </label>
                    <div style={{ display: "flex", gap: 2 }}>
                      <button
                        className="icon-btn"
                        title="Re-index document"
                        onClick={() => void onReindexDoc(doc.document_id)}
                      >
                        <RefreshCw size={14} />
                      </button>
                      <button
                        className="icon-btn"
                        title="Delete document"
                        onClick={() => void onDeleteDoc(doc.document_id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                  <div className="doc-meta">
                    <span className={`badge ${doc.status}`}>{doc.status}</span>
                    <span>
                      {formatBytes(doc.size_bytes)} · {doc.chunk_count} chunks
                    </span>
                  </div>
                  {doc.error_message && (
                    <small style={{ color: "#fbbf24", fontSize: 11 }}>{doc.error_message}</small>
                  )}
                </div>
              );
            })
          )
        ) : conversations.length === 0 ? (
          <p style={{ fontSize: 12, color: "var(--text-muted)", textAlign: "center", marginTop: 18 }}>
            No saved conversations yet.
          </p>
        ) : (
          conversations.map((conv) => (
            <div
              key={conv.conversation_id}
              className={`doc-card ${activeConversationId === conv.conversation_id ? "selected" : ""}`}
              style={{ cursor: "pointer" }}
              onClick={() => void onSelectConversation(conv.conversation_id)}
            >
              <span className="doc-name">{conv.title}</span>
              <span style={{ fontSize: 11, color: "var(--text-muted)" }}>
                {new Date(conv.updated_at).toLocaleString()}
              </span>
            </div>
          ))
        )}
      </div>
    </aside>
  );
};
