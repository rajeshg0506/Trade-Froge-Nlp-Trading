export default function TextInput({

    label,

    name,

    value,

    onChange,

    placeholder = "",

    required = false,

    disabled = false,

    type = "text"

}) {

    return (

        <div className="tf-input-group">

            <label className="tf-label">

                {label}

                {required && <span className="tf-required">*</span>}

            </label>

            <input

                className="tf-input"

                type={type}

                name={name}

                value={value}

                placeholder={placeholder}

                onChange={onChange}

                disabled={disabled}

                autoComplete="off"

            />

        </div>

    );

}