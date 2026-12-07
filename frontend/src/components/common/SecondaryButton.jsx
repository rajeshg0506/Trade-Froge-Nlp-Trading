export default function SecondaryButton({

    children,

    onClick,

    disabled = false,

    type = "button"

}) {

    return (

        <button

            type={type}

            className="tf-btn-secondary"

            disabled={disabled}

            onClick={onClick}

        >

            {children}

        </button>

    );

}