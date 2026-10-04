import { useEffect, useState } from "react";
import MainLayout from "../layouts/MainLayout";
import {
    FaChartPie,
    FaChartLine,
    FaWallet,
    FaTags,
} from "react-icons/fa";
import {
    ResponsiveContainer,
    LineChart,
    Line,
    XAxis,
    YAxis,
    Tooltip,
    CartesianGrid,
} from "recharts";
import {
    PieChart,
    Pie,
    Cell,
    Legend,
} from "recharts";
import {
    getSummary,
    getCategories,
    getMonthly,
} from "../services/analyticsService";

function Analytics() {

    const [summary, setSummary] = useState({});
    const [categories, setCategories] = useState([]);
    const [monthly, setMonthly] = useState([]);
    const COLORS = [
    "#0088FE",
    "#00C49F",
    "#FFBB28",
    "#FF8042",
    "#8884d8",
    "#82ca9d",
    "#ff6384",
    "#36a2eb",
    "#ffce56",
    "#4bc0c0",
    "#9966ff",
    "#ff9f40",
    "#8dd1e1",
    "#d0ed57",
    ];

    useEffect(() => {
        loadAnalytics();
    }, []);

    const loadAnalytics = async () => {

        try {

            const summaryData = await getSummary();
            const categoryData = await getCategories();
            const monthlyData = await getMonthly();

            setSummary(summaryData);
            setCategories(categoryData);
            setMonthly(monthlyData);

        } catch (err) {
            console.error(err);
        }

    };

    return (
        <MainLayout>

            <div className="d-flex justify-content-between align-items-center mb-4">

                <div>

                    <h2 className="fw-bold">
                        Financial Analytics 📊
                    </h2>

                    <p className="text-muted">
                        Analyze your spending habits and financial trends.
                    </p>

                </div>

            </div>

            {/* Top Analytics Cards */}

            <div className="row mb-4">

                <div className="col-md-3 mb-3">

                    <div className="card border-0 shadow-sm rounded-4 h-100">

                        <div className="card-body">

                            <FaChartPie
                                className="text-primary mb-3"
                                size={28}
                            />

                            <small className="text-muted">

                                Categories Used

                            </small>

                            <h2 className="fw-bold">

                                {categories.length}

                            </h2>

                        </div>

                    </div>

                </div>

                <div className="col-md-3 mb-3">

                    <div className="card border-0 shadow-sm rounded-4 h-100">

                        <div className="card-body">

                            <FaChartLine
                                className="text-success mb-3"
                                size={28}
                            />

                            <small className="text-muted">

                                Monthly Records

                            </small>

                            <h2 className="fw-bold">

                                {monthly.length}

                            </h2>

                        </div>

                    </div>

                </div>

                <div className="col-md-3 mb-3">

                    <div className="card border-0 shadow-sm rounded-4 h-100">

                        <div className="card-body">

                            <FaWallet
                                className="text-danger mb-3"
                                size={28}
                            />

                            <small className="text-muted">

                                Total Expense

                            </small>

                            <h2 className="fw-bold text-danger">

                                ₹ {(summary.total_expense || 0).toLocaleString("en-IN")}

                            </h2>

                        </div>

                    </div>

                </div>

                <div className="col-md-3 mb-3">

                    <div className="card border-0 shadow-sm rounded-4 h-100">

                        <div className="card-body">

                            <FaTags
                                className="text-warning mb-3"
                                size={28}
                            />

                            <small className="text-muted">

                                Largest Category

                            </small>

                            <h5 className="fw-bold">

                                {categories.length > 0
                                    ? categories.reduce((a, b) =>
                                        a.amount > b.amount ? a : b
                                    ).category
                                    : "-"}

                            </h5>

                        </div>

                    </div>

                </div>

            </div>

            {/* Charts */}

            <div className="row">

                <div className="col-lg-6 mb-4">

                    <div className="card shadow border-0 rounded-4 h-100">

                        <div className="card-body">

                            <h5 className="fw-bold mb-4">

                                Expense by Category

                            </h5>

                            <ResponsiveContainer
                                width="100%"
                                height={360}
                            >

                                <PieChart>

                                    <Pie
                                        data={categories}
                                        dataKey="amount"
                                        nameKey="category"
                                        innerRadius={70}
                                        outerRadius={130}
                                        paddingAngle={3}
                                        label
                                    >

                                        {categories.map((entry, index) => (

                                            <Cell
                                                key={index}
                                                fill={COLORS[index % COLORS.length]}
                                            />

                                        ))}

                                    </Pie>

                                    <Tooltip />

                                    <Legend />

                                </PieChart>

                            </ResponsiveContainer>

                        </div>

                    </div>

                </div>

                <div className="col-lg-6 mb-4">

                    <div className="card shadow border-0 rounded-4 h-100">

                        <div className="card-body">

                            <h5 className="fw-bold mb-4">

                                Monthly Expense Trend

                            </h5>

                            <ResponsiveContainer
                                width="100%"
                                height={360}
                            >

                                <LineChart data={monthly}>

                                    <CartesianGrid strokeDasharray="3 3" />

                                    <XAxis dataKey="month" />

                                    <YAxis />

                                    <Tooltip />

                                    <Line
                                        type="monotone"
                                        dataKey="expense"
                                        stroke="#2563EB"
                                        strokeWidth={3}
                                    />

                                </LineChart>

                            </ResponsiveContainer>

                        </div>

                    </div>

                </div>

            </div>

            {/* Breakdown Table */}

            <div className="card border-0 shadow rounded-4">

                <div className="card-body">

                    <h5 className="fw-bold mb-4">

                        Category Breakdown

                    </h5>

                    <table className="table align-middle">

                        <thead>

                            <tr>

                                <th>Category</th>

                                <th>Total</th>

                                <th>Percentage</th>

                            </tr>

                        </thead>

                        <tbody>

                            {categories.map((item) => {

                                const total = categories.reduce(
                                    (sum, c) => sum + c.amount,
                                    0
                                );

                                return (

                                    <tr key={item.category}>

                                        <td>

                                            {item.category}

                                        </td>

                                        <td>

                                            ₹ {item.amount.toLocaleString("en-IN")}

                                        </td>

                                        <td>

                                            {(
                                                (item.amount / total) *
                                                100
                                            ).toFixed(1)}
                                            %

                                        </td>

                                    </tr>

                                );

                            })}

                        </tbody>

                    </table>

                </div>

            </div>

        </MainLayout>
    )}

export default Analytics;