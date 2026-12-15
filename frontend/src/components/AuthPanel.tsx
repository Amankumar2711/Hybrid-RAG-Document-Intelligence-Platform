import React, { useState } from "react";
import { FileText } from "lucide-react";
import { api, ApiError } from "../services/api";
import { UserProfile } from "../types/api";

interface Props {
  onAuthenticated: (token: string, user: UserProfile) => void;
}

export const AuthPanel: React.FC<Props> = ({ onAuthenticated }) => {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res =
        mode === "login"
          ? await api.login(username.trim(), password)
          : await api.register(username.trim(), password, email.trim() || undefined);
      onAuthenticated(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <form className="auth-card" onSubmit={handleSubmit}>
        <div className="brand" style={{ fontSize: 18 }}>
          <FileText size={22} color="#4f8cff" />
          <span>DocMind RAG Assistant</span>
        </div>
        <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 13 }}>
          Upload PDF, DOCX, Markdown, HTML, CSV, or XLSX files and ask grounded questions with verified citations.
        </p>

        <div className="sidebar-tabs" style={{ padding: 0 }}>
          <button
            type="button"
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => {
              setMode("register");
              setError(null);
            }}
          >
            Create Account
          </button>
        </div>

        {error && <div className="error-banner">{error}</div>}

        <div className="field">
          <label htmlFor="username">Username</label>
          <input
            id="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="e.g. alice"
            required
            minLength={3}
          />
        </div>

        {mode === "register" && (
          <div className="field">
            <label htmlFor="email">Email (optional)</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="alice@example.com"
            />
          </div>
        )}

        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimum 6 characters"
            required
            minLength={6}
          />
        </div>

        <button className="primary-btn" type="submit" disabled={submitting} style={{ justifyContent: "center" }}>
          {submitting ? "Please wait..." : mode === "login" ? "Sign In" : "Register & Start"}
        </button>
      </form>
    </div>
  );
};
