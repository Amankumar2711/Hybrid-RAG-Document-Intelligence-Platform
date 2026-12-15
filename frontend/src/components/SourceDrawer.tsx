import React from "react";
import { BookOpen, X } from "lucide-react";
import { SourceReference } from "../types/api";

interface Props {
  source: SourceReference | null;
  onClose: () => void;
}

export const SourceDrawer: React.FC<Props> = ({ source, onClose }) => {
  if (!source) return null;

  return (
    <aside className="drawer">
      <div className="sidebar-header">
        <div className="brand">
          <BookOpen size={17} color="#4f8cff" />
          <span>Citation [{source.source_id}]</span>
        </div>
        <button className="icon-btn" onClick={onClose} title="Close citation inspector">
          <X size={18} />
        </button>
      </div>
      <div className="drawer-body">
        <div>
          <div style={{ color: "var(--text-muted)", fontSize: 11 }}>Document</div>
          <div style={{ fontWeight: 600 }}>{source.file_name}</div>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <div>
            <div style={{ color: "var(--text-muted)", fontSize: 11 }}>Page</div>
            <div>{source.page ?? "N/A"}</div>
          </div>
          <div>
            <div style={{ color: "var(--text-muted)", fontSize: 11 }}>Chunk ID</div>
            <div style={{ fontSize: 12, wordBreak: "break-all" }}>{source.chunk_id}</div>
          </div>
        </div>
        {source.section && (
          <div>
            <div style={{ color: "var(--text-muted)", fontSize: 11 }}>Section</div>
            <div>{source.section}</div>
          </div>
        )}
        <div>
          <div style={{ color: "var(--text-muted)", fontSize: 11, marginBottom: 6 }}>
            Retrieved Evidence Passage
          </div>
          <div className="excerpt-box">{source.excerpt}</div>
        </div>
      </div>
    </aside>
  );
};
