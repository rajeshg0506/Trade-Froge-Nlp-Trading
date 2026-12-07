import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function BreezeForm(){

    const [connected,setConnected]=useState(false);

    const [form,setForm]=useState({

        broker:"breeze",

        api_key:"",

        api_secret:"",

        session_token:""

    });

    const handleChange=(e)=>{

        setForm({
            ...form,
            [e.target.name]:e.target.value
        });

    };

    const handleConnect=async()=>{

        try{

            const res=await connectBroker(form);

            if(res.connected){

                setConnected(true);

                localStorage.setItem("connected_broker","breeze");

            }

        }catch(err){

            console.log(err);

        }

    };

    return(

        <div>

            <BrokerCardHeader
                title="ICICI Breeze"
                connected={connected}
            />

            <SecureInput
                label="API Key"
                name="api_key"
                value={form.api_key}
                onChange={handleChange}
            />

            <SecureInput
                label="API Secret"
                name="api_secret"
                value={form.api_secret}
                onChange={handleChange}
            />

            <SecureInput
                label="Session Token"
                name="session_token"
                value={form.session_token}
                onChange={handleChange}
            />

            <div style={{display:"flex",gap:12,marginTop:20}}>

                <SecondaryButton>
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