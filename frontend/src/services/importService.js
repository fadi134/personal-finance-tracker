import api from "./api";

export const uploadPDF = async (file, bank) => {

    const formData = new FormData();

    formData.append("bank", bank);
    formData.append("file", file);

    const response = await api.post("/import/pdf", formData);

    return response.data;
};

export const uploadCSV = async (file) => {

    const formData = new FormData();

    formData.append("file", file);

    const response = await api.post("/import/csv", formData);

    return response.data;
};