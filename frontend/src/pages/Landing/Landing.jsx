import { useNavigate } from "react-router-dom";
import "./Landing.css";

export default function Landing() {
  const navigate = useNavigate();

  return (
    <div className="landing-page">

      {/* Background image */}
      <img
        src="https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=1600&auto=format&fit=crop&q=80"
        alt="Trading"
        className="landing-bg"
      />
      <div className="landing-overlay" />

      {/* Content */}
      <div className="landing-content">

        <h1>
          Generate Trading Strategies<br />
          <span className="landing-highlight">with Plain English</span>
        </h1>

        <p>
          Transform your trading ideas into automated strategies with AI.
          Generate, backtest, and deploy seamlessly in seconds.
        </p>

        <div className="landing-btns">
          <button className="btn-primary" onClick={() => navigate("/register")}>
            Get Started Free →
          </button>
          <button className="btn-outline" onClick={() => navigate("/login")}>
            Sign In
          </button>
        </div>

        <div className="landing-stats">
          <div className="landing-stat">
            <span className="stat-num">4+</span>
            <span className="stat-label">Brokers</span>
          </div>
          <div className="landing-stat-divider" />
          <div className="landing-stat">
            <span className="stat-num">100%</span>
            <span className="stat-label">Automated</span>
          </div>
          <div className="landing-stat-divider" />
          <div className="landing-stat">
            <span className="stat-num">∞</span>
            <span className="stat-label">Strategies</span>
          </div>
        </div>

      </div>

    </div>
  );
}
