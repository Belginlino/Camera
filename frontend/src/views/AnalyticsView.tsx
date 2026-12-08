import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ActivityPoint, AnalyticsSummary } from '../types/surveillance';

interface AnalyticsViewProps {
  summary: AnalyticsSummary | null;
  activity: ActivityPoint[];
  days: number;
  onDaysChange: (days: number) => void;
}

export function AnalyticsView({ summary, activity, days, onDaysChange }: AnalyticsViewProps) {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <StatBox label="Total AI Detections" value={String(summary?.total_detections ?? 0)} />
        <StatBox label="Person Detections" value={String(summary?.person_detections ?? 0)} />
        <StatBox label="Weekly / Monthly Events" value={`${summary?.weekly_events ?? 0} / ${summary?.monthly_events ?? 0}`} />
        <StatBox
          label="Most Active Camera"
          value={summary?.most_active_camera?.name ?? '—'}
          sub={
            summary?.most_active_camera
              ? `${summary.most_active_camera.total} total events`
              : undefined
          }
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-medium text-zinc-200">Daily Activity Trend</h2>
            <div className="flex gap-1">
              {[7, 14, 30].map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => onDaysChange(d)}
                  className={`px-2 py-0.5 text-xs rounded border ${
                    days === d
                      ? 'bg-zinc-100 text-zinc-950 border-zinc-100 font-medium'
                      : 'bg-[#181b21] text-zinc-400 border-[#262a33]'
                  }`}
                >
                  {d}d
                </button>
              ))}
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={activity}>
                <CartesianGrid strokeDasharray="3 3" stroke="#222630" />
                <XAxis dataKey="date" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#161920',
                    borderColor: '#2a2f3a',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="detections" name="AI Detections" fill="#38bdf8" radius={[2, 2, 0, 0]} />
                <Bar dataKey="motion" name="Motion Events" fill="#f59e0b" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
          <h2 className="text-sm font-medium text-zinc-200 mb-4">Camera-Wise Activity</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={summary?.camera_activity || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#222630" />
                <XAxis dataKey="name" stroke="#71717a" fontSize={11} />
                <YAxis stroke="#71717a" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#161920',
                    borderColor: '#2a2f3a',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="detections" name="AI Detections" fill="#10b981" radius={[2, 2, 0, 0]} />
                <Bar dataKey="motion" name="Motion" fill="#6366f1" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
        <h2 className="text-sm font-medium text-zinc-200 mb-3">Detections by Object Class</h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          {(summary?.detections_by_class || []).map((item) => (
            <div
              key={item.label}
              className="flex items-center justify-between px-3 py-2 bg-[#161920] border border-[#262a33] rounded text-xs"
            >
              <span className="capitalize text-zinc-300">{item.label}</span>
              <span className="font-mono font-semibold text-zinc-100">{item.count}</span>
            </div>
          ))}
          {(summary?.detections_by_class || []).length === 0 && (
            <p className="text-xs text-zinc-500 col-span-full">No class detections recorded yet.</p>
          )}
        </div>
      </div>
    </div>
  );
}

function StatBox({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="bg-[#111317] border border-[#262a33] rounded-md p-3.5">
      <div className="text-xs text-zinc-400">{label}</div>
      <div className="text-xl font-semibold text-zinc-100 mt-1 truncate">{value}</div>
      {sub && <div className="text-[11px] text-zinc-500 mt-0.5">{sub}</div>}
    </div>
  );
}
