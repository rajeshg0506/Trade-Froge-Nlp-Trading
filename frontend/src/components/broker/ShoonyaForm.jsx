import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function ShoonyaForm() {

    const [connected, setConnected] = useState(false);

    const [form, setForm] = useState({

        broker: "shoonya",

        user_id: "",

        password: "",

        vendor_code: "",

        api_secret: "",

        imei: ""

    });

    const handleChange = (e) => {

        setForm({
            ...form,
            [e.target.name]: e.target.value
        });

    };

    const handleConnect = async () => {

        try {

            const res = await connectBroker(form);

            if (res.connected) {

                setConnected(true);

                localStorage.setItem("connected_broker","shoonya");

            }

        } catch(err){

            console.log(err);

        }

    };

    return (

        <div>

            <BrokerCardHeader title="Shoonya" connected={connected}/>

            <TextInput
                label="User ID"
                name="user_id"
                value={form.user_id}
                onChange={handleChange}
            />

            <SecureInput
                label="Password"
                name="password"
                value={form.password}
                onChange={handleChange}
            />

            <TextInput
                label="Vendor Code"
                name="vendor_code"
                value={form.vendor_code}
                onChange={handleChange}
            />

            <SecureInput
                label="API Secret"
                name="api_secret"
                value={form.api_secret}
                onChange={handleChange}
            />

            <SecureInput
                label="IMEI"
                name="imei"
                value={form.imei}
                onChange={handleChange}
            />

            <div style={{display:"flex",gap:12,marginTop:20}}>

                <SecondaryButton>
                    Test Connection
                </SecondaryButton>

                <PrimaryButton onClick={handleConnect}>
                    Connect Broker
                </PrimaryButton>

            </div>

        </div>

    );

}