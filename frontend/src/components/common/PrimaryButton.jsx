export default function PrimaryButton({

    children,

    onClick,

    disabled = false,

    type = "button"

}) {

    return (

        <button

            type={type}

            className="tf-btn-primary"

            disabled={disabled}

            onClick={onClick}

        >

            {children}

        </button>

    );

}