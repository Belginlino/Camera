export type StreamProfile = 'main' | 'sub';

export type ConnectionStatus =
  | 'disabled'
  | 'disconnected'
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'error';

export type NavSection =
  | 'overview'
  | 'live'
  | 'ai'
  | 'motion'
  | 'history'
  | 'recordings'
  | 'analytics'
  | 'camera-settings'
  | 'system-settings';

export interface UserProfile {
  id: number;
  username: string;
  email: string | null;
  role: 'admin' | 'operator' | 'viewer' | string;
  is_active: boolean;
}

export interface Camera {
  id: string;
  name: string;
  location: string;
  channel: number;
  stream_profile: StreamProfile;
  rtsp_channel_code: string;
  enabled: boolean;
  ai_enabled: boolean;
  motion_sensitivity: number;
  fps_limit: number;
  status: ConnectionStatus;
  fps: number;
  width: number;
  height: number;
  frames_received: number;
  reconnect_count: number;
  last_error: string | null;
}

export interface DetectionEvent {
  id: number;
  camera_id: string;
  camera_name: string;
  label: string;
  confidence: number;
  bbox: { x1?: number; y1?: number; x2?: number; y2?: number };
  severity: string;
  inference_ms: number;
  detected_at: string;
  snapshot_id: number | null;
}

export interface MotionEvent {
  id: number;
  camera_id: string;
  camera_name: string;
  motion_score: number;
  region_count: number;
  severity: string;
  detected_at: string;
  snapshot_id: number | null;
}

export interface NotificationItem {
  id: number;
  camera_id: string | null;
  event_type: string;
  title: string;
  message: string;
  severity: string;
  is_read: boolean;
  created_at: string;
}

export interface AnalyticsSummary {
  total_detections: number;
  person_detections: number;
  total_motion_events: number;
  daily_events: number;
  weekly_events: number;
  monthly_events: number;
  most_active_camera: { camera_id: string; name: string; total: number } | null;
  camera_activity: Array<{
    camera_id: string;
    name: string;
    detections: number;
    motion: number;
    total: number;
  }>;
  detections_by_class: Array<{ label: string; count: number }>;
  cameras_total: number;
  cameras_connected: number;
}

export interface ActivityPoint {
  date: string;
  detections: number;
  motion: number;
}

export interface SystemMetrics {
  process_cpu_percent: number;
  process_ram_mb: number;
  system_cpu_percent: number;
  system_ram_percent: number;
  gpu_available?: boolean;
  gpu_name?: string | null;
  gpu_memory_used_mb?: number;
}

export interface RecordingSegment {
  id: number;
  camera_id: string;
  recording_type: string;
  duration_seconds: number;
  file_size_bytes: number;
  started_at: string;
  ended_at: string | null;
}

export interface StorageUsage {
  recordings_count: number;
  recordings_mb: number;
  snapshots_mb: number;
  disk_free_gb: number;
  disk_total_gb: number;
}

export interface UserSettings {
  browser_notifications_enabled: boolean;
  retention_days: number;
  default_grid_layout: '1x1' | '1x2' | '2x2' | '2x4';
  ai_confidence_threshold: number;
}

export interface SystemLogItem {
  id: number;
  level: string;
  source: string;
  message: string;
  created_at: string;
}
