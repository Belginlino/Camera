import { Eye, Search, Trash2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { SnapshotModal } from '../components/SnapshotModal';
import type { Camera, DetectionEvent, MotionEvent } from '../types/surveillance';

interface EventsViewProps {
  mode: 'ai' | 'motion' | 'history';
  cameras: Camera[];
  detections: DetectionEvent[];
  motionEvents: MotionEvent[];
  isAdmin: boolean;
  onDeleteEvent: (kind: 'detection' | 'motion', id: number) => void;
}

const ALLOWED_CLASSES = [
  'person',
  'car',
  'motorcycle',
  'bicycle',
  'dog',
  'cat',
  'bus',
  'truck',
];

export function EventsViews({
  mode,
  cameras,
  detections,
  motionEvents,
  isAdmin,
  onDeleteEvent,
}: EventsViewProps) {
  const [cameraFilter, setCameraFilter] = useState('');
  const [labelFilter, setLabelFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [search, setSearch] = useState('');
  const [preview, setPreview] = useState<{ id: number; title: string } | null>(null);

  const unifiedRows = useMemo(() => {
    const detRows = detections.map((d) => ({
      key: `det-${d.id}`,
      kind: 'detection' as const,
      id: d.id,
      camera_id: d.camera_id,
      camera_name: d.camera_name,
      event_type: d.label,
      detail: `${(d.confidence * 100).toFixed(0)}% confidence (${d.inference_ms.toFixed(0)}ms)`,
      severity: d.severity,
      detected_at: d.detected_at,
      snapshot_id: d.snapshot_id,
    }));

    const motRows = motionEvents.map((m) => ({
      key: `mot-${m.id}`,
      kind: 'motion' as const,
      id: m.id,
      camera_id: m.camera_id,
      camera_name: m.camera_name,
      event_type: 'motion',
      detail: `Score ${m.motion_score.toFixed(2)} (${m.region_count} region${m.region_count === 1 ? '' : 's'})`,
      severity: m.severity,
      detected_at: m.detected_at,
      snapshot_id: m.snapshot_id,
    }));

    const base =
      mode === 'ai' ? detRows : mode === 'motion' ? motRows : [...detRows, ...motRows];

    return base
      .filter((row) => {
        if (cameraFilter && row.camera_id !== cameraFilter) return false;
        if (labelFilter && row.event_type !== labelFilter) return false;
        if (severityFilter && row.severity !== severityFilter) return false;
        if (search) {
          const q = search.toLowerCase();
          return (
            row.camera_name.toLowerCase().includes(q) ||
            row.event_type.toLowerCase().includes(q) ||
            row.detail.toLowerCase().includes(q)
          );
        }
        return true;
      })
      .sort((a, b) => new Date(b.detected_at).getTime() - new Date(a.detected_at).getTime());
  }, [mode, detections, motionEvents, cameraFilter, labelFilter, severityFilter, search]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2.5 bg-[#111317] border border-[#262a33] rounded-md p-3">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-2.5 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search camera, class, details..."
            className="w-full pl-8 pr-3 py-1.5 text-xs bg-[#090a0c] border border-[#262a33] rounded text-zinc-200 focus:outline-none focus:border-zinc-500"
          />
        </div>

        <select
          value={cameraFilter}
          onChange={(e) => setCameraFilter(e.target.value)}
          className="bg-[#090a0c] border border-[#262a33] text-xs text-zinc-200 rounded px-2.5 py-1.5"
        >
          <option value="">All Cameras</option>
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        {mode !== 'motion' && (
          <select
            value={labelFilter}
            onChange={(e) => setLabelFilter(e.target.value)}
            className="bg-[#090a0c] border border-[#262a33] text-xs text-zinc-200 rounded px-2.5 py-1.5"
          >
            <option value="">All Classes</option>
            {ALLOWED_CLASSES.map((cls) => (
              <option key={cls} value={cls}>
                {cls}
              </option>
            ))}
          </select>
        )}

        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="bg-[#090a0c] border border-[#262a33] text-xs text-zinc-200 rounded px-2.5 py-1.5"
        >
          <option value="">All Severities</option>
          <option value="low">low</option>
          <option value="medium">medium</option>
          <option value="high">high</option>
        </select>
      </div>

      <div className="bg-[#111317] border border-[#262a33] rounded-md overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#161920] border-b border-[#262a33] text-zinc-400">
            <tr>
              <th className="px-4 py-2.5 font-medium">Timestamp</th>
              <th className="px-4 py-2.5 font-medium">Camera</th>
              <th className="px-4 py-2.5 font-medium">Event Type</th>
              <th className="px-4 py-2.5 font-medium">Details</th>
              <th className="px-4 py-2.5 font-medium">Severity</th>
              <th className="px-4 py-2.5 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#20242d]">
            {unifiedRows.map((row) => (
              <tr key={row.key} className="hover:bg-[#161920]/60">
                <td className="px-4 py-2.5 font-mono text-zinc-400 whitespace-nowrap">
                  {new Date(row.detected_at).toLocaleString()}
                </td>
                <td className="px-4 py-2.5 text-zinc-200">{row.camera_name}</td>
                <td className="px-4 py-2.5 capitalize font-medium text-zinc-100">
                  {row.event_type}
                </td>
                <td className="px-4 py-2.5 text-zinc-400">{row.detail}</td>
                <td className="px-4 py-2.5">
                  <span
                    className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-medium ${
                      row.severity === 'high'
                        ? 'bg-red-950/60 text-red-400 border border-red-900/50'
                        : row.severity === 'medium'
                          ? 'bg-amber-950/60 text-amber-400 border border-amber-900/50'
                          : 'bg-zinc-800 text-zinc-300 border border-zinc-700'
                    }`}
                  >
                    {row.severity}
                  </span>
                </td>
                <td className="px-4 py-2.5 text-right whitespace-nowrap">
                  <div className="inline-flex items-center gap-1.5">
                    {row.snapshot_id && (
                      <button
                        type="button"
                        onClick={() =>
                          setPreview({
                            id: row.snapshot_id!,
                            title: `${row.camera_name} — ${row.event_type} (${new Date(
                              row.detected_at
                            ).toLocaleString()})`,
                          })
                        }
                        className="p-1 rounded bg-[#181b21] border border-[#262a33] text-zinc-300 hover:text-white"
                        title="Preview snapshot"
                      >
                        <Eye className="w-3.5 h-3.5" />
                      </button>
                    )}
                    {isAdmin && (
                      <button
                        type="button"
                        onClick={() => onDeleteEvent(row.kind, row.id)}
                        className="p-1 rounded bg-[#181b21] border border-[#262a33] text-zinc-400 hover:text-red-400"
                        title="Delete event"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
            {unifiedRows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-zinc-500">
                  No matching events found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <SnapshotModal
        snapshotId={preview?.id ?? null}
        title={preview?.title ?? ''}
        onClose={() => setPreview(null)}
      />
    </div>
  );
}
