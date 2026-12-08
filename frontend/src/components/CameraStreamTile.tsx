import { Maximize2, Minimize2, RefreshCw, VideoOff } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { buildWsUrl } from '../lib/api';
import type { Camera } from '../types/surveillance';

interface CameraStreamTileProps {
  camera: Camera;
  fps?: number;
  maxWidth?: number;
  overlay?: boolean;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
  onReconnect: (cameraId: string) => void;
}

const STATUS_DOT: Record<string, string> = {
  connected: 'bg-emerald-500',
  connecting: 'bg-amber-400',
  reconnecting: 'bg-amber-400',
  error: 'bg-red-500',
  disconnected: 'bg-zinc-500',
  disabled: 'bg-zinc-700',
};

export function CameraStreamTile({
  camera,
  fps = 15,
  maxWidth = 0,
  overlay = true,
  isFullscreen = false,
  onToggleFullscreen,
  onReconnect,
}: CameraStreamTileProps) {
  const [frameUrl, setFrameUrl] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const prevUrlRef = useRef<string | null>(null);

  useEffect(() => {
    if (!camera.enabled) {
      setWsConnected(false);
      return;
    }

    let active = true;
    let ws: WebSocket | null = null;
    let retryTimer: number | undefined;

    const connect = () => {
      if (!active) return;
      ws = new WebSocket(
        buildWsUrl(
          `/ws/cameras/${encodeURIComponent(camera.id)}?fps=${fps}&overlay=${overlay}&max_width=${maxWidth}`
        )
      );
      ws.binaryType = 'blob';

      ws.onopen = () => {
        if (active) setWsConnected(true);
      };

      ws.onmessage = (event: MessageEvent) => {
        if (!active || !(event.data instanceof Blob)) return;
        const nextUrl = URL.createObjectURL(event.data);
        if (prevUrlRef.current) {
          URL.revokeObjectURL(prevUrlRef.current);
        }
        prevUrlRef.current = nextUrl;
        setFrameUrl(nextUrl);
      };

      ws.onclose = () => {
        if (!active) return;
        setWsConnected(false);
        retryTimer = window.setTimeout(connect, 2500);
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      active = false;
      if (retryTimer) window.clearTimeout(retryTimer);
      ws?.close();
      if (prevUrlRef.current) {
        URL.revokeObjectURL(prevUrlRef.current);
        prevUrlRef.current = null;
      }
    };
  }, [camera.id, camera.enabled, fps, maxWidth, overlay]);

  return (
    <div className="flex flex-col bg-[#111317] border border-[#262a33] rounded-md overflow-hidden">
      <div className="flex items-center justify-between px-3 py-2 bg-[#161920] border-b border-[#262a33] text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <span
            className={`w-2 h-2 rounded-full shrink-0 ${STATUS_DOT[camera.status] || 'bg-zinc-500'}`}
            title={camera.status}
          />
          <span className="font-medium text-zinc-100 truncate">{camera.name}</span>
          <span className="text-zinc-500 shrink-0">CH {camera.rtsp_channel_code}</span>
        </div>
        <div className="flex items-center gap-2 shrink-0 text-zinc-400">
          <span className="font-mono text-[11px]">
            {camera.status === 'connected' ? `${camera.fps.toFixed(0)} fps` : camera.status}
          </span>
          <button
            type="button"
            onClick={() => onReconnect(camera.id)}
            title="Reconnect stream"
            className="p-1 rounded hover:bg-[#232732] hover:text-zinc-100 transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          {onToggleFullscreen && (
            <button
              type="button"
              onClick={onToggleFullscreen}
              title={isFullscreen ? 'Exit fullscreen' : 'Fullscreen'}
              className="p-1 rounded hover:bg-[#232732] hover:text-zinc-100 transition-colors"
            >
              {isFullscreen ? (
                <Minimize2 className="w-3.5 h-3.5" />
              ) : (
                <Maximize2 className="w-3.5 h-3.5" />
              )}
            </button>
          )}
        </div>
      </div>

      <div className="relative aspect-video bg-black flex items-center justify-center">
        {!camera.enabled ? (
          <div className="flex flex-col items-center gap-1.5 text-zinc-600 text-xs">
            <VideoOff className="w-5 h-5" />
            <span>Channel disabled</span>
          </div>
        ) : frameUrl ? (
          <img
            src={frameUrl}
            alt={camera.name}
            className="w-full h-full object-contain select-none"
          />
        ) : (
          <div className="flex flex-col items-center gap-2 text-zinc-500 text-xs">
            <div className="w-4 h-4 border-2 border-zinc-600 border-t-zinc-300 rounded-full animate-spin" />
            <span>{wsConnected ? 'Waiting for keyframe...' : 'Connecting stream...'}</span>
          </div>
        )}
      </div>
    </div>
  );
}
