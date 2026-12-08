import { Download, Film, HardDrive, Play } from 'lucide-react';
import { useState } from 'react';
import { recordingStreamUrl } from '../lib/api';
import type { Camera, RecordingSegment, StorageUsage } from '../types/surveillance';

interface RecordingsViewProps {
  cameras: Camera[];
  recordings: RecordingSegment[];
  storage: StorageUsage | null;
}

export function RecordingsView({ cameras, recordings, storage }: RecordingsViewProps) {
  const [cameraFilter, setCameraFilter] = useState('');
  const [activeRec, setActiveRec] = useState<RecordingSegment | null>(null);

  const filtered = recordings.filter((r) => !cameraFilter || r.camera_id === cameraFilter);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="bg-[#111317] border border-[#262a33] rounded-md p-3.5 text-xs">
          <div className="flex items-center justify-between text-zinc-400 mb-1">
            <span>Recorded Clips</span>
            <Film className="w-4 h-4 text-sky-400" />
          </div>
          <div className="text-xl font-semibold text-zinc-100">
            {storage?.recordings_count ?? 0}
          </div>
          <div className="text-[11px] text-zinc-500 mt-0.5">
            {storage?.recordings_mb.toFixed(1) ?? '0.0'} MB used
          </div>
        </div>

        <div className="bg-[#111317] border border-[#262a33] rounded-md p-3.5 text-xs">
          <div className="flex items-center justify-between text-zinc-400 mb-1">
            <span>Event Snapshots</span>
            <HardDrive className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="text-xl font-semibold text-zinc-100">
            {storage?.snapshots_mb.toFixed(1) ?? '0.0'} MB
          </div>
          <div className="text-[11px] text-zinc-500 mt-0.5">JPEG event captures</div>
        </div>

        <div className="bg-[#111317] border border-[#262a33] rounded-md p-3.5 text-xs">
          <div className="flex items-center justify-between text-zinc-400 mb-1">
            <span>Disk Capacity</span>
            <HardDrive className="w-4 h-4 text-zinc-400" />
          </div>
          <div className="text-xl font-semibold text-zinc-100">
            {storage ? `${storage.disk_free_gb.toFixed(1)} GB free` : '—'}
          </div>
          <div className="text-[11px] text-zinc-500 mt-0.5">
            {storage ? `of ${storage.disk_total_gb.toFixed(0)} GB total` : ''}
          </div>
        </div>
      </div>

      {activeRec && (
        <div className="bg-[#111317] border border-[#262a33] rounded-md overflow-hidden">
          <div className="flex items-center justify-between px-4 py-2 bg-[#161920] border-b border-[#262a33] text-xs">
            <span className="font-medium text-zinc-200">
              Playback: {activeRec.camera_id} ({activeRec.recording_type}) ·{' '}
              {new Date(activeRec.started_at).toLocaleString()}
            </span>
            <a
              href={recordingStreamUrl(activeRec.id)}
              download
              className="flex items-center gap-1.5 text-zinc-300 hover:text-white"
            >
              <Download className="w-3.5 h-3.5" />
              Export MP4
            </a>
          </div>
          <div className="bg-black flex justify-center">
            <video
              key={activeRec.id}
              src={recordingStreamUrl(activeRec.id)}
              controls
              autoPlay
              className="max-h-[60vh] w-full"
            />
          </div>
        </div>
      )}

      <div className="flex items-center justify-between bg-[#111317] border border-[#262a33] rounded-md p-3">
        <span className="text-xs font-medium text-zinc-300">Recording Timeline</span>
        <select
          value={cameraFilter}
          onChange={(e) => setCameraFilter(e.target.value)}
          className="bg-[#090a0c] border border-[#262a33] text-xs text-zinc-200 rounded px-2.5 py-1"
        >
          <option value="">All Cameras</option>
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      <div className="bg-[#111317] border border-[#262a33] rounded-md overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#161920] border-b border-[#262a33] text-zinc-400">
            <tr>
              <th className="px-4 py-2.5 font-medium">Started</th>
              <th className="px-4 py-2.5 font-medium">Camera</th>
              <th className="px-4 py-2.5 font-medium">Type</th>
              <th className="px-4 py-2.5 font-medium">Duration</th>
              <th className="px-4 py-2.5 font-medium text-right">Playback</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#20242d]">
            {filtered.map((rec) => (
              <tr key={rec.id} className="hover:bg-[#161920]/60">
                <td className="px-4 py-2.5 font-mono text-zinc-400">
                  {new Date(rec.started_at).toLocaleString()}
                </td>
                <td className="px-4 py-2.5 text-zinc-200">{rec.camera_id}</td>
                <td className="px-4 py-2.5 capitalize text-zinc-300">{rec.recording_type}</td>
                <td className="px-4 py-2.5 font-mono text-zinc-400">
                  {rec.duration_seconds.toFixed(1)}s
                </td>
                <td className="px-4 py-2.5 text-right">
                  <button
                    type="button"
                    onClick={() => setActiveRec(rec)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-[#181b21] border border-[#262a33] text-zinc-200 hover:text-white"
                  >
                    <Play className="w-3 h-3" />
                    Play
                  </button>
                </td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-zinc-500">
                  No local recording clips saved yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
