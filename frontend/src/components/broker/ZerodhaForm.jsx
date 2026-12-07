import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function ZerodhaForm({ brokerConnected, setBrokerConnected }) {
    const [loading, setLoading] = useState(false);
    const [form, setForm] = useState({
        broker: "zerodha",
        api_key: "",
        api_secret: "",
        request_token: ""
    });

    const isConnected = brokerConnected || localStorage.getItem("connected_broker") === "zerodha";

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
                localStorage.setItem("connected_broker", "zerodha");
                alert("Zerodha Kite connected successfully!");
            } else {
                alert(`Zerodha connection failed: ${res.message || "Invalid credentials"}`);
            }
        } catch (err) {
            console.error("Zerodha connection error:", err);
            alert("Error connecting to Zerodha. Check backend logs.");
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
                title="Zerodha Kite Connect"
                connected={isConnected}
            />

            <SecureInput
                label="API Key"
                name="api_key"
                value={form.api_key}
                placeholder="Enter Zerodha API Key"
                onChange={handleChange}
            />

            <SecureInput
                label="API Secret"
                name="api_secret"
                value={form.api_secret}
                placeholder="Enter Zerodha API Secret"
                onChange={handleChange}
            />

            <TextInput
                label="Request Token / Access Token"
                name="request_token"
                value={form.request_token}
                placeholder="Enter Request Token from Login URL"
                onChange={handleChange}
            />

            <div className="btn-row" style={{ marginTop: "1rem", display: "flex", gap: "0.5rem" }}>
                {isConnected ? (
                    <SecondaryButton onClick={handleDisconnect}>
                        Disconnect Zerodha
                    </SecondaryButton>
                ) : (
                    <PrimaryButton onClick={handleConnect} disabled={loading}>
                        {loading ? "Connecting..." : "Connect Zerodha"}
                    </PrimaryButton>
                )}
            </div>
        </div>
    );
}