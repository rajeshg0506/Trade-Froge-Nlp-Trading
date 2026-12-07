import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function BybitForm(){

    const [connected,setConnected]=useState(false);

    const [form,setForm]=useState({

        broker:"bybit",

        api_key:"",

        secret_key:""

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

                localStorage.setItem("connected_broker","bybit");

            }

        }catch(err){

            console.log(err);

        }

    };

    return(

        <div>

            <BrokerCardHeader title="Bybit" connected={connected}/>

            <SecureInput
                label="API Key"
                name="api_key"
                value={form.api_key}
                onChange={handleChange}
            />

            <SecureInput
                label="Secret Key"
                name="secret_key"
                value={form.secret_key}
                onChange={handleChange}
            />

            <div style={{display:"flex",gap:12,marginTop:20}}>

                <SecondaryButton>Test Connection</SecondaryButton>

                <PrimaryButton onClick={handleConnect}>
                    Connect Broker
                </PrimaryButton>

            </div>

        </div>

    );

}