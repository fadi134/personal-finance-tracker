import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import MainLayout from "../layouts/MainLayout";

import SummaryCard from "../components/SummaryCard";
import RecentTransactions from "../components/RecentTransactions";
import CategoryChart from "../components/CategoryChart";
import MonthlyChart from "../components/MonthlyChart";

import { getDashboardSummary } from "../services/dashboardService";

function Dashboard() {

    const navigate = useNavigate();

    const [summary, setSummary] = useState(null);

    useEffect(() => {
        loadDashboard();
    }, []);

    const loadDashboard = async () => {
        try {
            const data = await getDashboardSummary();
            setSummary(data);
        } catch (err) {
            console.error(err);
        }
    };

    if (!summary) {
        return (
            <MainLayout>
                <h3>Loading Dashboard...</h3>
            </MainLayout>
        );
    }

    return (
        <MainLayout>

            {/* Welcome Header */}

            <div className="d-flex justify-content-between align-items-center mb-4">

                <div>

                    <h2 className="fw-bold">
                        Welcome 👋
                    </h2>

                    <p className="text-muted mb-0">
                        Here's your financial overview.
                    </p>

                </div>

                <div className="text-end">

                    <h5 className="fw-bold text-primary mb-0">
                        MoneyMate
                    </h5>

                    <small className="text-muted">
                        Personal Finance Tracker
                    </small>

                </div>

            </div>

            {/* Summary Cards */}

            <div className="row">

                <SummaryCard
                    title="Income"
                    value={`₹${summary.total_income}`}
                    color="#22C55E"
                    icon="💰"
                />

                <SummaryCard
                    title="Expense"
                    value={`₹${summary.total_expense}`}
                    color="#EF4444"
                    icon="💸"
                />

                <SummaryCard
                    title="Balance"
                    value={`₹${summary.balance}`}
                    color="#2563EB"
                    icon="💳"
                />

                <SummaryCard
                    title="Transactions"
                    value={summary.total_transactions}
                    color="#7C3AED"
                    icon="📊"
                />

            </div>

            {/* Quick Actions */}

            <div className="card shadow-sm border-0 mt-3 mb-4">

                <div className="card-body">

                    <h5 className="mb-3">

                        Quick Actions

                    </h5>

                    <div className="d-flex gap-3 flex-wrap">

                        <button
                            className="btn btn-primary"
                            onClick={() => navigate("/transactions")}
                        >
                            + Add Transaction
                        </button>

                        <button
                            className="btn btn-success"
                            onClick={() => navigate("/import")}
                        >
                            📄 Import Statement
                        </button>

                        <button
                            className="btn btn-warning text-white"
                            onClick={() => navigate("/analytics")}
                        >
                            📈 View Analytics
                        </button>

                    </div>

                </div>

            </div>

            {/* Charts */}

            <div className="row">

                <div className="col-lg-7 mb-4">

                    <MonthlyChart />

                </div>

                <div className="col-lg-5 mb-4">

                    <CategoryChart />

                </div>

            </div>

            {/* Recent Transactions */}

            <div className="card shadow-sm border-0">

                <div className="card-body">

                    <h5 className="mb-3">

                        Recent Transactions

                    </h5>

                    <RecentTransactions />

                </div>

            </div>

        </MainLayout>
    );
}

export default Dashboard;