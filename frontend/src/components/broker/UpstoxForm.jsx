import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function UpstoxForm({ brokerConnected, setBrokerConnected }) {
    const [loading, setLoading] = useState(false);
    const [form, setForm] = useState({
        broker: "upstox",
        api_key: "",
        api_secret: "",
        access_token: ""
    });

    const isConnected = brokerConnected || localStorage.getItem("connected_broker") === "upstox";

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
                localStorage.setItem("connected_broker", "upstox");
                alert("Upstox Pro API connected successfully!");
            } else {
                alert(`Upstox connection failed: ${res.message || "Invalid credentials"}`);
            }
        } catch (err) {
            console.error("Upstox connection error:", err);
            alert("Error connecting to Upstox. Check backend logs.");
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
                title="Upstox Pro API"
                connected={isConnected}
            />

            <SecureInput
                label="API Key"
                name="api_key"
                value={form.api_key}
                placeholder="Enter Upstox API Key"
                onChange={handleChange}
            />

            <SecureInput
                label="API Secret"
                name="api_secret"
                value={form.api_secret}
                placeholder="Enter Upstox API Secret"
                onChange={handleChange}
            />

            <TextInput
                label="Access Token"
                name="access_token"
                value={form.access_token}
                placeholder="Enter Upstox Access Token"
                onChange={handleChange}
            />

            <div className="btn-row" style={{ marginTop: "1rem", display: "flex", gap: "0.5rem" }}>
                {isConnected ? (
                    <SecondaryButton onClick={handleDisconnect}>
                        Disconnect Upstox
                    </SecondaryButton>
                ) : (
                    <PrimaryButton onClick={handleConnect} disabled={loading}>
                        {loading ? "Connecting..." : "Connect Upstox"}
                    </PrimaryButton>
                )}
            </div>
        </div>
    );
}