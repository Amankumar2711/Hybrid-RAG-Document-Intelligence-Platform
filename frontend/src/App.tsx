import React from "react";
import { AuthPanel } from "./components/AuthPanel";
import { useAuth } from "./hooks/useAuth";
import { WorkspacePage } from "./pages/WorkspacePage";

export const App: React.FC = () => {
  const { token, user, loading, setSession, logout } = useAuth();

  if (loading) {
    return (
      <div className="auth-page">
        <div style={{ color: "var(--text-muted)" }}>Loading workspace...</div>
      </div>
    );
  }

  if (!token || !user) {
    return <AuthPanel onAuthenticated={setSession} />;
  }

  return <WorkspacePage token={token} user={user} onLogout={logout} />;
};

export default App;
