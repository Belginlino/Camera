import { Lock, Shield } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { api } from '../lib/api';

interface LoginViewProps {
  onSuccess: () => void;
}

export function LoginView({ onSuccess }: LoginViewProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api.login(username.trim(), password);
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#090a0c] flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-[#111317] border border-[#262a33] rounded-md p-6">
        <div className="flex items-center gap-2.5 mb-6">
          <div className="p-2 rounded bg-[#181b21] border border-[#262a33]">
            <Shield className="w-5 h-5 text-emerald-500" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-zinc-100">Sentinel NVR</h1>
            <p className="text-xs text-zinc-400">Hikvision AI Surveillance Console</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1.5">Username</label>
            <input
              type="text"
              required
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-[#090a0c] border border-[#262a33] rounded text-zinc-100 focus:outline-none focus:border-zinc-500"
              placeholder="admin"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1.5">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3 py-2 text-sm bg-[#090a0c] border border-[#262a33] rounded text-zinc-100 focus:outline-none focus:border-zinc-500"
              placeholder="••••••••"
            />
          </div>

          {error && (
            <div className="px-3 py-2 text-xs text-red-400 bg-red-950/30 border border-red-900/50 rounded">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 py-2 px-4 text-sm font-medium bg-zinc-100 text-zinc-950 rounded hover:bg-white disabled:opacity-50 transition-colors"
          >
            <Lock className="w-3.5 h-3.5" />
            {loading ? 'Signing in...' : 'Sign In'}
          </button>
        </form>
      </div>
    </div>
  );
}
