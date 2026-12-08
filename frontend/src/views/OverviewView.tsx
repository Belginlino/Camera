import { Activity, Camera as CameraIcon, Cpu, ShieldAlert, Users } from 'lucide-react';
import type {
  AnalyticsSummary,
  Camera,
  DetectionEvent,
  MotionEvent,
  SystemMetrics,
} from '../types/surveillance';

interface OverviewViewProps {
  cameras: Camera[];
  summary: AnalyticsSummary | null;
  metrics: SystemMetrics | null;
  detections: DetectionEvent[];
  motionEvents: MotionEvent[];
  onNavigateLive: () => void;
}

export function OverviewView({
  cameras,
  summary,
  metrics,
  detections,
  motionEvents,
  onNavigateLive,
}: OverviewViewProps) {
  const connectedCount = cameras.filter((c) => c.status === 'connected').length;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiCard
          label="Cameras Online"
          value={`${connectedCount} / ${cameras.length}`}
          sub="Hikvision DVR CH 1–8"
          icon={<CameraIcon className="w-4 h-4 text-emerald-500" />}
        />
        <KpiCard
          label="Person Detections"
          value={String(summary?.person_detections ?? 0)}
          sub={`Total AI: ${summary?.total_detections ?? 0}`}
          icon={<Users className="w-4 h-4 text-sky-400" />}
        />
        <KpiCard
          label="Motion Events (24h)"
          value={String(summary?.daily_events ?? 0)}
          sub={`Total motion: ${summary?.total_motion_events ?? 0}`}
          icon={<Activity className="w-4 h-4 text-amber-400" />}
        />
        <KpiCard
          label="System Load"
          value={metrics ? `${metrics.system_cpu_percent.toFixed(0)}% CPU` : '—'}
          sub={metrics ? `Backend RAM: ${metrics.process_ram_mb.toFixed(0)} MB` : 'Measuring...'}
          icon={<Cpu className="w-4 h-4 text-zinc-400" />}
        />
      </div>

      <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-medium text-zinc-200">Channel Health</h2>
          <button
            type="button"
            onClick={onNavigateLive}
            className="text-xs text-zinc-300 hover:text-white px-2.5 py-1 bg-[#181b21] border border-[#262a33] rounded"
          >
            Open Live Grid
          </button>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          {cameras.map((cam) => (
            <div
              key={cam.id}
              className="flex items-center justify-between px-3 py-2 bg-[#161920] border border-[#262a33] rounded text-xs"
            >
              <div className="min-w-0">
                <div className="font-medium text-zinc-200 truncate">{cam.name}</div>
                <div className="text-zinc-500">
                  CH {cam.rtsp_channel_code} · {cam.width ? `${cam.width}×${cam.height}` : '—'}
                </div>
              </div>
              <span
                className={`px-1.5 py-0.5 rounded text-[10px] font-medium uppercase ${
                  cam.status === 'connected'
                    ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-900/60'
                    : 'bg-zinc-800 text-zinc-400 border border-zinc-700'
                }`}
              >
                {cam.status}
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
          <h2 className="text-sm font-medium text-zinc-200 mb-3 flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-zinc-400" />
            Recent AI Detections
          </h2>
          <div className="divide-y divide-[#20242d]">
            {detections.slice(0, 6).map((d) => (
              <div key={d.id} className="py-2 flex items-center justify-between text-xs">
                <div>
                  <span className="font-medium text-zinc-200 capitalize">{d.label}</span>
                  <span className="text-zinc-500 ml-2">on {d.camera_name}</span>
                </div>
                <div className="text-zinc-400 font-mono">
                  {(d.confidence * 100).toFixed(0)}% · {new Date(d.detected_at).toLocaleTimeString()}
                </div>
              </div>
            ))}
            {detections.length === 0 && (
              <p className="text-xs text-zinc-500 py-4 text-center">No AI detections recorded yet.</p>
            )}
          </div>
        </div>

        <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
          <h2 className="text-sm font-medium text-zinc-200 mb-3 flex items-center gap-2">
            <Activity className="w-4 h-4 text-zinc-400" />
            Recent Motion Events
          </h2>
          <div className="divide-y divide-[#20242d]">
            {motionEvents.slice(0, 6).map((m) => (
              <div key={m.id} className="py-2 flex items-center justify-between text-xs">
                <div>
                  <span className="font-medium text-zinc-200">{m.camera_name}</span>
                  <span className="text-zinc-500 ml-2">{m.region_count} region(s)</span>
                </div>
                <div className="text-zinc-400 font-mono">
                  score {m.motion_score.toFixed(2)} · {new Date(m.detected_at).toLocaleTimeString()}
                </div>
              </div>
            ))}
            {motionEvents.length === 0 && (
              <p className="text-xs text-zinc-500 py-4 text-center">No motion events recorded yet.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  icon,
}: {
  label: string;
  value: string;
  sub: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="bg-[#111317] border border-[#262a33] rounded-md p-3.5">
      <div className="flex items-center justify-between text-xs text-zinc-400 mb-1.5">
        <span>{label}</span>
        {icon}
      </div>
      <div className="text-xl font-semibold text-zinc-100">{value}</div>
      <div className="text-[11px] text-zinc-500 mt-0.5">{sub}</div>
    </div>
  );
}
