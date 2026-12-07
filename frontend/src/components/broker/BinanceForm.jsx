import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function BinanceForm({ brokerConnected, setBrokerConnected }) {
    const [loading, setLoading] = useState(false);
    const [form, setForm] = useState({
        broker: "binance",
        api_key: "",
        secret_key: ""
    });

    const isConnected = brokerConnected || localStorage.getItem("connected_broker") === "binance";

    const handleChange = (e) => {
        setForm({
            ...form,
            [e.target.name]: e.target.value
        });
    };

    const handleConnect = async () => {
        setLoading(true);
        try {
            const res = await connectBroker(form);
            if (res.connected || res.status === "success") {
                if (setBrokerConnected) setBrokerConnected(true);
                localStorage.setItem("connected_broker", "binance");
                alert("Binance Futures / Spot API connected successfully!");
            } else {
                alert(`Binance connection failed: ${res.message || "Invalid credentials"}`);
            }
        } catch (err) {
            console.error("Binance connection error:", err);
            alert("Error connecting to Binance. Check backend logs.");
        } finally {
            setLoading(false);
        }
    };

    const handleDisconnect = () => {
        if (setBrokerConnected) setBrokerConnected(false);
        localStorage.removeItem("connected_broker");
    };

    return (
        <div className="broker-form-card shadow-card">
            <BrokerCardHeader
                title="Binance Exchange API"
                connected={isConnected}
            />

            <SecureInput
                label="API Key"
                name="api_key"
                value={form.api_key}
                placeholder="Enter Binance API Key"
                onChange={handleChange}
            />

            <SecureInput
                label="API Secret / Secret Key"
                name="secret_key"
                value={form.secret_key}
                placeholder="Enter Binance Secret Key"
                onChange={handleChange}
            />

            <div className="btn-row" style={{ marginTop: "1rem", display: "flex", gap: "0.5rem" }}>
                {isConnected ? (
                    <SecondaryButton onClick={handleDisconnect}>
                        Disconnect Binance
                    </SecondaryButton>
                ) : (
                    <PrimaryButton onClick={handleConnect} disabled={loading}>
                        {loading ? "Connecting..." : "Connect Binance"}
                    </PrimaryButton>
                )}
            </div>
        </div>
    );
}