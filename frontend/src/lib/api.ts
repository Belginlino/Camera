import type {
  ActivityPoint,
  AnalyticsSummary,
  Camera,
  DetectionEvent,
  MotionEvent,
  NotificationItem,
  RecordingSegment,
  StorageUsage,
  SystemLogItem,
  SystemMetrics,
  UserProfile,
  UserSettings,
} from '../types/surveillance';

const TOKEN_KEY = 'cctv_jwt_token';
const SERVER_URL_KEY = 'sentinel_server_url';

export function isNativeApp(): boolean {
  const cap = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor;
  return Boolean(cap?.isNativePlatform?.());
}

export function getServerUrl(): string {
  const saved = localStorage.getItem(SERVER_URL_KEY) || '';
  if (saved) return saved.replace(/\/+$/, '');
  return '';
}

export function setServerUrl(url: string): void {
  const clean = url.trim().replace(/\/+$/, '');
  if (!clean) {
    localStorage.removeItem(SERVER_URL_KEY);
    return;
  }
  const normalized = /^https?:\/\//i.test(clean) ? clean : `http://${clean}`;
  localStorage.setItem(SERVER_URL_KEY, normalized);
}

export function apiUrl(path: string): string {
  const base = getServerUrl();
  return base ? `${base}${path}` : path;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function buildWsUrl(path: string): string {
  const base = getServerUrl();
  const target = base ? new URL(base) : window.location;
  const wsProto = target.protocol === 'https:' ? 'wss:' : 'ws:';
  const token = getStoredToken() || '';
  const sep = path.includes('?') ? '&' : '?';
  return `${wsProto}//${target.host}${path}${sep}token=${encodeURIComponent(token)}`;
}

export function snapshotUrl(snapshotId: number): string {
  const token = getStoredToken() || '';
  return apiUrl(`/api/events/snapshots/${snapshotId}?token=${encodeURIComponent(token)}`);
}

export function recordingStreamUrl(recordingId: number): string {
  const token = getStoredToken() || '';
  return apiUrl(`/api/recordings/${recordingId}/stream?token=${encodeURIComponent(token)}`);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (init.body && typeof init.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(apiUrl(path), { ...init, headers });
  if (res.status === 401) {
    setStoredToken(null);
    window.dispatchEvent(new CustomEvent('auth:unauthorized'));
    throw new Error('Authentication required');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  async login(username: string, password: string): Promise<{ access_token: string; role: string }> {
    const form = new URLSearchParams();
    form.set('username', username);
    form.set('password', password);
    const res = await fetch(apiUrl('/api/auth/login'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: form.toString(),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Invalid credentials' }));
      throw new Error(err.detail || 'Login failed');
    }
    const data = (await res.json()) as { access_token: string; role: string };
    setStoredToken(data.access_token);
    return data;
  },

  me: () => request<UserProfile>('/api/auth/me'),

  getCameras: () => request<Camera[]>('/api/cameras'),
  updateCamera: (id: string, body: Partial<Camera>) =>
    request<Camera>(`/api/cameras/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  reconnectCamera: (id: string) =>
    request<{ status: string }>(`/api/cameras/${encodeURIComponent(id)}/reconnect`, {
      method: 'POST',
    }),
  discoverCameras: () =>
    request<{ discovered_channels: number; newly_registered: number }>('/api/cameras/discover', {
      method: 'POST',
    }),
  getDvrConfig: () =>
    request<{ ip: string; rtsp_port: number; username: string; has_password: boolean }>(
      '/api/cameras/dvr-config/current'
    ),
  saveDvrConfig: (body: {
    brand?: string;
    ip: string;
    rtsp_port: number;
    username: string;
    password: string;
  }) =>
    request<{ status: string; ip: string }>('/api/cameras/dvr-config/save', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  scanNetwork: () =>
    request<Array<{ ip: string; rtsp_port: number; brand_hint: string }>>(
      '/api/cameras/scan-network',
      { method: 'POST' }
    ),

  getDetections: (params?: { camera_id?: string; label?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.camera_id) qs.set('camera_id', params.camera_id);
    if (params?.label) qs.set('label', params.label);
    if (params?.limit) qs.set('limit', String(params.limit));
    return request<DetectionEvent[]>(`/api/events/detections?${qs.toString()}`);
  },
  getMotionEvents: (params?: { camera_id?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.camera_id) qs.set('camera_id', params.camera_id);
    if (params?.limit) qs.set('limit', String(params.limit));
    return request<MotionEvent[]>(`/api/events/motion?${qs.toString()}`);
  },
  deleteEvent: (kind: 'detection' | 'motion', id: number) =>
    request<void>(`/api/events/${kind}/${id}`, { method: 'DELETE' }),

  getSummary: () => request<AnalyticsSummary>('/api/analytics/summary'),
  getActivity: (days = 7) => request<ActivityPoint[]>(`/api/analytics/activity?days=${days}`),
  getSystemMetrics: () => request<SystemMetrics>('/api/analytics/system'),

  getNotifications: (limit = 30) => request<NotificationItem[]>(`/api/notifications?limit=${limit}`),
  markAllNotificationsRead: () =>
    request<{ marked_read: number }>('/api/notifications/read-all', { method: 'POST' }),

  getSettings: () => request<UserSettings>('/api/settings'),
  updateSettings: (body: Partial<UserSettings>) =>
    request<UserSettings>('/api/settings', {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  runCleanup: () =>
    request<{ deleted_snapshots: number; retention_days: number }>('/api/settings/cleanup', {
      method: 'POST',
    }),
  getLogs: () => request<SystemLogItem[]>('/api/settings/logs?limit=100'),

  getRecordings: (cameraId?: string) => {
    const qs = cameraId ? `?camera_id=${encodeURIComponent(cameraId)}` : '';
    return request<RecordingSegment[]>(`/api/recordings${qs}`);
  },
  getStorageUsage: () => request<StorageUsage>('/api/recordings/storage'),
};
