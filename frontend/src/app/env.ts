// Vite variables are public browser configuration. Never put secrets here.
export const env = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL?.trim() || 'http://localhost:8000/api/v1').replace(
    /\/+$/,
    '',
  ),
} as const;
