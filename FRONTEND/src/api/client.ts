export class ApiError extends Error {
  status: number;
  data: any;

  constructor(status: number, message: string, data?: any) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

function formatApiErrorDetail(data: any, status: number): string {
  const raw = data?.detail ?? data?.message;
  if (typeof raw === 'string' && raw.trim()) {
    return raw;
  }
  if (Array.isArray(raw)) {
    const msgs = raw.map((item: any) => {
      if (typeof item === 'string') return item;
      const loc = Array.isArray(item?.loc) ? item.loc.slice(1).join('.') : '';
      const msg = item?.msg || JSON.stringify(item);
      if (loc === 'totp_code' || String(msg).toLowerCase().includes('totp_code')) {
        return 'Backend API needs restart to apply 2FA removal (restart uvicorn backend.main:app on port 8000)';
      }
      return loc ? `${loc}: ${msg}` : String(msg);
    });
    if (msgs.length > 0) return msgs.join(' • ');
  }
  if (raw && typeof raw === 'object') {
    return raw.message || JSON.stringify(raw);
  }
  return `Request failed with status ${status}`;
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const token = localStorage.getItem('clinical_lens_jwt');
  const headers = new Headers(options.headers || {});

  if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(endpoint, {
    ...options,
    headers,
    credentials: 'include', // sends httpOnly cookies
  });

  if (response.status === 204) {
    return {} as T;
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const errorMsg = formatApiErrorDetail(data, response.status);
    throw new ApiError(response.status, errorMsg, data);
  }

  return data as T;
}
