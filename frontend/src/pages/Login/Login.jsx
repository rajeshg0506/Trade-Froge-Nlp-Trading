import { useState, useEffect } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import "./Login.css";

// Your Google Client ID — must match what's in backend/.env GOOGLE_CLIENT_ID
// and what's configured in https://console.cloud.google.com
const GOOGLE_CLIENT_ID = process.env.REACT_APP_GOOGLE_CLIENT_ID;

export default function Login() {
  const { login, googleSignIn }   = useAuth();
  const navigate                  = useNavigate();
  const [form, setForm]           = useState({ username: "", password: "" });
  const [error, setError]         = useState("");
  const [loading, setLoading]     = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

  // Load the Google Identity Services script once
  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return undefined;

    const script = document.createElement("script");
    script.src   = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    document.body.appendChild(script);

    script.onload = () => {
      window.google.accounts.oauth2
        .initTokenClient({
          client_id: GOOGLE_CLIENT_ID,
          scope: "openid email profile",
          callback: handleGoogleCallback,
        });
    };

    return () => {
      document.body.removeChild(script);
    };
  }, []);

  const handleGoogleCallback = async (response) => {
    if (response.error) {
      setError("Google sign-in was cancelled or failed. Please try again.");
      setGoogleLoading(false);
      return;
    }
    setError("");
    setGoogleLoading(true);
    try {
      await googleSignIn(response.access_token);
      navigate("/dashboard");
    } catch (err) {
      setError(
        err.response?.data?.error ||
        "Google sign-in failed. Please try again."
      );
    } finally {
      setGoogleLoading(false);
    }
  };

  const handleGoogleClick = () => {
    if (!GOOGLE_CLIENT_ID) {
      setError("Google sign-in is not configured. Set REACT_APP_GOOGLE_CLIENT_ID in frontend/.env and restart the frontend.");
      return;
    }

    if (!window.google) {
      setError("Google sign-in is not ready yet. Please wait a moment and try again.");
      return;
    }
    setGoogleLoading(true);
    const tokenClient = window.google.accounts.oauth2.initTokenClient({
      client_id: GOOGLE_CLIENT_ID,
      scope: "openid email profile",
      callback: handleGoogleCallback,
    });
    tokenClient.requestAccessToken();
  };

  const handleChange = (e) =>
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(form);
      navigate("/dashboard");
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        "Invalid credentials. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-split">

      {/* LEFT — trading visual */}
      <div className="auth-visual">
        <img
          src="https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=1200&auto=format&fit=crop&q=80"
          alt="Trading charts"
          className="auth-bg-img"
        />
        <div className="auth-visual-overlay" />
        <div className="auth-visual-content">
          <h2>Automated Trading Strategies</h2>
          <p>
            Describe your strategy in plain English. Generate, backtest, and deploy
            production-ready algorithmic trading logic instantly.
          </p>
          <div className="auth-stats">
            <div className="stat-item">
              <span className="stat-num">4+</span>
              <span className="stat-label">Brokers</span>
            </div>
            <div className="stat-item">
              <span className="stat-num">AI</span>
              <span className="stat-label">Engine</span>
            </div>
            <div className="stat-item">
              <span className="stat-num">∞</span>
              <span className="stat-label">Strategies</span>
            </div>
          </div>
        </div>
      </div>

      {/* RIGHT — form */}
      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <div className="auth-form-header">
            <h1>Welcome back</h1>
            <p>Sign in to your trading dashboard</p>
          </div>

          {error && (
            <div className="auth-error-box">
              <span>⚠</span> {error}
            </div>
          )}

          {/* Google Sign In button */}
          <button
            type="button"
            className="google-signin-btn"
            onClick={handleGoogleClick}
            disabled={googleLoading || loading}
          >
            {googleLoading ? (
              <span className="btn-spinner google-spinner" />
            ) : (
              <GoogleIcon />
            )}
            <span>{googleLoading ? "Signing in with Google…" : "Continue with Google"}</span>
          </button>

          <div className="auth-divider">
            <span>or sign in with email</span>
          </div>

          <form onSubmit={handleSubmit} className="auth-form">
            <div className="form-group">
              <label>Username</label>
              <div className="input-wrapper">
                <span className="input-icon">👤</span>
                <input
                  name="username"
                  type="text"
                  value={form.username}
                  onChange={handleChange}
                  placeholder="Enter your username"
                  autoFocus
                  required
                />
              </div>
            </div>

            <div className="form-group">
              <label>Password</label>
              <div className="input-wrapper">
                <span className="input-icon">🔒</span>
                <input
                  name="password"
                  type="password"
                  value={form.password}
                  onChange={handleChange}
                  placeholder="Enter your password"
                  required
                />
              </div>
            </div>

            <button
              type="submit"
              className="auth-primary-btn"
              disabled={loading || googleLoading}
            >
              {loading ? (
                <><span className="btn-spinner" /> Signing in…</>
              ) : (
                "Sign In →"
              )}
            </button>
          </form>

          <p className="auth-footer-text">
            Don't have an account? <Link to="/register">Create one free</Link>
          </p>
        </div>
      </div>

    </div>
  );
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" xmlns="http://www.w3.org/2000/svg">
      <path d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.716v2.259h2.908c1.702-1.567 2.684-3.875 2.684-6.615z" fill="#4285F4"/>
      <path d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.259c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z" fill="#34A853"/>
      <path d="M3.964 10.706A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.706V4.962H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.038l3.007-2.332z" fill="#FBBC05"/>
      <path d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.962L3.964 7.294C4.672 5.163 6.656 3.58 9 3.58z" fill="#EA4335"/>
    </svg>
  );
}
