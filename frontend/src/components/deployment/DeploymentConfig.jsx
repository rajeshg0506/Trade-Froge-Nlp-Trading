import BrokerCredentials from "./BrokerCredentials";
import "./DeploymentConfig.css";

export default function DeploymentConfig({
  selectedBroker,
  selectedMode,
  brokerConnected,
  setBrokerConnected
}) {
  return (
    <div className="deploy-card">
      <h2 className="deploy-card-title">Broker Connection</h2>

      <BrokerCredentials
        broker={selectedBroker}
        execution={selectedMode}
        brokerConnected={brokerConnected}
        setBrokerConnected={setBrokerConnected}
      />
    </div>
  );
}