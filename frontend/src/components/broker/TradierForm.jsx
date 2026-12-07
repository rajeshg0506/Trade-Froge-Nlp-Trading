import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function TradierForm(){

    const [connected,setConnected]=useState(false);

    const [form,setForm]=useState({

        broker:"tradier",

        access_token:""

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

            }

        }catch(err){

            console.log(err);

        }

    };

    return(

        <div>

            <BrokerCardHeader
                title="Tradier"
                connected={connected}
            />

            <SecureInput
                label="Access Token"
                name="access_token"
                value={form.access_token}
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