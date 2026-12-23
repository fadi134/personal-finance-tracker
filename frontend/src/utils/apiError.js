export function getApiError(error, fallback = "Request failed") {
    const detail = error?.response?.data?.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (typeof detail?.message === "string" && detail.message.trim()) return detail.message;
    if (Array.isArray(detail)) {
        const messages = detail.map((item) => item?.msg).filter((msg) => typeof msg === "string");
        if (messages.length) return messages.join("; ");
    }
    if (error?.request && !error.response) return "Cannot reach the server. Check your connection and try again.";
    return fallback;
}
