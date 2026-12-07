import StatusBadge from "./StatusBadge";

export default function BrokerCardHeader({

    title,

    connected

}) {

    return (

        <div className="tf-broker-header">

            <h3>{title}</h3>

            <StatusBadge connected={connected} />

        </div>

    );

}