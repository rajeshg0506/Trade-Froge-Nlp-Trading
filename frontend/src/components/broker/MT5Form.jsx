import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function MT5Form({
    brokerConnected,
    setBrokerConnected
}) {

    const [form, setForm] = useState({
        broker: "mt5",
        login: "",
        password: "",
        server: ""
    });

    const handleChange = (e) => {
        setForm({
            ...form,
            [e.target.name]: e.target.value
        });
    };

    const testConnection = () => {
        console.log("Testing MT5...");
    };

    const handleConnect = async () => {

        try {

            const res = await connectBroker(form);

            if (res.connected) {

                setBrokerConnected(true);
                console.log("MT5 Connected");
                console.log("Parent State Updated");

                localStorage.setItem(
                    "connected_broker",
                    "mt5"
                );

                alert("✅ MT5 Connected Successfully");

            } else {

                setBrokerConnected(false);

                localStorage.removeItem(
                    "connected_broker"
                );

                alert("❌ Connection Failed");

            }

        } catch (err) {

            console.error(err);

            setBrokerConnected(false);

            localStorage.removeItem(
                "connected_broker"
            );

            alert(
                err?.response?.data?.message ||
                "Unable to connect MT5."
            );

        }

    };

    return (

        <div>

            <BrokerCardHeader
                title="MetaTrader 5"
                connected={brokerConnected}
            />

            <TextInput
                label="Login"
                name="login"
                value={form.login}
                placeholder="12345678"
                onChange={handleChange}
            />

            <SecureInput
                label="Password"
                name="password"
                value={form.password}
                placeholder="Password"
                onChange={handleChange}
            />

            <TextInput
                label="Server"
                name="server"
                value={form.server}
                placeholder="MetaQuotes-Demo"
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
                >
                    Connect Broker
                </PrimaryButton>

            </div>

        </div>

    );

}