import { useState, useEffect } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import "./Register.css";

const GOOGLE_CLIENT_ID = process.env.REACT_APP_GOOGLE_CLIENT_ID;

export default function Register() {
  const { register, googleSignIn } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

  useEffect(() => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    document.body.appendChild(script);
    return () => { document.body.removeChild(script); };
  }, []);

  const handleGoogleCallback = async (response) => {
    if (response.error) {
      setErrors({ non_field: "Google sign-up was cancelled or failed." });
      setGoogleLoading(false);
      return;
    }
    setErrors({});
    setGoogleLoading(true);
    try {
      await googleSignIn(response.access_token);
      navigate("/dashboard");
    } catch (err) {
      setErrors({
        non_field:
          err.response?.data?.error || "Google sign-up failed. Please try again.",
      });
    } finally {
      setGoogleLoading(false);
    }
  };

  const handleGoogleClick = () => {
    if (!GOOGLE_CLIENT_ID) {
      setErrors({ non_field: "Google sign-in is not configured. Set REACT_APP_GOOGLE_CLIENT_ID in frontend/.env and restart the frontend." });
      return;
    }

    if (!window.google) {
      setErrors({ non_field: "Google sign-in is not ready yet. Please wait." });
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
    setErrors({});
    setLoading(true);
    try {
      await register(form);
      navigate("/dashboard");
    } catch (err) {
      const data = err.response?.data;
      if (data && typeof data === "object") {
        setErrors(data);
      } else {
        setErrors({ non_field: "Registration failed. Please try again." });
      }
    } finally {
      setLoading(false);
    }
  };

  const fieldErr = (key) =>
    errors[key] ? (
      <span className="field-error">
        {Array.isArray(errors[key]) ? errors[key][0] : errors[key]}
      </span>
    ) : null;

  return (
    <div className="auth-split">

      {/* LEFT visual */}
      <div className="auth-visual">
        <img
          src="https://images.unsplash.com/photo-1642790106117-e829e14a795f?w=1200&auto=format&fit=crop&q=80"
          alt="Stock market"
          className="auth-bg-img"
        />
        <div className="auth-visual-overlay" />
        <div className="auth-visual-content">
          <h2>Start Building Automated Strategies Today</h2>
          <p>
            Transform plain English trading rules into executable algorithmic strategies
            with instant backtesting and automated deployment.
          </p>
          <div className="auth-features">
            <div className="feature-row">
              <span className="feature-check">✓</span>
              <span>Backtest against historical market data</span>
            </div>
            <div className="feature-row">
              <span className="feature-check">✓</span>
              <span>Deploy to live &amp; paper trading execution</span>
            </div>
          </div>
        </div>
      </div>

      {/* RIGHT form */}
      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <div className="auth-form-header">
            <h1>Create account</h1>
            <p>Start generating AI-powered strategies</p>
          </div>

          {errors.non_field && (
            <div className="auth-error-box">
              <span>⚠</span> {errors.non_field}
            </div>
          )}

          {/* Google Sign Up button */}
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
            <span>
              {googleLoading ? "Signing up with Google…" : "Continue with Google"}
            </span>
          </button>

          <div className="auth-divider">
            <span>or create account with email</span>
          </div>

          <form onSubmit={handleSubmit} className="auth-form">
            <div className="form-group">
              <label>Username</label>
              <div className="input-wrapper">
                <span className="input-icon">👤</span>
                <input
                  name="username" type="text"
                  value={form.username} onChange={handleChange}
                  placeholder="Choose a username" autoFocus required
                />
              </div>
              {fieldErr("username")}
            </div>

            <div className="form-group">
              <label>Email</label>
              <div className="input-wrapper">
                <span className="input-icon">✉</span>
                <input
                  name="email" type="email"
                  value={form.email} onChange={handleChange}
                  placeholder="your@email.com" required
                />
              </div>
              {fieldErr("email")}
            </div>

            <div className="form-group">
              <label>Password</label>
              <div className="input-wrapper">
                <span className="input-icon">🔒</span>
                <input
                  name="password" type="password"
                  value={form.password} onChange={handleChange}
                  placeholder="Min 6 characters" required minLength={6}
                />
              </div>
              {fieldErr("password")}
            </div>

            <button
              type="submit"
              className="auth-primary-btn"
              disabled={loading || googleLoading}
            >
              {loading ? (
                <><span className="btn-spinner" /> Creating account…</>
              ) : (
                "Create Account →"
              )}
            </button>
          </form>

          <p className="auth-footer-text">
            Already have an account? <Link to="/login">Sign in</Link>
          </p>
        </div>
      </div>

    </div>
  );
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" xmlns="http://www.w3.org/2000/svg">
      <path d="M17.64 9.2c0-.637-.057-1.251-.164-1.84H9v3.481h4.844a4.14 4.14 0 0 1-1.796 2.716v2.259h2.908c1.702-1.567 2.684-3.875 2.684-6.615z" fill="#4285F4" />
      <path d="M9 18c2.43 0 4.467-.806 5.956-2.184l-2.908-2.259c-.806.54-1.837.86-3.048.86-2.344 0-4.328-1.584-5.036-3.711H.957v2.332A8.997 8.997 0 0 0 9 18z" fill="#34A853" />
      <path d="M3.964 10.706A5.41 5.41 0 0 1 3.682 9c0-.593.102-1.17.282-1.706V4.962H.957A8.996 8.996 0 0 0 0 9c0 1.452.348 2.827.957 4.038l3.007-2.332z" fill="#FBBC05" />
      <path d="M9 3.58c1.321 0 2.508.454 3.44 1.345l2.582-2.58C13.463.891 11.426 0 9 0A8.997 8.997 0 0 0 .957 4.962L3.964 7.294C4.672 5.163 6.656 3.58 9 3.58z" fill="#EA4335" />
    </svg>
  );
}
