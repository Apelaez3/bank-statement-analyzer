const env = import.meta.env as { VITE_API_BASE_URL?: string };

export const apiBaseUrl: string =
  env.VITE_API_BASE_URL || "http://localhost:8000";
