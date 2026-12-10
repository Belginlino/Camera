import {
  Activity,
  BarChart3,
  Bell,
  Camera as CameraIcon,
  Film,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanEye,
  Settings,
  Shield,
  Sliders,
  X,
} from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { LoginView } from './components/LoginView';
import { SetupWizard } from './components/SetupWizard';
import { api, buildWsUrl, getServerUrl, isNativeApp, setServerUrl, setStoredToken } from './lib/api';
import type {
  ActivityPoint,
  AnalyticsSummary,
  Camera,
  DetectionEvent,
  MotionEvent,
  NavSection,
  NotificationItem,
  RecordingSegment,
  StorageUsage,
  SystemLogItem,
  SystemMetrics,
  UserProfile,
  UserSettings,
} from './types/surveillance';
import { AnalyticsView } from './views/AnalyticsView';
import { EventsViews } from './views/EventsViews';
import { LiveCamerasView } from './views/LiveCamerasView';
import { OverviewView } from './views/OverviewView';
import { RecordingsView } from './views/RecordingsView';
import { CameraSettingsView, SystemSettingsView } from './views/SettingsViews';

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: React.ReactNode }> = [
  { id: 'overview', label: 'Overview', icon: <LayoutDashboard className="w-4 h-4" /> },
  { id: 'live', label: 'Live Cameras', icon: <CameraIcon className="w-4 h-4" /> },
  { id: 'ai', label: 'AI Detection', icon: <ScanEye className="w-4 h-4" /> },
  { id: 'motion', label: 'Motion Events', icon: <Activity className="w-4 h-4" /> },
  { id: 'history', label: 'Event History', icon: <History className="w-4 h-4" /> },
  { id: 'recordings', label: 'Recordings', icon: <Film className="w-4 h-4" /> },
  { id: 'analytics', label: 'Analytics', icon: <BarChart3 className="w-4 h-4" /> },
  { id: 'camera-settings', label: 'Camera Settings', icon: <Sliders className="w-4 h-4" /> },
  { id: 'system-settings', label: 'System Settings', icon: <Settings className="w-4 h-4" /> },
];

export function App() {
  const [setupDone, setSetupDone] = useState<boolean>(
    () => Boolean(localStorage.getItem('sentinel_setup_done'))
  );
  const [authed, setAuthed] = useState<boolean>(true);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [section, setSection] = useState<NavSection>('overview');

  const [cameras, setCameras] = useState<Camera[]>([]);
  const [detections, setDetections] = useState<DetectionEvent[]>([]);
  const [motionEvents, setMotionEvents] = useState<MotionEvent[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [activity, setActivity] = useState<ActivityPoint[]>([]);
  const [activityDays, setActivityDays] = useState(7);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [recordings, setRecordings] = useState<RecordingSegment[]>([]);
  const [storage, setStorage] = useState<StorageUsage | null>(null);
  const [logs, setLogs] = useState<SystemLogItem[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [serverInput, setServerInput] = useState(() => getServerUrl() || '192.168.1.3:8000');
  const [needsServerConfig, setNeedsServerConfig] = useState(
    () => isNativeApp() && !getServerUrl()
  );

  const loadAll = useCallback(async () => {
    try {
      const [me, cams, dets, mots, notifs, sum, act, sys, cfg, recs, stor] = await Promise.all([
        api.me(),
        api.getCameras(),
        api.getDetections({ limit: 80 }),
        api.getMotionEvents({ limit: 80 }),
        api.getNotifications(30),
        api.getSummary(),
        api.getActivity(activityDays),
        api.getSystemMetrics(),
        api.getSettings(),
        api.getRecordings(),
        api.getStorageUsage(),
      ]);
      setUser(me);
      setCameras(cams);
      setDetections(dets);
      setMotionEvents(mots);
      setNotifications(notifs);
      setSummary(sum);
      setActivity(act);
      setMetrics(sys);
      setSettings(cfg);
      setRecordings(recs);
      setStorage(stor);
      if (me.role === 'admin' || me.role === 'operator') {
        api.getLogs().then(setLogs).catch(() => {});
      }
    } catch {
      // Handled by unauthorized event listener
    }
  }, [activityDays]);

  useEffect(() => {
    const onUnauthorized = () => {
      setAuthed(false);
      setUser(null);
    };
    window.addEventListener('auth:unauthorized', onUnauthorized);
    return () => window.removeEventListener('auth:unauthorized', onUnauthorized);
  }, []);

  useEffect(() => {
    if (!authed) return;
    loadAll();
    const timer = window.setInterval(() => {
      api.getCameras().then(setCameras).catch(() => {});
      api.getSystemMetrics().then(setMetrics).catch(() => {});
    }, 5000);
    return () => window.clearInterval(timer);
  }, [authed, loadAll]);

  // Real-time event & notification WebSocket with auto-reconnect
  useEffect(() => {
    if (!authed) return;
    let active = true;
    let ws: WebSocket | null = null;
    let retryTimer: number | undefined;

    const connect = () => {
      if (!active) return;
      ws = new WebSocket(buildWsUrl('/ws/events'));
      ws.onmessage = (ev) => {
        if (!active) return;
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === 'ping') return;
          if (msg.type === 'notification') {
            setNotifications((prev) => [msg.data, ...prev].slice(0, 30));
            if (
              settings?.browser_notifications_enabled &&
              'Notification' in window &&
              Notification.permission === 'granted'
            ) {
              new Notification(msg.data.title, { body: msg.data.message });
            }
          } else if (msg.type === 'detection_event' || msg.type === 'motion_event') {
            api.getDetections({ limit: 80 }).then(setDetections).catch(() => {});
            api.getMotionEvents({ limit: 80 }).then(setMotionEvents).catch(() => {});
            api.getSummary().then(setSummary).catch(() => {});
          }
        } catch {
          // Ignore malformed WS payloads
        }
      };
      ws.onclose = () => {
        if (!active) return;
        retryTimer = window.setTimeout(connect, 2500);
      };
      ws.onerror = () => ws?.close();
    };

    connect();
    return () => {
      active = false;
      if (retryTimer) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [authed, settings?.browser_notifications_enabled]);

  if (!setupDone) {
    return (
      <SetupWizard
        onComplete={() => {
          setSetupDone(true);
          loadAll();
        }}
      />
    );
  }

  if (!authed) {
    return <LoginView onSuccess={() => setAuthed(true)} />;
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const isAdmin = user?.role === 'admin';

  return (
    <div className="min-h-screen bg-[#090a0c] text-zinc-100 flex">
      {/* Mobile Drawer Backdrop */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 md:hidden"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Sidebar (Desktop fixed, Mobile slide-over) */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-56 shrink-0 bg-[#111317] border-r border-[#262a33] flex flex-col transform transition-transform duration-150 md:static md:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-[#262a33]">
          <div className="flex items-center gap-2.5">
            <Shield className="w-4 h-4 text-emerald-500" />
            <span className="text-sm font-semibold tracking-tight">Sentinel NVR</span>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="p-1 text-zinc-400 hover:text-white md:hidden"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 p-2.5 space-y-0.5 overflow-y-auto">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setSection(item.id);
                setMobileMenuOpen(false);
              }}
              className={`w-full flex items-center gap-2.5 px-3 py-2 text-xs rounded transition-colors ${
                section === item.id
                  ? 'bg-[#1c2029] text-white font-medium border border-[#2d3340]'
                  : 'text-zinc-400 hover:text-zinc-200 hover:bg-[#161920]'
              }`}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="p-3 border-t border-[#262a33] flex items-center justify-between text-xs">
          <div className="min-w-0">
            <div className="font-medium text-zinc-200 truncate">{user?.username || 'user'}</div>
            <div className="text-[11px] text-zinc-500 uppercase">{user?.role || 'viewer'}</div>
          </div>
          <button
            type="button"
            title="Sign out"
            onClick={() => {
              setStoredToken(null);
              setAuthed(false);
            }}
            className="p-1.5 rounded text-zinc-400 hover:text-white hover:bg-[#181b21]"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 px-4 md:px-5 bg-[#111317] border-b border-[#262a33] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="p-1.5 rounded bg-[#181b21] border border-[#262a33] text-zinc-300 hover:text-white md:hidden"
              aria-label="Open menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <h1 className="text-sm font-medium text-zinc-200">
              {NAV_ITEMS.find((i) => i.id === section)?.label}
            </h1>
          </div>

          <div className="relative flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setSetupDone(false)}
              className="px-2 py-1 text-xs rounded bg-[#181b21] border border-[#262a33] text-zinc-300 hover:text-white"
            >
              Setup
            </button>
            <span className="text-xs text-zinc-500 hidden sm:inline">
              DVR 192.168.1.100 · {cameras.filter((c) => c.status === 'connected').length}/
              {cameras.length} online
            </span>

            <button
              type="button"
              onClick={() => setNotifOpen((o) => !o)}
              className="relative p-1.5 rounded bg-[#181b21] border border-[#262a33] text-zinc-300 hover:text-white"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 px-1 min-w-[16px] h-4 text-[10px] leading-4 text-center bg-red-600 text-white rounded-full">
                  {unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 top-11 w-80 bg-[#111317] border border-[#2a2f3a] rounded-md shadow-xl z-40 overflow-hidden">
                <div className="flex items-center justify-between px-3 py-2 border-b border-[#262a33] bg-[#161920] text-xs">
                  <span className="font-medium text-zinc-200">Notifications</span>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.markAllNotificationsRead();
                      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
                    }}
                    className="text-zinc-400 hover:text-white"
                  >
                    Mark all read
                  </button>
                </div>
                <div className="max-h-72 overflow-y-auto divide-y divide-[#20242d]">
                  {notifications.map((n) => (
                    <div key={n.id} className="px-3 py-2 text-xs">
                      <div className="font-medium text-zinc-200">{n.title}</div>
                      <div className="text-zinc-400 mt-0.5">{n.message}</div>
                    </div>
                  ))}
                  {notifications.length === 0 && (
                    <div className="px-3 py-6 text-center text-xs text-zinc-500">
                      No notifications
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-3 sm:p-5 overflow-y-auto">
          {(needsServerConfig || isNativeApp()) && (
            <div className="mb-4 bg-[#111317] border border-[#262a33] rounded-md p-3 flex flex-wrap items-center gap-2 text-xs">
              <span className="text-zinc-400 font-medium">PC Server:</span>
              <input
                value={serverInput}
                onChange={(e) => setServerInput(e.target.value)}
                placeholder="192.168.1.3:8000"
                className="flex-1 min-w-[160px] px-2.5 py-1.5 bg-[#090a0c] border border-[#262a33] rounded text-zinc-200"
              />
              <button
                type="button"
                onClick={() => {
                  setServerUrl(serverInput);
                  setNeedsServerConfig(false);
                  loadAll();
                }}
                className="px-3 py-1.5 bg-zinc-100 text-zinc-950 font-medium rounded hover:bg-white"
              >
                Connect
              </button>
            </div>
          )}
          {section === 'overview' && (
            <OverviewView
              cameras={cameras}
              summary={summary}
              metrics={metrics}
              detections={detections}
              motionEvents={motionEvents}
              onNavigateLive={() => setSection('live')}
            />
          )}
          {section === 'live' && (
            <LiveCamerasView
              cameras={cameras}
              defaultLayout={
                window.innerWidth < 768 ? '1x1' : settings?.default_grid_layout || '2x4'
              }
              onReconnect={async (id) => {
                await api.reconnectCamera(id);
                api.getCameras().then(setCameras).catch(() => {});
              }}
              onRefresh={() => api.getCameras().then(setCameras).catch(() => {})}
            />
          )}
          {(section === 'ai' || section === 'motion' || section === 'history') && (
            <EventsViews
              mode={section === 'ai' ? 'ai' : section === 'motion' ? 'motion' : 'history'}
              cameras={cameras}
              detections={detections}
              motionEvents={motionEvents}
              isAdmin={isAdmin}
              onDeleteEvent={async (kind, id) => {
                await api.deleteEvent(kind, id);
                loadAll();
              }}
            />
          )}
          {section === 'recordings' && (
            <RecordingsView cameras={cameras} recordings={recordings} storage={storage} />
          )}
          {section === 'analytics' && (
            <AnalyticsView
              summary={summary}
              activity={activity}
              days={activityDays}
              onDaysChange={(d) => setActivityDays(d)}
            />
          )}
          {section === 'camera-settings' && (
            <CameraSettingsView
              cameras={cameras}
              isAdmin={isAdmin}
              onUpdateCamera={async (id, patch) => {
                await api.updateCamera(id, patch);
                await loadAll();
              }}
              onDiscover={async () => {
                await api.discoverCameras();
                await loadAll();
              }}
            />
          )}
          {section === 'system-settings' && (
            <SystemSettingsView
              settings={settings}
              logs={logs}
              isAdmin={isAdmin}
              onSaveSettings={async (patch) => {
                const updated = await api.updateSettings(patch);
                setSettings(updated);
              }}
              onRunCleanup={async () => {
                await api.runCleanup();
                api.getLogs().then(setLogs).catch(() => {});
              }}
              onRefreshLogs={() => api.getLogs().then(setLogs).catch(() => {})}
            />
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
