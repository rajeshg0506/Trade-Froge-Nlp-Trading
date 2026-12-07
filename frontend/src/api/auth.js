import axios from "axios";

export const BASE_URL = (
  process.env.REACT_APP_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const api = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
});

// Attach JWT to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Auto-refresh on 401
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true;
      try {
        const refresh = localStorage.getItem("refresh_token");
        const { data } = await axios.post(
          `${BASE_URL}/api/users/token/refresh/`,
          { refresh }
        );
        localStorage.setItem("access_token", data.access);
        original.headers.Authorization = `Bearer ${data.access}`;
        return api(original);
      } catch {
        localStorage.clear();
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export const registerUser     = (data)        => api.post("/api/users/register/", data);
export const loginUser        = (data)        => api.post("/api/users/login/", data);
export const googleLogin      = (accessToken) => api.post("/api/users/google-login/", { access_token: accessToken });
export const setUsername      = (username)    => api.post("/api/users/set-username/", { username });
export const checkUsername    = (username)    => api.get("/api/users/check-username/", { params: { username } });
export const logoutUser       = (refresh)     => api.post("/api/users/logout/", { refresh });
export const getProfile       = ()            => api.get("/api/users/profile/");
export const generateStrategy = (data) => {
  const payload = { ...data };

  if (payload.deployment && !payload.deployment_target) {
    payload.deployment_target = payload.deployment;
  }

  delete payload.deployment;

  return api.post("/api/ai/generate/", payload);
};

export default api;