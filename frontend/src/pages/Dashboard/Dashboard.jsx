import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../theme/ThemeContext";
import "./Dashboard.css";

// Each card carries two variants of the same photo: `img` for dark mode
// (unchanged from before) and `lightImg` for light mode — brighter and less
// saturated via Unsplash's own imgix query params (&exp / &sat), so the
// same photo reads well against a white card instead of a black one.
//
// These are treatments of the *same* source photos, not different photos —
// this environment has no image search/browsing access, so pointing at an
// unverified new Unsplash photo ID risked a broken image. If you have
// specific alternate photos in mind for light mode, send the URLs and
// `lightImg` can point at those directly instead.
const CARDS = [
  {
    to: "/strategy-generator",
    icon: "✨",
    title: "Strategy Generator",
    desc: "Describe in plain English — get Python and Pine Script code instantly.",
    tag: "AI Powered",
    color: "#00e5a0",
    img: "https://images.unsplash.com/photo-1642790106117-e829e14a795f?w=600&auto=format&fit=crop&q=60",
    lightImg: "https://images.unsplash.com/photo-1642790106117-e829e14a795f?w=600&auto=format&fit=crop&q=60&exp=15&sat=-25",
  },
  {
    to: "/backtesting",
    icon: "📊",
    title: "Backtesting",
    desc: "Test strategies against historical market data with performance metrics.",
    tag: "Analytics",
    color: "#4f9eff",
    img: "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=600&auto=format&fit=crop&q=60",
    lightImg: "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=600&auto=format&fit=crop&q=60&exp=15&sat=-25",
  },
  {
    to: "/analytics",
    icon: "📈",
    title: "Analytics",
    desc: "Deep performance charts and insights for all your strategies.",
    tag: "Charts",
    color: "#a78bfa",
    img: "https://images.unsplash.com/photo-1518186285589-2f7649de83e0?w=600&auto=format&fit=crop&q=60",
    lightImg: "https://images.unsplash.com/photo-1518186285589-2f7649de83e0?w=600&auto=format&fit=crop&q=60&exp=15&sat=-25",
  },
  {
    to: "/history",
    icon: "🕘",
    title: "History",
    desc: "Browse and reload all strategies you have generated.",
    tag: "Records",
    color: "#fb923c",
    img: "https://images.unsplash.com/photo-1590283603385-17ffb3a7f29f?w=600&auto=format&fit=crop&q=60",
    lightImg: "https://images.unsplash.com/photo-1590283603385-17ffb3a7f29f?w=600&auto=format&fit=crop&q=60&exp=15&sat=-25",
  },
  {
    to: "/profile",
    icon: "👤",
    title: "Profile",
    desc: "Manage your account settings and preferences.",
    tag: "Account",
    color: "#34d399",
  },
];

const HERO_IMG =
  "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=1400&auto=format&fit=crop&q=70";
const HERO_IMG_LIGHT =
  "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=1400&auto=format&fit=crop&q=70&exp=15&sat=-25";

export default function Dashboard() {
  const { user } = useAuth();
  const { resolvedTheme } = useTheme();
  const isLight = resolvedTheme === "light";
  const navigate = useNavigate();
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  return (
    <div className="dash-page">
      <div className="dash-hero">
        <div className="dash-hero-img-wrap">
          <img
            src={isLight ? HERO_IMG_LIGHT : HERO_IMG}
            alt="Trading"
            className="dash-hero-img"
          />
          <div className="dash-hero-overlay" />
        </div>
        <div className="dash-hero-content">
          <p className="dash-greeting">{greeting}, {user?.username} 👋</p>
          <h1>Your Trading Dashboard</h1>
          <p className="dash-sub">TradeForge: NLP-Based Algorithmic Trading Platform</p>
          <button
            className="dash-hero-btn"
            onClick={() => navigate("/strategy-generator")}
          >
            ✨ Generate New Strategy
          </button>
        </div>
      </div>

      <div className="dash-section">
        <h2 className="dash-section-title">Quick Access</h2>
        <div className="dash-grid">
          {CARDS.map(({ to, icon, title, desc, tag, color, img, lightImg }) => (
            <div
              key={to}
              className="dash-card"
              onClick={() => navigate(to)}
            >
              <div className="dash-card-img-wrap">
                {img && (
                  <img
                    src={isLight && lightImg ? lightImg : img}
                    alt={title}
                    className="dash-card-img"
                  />
                )}
                <div
                  className="dash-card-img-overlay"
                  style={{ background: `linear-gradient(135deg, ${color}22, #0f111788)` }}
                />
                <span
                  className="dash-card-tag"
                  style={{ color, borderColor: `${color}44`, background: `${color}11` }}
                >
                  {tag}
                </span>
              </div>
              <div className="dash-card-body">
                <div className="dash-card-icon">{icon}</div>
                <h3>{title}</h3>
                <p>{desc}</p>
                <span className="dash-card-arrow" style={{ color }}>→</span>
              </div>
            </div>
          ))}
        </div>
      </div>

    </div>
  );
}