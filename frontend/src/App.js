import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./theme/ThemeContext";
import ProtectedRoute from "./components/ProtectedRoute/ProtectedRoute";
import Sidebar from "./components/Sidebar/Sidebar";
import "./theme/theme.css";

import Landing from "./pages/Landing/Landing";
import Login from "./pages/Login/Login";
import Register from "./pages/Register/Register";

import Dashboard from "./pages/Dashboard/Dashboard";
import StrategyGenerator from "./pages/StrategyGenerator/StrategyGenerator";
import Backtesting from "./pages/Backtesting/Backtesting";
import Analytics from "./pages/Analytics/Analytics";
import History from "./pages/History/History";
import Profile from "./pages/Profile/Profile";

// Import these ONLY if the files exist
import RunningStrategies from "./pages/RunningStrategies/RunningStrategies";
import Orders from "./pages/Orders/Orders";

function AppLayout({ children }) {
  return (
    <div
      style={{
        display: "flex",
        minHeight: "100vh",
        background: "var(--bg-app)",
      }}
    >
      <Sidebar />
      <main
        style={{
          flex: 1,
          overflowY: "auto",
        }}
      >
        {children}
      </main>
    </div>
  );
}

function Protected({ children }) {
  return (
    <ProtectedRoute>
      <AppLayout>{children}</AppLayout>
    </ProtectedRoute>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>

            {/* Public Routes */}
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />

            {/* Protected Routes */}
            <Route
              path="/dashboard"
              element={
                <Protected>
                  <Dashboard />
                </Protected>
              }
            />

            <Route
              path="/strategy-generator"
              element={
                <Protected>
                  <StrategyGenerator />
                </Protected>
              }
            />

            <Route
              path="/backtesting"
              element={
                <Protected>
                  <Backtesting />
                </Protected>
              }
            />

            <Route
              path="/analytics"
              element={
                <Protected>
                  <Analytics />
                </Protected>
              }
            />

            <Route
              path="/history"
              element={
                <Protected>
                  <History />
                </Protected>
              }
            />

            <Route
              path="/profile"
              element={
                <Protected>
                  <Profile />
                </Protected>
              }
            />

            <Route
              path="/running-strategies"
              element={
                <Protected>
                  <RunningStrategies />
                </Protected>
              }
            />

            <Route
              path="/orders"
              element={
                <Protected>
                  <Orders />
                </Protected>
              }
            />

            {/* Default */}
            <Route path="*" element={<Navigate to="/" replace />} />

          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}