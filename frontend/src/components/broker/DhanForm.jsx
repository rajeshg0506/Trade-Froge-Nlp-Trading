import { useState } from "react";

import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function DhanForm() {

    const [connected, setConnected] = useState(false);

    const [form, setForm] = useState({

        broker: "dhan",

        client_id: "",

        access_token: ""

    });

    const handleChange = (e) => {

        setForm({

            ...form,

            [e.target.name]: e.target.value

        });

    };

    const testConnection = () => {

        console.log("Testing Dhan...");

    };

    const handleConnect = async () => {

        try {

            const res = await connectBroker(form);

            if (res.connected) {

                setConnected(true);

                localStorage.setItem("connected_broker", "dhan");

            }

        }

        catch (err) {

            console.log(err);

        }

    };

    return (

        <div>

            <BrokerCardHeader
                title="Dhan"
                connected={connected}
            />

            <TextInput
                label="Client ID"
                name="client_id"
                value={form.client_id}
                placeholder="Client ID"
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