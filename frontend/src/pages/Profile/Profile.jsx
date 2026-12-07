import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../theme/ThemeContext";
import "./Profile.css";

export default function Profile() {
  const { user, logout, loading: authLoading } = useAuth();
  const { mode, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!authLoading) {
      setLoading(false);
    }
  }, [authLoading]);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const avatarUrl = localStorage.getItem("user_avatar");
  const userDisplayName = user?.first_name ? `${user.first_name} ${user.last_name || ""}`.trim() : (user?.username || "Trader");

  // SKELETON LOADING STATE
  if (loading) {
    return (
      <div className="profile-settings-page">
        <div className="profile-container">
          <div className="profile-skeleton-card">
            <div className="sk-avatar-circle" />
            <div className="sk-line sk-title" />
            <div className="sk-line sk-sub" />
            <div className="sk-grid">
              <div className="sk-box" />
              <div className="sk-box" />
              <div className="sk-box" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ERROR STATE WITH RETRY
  if (error) {
    return (
      <div className="profile-settings-page">
        <div className="profile-container">
          <div className="profile-error-card">
            <span className="error-icon">⚠️</span>
            <h2>Failed to load account profile</h2>
            <p>{error}</p>
            <button className="btn-retry" onClick={() => window.location.reload()}>
              🔄 Retry
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="profile-settings-page">
      <div className="profile-container">

        {/* TOP PROFILE HEADER SECTION */}
        <section className="profile-header-card shadow-sm">
          <div className="profile-header-top">
            <div className="avatar-wrapper">
              {avatarUrl ? (
                <img src={avatarUrl} alt="Account Profile" className="profile-avatar" />
              ) : (
                <div className="profile-avatar-fallback">
                  {(user?.username || "T")[0].toUpperCase()}
                </div>
              )}
            </div>

            <div className="profile-identity">
              <div className="name-badge-row">
                <h1>{userDisplayName}</h1>
                <span className="badge-verified">✓ Verified</span>
                <span className={`badge-tier ${user?.is_premium ? "prem" : "std"}`}>
                  {user?.is_premium ? "Premium Pro" : "Standard"}
                </span>
              </div>
              <p className="email-text font-mono">{user?.email}</p>
              <div className="status-chip-row">
                <span className="status-chip active font-mono">🟢 Account Active</span>
              </div>
            </div>
          </div>
        </section>

        {/* ACCOUNT INFORMATION CARD */}
        <section className="settings-card shadow-sm">
          <div className="card-title-row">
            <h2>Account Details</h2>
            <span className="info-tag">Identity</span>
          </div>

          <div className="info-fields-grid font-mono">
            {user?.username && (
              <div className="info-field">
                <span className="field-label">Username</span>
                <span className="field-value">@{user.username}</span>
              </div>
            )}

            {user?.email && (
              <div className="info-field">
                <span className="field-label">Email Address</span>
                <span className="field-value">{user.email}</span>
              </div>
            )}

            <div className="info-field">
              <span className="field-label">Account Tier</span>
              <span className="field-value">{user?.is_premium ? "Premium Pro Plan" : "Standard Tier"}</span>
            </div>

            <div className="info-field">
              <span className="field-label">Login Method</span>
              <span className="field-value">Google SSO (OAuth 2.0)</span>
            </div>

            {user?.date_joined && (
              <div className="info-field">
                <span className="field-label">Member Since</span>
                <span className="field-value">{new Date(user.date_joined).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}</span>
              </div>
            )}
          </div>
        </section>

        {/* PREFERENCES CARD */}
        <section className="settings-card shadow-sm">
          <div className="card-title-row">
            <h2>Platform Preferences</h2>
            <span className="info-tag">Interface</span>
          </div>

          <div className="preferences-list font-mono">
            <div className="pref-row">
              <div className="pref-label-group">
                <span className="pref-title">Theme Mode</span>
                <span className="pref-desc">Toggle interface appearance</span>
              </div>
              <button className="theme-toggle-btn" onClick={toggleTheme}>
                {mode === "dark" ? "🌙 Dark Mode" : "☀️ Light Mode"}
              </button>
            </div>

            <div className="pref-row">
              <div className="pref-label-group">
                <span className="pref-title">Language</span>
                <span className="pref-desc">System locale</span>
              </div>
              <span className="pref-val font-inter">English (US)</span>
            </div>

            <div className="pref-row">
              <div className="pref-label-group">
                <span className="pref-title">Base Currency</span>
                <span className="pref-desc">Default valuation unit</span>
              </div>
              <span className="pref-val font-mono">INR (₹)</span>
            </div>

            <div className="pref-row">
              <div className="pref-label-group">
                <span className="pref-title">Timezone</span>
                <span className="pref-desc">Market schedule alignment</span>
              </div>
              <span className="pref-val font-mono">IST (UTC+5:30)</span>
            </div>
          </div>
        </section>

        {/* ACCOUNT ACTIONS CARD */}
        <section className="settings-card shadow-sm">
          <div className="card-title-row">
            <h2>Account Management</h2>
            <span className="info-tag">Actions</span>
          </div>

          <div className="actions-list">
            <button className="action-btn secondary" onClick={() => navigate("/complete-profile")}>
              ✏️ Edit Username
            </button>
            <button className="action-btn secondary" onClick={() => navigate("/running-strategies")}>
              🔌 Manage Connected Broker
            </button>

            <div className="destructive-divider" />

            <button className="action-btn destructive" onClick={handleLogout}>
              🚪 Sign Out of Account
            </button>
          </div>
        </section>

      </div>
    </div>
  );
}
