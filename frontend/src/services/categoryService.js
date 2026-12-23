import api from "./api";

export const getCategories = async (transactionType = null) => {
    const response = await api.get("/transactions/categories", {
        params: transactionType
            ? { transaction_type: transactionType }
            : {},
    });

    return response.data;
};