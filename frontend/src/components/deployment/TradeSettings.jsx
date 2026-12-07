import { useState } from "react";
import "./DeploymentConfig.css";
import "./TradeSettings.css";

export default function TradeSettings({ onChange }) {
  const [settings, setSettings] = useState({
    quantity: 1,
    orderType: "MARKET",
    product: "MIS",
    stopLoss: "",
    target: "",
    trailing: false,
  });

  const update = (key, value) => {
    const updated = { ...settings, [key]: value };
    setSettings(updated);

    if (onChange) onChange(updated);
  };

  return (
    <div className="deploy-card">
      <h2 className="deploy-card-title">Trade Settings</h2>

      <div className="deploy-card-grid deploy-card-grid-3">
        <div className="deploy-field">
          <label>Quantity</label>
          <input
            type="number"
            value={settings.quantity}
            min={1}
            onChange={(e) => update("quantity", e.target.value)}
          />
        </div>

        <div className="deploy-field">
          <label>Order Type</label>
          <select
            value={settings.orderType}
            onChange={(e) => update("orderType", e.target.value)}
          >
            <option>MARKET</option>
            <option>LIMIT</option>
          </select>
        </div>

        <div className="deploy-field">
          <label>Product</label>
          <select
            value={settings.product}
            onChange={(e) => update("product", e.target.value)}
          >
            <option>MIS</option>
            <option>CNC</option>
            <option>NRML</option>
          </select>
        </div>
      </div>

      <div className="deploy-card-grid">
        <div className="deploy-field">
          <label>Stop Loss (%) <span className="ts-optional">optional</span></label>
          <input
            type="number"
            placeholder="e.g. 1.5"
            value={settings.stopLoss}
            onChange={(e) => update("stopLoss", e.target.value)}
          />
        </div>

        <div className="deploy-field">
          <label>Target (%) <span className="ts-optional">optional</span></label>
          <input
            type="number"
            placeholder="e.g. 3"
            value={settings.target}
            onChange={(e) => update("target", e.target.value)}
          />
        </div>
      </div>

      <label className="ts-checkbox-field">
        <input
          type="checkbox"
          checked={settings.trailing}
          onChange={(e) => update("trailing", e.target.checked)}
        />
        <span className="ts-checkbox-box" aria-hidden="true" />
        <span className="ts-checkbox-label">Enable Trailing Stop</span>
      </label>
    </div>
  );
}