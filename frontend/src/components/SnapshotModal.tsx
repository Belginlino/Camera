import { X } from 'lucide-react';
import { snapshotUrl } from '../lib/api';

interface SnapshotModalProps {
  snapshotId: number | null;
  title: string;
  onClose: () => void;
}

export function SnapshotModal({ snapshotId, title, onClose }: SnapshotModalProps) {
  if (snapshotId === null) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-[#111317] border border-[#2a2f3a] rounded-md max-w-4xl w-full overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-4 py-2.5 border-b border-[#262a33] bg-[#161920]">
          <span className="text-sm font-medium text-zinc-200">{title}</span>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-zinc-400 hover:text-zinc-100 rounded hover:bg-[#232732]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="bg-black p-2 flex items-center justify-center">
          <img
            src={snapshotUrl(snapshotId)}
            alt={title}
            className="max-h-[75vh] w-auto object-contain"
          />
        </div>
      </div>
    </div>
  );
}
