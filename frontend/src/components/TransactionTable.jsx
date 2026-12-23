import { confidenceLabel } from "../utils/categoryConfidence";
import { FaEdit, FaTrash } from "react-icons/fa";

function TransactionTable({
    transactions,
    onEdit,
    onDelete,
}) {
    return (
        <div className="card border-0 shadow-sm rounded-4">

            <div className="card-body p-0 table-responsive">

                <table className="table align-middle mb-0">

                    <thead style={{ background: "#F8FAFC" }}>

                        <tr>

                            <th className="ps-4">Date</th>

                            <th>Description</th>

                            <th>Category</th>

                            <th>Type</th>

                            <th>Amount</th>

                            <th className="text-center">Actions</th>

                        </tr>

                    </thead>

                    <tbody>

                        {transactions.length > 0 ? (

                            transactions.map((t) => (

                                <tr key={t.id}>

                                    <td className="ps-4">
                                        {t.date}
                                    </td>

                                    <td>
                                        <strong>{t.description}</strong>
                                        {t.notes && <div className="small text-muted">{t.notes}</div>}
                                    </td>

                                    <td>

                                        <span className="badge rounded-pill bg-light text-dark px-3 py-2">

                                            {t.category ?? "Uncategorized"}

                                        </span>
                                        <div className="small text-muted">{t.category_source ?? "Unknown source"} · {confidenceLabel(t.confidence)}</div>
                                        {t.category_reason && <div className="small text-muted">{t.category_reason}</div>}

                                    </td>

                                    <td>

                                        <span
                                            className={`badge rounded-pill px-3 py-2 ${
                                                t.transaction_type === "Income"
                                                    ? "bg-success"
                                                    : "bg-danger"
                                            }`}
                                        >

                                            {t.transaction_type}

                                        </span>

                                    </td>

                                    <td
                                        className={
                                            t.transaction_type === "Income"
                                                ? "text-success fw-bold"
                                                : "text-danger fw-bold"
                                        }
                                    >

                                        ₹ {Number(t.amount).toLocaleString("en-IN")}

                                    </td>

                                    <td className="text-center">

                                        <button
                                            className="btn btn-outline-primary btn-sm me-2 rounded-circle"
                                            aria-label="Edit transaction"
                                            onClick={() => onEdit(t)}
                                        >

                                            <FaEdit />

                                        </button>

                                        <button
                                            className="btn btn-outline-danger btn-sm rounded-circle"
                                            aria-label="Delete transaction"
                                            onClick={() => onDelete(t.id)}
                                        >

                                            <FaTrash />

                                        </button>

                                    </td>

                                </tr>

                            ))

                        ) : (

                            <tr>

                                <td colSpan="6" className="text-center py-5 text-muted">

                                    No transactions found.

                                </td>

                            </tr>

                        )}

                    </tbody>

                </table>

            </div>

        </div>
    );
}

export default TransactionTable;