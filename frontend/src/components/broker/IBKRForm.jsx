import { useState } from "react";

import BrokerCardHeader from "../common/BrokerCardHeader";
import TextInput from "../common/TextInput";
import PrimaryButton from "../common/PrimaryButton";
import SecondaryButton from "../common/SecondaryButton";

import "../common/Common.css";

export default function IBKRForm(){

    return(

        <div>

            <BrokerCardHeader
                title="Interactive Brokers"
                connected={false}
            />

            <TextInput
                label="Host"
                name="host"
                value="127.0.0.1"
            />

            <TextInput
                label="Port"
                name="port"
                value="7497"
            />

            <TextInput
                label="Client ID"
                name="client_id"
                value=""
            />

            <div style={{display:"flex",gap:12,marginTop:20}}>

                <SecondaryButton>
                    Test Connection
                </SecondaryButton>

                <PrimaryButton>
                    Connect Broker
                </PrimaryButton>

            </div>

        </div>

    );

}