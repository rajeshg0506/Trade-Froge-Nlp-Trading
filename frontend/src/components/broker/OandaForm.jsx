import { useState } from "react";
import { connectBroker } from "../../services/brokerService";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import SecureInput from "../common/SecureInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function OandaForm(){

    const [connected,setConnected]=useState(false);

    const [form,setForm]=useState({

        broker:"oanda",

        account_id:"",

        api_token:""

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

            <BrokerCardHeader title="OANDA" connected={connected}/>

            <TextInput
                label="Account ID"
                name="account_id"
                value={form.account_id}
                onChange={handleChange}
            />

            <SecureInput
                label="API Token"
                name="api_token"
                value={form.api_token}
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