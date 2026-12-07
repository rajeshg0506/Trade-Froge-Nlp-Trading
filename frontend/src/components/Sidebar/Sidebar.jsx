import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import ThemeToggle from "../../theme/ThemeToggle";
import "./Sidebar.css";

const NAV_ITEMS = [
  { to: "/dashboard", icon: "🏠", label: "Dashboard" },
  { to: "/strategy-generator", icon: "✨", label: "Strategy Generator" },
  { to: "/running-strategies", icon: "📡", label: "Running Strategies" },
  { to: "/backtesting", icon: "📊", label: "Backtesting" },
  { to: "/analytics", icon: "📈", label: "Analytics" },
  { to: "/history", icon: "🕘", label: "History" },
  { to: "/profile", icon: "👤", label: "Profile" },
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <>
      <div
        style={{
          position: "fixed",
          top: "1.25rem",
          right: "1.5rem",
          zIndex: 200,
        }}
      >
        <ThemeToggle />
      </div>

      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">📈</div>
          <div className="brand-text-wrap">
            <span className="brand-name">TradeForge</span>
            <span className="brand-tag">NLP-Based Algorithmic Trading Platform</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          <p className="nav-section-label">Menu</p>
          {NAV_ITEMS.map(({ to, icon, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                isActive ? "sidebar-link active" : "sidebar-link"
              }
            >
              <span className="nav-icon">{icon}</span>
              <span className="nav-label">{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-user">
            <div className="user-avatar">
              {user?.username?.[0]?.toUpperCase() || "U"}
            </div>
            <div className="user-info">
              <span className="user-name">{user?.username || "Trader"}</span>
              <span className="user-role">Trader</span>
            </div>
          </div>
          <button className="logout-btn" onClick={handleLogout}>
            ← Sign Out
          </button>
        </div>
      </aside>
    </>
  );
}