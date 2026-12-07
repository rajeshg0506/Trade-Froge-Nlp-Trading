import AngelOneForm from "../broker/AngelOneForm";
import MT5Form from "../broker/MT5Form";
import ZerodhaForm from "../broker/ZerodhaForm";
import UpstoxForm from "../broker/UpstoxForm";
import BinanceForm from "../broker/BinanceForm";
import BybitForm from "../broker/BybitForm";
import AlpacaForm from "../broker/AlpacaForm";
import BreezeForm from "../broker/BreezeForm";
import AliceBlueForm from "../broker/AliceBlueForm";

import "./BrokerCredentials.css";

export default function BrokerCredentials({
    broker,
    brokerConnected,
    setBrokerConnected
}) {
    const brokerKey = String(broker || "").toLowerCase().trim();

    switch (brokerKey) {

        case "angelone":
        case "angel":
            return (
                <div className="broker-credentials">
                    <AngelOneForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "mt5":
        case "metatrader":
        case "metatrader5":
            return (
                <div className="broker-credentials">
                    <MT5Form
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "zerodha":
        case "kite":
            return (
                <div className="broker-credentials">
                    <ZerodhaForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "upstox":
            return (
                <div className="broker-credentials">
                    <UpstoxForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "binance":
            return (
                <div className="broker-credentials">
                    <BinanceForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "bybit":
            return (
                <div className="broker-credentials">
                    <BybitForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "alpaca":
            return (
                <div className="broker-credentials">
                    <AlpacaForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "breeze":
        case "icici":
            return (
                <div className="broker-credentials">
                    <BreezeForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        case "aliceblue":
            return (
                <div className="broker-credentials">
                    <AliceBlueForm
                        brokerConnected={brokerConnected}
                        setBrokerConnected={setBrokerConnected}
                    />
                </div>
            );

        default:
            return (
                <div className="broker-credentials">
                    <div className="broker-credentials-empty">
                        <span className="broker-credentials-empty-icon">
                            🔌
                        </span>
                        <div>
                            <p className="broker-credentials-empty-title">
                                Broker connection required
                            </p>
                            <p className="broker-credentials-empty-desc">
                                Select Zerodha, Upstox, Binance, Angel One, MT5, Bybit, or Alpaca above to connect your account.
                            </p>
                        </div>
                    </div>
                </div>
            );
    }
}