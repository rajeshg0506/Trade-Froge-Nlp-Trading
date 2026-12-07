import axios from "axios";
import { BASE_URL } from "./auth";

const API_URL = `${BASE_URL}/api/strategy/generate/`;

export const generateStrategy = async (data) => {
  return axios.post(API_URL, data);
};