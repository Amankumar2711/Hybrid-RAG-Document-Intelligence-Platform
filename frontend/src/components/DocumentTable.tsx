import React, { useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Cpu,
  Database,
  FileSpreadsheet,
  FileText,
  Layers,
  MessageSquare,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
  XCircle,
} from "lucide-react";
import { DocumentItem, DocumentStatus, HealthInfo } from "../types/api";

interface Props {
  documents: DocumentItem[];
  selectedDocIds: string[];
  health: HealthInfo | null;
  uploading: boolean;
  onToggleDoc: (docId: string) => void;
  onSelectAllReady: () => void;
  onClearSelection: () => void;
  onUploadFiles: (files: FileList) => Promise<void>;
  onDeleteDoc: (docId: string) => Promise<void>;
  onReindexDoc: (docId: string) => Promise<void>;
  onAskAboutDoc: (docId: string) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getFileExtension(name: string): string {
  const parts = name.split(".");
  return parts.length > 1 ? parts.pop()!.toUpperCase() : "DOC";
}

function getTypeColorClass(ext: string): string {
  switch (ext) {
    case "PDF":
      return "type-pdf";
    case "DOCX":
      return "type-docx";
    case "CSV":
    case "XLSX":
      return "type-sheet";
    case "MD":
    case "TXT":
      return "type-text";
    case "HTML":
    case "HTM":
      return "type-html";
    default:
      return "type-default";
  }
}

export const DocumentTable: React.FC<Props> = ({
  documents,
  selectedDocIds,
  health,
  uploading,
  onToggleDoc,
  onSelectAllReady,
  onClearSelection,
  onUploadFiles,
  onDeleteDoc,
  onReindexDoc,
  onAskAboutDoc,
}) => {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | DocumentStatus>("all");
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const stats = useMemo(() => {
    const completed = documents.filter((d) => d.status === "completed").length;
    const processing = documents.filter(
      (d) => d.status === "queued" || d.status === "processing"
    ).length;
    const failed = documents.filter((d) => d.status === "failed").length;
    const totalChunks = documents.reduce((acc, d) => acc + d.chunk_count, 0);
    const totalPages = documents.reduce((acc, d) => acc + d.page_count, 0);
    const totalBytes = documents.reduce((acc, d) => acc + d.size_bytes, 0);
    return {
      total: documents.length,
      completed,
      processing,
      failed,
      totalChunks,
      totalPages,
      totalBytes,
    };
  }, [documents]);

  const filteredDocs = useMemo(() => {
    return documents.filter((doc) => {
      const matchesSearch = doc.file_name
        .toLowerCase()
        .includes(search.trim().toLowerCase());
      const matchesStatus =
        statusFilter === "all" ||
        doc.status === statusFilter ||
        (statusFilter === "processing" && doc.status === "queued");
      return matchesSearch && matchesStatus;
    });
  }, [documents, search, statusFilter]);

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.length) {
      await onUploadFiles(e.dataTransfer.files);
    }
  };

  return (
    <section className="dashboard-section">
      {/* Colorful KPI Stat Cards */}
      <div className="kpi-grid">
        <div className="kpi-card kpi-indigo">
          <div className="kpi-icon">
            <FileText size={22} />
          </div>
          <div className="kpi-body">
            <span className="kpi-label">Total Documents</span>
            <strong className="kpi-value">{stats.total}</strong>
            <span className="kpi-sub">{stats.completed} indexed & ready</span>
          </div>
        </div>

        <div className="kpi-card kpi-emerald">
          <div className="kpi-icon">
            <Layers size={22} />
          </div>
          <div className="kpi-body">
            <span className="kpi-label">Searchable Chunks</span>
            <strong className="kpi-value">{stats.totalChunks}</strong>
            <span className="kpi-sub">
              {health?.indexed_vectors ?? 0} vectors in ChromaDB
            </span>
          </div>
        </div>

        <div className="kpi-card kpi-amber">
          <div className="kpi-icon">
            <FileSpreadsheet size={22} />
          </div>
          <div className="kpi-body">
            <span className="kpi-label">Pages & Segments</span>
            <strong className="kpi-value">{stats.totalPages}</strong>
            <span className="kpi-sub">{formatBytes(stats.totalBytes)} stored</span>
          </div>
        </div>

        <div className="kpi-card kpi-pink">
          <div className="kpi-icon">
            <Cpu size={22} />
          </div>
          <div className="kpi-body">
            <span className="kpi-label">Active AI Engine</span>
            <strong className="kpi-value" style={{ fontSize: 16 }}>
              {health?.llm_model || health?.llm_provider || "Groq LLM"}
            </strong>
            <span className="kpi-sub">
              Hybrid Vector + BM25 Ready
            </span>
          </div>
        </div>
      </div>

      {/* Interactive Colorful Document Table Panel */}
      <div
        className={`table-panel ${dragging ? "dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <div className="table-toolbar">
          <div className="toolbar-left">
            <div className="search-box">
              <Search size={15} />
              <input
                type="text"
                placeholder="Search documents by name..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            <div className="filter-pills">
              <button
                type="button"
                className={`filter-chip chip-all ${statusFilter === "all" ? "active" : ""}`}
                onClick={() => setStatusFilter("all")}
              >
                All ({stats.total})
              </button>
              <button
                type="button"
                className={`filter-chip chip-done ${statusFilter === "completed" ? "active" : ""}`}
                onClick={() => setStatusFilter("completed")}
              >
                Ready ({stats.completed})
              </button>
              <button
                type="button"
                className={`filter-chip chip-proc ${statusFilter === "processing" ? "active" : ""}`}
                onClick={() => setStatusFilter("processing")}
              >
                Processing ({stats.processing})
              </button>
              <button
                type="button"
                className={`filter-chip chip-fail ${statusFilter === "failed" ? "active" : ""}`}
                onClick={() => setStatusFilter("failed")}
              >
                Failed ({stats.failed})
              </button>
            </div>
          </div>

          <div className="toolbar-right">
            {stats.completed > 0 && (
              <div className="scope-actions">
                <button
                  type="button"
                  className="ghost-btn"
                  onClick={onSelectAllReady}
                >
                  Select All Ready
                </button>
                {selectedDocIds.length > 0 && (
                  <button
                    type="button"
                    className="ghost-btn"
                    onClick={onClearSelection}
                  >
                    Clear ({selectedDocIds.length})
                  </button>
                )}
              </div>
            )}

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
            <button
              type="button"
              className="gradient-upload-btn"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <UploadCloud size={16} />
              {uploading ? "Uploading..." : "Upload Document"}
            </button>
          </div>
        </div>

        <div className="table-scroll">
          <table className="doc-table">
            <thead>
              <tr>
                <th style={{ width: 42 }}>Scope</th>
                <th>Document</th>
                <th>Type</th>
                <th>Status</th>
                <th>Pages</th>
                <th>Chunks</th>
                <th>Size</th>
                <th>Uploaded</th>
                <th style={{ textAlign: "right" }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredDocs.length === 0 ? (
                <tr>
                  <td colSpan={9} className="table-empty">
                    <div className="empty-drop-card" onClick={() => fileInputRef.current?.click()}>
                      <Database size={28} color="#38bdf8" />
                      <strong>
                        {documents.length === 0
                          ? "Drop PDF, Word, Markdown, HTML, CSV, or Excel files here"
                          : "No documents match your filter"}
                      </strong>
                      <span>
                        {documents.length === 0
                          ? "Click or drag files anywhere onto this table to index them instantly."
                          : "Try clearing the search query or switching the status filter."}
                      </span>
                    </div>
                  </td>
                </tr>
              ) : (
                filteredDocs.map((doc) => {
                  const ext = getFileExtension(doc.file_name);
                  const ready = doc.status === "completed";
                  const selected = selectedDocIds.includes(doc.document_id);

                  return (
                    <tr key={doc.document_id} className={selected ? "row-selected" : ""}>
                      <td>
                        <input
                          type="checkbox"
                          className="scope-checkbox"
                          checked={selected}
                          disabled={!ready}
                          onChange={() => onToggleDoc(doc.document_id)}
                          title={ready ? "Include in Vartalaap chat scope" : "Waiting for indexing"}
                        />
                      </td>
                      <td>
                        <div className="doc-cell-name">
                          <span className="doc-filename" title={doc.file_name}>
                            {doc.file_name}
                          </span>
                          <span className="doc-sub-id">
                            ID: {doc.document_id} · SHA {doc.checksum.slice(0, 8)}
                          </span>
                          {doc.error_message && (
                            <span className="doc-warn">{doc.error_message}</span>
                          )}
                        </div>
                      </td>
                      <td>
                        <span className={`type-pill ${getTypeColorClass(ext)}`}>{ext}</span>
                      </td>
                      <td>
                        <span className={`status-pill status-${doc.status}`}>
                          {doc.status === "completed" && <CheckCircle2 size={12} />}
                          {(doc.status === "queued" || doc.status === "processing") && (
                            <Clock size={12} />
                          )}
                          {doc.status === "failed" && <XCircle size={12} />}
                          {doc.status}
                        </span>
                      </td>
                      <td>
                        <span className="num-pill num-amber">{doc.page_count}</span>
                      </td>
                      <td>
                        <span className="num-pill num-emerald">{doc.chunk_count}</span>
                      </td>
                      <td className="muted-cell">{formatBytes(doc.size_bytes)}</td>
                      <td className="muted-cell">
                        {new Date(doc.created_at).toLocaleDateString()}
                      </td>
                      <td>
                        <div className="row-actions">
                          <button
                            type="button"
                            className="ask-ai-btn"
                            disabled={!ready}
                            onClick={() => onAskAboutDoc(doc.document_id)}
                            title="Chat with this document"
                          >
                            <Sparkles size={13} />
                            <MessageSquare size={12} />
                            Vartalaap
                          </button>
                          <button
                            type="button"
                            className="action-icon-btn refresh"
                            title="Re-index document"
                            onClick={() => void onReindexDoc(doc.document_id)}
                          >
                            <RefreshCw size={14} />
                          </button>
                          <button
                            type="button"
                            className="action-icon-btn delete"
                            title="Delete document"
                            onClick={() => void onDeleteDoc(doc.document_id)}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
};
