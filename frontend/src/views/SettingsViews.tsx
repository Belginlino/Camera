import { RefreshCw, Save, Search, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api, getServerUrl, setServerUrl } from '../lib/api';
import type { Camera, SystemLogItem, UserSettings } from '../types/surveillance';

interface CameraSettingsViewProps {
  cameras: Camera[];
  isAdmin: boolean;
  onUpdateCamera: (id: string, patch: Partial<Camera>) => Promise<void>;
  onDiscover: () => Promise<void>;
}

export function CameraSettingsView({
  cameras,
  isAdmin,
  onUpdateCamera,
  onDiscover,
}: CameraSettingsViewProps) {
  const [discovering, setDiscovering] = useState(false);
  const [gatewayUrl, setGatewayUrl] = useState(() => getServerUrl());
  const [dvrBrand, setDvrBrand] = useState('hikvision');
  const [dvrIp, setDvrIp] = useState('192.168.1.100');
  const [dvrPort, setDvrPort] = useState(554);
  const [dvrUser, setDvrUser] = useState('admin');
  const [dvrPass, setDvrPass] = useState('');
  const [dvrHasPass, setDvrHasPass] = useState(false);
  const [dvrSaving, setDvrSaving] = useState(false);
  const [dvrMsg, setDvrMsg] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [foundDevices, setFoundDevices] = useState<
    Array<{ ip: string; rtsp_port: number; brand_hint: string }>
  >([]);

  useEffect(() => {
    api
      .getDvrConfig()
      .then((c) => {
        setDvrIp(c.ip);
        setDvrPort(c.rtsp_port);
        setDvrUser(c.username || 'admin');
        setDvrHasPass(c.has_password);
      })
      .catch(() => {});
  }, []);

  const handleSaveDvr = async () => {
    setDvrSaving(true);
    setDvrMsg(null);
    try {
      if (gatewayUrl.trim()) setServerUrl(gatewayUrl);
      await api.saveDvrConfig({
        brand: dvrBrand,
        ip: dvrIp,
        rtsp_port: dvrPort,
        username: dvrUser,
        password: dvrPass,
      });
      setDvrHasPass(true);
      setDvrPass('');
      setDvrMsg('Camera/DVR config saved. Connecting...');
    } catch (err) {
      const raw = err instanceof Error ? err.message : 'Failed to save DVR config';
      if (window.location.protocol === 'https:' && /^http:\/\//i.test(gatewayUrl.trim())) {
        setDvrMsg('Blocked: HTTPS site cannot connect to HTTP gateway URL. Use an HTTPS tunnel URL.');
      } else {
        setDvrMsg(raw);
      }
    } finally {
      setDvrSaving(false);
    }
  };

  const handleScanNetwork = async () => {
    setScanning(true);
    setDvrMsg(null);
    try {
      if (gatewayUrl.trim()) setServerUrl(gatewayUrl);
      const devices = await api.scanNetwork();
      setFoundDevices(devices);
      if (devices.length === 0) setDvrMsg('No RTSP devices found on port 554.');
    } catch (err) {
      const raw = err instanceof Error ? err.message : 'Network scan failed.';
      if (window.location.protocol === 'https:' && /^http:\/\//i.test(gatewayUrl.trim())) {
        setDvrMsg('Blocked: HTTPS site cannot connect to HTTP gateway URL. Use an HTTPS tunnel URL.');
      } else {
        setDvrMsg(raw);
      }
    } finally {
      setScanning(false);
    }
  };

  const handleDiscover = async () => {
    setDiscovering(true);
    try {
      await onDiscover();
    } finally {
      setDiscovering(false);
    }
  };

  return (
    <div className="space-y-4">
      {(isAdmin || cameras.length === 0) && (
        <div className="bg-[#111317] border border-[#262a33] rounded-md p-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-medium text-zinc-200">Camera / DVR Connection</h2>
              <p className="text-zinc-500">
                {dvrHasPass
                  ? 'RTSP credentials configured.'
                  : 'Enter your NVR Gateway URL, Camera IP, Brand, and RTSP credentials.'}
              </p>
            </div>
            {dvrMsg && <span className="text-amber-400">{dvrMsg}</span>}
          </div>
          <div>
            <label className="block text-zinc-400 mb-1">NVR Backend / PC Gateway URL</label>
            <input
              value={gatewayUrl}
              onChange={(e) => setGatewayUrl(e.target.value)}
              placeholder="http://192.168.1.3:8000 (or HTTPS Tailscale/Cloudflare URL)"
              className="w-full px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
            <select
              value={dvrBrand}
              onChange={(e) => setDvrBrand(e.target.value)}
              className="px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            >
              <option value="hikvision">Hikvision DVR / NVR</option>
              <option value="ezviz">EZVIZ Camera</option>
              <option value="dahua">Dahua DVR / NVR</option>
              <option value="tapo">TP-Link Tapo</option>
              <option value="reolink">Reolink</option>
              <option value="generic">Generic RTSP</option>
            </select>
            <input
              value={dvrIp}
              onChange={(e) => setDvrIp(e.target.value)}
              placeholder="Camera / DVR IP"
              className="px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            />
            <input
              type="number"
              value={dvrPort}
              onChange={(e) => setDvrPort(Number(e.target.value))}
              placeholder="554"
              className="px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            />
            <input
              value={dvrUser}
              onChange={(e) => setDvrUser(e.target.value)}
              placeholder="RTSP Username"
              className="px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            />
            <input
              type="password"
              value={dvrPass}
              onChange={(e) => setDvrPass(e.target.value)}
              placeholder={dvrHasPass ? '•••••••• (saved)' : 'RTSP Password'}
              className="px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            />
          </div>
          {foundDevices.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1">
              {foundDevices.map((dev) => (
                <button
                  key={dev.ip}
                  type="button"
                  onClick={() => {
                    setDvrIp(dev.ip);
                    setDvrPort(dev.rtsp_port);
                    if (dev.brand_hint !== 'generic') setDvrBrand(dev.brand_hint);
                  }}
                  className="px-2.5 py-1 rounded bg-[#181b21] border border-emerald-800/60 text-emerald-400 hover:text-white"
                >
                  Use {dev.ip} ({dev.brand_hint})
                </button>
              ))}
            </div>
          )}
          <div className="flex justify-between items-center">
            <button
              type="button"
              disabled={scanning}
              onClick={handleScanNetwork}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-[#181b21] border border-[#262a33] text-zinc-200 rounded hover:text-white disabled:opacity-50"
            >
              <Search className="w-3.5 h-3.5" />
              {scanning ? 'Scanning Wi-Fi/LAN...' : 'Auto-Detect Cameras on Network'}
            </button>
            <button
              type="button"
              disabled={dvrSaving}
              onClick={handleSaveDvr}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-zinc-100 text-zinc-950 font-medium rounded hover:bg-white disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {dvrSaving ? 'Connecting...' : 'Save & Connect'}
            </button>
          </div>
        </div>
      )}
      <div className="flex items-center justify-between bg-[#111317] border border-[#262a33] rounded-md px-4 py-3">
        <div>
          <h2 className="text-sm font-medium text-zinc-200">Hikvision DVR Channels (1–8)</h2>
          <p className="text-xs text-zinc-500">
            Configure sub-stream (02) or main-stream (01), AI inference, and motion sensitivity.
          </p>
        </div>
        {isAdmin && (
          <button
            type="button"
            disabled={discovering}
            onClick={handleDiscover}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-[#181b21] border border-[#262a33] rounded text-zinc-200 hover:text-white disabled:opacity-50"
          >
            <Search className="w-3.5 h-3.5" />
            {discovering ? 'Probing DVR...' : 'Probe DVR Channels'}
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {cameras.map((cam) => (
          <CameraConfigCard key={cam.id} camera={cam} onSave={onUpdateCamera} />
        ))}
      </div>
    </div>
  );
}

function CameraConfigCard({
  camera,
  onSave,
}: {
  camera: Camera;
  onSave: (id: string, patch: Partial<Camera>) => Promise<void>;
}) {
  const [name, setName] = useState(camera.name);
  const [location, setLocation] = useState(camera.location);
  const [streamProfile, setStreamProfile] = useState(camera.stream_profile);
  const [enabled, setEnabled] = useState(camera.enabled);
  const [aiEnabled, setAiEnabled] = useState(camera.ai_enabled);
  const [fpsLimit, setFpsLimit] = useState(camera.fps_limit);
  const [sensitivity, setSensitivity] = useState(camera.motion_sensitivity);
  const [saving, setSaving] = useState(false);

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSave(camera.id, {
        name,
        location,
        stream_profile: streamProfile,
        enabled,
        ai_enabled: aiEnabled,
        fps_limit: fpsLimit,
        motion_sensitivity: sensitivity,
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-[#111317] border border-[#262a33] rounded-md p-4 space-y-3 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-medium text-zinc-100">
          Channel {camera.channel} ({camera.rtsp_channel_code})
        </span>
        <span className="text-zinc-500">{camera.status}</span>
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <div>
          <label className="block text-zinc-400 mb-1">Camera Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
          />
        </div>
        <div>
          <label className="block text-zinc-400 mb-1">Location</label>
          <input
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            className="w-full px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
          />
        </div>
        <div>
          <label className="block text-zinc-400 mb-1">Stream Profile</label>
          <select
            value={streamProfile}
            onChange={(e) => setStreamProfile(e.target.value as 'main' | 'sub')}
            className="w-full px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
          >
            <option value="sub">Sub-stream ({camera.channel}02)</option>
            <option value="main">Main-stream ({camera.channel}01)</option>
          </select>
        </div>
        <div>
          <label className="block text-zinc-400 mb-1">FPS Cap ({fpsLimit})</label>
          <input
            type="range"
            min={2}
            max={25}
            value={fpsLimit}
            onChange={(e) => setFpsLimit(Number(e.target.value))}
            className="w-full accent-zinc-300 mt-1"
          />
        </div>
      </div>

      <div>
        <label className="block text-zinc-400 mb-1">
          Motion Sensitivity ({(sensitivity * 100).toFixed(0)}%)
        </label>
        <input
          type="range"
          min={0.1}
          max={1.0}
          step={0.05}
          value={sensitivity}
          onChange={(e) => setSensitivity(Number(e.target.value))}
          className="w-full accent-zinc-300"
        />
      </div>

      <div className="flex items-center justify-between pt-1">
        <div className="flex items-center gap-4">
          <label className="inline-flex items-center gap-1.5 text-zinc-300">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
              className="accent-emerald-500"
            />
            Enabled
          </label>
          <label className="inline-flex items-center gap-1.5 text-zinc-300">
            <input
              type="checkbox"
              checked={aiEnabled}
              onChange={(e) => setAiEnabled(e.target.checked)}
              className="accent-emerald-500"
            />
            AI Detection
          </label>
        </div>
        <button
          type="button"
          disabled={saving}
          onClick={handleSave}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-zinc-100 text-zinc-950 font-medium rounded hover:bg-white disabled:opacity-50"
        >
          <Save className="w-3.5 h-3.5" />
          {saving ? 'Saving...' : 'Apply'}
        </button>
      </div>
    </div>
  );
}

interface SystemSettingsViewProps {
  settings: UserSettings | null;
  logs: SystemLogItem[];
  isAdmin: boolean;
  onSaveSettings: (patch: Partial<UserSettings>) => Promise<void>;
  onRunCleanup: () => Promise<void>;
  onRefreshLogs: () => void;
}

export function SystemSettingsView({
  settings,
  logs,
  isAdmin,
  onSaveSettings,
  onRunCleanup,
  onRefreshLogs,
}: SystemSettingsViewProps) {
  const [retentionDays, setRetentionDays] = useState(settings?.retention_days ?? 30);
  const [aiConf, setAiConf] = useState(settings?.ai_confidence_threshold ?? 0.35);
  const [gridLayout, setGridLayout] = useState(settings?.default_grid_layout ?? '2x4');
  const [browserNotif, setBrowserNotif] = useState(
    settings?.browser_notifications_enabled ?? true
  );
  const [saving, setSaving] = useState(false);

  const handleBrowserNotifToggle = async (checked: boolean) => {
    setBrowserNotif(checked);
    if (checked && 'Notification' in window && Notification.permission === 'default') {
      await Notification.requestPermission();
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await onSaveSettings({
        retention_days: retentionDays,
        ai_confidence_threshold: aiConf,
        default_grid_layout: gridLayout,
        browser_notifications_enabled: browserNotif,
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-[#111317] border border-[#262a33] rounded-md p-4 space-y-4 text-xs">
        <h2 className="text-sm font-medium text-zinc-200">Surveillance & Retention Preferences</h2>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-zinc-400 mb-1">Snapshot Retention (Days)</label>
            <input
              type="number"
              min={1}
              max={365}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
              className="w-full px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            />
          </div>
          <div>
            <label className="block text-zinc-400 mb-1">
              AI Confidence Threshold ({(aiConf * 100).toFixed(0)}%)
            </label>
            <input
              type="range"
              min={0.15}
              max={0.9}
              step={0.05}
              value={aiConf}
              onChange={(e) => setAiConf(Number(e.target.value))}
              className="w-full accent-zinc-300 mt-1.5"
            />
          </div>
          <div>
            <label className="block text-zinc-400 mb-1">Default Live Grid</label>
            <select
              value={gridLayout}
              onChange={(e) => setGridLayout(e.target.value as UserSettings['default_grid_layout'])}
              className="w-full px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
            >
              <option value="1x1">Single Camera (1×1)</option>
              <option value="1x2">2-Camera Grid</option>
              <option value="2x2">4-Camera Grid</option>
              <option value="2x4">8-Camera Grid</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#20242d]">
          <label className="inline-flex items-center gap-2 text-zinc-300">
            <input
              type="checkbox"
              checked={browserNotif}
              onChange={(e) => handleBrowserNotifToggle(e.target.checked)}
              className="accent-emerald-500"
            />
            Enable Browser Push Notifications (Person / Motion / Disconnect)
          </label>

          <div className="flex items-center gap-2">
            {isAdmin && (
              <button
                type="button"
                onClick={onRunCleanup}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-[#181b21] border border-[#262a33] rounded text-zinc-300 hover:text-white"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Purge Expired Snapshots
              </button>
            )}
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-zinc-100 text-zinc-950 font-medium rounded hover:bg-white disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </div>
      </div>

      <div className="bg-[#111317] border border-[#262a33] rounded-md p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-medium text-zinc-200">System Audit Logs</h2>
          <button
            type="button"
            onClick={onRefreshLogs}
            className="flex items-center gap-1.5 px-2.5 py-1 text-xs bg-[#181b21] border border-[#262a33] rounded text-zinc-300 hover:text-white"
          >
            <RefreshCw className="w-3 h-3" />
            Refresh
          </button>
        </div>
        <div className="max-h-72 overflow-y-auto divide-y divide-[#20242d] text-xs font-mono">
          {logs.map((log) => (
            <div key={log.id} className="py-1.5 flex items-start gap-3">
              <span className="text-zinc-500 shrink-0">
                {new Date(log.created_at).toLocaleTimeString()}
              </span>
              <span className="text-emerald-400 shrink-0 w-14">[{log.level}]</span>
              <span className="text-zinc-400 shrink-0 w-20">{log.source}</span>
              <span className="text-zinc-200">{log.message}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
