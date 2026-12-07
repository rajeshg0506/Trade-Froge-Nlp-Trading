import { useState } from "react";

import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function AngelOneForm({
    brokerConnected,
    setBrokerConnected
}) {
    const [loading, setLoading] = useState(false);

    const [form, setForm] = useState({
        broker: "angelone",
        api_key: "",
        client_code: "",
        password: "",
        totp_secret: ""
    });

    const isConnected = brokerConnected || localStorage.getItem("connected_broker") === "angelone";

    const handleChange = (e) => {
        setForm({
            ...form,
            [e.target.name]: e.target.value
        });
    };

    const testConnection = () => {
        console.log("Testing Angel One...");
        alert("Testing connection to Angel One...");
    };

    const handleConnect = async () => {
        setLoading(true);
        try {
            const res = await connectBroker(form);

            if (res && res.connected) {
                if (typeof setBrokerConnected === "function") {
                    setBrokerConnected(true);
                }
                localStorage.setItem("connected_broker", "angelone");
                alert("✅ Angel One Connected Successfully");
            } else {
                if (typeof setBrokerConnected === "function") {
                    setBrokerConnected(false);
                }
                localStorage.removeItem("connected_broker");
                alert("❌ Connection Failed");
            }
        } catch (err) {
            console.error(err);
            if (typeof setBrokerConnected === "function") {
                setBrokerConnected(false);
            }
            localStorage.removeItem("connected_broker");
            alert(
                err?.response?.data?.message ||
                "Unable to connect Angel One."
            );
        } finally {
            setLoading(false);
        }
    };

    return (
        <div>
            <BrokerCardHeader
                title="Angel One"
                connected={isConnected}
            />

            <TextInput
                label="Client ID"
                name="client_code"
                value={form.client_code}
                placeholder="AB12345"
                onChange={handleChange}
            />

            <SecureInput
                label="API Key"
                name="api_key"
                value={form.api_key}
                placeholder="API Key"
                onChange={handleChange}
            />

            <SecureInput
                label="PIN"
                name="password"
                value={form.password}
                placeholder="PIN"
                onChange={handleChange}
            />

            <SecureInput
                label="TOTP Secret"
                name="totp_secret"
                value={form.totp_secret}
                placeholder="TOTP Secret"
                onChange={handleChange}
            />

            <div
                style={{
                    display: "flex",
                    gap: "12px",
                    marginTop: "20px"
                }}
            >
                <SecondaryButton
                    onClick={testConnection}
                >
                    Test Connection
                </SecondaryButton>

                <PrimaryButton
                    onClick={handleConnect}
                    disabled={loading}
                >
                    {loading ? "Connecting..." : "Connect Broker"}
                </PrimaryButton>
            </div>
        </div>
    );
}