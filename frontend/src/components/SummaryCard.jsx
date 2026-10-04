import "../styles/SummaryCard.css";

function SummaryCard({
    title,
    value,
    color,
    icon
}) {

    return (

        <div className="col-lg-3 col-md-6 mb-4">

            <div
                className="summary-card"
                style={{
                    borderTop: `5px solid ${color}`
                }}
            >

                <div
                    className="summary-icon"
                    style={{
                        background: color
                    }}
                >

                    {icon}

                </div>

                <h6>

                    {title}

                </h6>

                <h2>

                    {value}

                </h2>

            </div>

        </div>

    );

}

export default SummaryCard;