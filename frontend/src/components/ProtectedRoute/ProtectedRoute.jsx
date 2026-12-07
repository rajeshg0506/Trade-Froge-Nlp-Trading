import { Navigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

export default function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "#0a0c10",
        color: "#00c896",
        fontFamily: "monospace",
        fontSize: "1rem",
      }}>
        Loading…
      </div>
    );
  }

  return user ? children : <Navigate to="/login" replace />;
}