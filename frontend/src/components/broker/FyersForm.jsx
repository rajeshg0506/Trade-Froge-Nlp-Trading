import { useState } from "react";

import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function FyersForm() {

    const [connected, setConnected] = useState(false);

    const [form, setForm] = useState({

        broker: "fyers",

        app_id: "",

        secret_key: "",

        redirect_url: "",

        access_token: ""

    });

    const handleChange = (e) => {

        setForm({

            ...form,

            [e.target.name]: e.target.value

        });

    };

    const testConnection = () => {

        console.log("Testing Fyers...");

    };

    const handleConnect = async () => {

        try {

            const res = await connectBroker(form);

            if (res.connected) {

                setConnected(true);

                localStorage.setItem("connected_broker", "fyers");

            }

        }

        catch (err) {

            console.log(err);

        }

    };

    return (

        <div>

            <BrokerCardHeader
                title="Fyers"
                connected={connected}
            />

            <TextInput
                label="App ID"
                name="app_id"
                value={form.app_id}
                placeholder="App ID"
                onChange={handleChange}
            />

            <SecureInput
                label="Secret Key"
                name="secret_key"
                value={form.secret_key}
                placeholder="Secret Key"
                onChange={handleChange}
            />

            <TextInput
                label="Redirect URL"
                name="redirect_url"
                value={form.redirect_url}
                placeholder="https://..."
                onChange={handleChange}
            />

            <SecureInput
                label="Access Token"
                name="access_token"
                value={form.access_token}
                placeholder="Access Token"
                onChange={handleChange}
            />

            <div style={{display:"flex",gap:"12px",marginTop:"20px"}}>

                <SecondaryButton onClick={testConnection}>
                    Test Connection
                </SecondaryButton>

                <PrimaryButton onClick={handleConnect}>
                    Connect Broker
                </PrimaryButton>

            </div>

        </div>

    );

}