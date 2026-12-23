export function dashboardInsights(twin, budgets, review) {
    const insights = [];
    if (twin?.current_month?.net_cash_flow < 0) insights.push('Recorded current-month expenses exceed income.');
    if (twin?.baseline?.monthly_surplus < 0) insights.push('Estimated monthly expenses exceed estimated income.');
    if (twin?.expense_forecast?.current_month?.actual_above_baseline === true) insights.push('Current-month spending already exceeds the historical full-month baseline.');
    if (budgets?.alerts?.length > 0) insights.push(`${budgets.alerts.length} budget(s) have reached their alert threshold.`);
    if (review?.needs_review?.count > 0) insights.push(`${review.needs_review.count} transactions need category review.`);
    return insights;
}
