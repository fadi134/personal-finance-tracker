import {
    Chart as ChartJS,
    CategoryScale,
    LinearScale,
    BarElement,
    Tooltip,
    Legend
} from "chart.js";

import { Bar } from "react-chartjs-2";

import { useEffect, useState } from "react";

import { getMonthlySummary } from "../services/dashboardService";

ChartJS.register(
    CategoryScale,
    LinearScale,
    BarElement,
    Tooltip,
    Legend
);

function MonthlyChart() {

    const [chartData, setChartData] = useState(null);

    useEffect(() => {
        loadChart();
    }, []);

    const loadChart = async () => {

        const data = await getMonthlySummary();

        setChartData({
            labels: data.map((x) => x.month),

            datasets: [
                {
                    label: "Expense",
                    data: data.map((x) => x.expense),
                    backgroundColor: ["#dc3545", "#ffc107", "#198754", "#0d6efd", "#6f42c1", "#fd7e14", "#20c997", "#6610f2", "#e83e8c", "#fd7e14"],
                    borderColor: "#ffffff",
                    borderWidth: 2,
                },
            ],
        });
    };

    if (!chartData) return <p>Loading...</p>;

    return (
        <div className="card shadow-sm border-0">
            <div className="card-body">
                <h5 className="mb-3">
                    Monthly Expenses
                </h5>

                <Bar data={chartData} />
            </div>
        </div>
    );
}

export default MonthlyChart;