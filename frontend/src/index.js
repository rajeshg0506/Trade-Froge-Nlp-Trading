import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";

// Suppress unhandled third-party cross-origin script errors (e.g. TradingView widget embed error)
window.onerror = function (message, source) {
  if (
    message === "Script error." ||
    (source && String(source).includes("tradingview"))
  ) {
    return true; // Prevents React Dev Error Overlay from popping up
  }
  return false;
};

window.addEventListener(
  "error",
  function (e) {
    if (
      e.message === "Script error." ||
      (e.filename && String(e.filename).includes("tradingview"))
    ) {
      if (typeof e.stopImmediatePropagation === "function") e.stopImmediatePropagation();
      if (typeof e.preventDefault === "function") e.preventDefault();
    }
  },
  true
);

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);