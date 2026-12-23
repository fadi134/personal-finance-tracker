export function predictionSeries(data) {
    return [...data.history.map(row=>({month:row.month, actual:row.net_expense})), ...data.forecasts.map(row=>({month:row.month, forecast:row.predicted_net_expense}))];
}
export function modelLabel(model) {
    return model ? model.replaceAll('_',' ') : 'Not available';
}
