import api from "../api/auth";

export const connectBroker = async (data) => {
    const response = await api.post("/api/brokers/connect/", data);
    return response.data;
};