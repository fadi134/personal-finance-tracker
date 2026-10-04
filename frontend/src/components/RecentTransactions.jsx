import { useEffect, useState } from "react";
import { getRecentTransactions } from "../services/dashboardService";

function RecentTransactions() {
    const [transactions, setTransactions] = useState([]);

    useEffect(() => {
        loadTransactions();
    }, []);

    const loadTransactions = async () => {
        try {
            const data = await getRecentTransactions();
            setTransactions(data);
        } catch (err) {
            console.error(err);
        }
    };

    return (
        <div className="card shadow-sm border-0 h-100">
            <div className="card-body">
                <h5 className="mb-3">Recent Transactions</h5>

                <table className="table table-hover">
                    <thead>
                        <tr>
                            <th>Date</th>
                            <th>Description</th>
                            <th>Category</th>
                            <th>Amount</th>
                        </tr>
                    </thead>

                    <tbody>
                        {transactions.map((t) => (
                            <tr key={t.id}>
                                <td>{t.date}</td>
                                <td>{t.description}</td>
                                <td>{t.category}</td>
                                <td
                                    className={
                                        t.transaction_type === "Income"
                                            ? "text-success fw-bold"
                                            : "text-danger fw-bold"
                                    }
                                >
                                    ₹{t.amount}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
}

export default RecentTransactions;