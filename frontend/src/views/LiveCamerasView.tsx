import { ChevronLeft, ChevronRight, Grid2X2, Grid3X3, RefreshCw, ScanEye, Square } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { CameraStreamTile } from '../components/CameraStreamTile';
import type { Camera } from '../types/surveillance';

type GridMode = '1x1' | '1x2' | '2x2' | '2x4';

interface LiveCamerasViewProps {
  cameras: Camera[];
  defaultLayout?: GridMode;
  onReconnect: (cameraId: string) => void;
  onRefresh: () => void;
}

export function LiveCamerasView({
  cameras,
  defaultLayout = '2x4',
  onReconnect,
  onRefresh,
}: LiveCamerasViewProps) {
  const [layout, setLayout] = useState<GridMode>(defaultLayout);
  const [selectedId, setSelectedId] = useState<string>(cameras[0]?.id || '');
  const [fullscreenCamId, setFullscreenCamId] = useState<string | null>(null);
  const [aiOverlay, setAiOverlay] = useState(true);

  const enabledCameras = cameras.filter((c) => c.enabled);
  const visibleCount = layout === '1x1' ? 1 : layout === '1x2' ? 2 : layout === '2x2' ? 4 : 8;

  const stepCamera = useCallback(
    (delta: number) => {
      if (enabledCameras.length === 0) return;
      const activeId = fullscreenCamId || selectedId || enabledCameras[0].id;
      const idx = enabledCameras.findIndex((c) => c.id === activeId);
      const nextIdx =
        idx === -1 ? 0 : (idx + delta + enabledCameras.length) % enabledCameras.length;
      const nextId = enabledCameras[nextIdx].id;
      if (fullscreenCamId) {
        setFullscreenCamId(nextId);
      } else {
        setSelectedId(nextId);
      }
    },
    [enabledCameras, fullscreenCamId, selectedId]
  );

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        if (layout !== '1x1' && !fullscreenCamId) setLayout('1x1');
        stepCamera(1);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        if (layout !== '1x1' && !fullscreenCamId) setLayout('1x1');
        stepCamera(-1);
      } else if (e.key === 'Escape' && fullscreenCamId) {
        setFullscreenCamId(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [layout, fullscreenCamId, stepCamera]);

  let displayedCameras: Camera[] = enabledCameras;
  if (fullscreenCamId) {
    displayedCameras = cameras.filter((c) => c.id === fullscreenCamId);
  } else if (layout === '1x1' && selectedId) {
    const found = cameras.find((c) => c.id === selectedId);
    displayedCameras = found ? [found] : enabledCameras.slice(0, 1);
  } else {
    displayedCameras = enabledCameras.slice(0, visibleCount);
  }

  const gridClass =
    fullscreenCamId || layout === '1x1'
      ? 'grid-cols-1'
      : layout === '1x2'
        ? 'grid-cols-1 lg:grid-cols-2'
        : layout === '2x2'
          ? 'grid-cols-1 md:grid-cols-2'
          : 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4';

  const streamFps = layout === '1x1' || fullscreenCamId ? 25 : layout === '2x4' ? 12 : 15;
  const streamMaxWidth = layout === '1x1' || fullscreenCamId ? 0 : layout === '2x4' ? 540 : 720;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#111317] border border-[#262a33] rounded-md px-3.5 py-2.5">
        <div className="flex items-center gap-1.5">
          {(['1x1', '1x2', '2x2', '2x4'] as GridMode[]).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => {
                setFullscreenCamId(null);
                setLayout(mode);
              }}
              className={`flex items-center gap-1.5 px-2.5 py-1 text-xs rounded border transition-colors ${
                layout === mode && !fullscreenCamId
                  ? 'bg-zinc-100 text-zinc-950 border-zinc-100 font-medium'
                  : 'bg-[#181b21] text-zinc-300 border-[#262a33] hover:text-white'
              }`}
            >
              {mode === '1x1' ? (
                <Square className="w-3 h-3" />
              ) : mode === '2x4' ? (
                <Grid3X3 className="w-3 h-3" />
              ) : (
                <Grid2X2 className="w-3 h-3" />
              )}
              {mode === '1x1' ? '1 Cam' : mode === '1x2' ? '2 Cam' : mode === '2x2' ? '4 Cam' : '8 Cam'}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          {(layout === '1x1' || fullscreenCamId) && (
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => stepCamera(-1)}
                title="Previous camera (Left Arrow)"
                className="p-1 bg-[#181b21] border border-[#262a33] rounded text-zinc-300 hover:text-white"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <select
                value={fullscreenCamId || selectedId}
                onChange={(e) =>
                  fullscreenCamId
                    ? setFullscreenCamId(e.target.value)
                    : setSelectedId(e.target.value)
                }
                className="bg-[#181b21] border border-[#262a33] text-zinc-200 text-xs rounded px-2.5 py-1 focus:outline-none"
              >
                {cameras.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} (CH {c.rtsp_channel_code})
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => stepCamera(1)}
                title="Next camera (Right Arrow)"
                className="p-1 bg-[#181b21] border border-[#262a33] rounded text-zinc-300 hover:text-white"
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
          <button
            type="button"
            onClick={() => setAiOverlay((v) => !v)}
            className={`flex items-center gap-1.5 px-2.5 py-1 text-xs rounded border transition-colors ${
              aiOverlay
                ? 'bg-emerald-950/60 text-emerald-400 border-emerald-800/60'
                : 'bg-[#181b21] text-zinc-400 border-[#262a33] hover:text-white'
            }`}
          >
            <ScanEye className="w-3.5 h-3.5" />
            AI Overlay {aiOverlay ? 'ON' : 'OFF'}
          </button>
          <button
            type="button"
            onClick={onRefresh}
            className="flex items-center gap-1.5 px-2.5 py-1 text-xs bg-[#181b21] border border-[#262a33] rounded text-zinc-300 hover:text-white"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh Status
          </button>
        </div>
      </div>

      <div className={`grid gap-3 ${gridClass}`}>
        {displayedCameras.map((cam) => (
          <CameraStreamTile
            key={cam.id}
            camera={cam}
            fps={streamFps}
            maxWidth={streamMaxWidth}
            overlay={aiOverlay}
            isFullscreen={fullscreenCamId === cam.id}
            onToggleFullscreen={() =>
              setFullscreenCamId((prev) => (prev === cam.id ? null : cam.id))
            }
            onReconnect={onReconnect}
          />
        ))}
      </div>
    </div>
  );
}
