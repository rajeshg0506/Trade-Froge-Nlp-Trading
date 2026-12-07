import { useState } from "react";
import { FiEye, FiEyeOff } from "react-icons/fi";

export default function SecureInput({

    label,

    name,

    value,

    onChange,

    placeholder = "",

    required = false,

    disabled = false,

}) {

    const [show, setShow] = useState(false);

    return (

        <div className="tf-input-group">

            <label className="tf-label">

                {label}

                {required && <span className="tf-required">*</span>}

            </label>

            <div className="tf-password-wrapper">

                <input

                    className="tf-input"

                    type={show ? "text" : "password"}

                    name={name}

                    value={value}

                    placeholder={placeholder}

                    onChange={onChange}

                    disabled={disabled}

                    autoComplete="off"

                />

                <button

                    type="button"

                    className="tf-eye-btn"

                    onClick={() => setShow(!show)}

                >

                    {show ? <FiEyeOff /> : <FiEye />}

                </button>

            </div>

        </div>

    );

}