import React from "react";
import { AuthPanel } from "./components/AuthPanel";
import { useAuth } from "./hooks/useAuth";
import { WorkspacePage } from "./pages/WorkspacePage";

export const App: React.FC = () => {
  const { token, user, authRequired, health, loading, setSession, logout } = useAuth();

  if (loading) {
    return (
      <div className="auth-page">
        <div style={{ color: "var(--text-muted)", fontSize: 15 }}>
          Loading Document se Vartalaap...
        </div>
      </div>
    );
  }

  if (authRequired && (!token || !user)) {
    return <AuthPanel onAuthenticated={setSession} />;
  }

  return (
    <WorkspacePage
      token={token}
      user={
        user ?? {
          user_id: "workspace_user",
          username: "Workspace",
          tenant_id: "default",
        }
      }
      authRequired={authRequired}
      initialHealth={health}
      onLogout={logout}
    />
  );
};

export default App;
