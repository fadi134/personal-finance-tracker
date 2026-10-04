import {
    Chart as ChartJS,
    ArcElement,
    Tooltip,
    Legend
} from "chart.js";

import { Pie } from "react-chartjs-2";
import { useEffect, useState } from "react";
import { getCategorySummary } from "../services/dashboardService";

ChartJS.register(
    ArcElement,
    Tooltip,
    Legend
);

function CategoryChart() {

    const [chartData, setChartData] = useState(null);

    useEffect(() => {
        loadChart();
    }, []);

    const loadChart = async () => {

        const data = await getCategorySummary();

        setChartData({
            labels: data.map((x) => x.category),
            datasets: [
                {
                    data: data.map((x) => x.amount),

                    backgroundColor: [
                        "#4CAF50",
                        "#2196F3",
                        "#FF9800",
                        "#E91E63",
                        "#9C27B0",
                        "#009688",
                        "#F44336",
                        "#795548",
                        "#3F51B5",
                        "#8BC34A"
                    ],

                    borderColor: "#ffffff",
                    borderWidth: 2,
                },
            ],
        });
    };

    if (!chartData) return <p>Loading...</p>;

    return (
        <div className="card shadow-sm border-0 h-100">
            <div className="card-body">
                <h5 className="mb-3">
                    Spending by Category
                </h5>

                <Pie data={chartData} />
            </div>
        </div>
    );
}

export default CategoryChart;