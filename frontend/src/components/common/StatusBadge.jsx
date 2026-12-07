import { FiCheckCircle, FiXCircle } from "react-icons/fi";

export default function StatusBadge({

    connected = false

}) {

    return (

        <div
            className={
                connected
                    ? "tf-status connected"
                    : "tf-status disconnected"
            }
        >

            {

                connected

                    ? <FiCheckCircle />

                    : <FiXCircle />

            }

            <span>

                {

                    connected

                        ? "Connected"

                        : "Disconnected"

                }

            </span>

        </div>

    );

}