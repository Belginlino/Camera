import { Camera, CheckCircle2, Search, Server, Shield } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { api, getServerUrl, setServerUrl } from '../lib/api';

interface SetupWizardProps {
  onComplete: () => void;
}

export function SetupWizard({ onComplete }: SetupWizardProps) {
  const [serverInput, setServerInput] = useState(
    () => getServerUrl() || (window.location.hostname === 'localhost' ? '' : 'http://192.168.1.3:8000')
  );
  const [brand, setBrand] = useState('hikvision');
  const [modelName, setModelName] = useState('iDS-7208HQHI-M1/FA');
  const [ip, setIp] = useState('192.168.1.100');
  const [port, setPort] = useState(554);
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');

  const [scanning, setScanning] = useState(false);
  const [foundDevices, setFoundDevices] = useState<
    Array<{ ip: string; rtsp_port: number; brand_hint: string }>
  >([]);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const formatConnectionError = (err: unknown): string => {
    const raw = err instanceof Error ? err.message : 'Connection failed.';
    const target = serverInput.trim();
    if (window.location.protocol === 'https:' && /^http:\/\//i.test(target)) {
      return `Blocked by browser (Mixed Content): This HTTPS site cannot connect to an HTTP address (${target}). Use an HTTPS tunnel URL (e.g. Tailscale HTTPS / Cloudflare Tunnel), or open ${target} directly.`;
    }
    if (raw.toLowerCase().includes('failed to fetch')) {
      return `Cannot reach NVR Backend at ${target || window.location.origin}. Ensure Sentinel NVR is running on your PC, port 8000 is open in Windows Firewall, and you are on the same Wi-Fi/VPN.`;
    }
    return raw;
  };

  const handleScan = async () => {
    setError(null);
    setScanning(true);
    try {
      if (serverInput.trim()) setServerUrl(serverInput);
      const devices = await api.scanNetwork();
      setFoundDevices(devices);
      if (devices.length === 0) {
        setError('No RTSP devices found on port 554. Enter your camera IP manually.');
      }
    } catch (err) {
      setError(formatConnectionError(err));
    } finally {
      setScanning(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setConnecting(true);
    try {
      if (serverInput.trim()) {
        setServerUrl(serverInput);
      }
      await api.saveDvrConfig({
        brand,
        ip: ip.trim(),
        rtsp_port: port,
        username: username.trim(),
        password,
      });
      localStorage.setItem('sentinel_setup_done', '1');
      localStorage.setItem('sentinel_camera_model', modelName.trim());
      onComplete();
    } catch (err) {
      setError(formatConnectionError(err));
    } finally {
      setConnecting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#090a0c] text-zinc-100 flex items-center justify-center p-4">
      <div className="w-full max-w-lg bg-[#111317] border border-[#262a33] rounded-md p-5 sm:p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-[#262a33] pb-4">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded bg-[#181b21] border border-[#262a33]">
              <Shield className="w-5 h-5 text-emerald-500" />
            </div>
            <div>
              <h1 className="text-base font-semibold text-zinc-100">Sentinel NVR Setup</h1>
              <p className="text-xs text-zinc-400">
                Connect your CCTV camera or DVR to start AI monitoring
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              localStorage.setItem('sentinel_setup_done', '1');
              onComplete();
            }}
            className="text-xs text-zinc-400 hover:text-zinc-200"
          >
            Skip
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 text-xs">
          {/* Step 1: NVR Backend Gateway */}
          <div className="bg-[#161920] border border-[#262a33] rounded p-3 space-y-2">
            <label className="flex items-center gap-1.5 font-medium text-zinc-200">
              <Server className="w-3.5 h-3.5 text-emerald-500" />
              NVR Backend / PC Gateway URL
            </label>
            <input
              type="text"
              value={serverInput}
              onChange={(e) => setServerInput(e.target.value)}
              placeholder="http://192.168.1.3:8000 (or Tailscale URL)"
              className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100 focus:outline-none focus:border-zinc-500"
            />
            <p className="text-[11px] text-zinc-500">
              Leave blank if running locally on the same PC, or enter your Sentinel PC LAN/Tailscale URL.
            </p>
          </div>

          {/* Step 2: Camera Brand & Model */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-zinc-400 mb-1">Camera / DVR Brand</label>
              <select
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100"
              >
                <option value="hikvision">Hikvision DVR / NVR</option>
                <option value="ezviz">EZVIZ (Standard / 360°)</option>
                <option value="dahua">Dahua DVR / NVR</option>
                <option value="tapo">TP-Link Tapo</option>
                <option value="reolink">Reolink</option>
                <option value="generic">Generic ONVIF / RTSP</option>
              </select>
            </div>
            <div>
              <label className="block text-zinc-400 mb-1">Camera / DVR Model</label>
              <input
                type="text"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                placeholder="e.g. iDS-7208HQHI-M1/FA"
                className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100"
              />
            </div>
          </div>

          {/* Step 3: Camera IP & Port + Auto-Detect */}
          <div className="space-y-2">
            <div className="grid grid-cols-3 gap-3">
              <div className="col-span-2">
                <label className="block text-zinc-400 mb-1">Camera / DVR IP Address</label>
                <input
                  type="text"
                  required
                  value={ip}
                  onChange={(e) => setIp(e.target.value)}
                  placeholder="192.168.1.100"
                  className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100"
                />
              </div>
              <div>
                <label className="block text-zinc-400 mb-1">RTSP Port</label>
                <input
                  type="number"
                  required
                  value={port}
                  onChange={(e) => setPort(Number(e.target.value))}
                  className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100"
                />
              </div>
            </div>

            <button
              type="button"
              disabled={scanning}
              onClick={handleScan}
              className="w-full flex items-center justify-center gap-1.5 py-2 px-3 bg-[#181b21] border border-[#262a33] rounded text-zinc-200 hover:text-white disabled:opacity-50"
            >
              <Search className="w-3.5 h-3.5" />
              {scanning ? 'Scanning Local Network...' : 'Auto-Detect Cameras on Wi-Fi / LAN'}
            </button>

            {foundDevices.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {foundDevices.map((dev) => (
                  <button
                    key={dev.ip}
                    type="button"
                    onClick={() => {
                      setIp(dev.ip);
                      setPort(dev.rtsp_port);
                      if (dev.brand_hint !== 'generic') setBrand(dev.brand_hint);
                    }}
                    className="flex items-center gap-1 px-2.5 py-1 rounded bg-[#181b21] border border-emerald-800/60 text-emerald-400 hover:text-white"
                  >
                    <Camera className="w-3 h-3" />
                    {dev.ip} ({dev.brand_hint})
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Step 4: RTSP Credentials */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-zinc-400 mb-1">RTSP Username</label>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="admin"
                className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100"
              />
            </div>
            <div>
              <label className="block text-zinc-400 mb-1">RTSP Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Camera / DVR password"
                className="w-full px-3 py-2 bg-[#090a0c] border border-[#262a33] rounded text-zinc-100"
              />
            </div>
          </div>

          {error && (
            <div className="px-3 py-2 text-xs text-red-400 bg-red-950/30 border border-red-900/50 rounded">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={connecting}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 text-sm font-medium bg-zinc-100 text-zinc-950 rounded hover:bg-white disabled:opacity-50"
          >
            <CheckCircle2 className="w-4 h-4" />
            {connecting ? 'Connecting Camera...' : 'Connect & Open Dashboard'}
          </button>
        </form>
      </div>
    </div>
  );
}
