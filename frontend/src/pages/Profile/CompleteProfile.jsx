import { useState, useEffect, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { setUsername, checkUsername } from "../../api/auth";
import "./CompleteProfile.css";

export default function CompleteProfile() {
  const { user, updateUser, logout } = useAuth();
  const navigate = useNavigate();

  const [username, setUsernameVal] = useState("");
  const [checking, setChecking] = useState(false);
  const [available, setAvailable] = useState(null); // null | true | false
  const [checkMsg, setCheckMsg] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [submitStep, setSubmitStep] = useState(0); // 0 = default, 1..4 = steps

  // If user already has a real username (not a temp one) send them to dashboard
  useEffect(() => {
    if (user && !user.username.startsWith("google_user_")) {
      navigate("/dashboard", { replace: true });
    }
  }, [user, navigate]);

  // Debounced availability check as user types
  useEffect(() => {
    if (!username.trim() || username.length < 3) {
      setAvailable(null);
      setCheckMsg("");
      return;
    }

    if (!/^[a-zA-Z0-9_]+$/.test(username)) {
      setAvailable(false);
      setCheckMsg("Only letters, numbers, and underscores allowed.");
      return;
    }

    const timer = setTimeout(async () => {
      setChecking(true);
      try {
        const { data } = await checkUsername(username);
        setAvailable(data.available);
        setCheckMsg(data.message || "");
      } catch {
        setAvailable(null);
        setCheckMsg("");
      } finally {
        setChecking(false);
      }
    }, 350);

    return () => clearTimeout(timer);
  }, [username]);

  // Smart Username Suggestions Generator
  const suggestions = useMemo(() => {
    const base = (username.trim() || user?.first_name || user?.email?.split("@")[0] || "trader")
      .toLowerCase()
      .replace(/[^a-z0-9_]/g, "");

    const cleanBase = base.slice(0, 15) || "trader";
    return [
      `${cleanBase}_ai`,
      `${cleanBase}_trader`,
      `${cleanBase}_fx`,
      `${cleanBase}_quant`,
      `${cleanBase}01`,
    ];
  }, [username, user]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!username.trim() || available === false) return;
    setError("");
    setSubmitting(true);

    // Multi-step visual onboarding animation sequence
    setSubmitStep(1);
    await new Promise((r) => setTimeout(r, 400));
    setSubmitStep(2);
    await new Promise((r) => setTimeout(r, 450));
    setSubmitStep(3);

    try {
      const { data } = await setUsername(username.trim());
      setSubmitStep(4);
      await new Promise((r) => setTimeout(r, 400));
      updateUser(data.user);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setSubmitStep(0);
      setError(
        err.response?.data?.error ||
        "Could not save username. Please try again."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const statusIcon = () => {
    if (!username || username.length < 3) return null;
    if (checking) return <span className="cp-status checking">⟳</span>;
    if (available === true) return <span className="cp-status available">✓</span>;
    if (available === false) return <span className="cp-status taken">✗</span>;
    return null;
  };

  const avatarUrl = localStorage.getItem("user_avatar");
  const userDisplayName = user?.first_name ? `${user.first_name} ${user.last_name || ""}`.trim() : "Trader";

  return (
    <div className="cp-page">
      <div className="cp-card shadow-glow">

        {/* TOP HEADER & ONBOARDING PROGRESS BAR */}
        <div className="cp-progress-header">
          <div className="cp-step-badge font-mono">
            <span>Step 2 of 3</span>
            <span className="cp-pct-pill">80%</span>
          </div>
          <div className="cp-progress-bar-container">
            <div className="cp-progress-bar-fill" style={{ width: "80%" }} />
          </div>
          <p className="cp-progress-sub">Profile Completion</p>
        </div>

        {/* GOOGLE PROFILE IDENTITY */}
        <div className="cp-user-identity-card">
          {avatarUrl ? (
            <img
              src={avatarUrl}
              alt="Google Profile"
              className="cp-avatar"
            />
          ) : (
            <div className="cp-avatar-fallback">
              {userDisplayName[0]?.toUpperCase() || "T"}
            </div>
          )}

          <div className="cp-identity-info">
            <div className="cp-welcome-row">
              <h2>Welcome, {userDisplayName}! 👋</h2>
              <span className="cp-badge-google">🛡️ Verified Google Account</span>
            </div>
            <p className="cp-email-text font-mono">{user?.email}</p>
          </div>
        </div>

        {error && (
          <div className="cp-error-box">
            <span>⚠</span> {error}
          </div>
        )}

        {/* ONBOARDING FORM */}
        <form onSubmit={handleSubmit} className="cp-form">
          <div className="cp-field">
            <label htmlFor="cp-username">Create Your Handle / Username</label>
            <div className="cp-input-wrapper">
              <input
                id="cp-username"
                type="text"
                value={username}
                onChange={(e) => setUsernameVal(e.target.value.toLowerCase())}
                placeholder="e.g. nithin_trader"
                maxLength={30}
                autoFocus
                autoComplete="off"
                spellCheck={false}
              />
              <span className="cp-status-icon">{statusIcon()}</span>
            </div>

            {/* LIVE VALIDATION & QUALITY RATING */}
            <div className="cp-field-feedback">
              {checking && (
                <span className="hint-checking">Checking availability...</span>
              )}

              {available === true && !checking && (
                <div className="cp-quality-box">
                  <div className="cp-stars-row">
                    <span className="stars-gold">★★★★★</span>
                    <span className="cp-quality-status">✓ Available</span>
                  </div>
                  <div className="cp-quality-tags">
                    <span className="q-tag">Professional</span>
                    <span className="q-tag">Easy to remember</span>
                    <span className="q-tag">Valid</span>
                  </div>
                </div>
              )}

              {available === false && !checking && (
                <div className="cp-taken-box">
                  <span className="hint-err">✗ {checkMsg || "Username already taken."}</span>
                </div>
              )}
            </div>
          </div>

          {/* SMART USERNAME SUGGESTIONS */}
          {(available === false || (!username && suggestions.length > 0)) && (
            <div className="cp-suggestions-section">
              <span className="cp-sugg-title font-mono">Suggested Handles:</span>
              <div className="cp-sugg-grid">
                {suggestions.map((sug) => (
                  <div key={sug} className="cp-sugg-chip">
                    <span className="sug-text font-mono">@{sug}</span>
                    <button
                      type="button"
                      className="sug-use-btn"
                      onClick={() => setUsernameVal(sug)}
                    >
                      Use
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* SUBMIT BUTTON WITH ANIMATED STEP PROGRESS */}
          <button
            type="submit"
            className="cp-submit-btn"
            disabled={submitting || available === false || available === null || checking}
          >
            {submitting ? (
              <div className="cp-submitting-loader">
                <span className="btn-spinner" />
                {submitStep === 1 && "Creating your trading account..."}
                {submitStep === 2 && "✓ Validating Username..."}
                {submitStep === 3 && "✓ Preparing Dashboard..."}
                {submitStep === 4 && "✓ Almost Done..."}
              </div>
            ) : (
              <span>Continue to Dashboard →</span>
            )}
          </button>
        </form>

        <button className="cp-logout-link" onClick={handleLogout}>
          Sign out and use a different Google account
        </button>

      </div>
    </div>
  );
}
