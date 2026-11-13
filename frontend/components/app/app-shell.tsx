"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  ArrowUp,
  ArrowUpRight,
  BadgeCheck,
  Bell,
  BriefcaseBusiness,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  ChevronLeft,
  CircleHelp,
  FileBarChart,
  FileText,
  FolderKanban,
  Gauge,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings2,
  Shield,
  Sparkles,
  Target,
  Users,
  Workflow,
  X,
} from "lucide-react";
import { clearDemoSession } from "@/lib/auth";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  apiMode,
  apiRequest,
  restoreBackendSession,
  setAccessToken,
} from "@/lib/api";
import { useUiStore, type AppRole } from "@/lib/store";

const groups = [
  {
    title: "WORKSPACE",
    items: [
      { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
      { href: "/resume", label: "Resume", icon: FileText },
      { href: "/profile", label: "Profile", icon: Users },
      { href: "/jobs", label: "Live jobs", icon: BriefcaseBusiness },
      { href: "/analyzer", label: "JD analyzer", icon: Search },
      { href: "/gaps", label: "Skill gaps", icon: Target },
      { href: "/workspace", label: "Agent workspace", icon: Workflow },
    ],
  },
  {
    title: "GROWTH",
    items: [
      { href: "/roles", label: "Role matcher", icon: Gauge },
      { href: "/strategy", label: "Career strategy", icon: Target },
      { href: "/simulator", label: "What-if", icon: Activity },
      { href: "/assessment", label: "Assessment", icon: Check },
      { href: "/roadmap", label: "Roadmap", icon: GraduationCap },
      { href: "/resources", label: "Resources", icon: FileText },
      { href: "/projects", label: "Projects", icon: FolderKanban },
      { href: "/portfolio", label: "Portfolio intel", icon: Workflow },
      { href: "/market", label: "Market intel", icon: ChartNoAxesCombined },
    ],
  },
  {
    title: "TRACK",
    items: [
      { href: "/evidence", label: "Evidence graph", icon: Workflow },
      { href: "/reports", label: "Reports", icon: FileBarChart },
      { href: "/passport", label: "Skill passport", icon: BadgeCheck },
      { href: "/copilot", label: "Copilot", icon: Sparkles },
      { href: "/outcomes", label: "Outcomes", icon: Target },
      { href: "/integrations", label: "Integrations", icon: Settings2 },
      { href: "/settings", label: "Settings", icon: Settings2 },
    ],
  },
];
const recruiterItem = { href: "/recruiter", label: "Recruiter", icon: BriefcaseBusiness };
const adminItem = { href: "/admin", label: "Admin console", icon: Shield };
const institutionalItem = { href: "/institutional", label: "Institutional workspace", icon: GraduationCap };
const allItems = [
  ...groups.flatMap((group) => group.items),
  institutionalItem,
  recruiterItem,
  adminItem,
];
const titleMap: Record<string, string> = {
  dashboard: "Overview",
  resume: "Resume ingestion",
  profile: "Profile & skills",
  jobs: "Live jobs",
  compare: "Compare roles",
  analyzer: "Job description analyzer",
  gaps: "Skill gap matrix",
  workspace: "Agent workspace",
  roles: "Career role matcher",
  simulator: "What-if simulator",
  assessment: "Skill assessment",
  roadmap: "Learning roadmap",
  projects: "Portfolio projects",
  market: "Market intelligence",
  reports: "Reports",
  passport: "Skill passport",
  copilot: "Grounded copilot",
  outcomes: "Your outcomes",
  evidence: "Evidence graph",
  strategy: "Career strategy",
  resources: "Learning resources",
  portfolio: "Portfolio intelligence",
  integrations: "Integrations & webhooks",
  settings: "Settings",
  institutional: "Institutional workspace",
  recruiter: "Recruiter workspace",
  admin: "Admin console",
  "403": "Access denied",
  "500": "Something went wrong",
  docs: "API & demo notes",
};

type NotificationItem = {
  id: string;
  category?: string;
  notification_type?: string;
  title: string;
  message?: string;
  body?: string;
  action_url?: string | null;
  metadata?: { href?: string } | null;
  is_read: boolean;
  created_at?: string | null;
};

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const storedRole = useUiStore((state) => state.role);
  const setStoredRole = useUiStore((state) => state.setRole);
  const role: AppRole = storedRole ?? "candidate";
  const [sessionReady, setSessionReady] = useState(apiMode === "mock");
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchValue, setSearchValue] = useState("");
  const [notifications, setNotifications] = useState(false);
  const [notifItems, setNotifItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifLoading, setNotifLoading] = useState(false);
  const [notifError, setNotifError] = useState("");
  const [profileMenu, setProfileMenu] = useState(false);

  const loadUnreadCount = useCallback(async () => {
    try {
      const res = await apiRequest<{ unread_count?: number }>(
        "/notifications/unread-count",
      );
      setUnreadCount(Number(res?.unread_count ?? 0));
    } catch {
      // Keep quiet on background unread polling; drawer shows explicit error.
    }
  }, []);

  const loadNotifications = useCallback(async () => {
    setNotifLoading(true);
    setNotifError("");
    try {
      const res = await apiRequest<{
        notifications?: NotificationItem[];
        unread_count?: number;
      }>("/notifications?limit=12");
      setNotifItems(Array.isArray(res?.notifications) ? res.notifications : []);
      setUnreadCount(
        typeof res?.unread_count === "number"
          ? res.unread_count
          : (res?.notifications?.filter((n) => !n.is_read).length ?? 0),
      );
    } catch (err) {
      setNotifError(
        err instanceof Error ? err.message : "Unable to load notifications.",
      );
    } finally {
      setNotifLoading(false);
    }
  }, []);

  const markNotificationRead = async (id: string) => {
    try {
      await apiRequest(`/notifications/${encodeURIComponent(id)}/read`, {
        method: "PATCH",
      });
      setNotifItems((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)),
      );
      setUnreadCount((c) => Math.max(0, c - 1));
    } catch {
      // Surface toast via apiRequest
    }
  };

  const markAllNotificationsRead = async () => {
    try {
      await apiRequest("/notifications/read-all", { method: "POST" });
      setNotifItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch {
      // Surface toast via apiRequest
    }
  };

  useEffect(() => {
    if (!sessionReady) return;
    void loadUnreadCount();
  }, [sessionReady, loadUnreadCount]);

  useEffect(() => {
    if (notifications && sessionReady) {
      void loadNotifications();
    }
  }, [notifications, sessionReady, loadNotifications]);
  useEffect(() => {
    if (apiMode === "mock") {
      const match = document.cookie.match(
        /(?:^|; )skillora-demo=(admin|candidate)/,
      );
      setStoredRole(
        match?.[1] === "admin" ? "admin" : match ? "candidate" : null,
      );
      setSessionReady(true);
      return;
    }
    if (useUiStore.getState().role) {
      setSessionReady(true);
      return;
    }
    let active = true;
    setSessionReady(false);
    void restoreBackendSession().then((restored) => {
      if (!active) return;
      if (restored) {
        if (!useUiStore.getState().role) setStoredRole("candidate");
        setSessionReady(true);
      } else {
        router.replace(`/signin?next=${encodeURIComponent(pathname)}`);
      }
    });
    return () => {
      active = false;
    };
  }, [pathname, router, setStoredRole]);
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen((value) => !value);
      }
      if (event.key === "Escape") setSearchOpen(false);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const pathParts = pathname.split("/").filter(Boolean);
  const root = pathParts[0] ?? "dashboard";
  const sub = pathParts[1];
  const pageTitle =
    root === "jobs" && sub === "compare"
      ? "Compare roles"
      : (titleMap[sub ?? root] ?? "Skillora workspace");
  const filtered = useMemo(
    () =>
      allItems.filter(
        (item) =>
          (role === "admin" || item.href !== "/admin") &&
          (role === "recruiter" || role === "admin" || item.href !== "/recruiter") &&
          item.label.toLowerCase().includes(searchValue.toLowerCase()),
      ),
    [role, searchValue],
  );
  const logout = async () => {
    if (apiMode === "live") {
      try {
        await apiRequest("/auth/logout", { method: "POST" });
      } catch {
        // The API adapter already surfaced a visible error toast; clear locally.
      }
    }
    clearDemoSession();
    setAccessToken(undefined);
    setStoredRole(null);
    router.replace("/signin");
  };
  return (
    <div className={`app-shell ${collapsed ? "sidebar-collapsed" : ""}`}>
      <aside
        className={`app-sidebar ${mobileOpen ? "mobile-open" : ""}`}
        aria-label="Product navigation"
      >
        <div className="sidebar-brand">
          <Link href="/dashboard">
            <Image src="/brand/logo.svg" alt="" width={36} height={36} />
            <span>
              SKILLORA<small>CAREER INTELLIGENCE</small>
            </span>
          </Link>
          <button
            className="sidebar-collapse"
            onClick={() => setCollapsed(!collapsed)}
            type="button"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <ChevronLeft size={16} />
          </button>
          <button
            className="sidebar-mobile-close"
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={19} />
          </button>
        </div>
        <div className="workspace-switch">
          <span className="workspace-glyph">S</span>
          <span>
            {apiMode === "mock" ? "Personal workspace" : "Workspace"}
            <small>
              {apiMode === "mock" ? "DEMO TENANT" : "LIVE SESSION"} ·{" "}
              {role.toUpperCase()}
            </small>
          </span>
          <ChevronDown size={13} />
        </div>
        <nav className="sidebar-nav">
          {groups.map((group) => (
            <div className="nav-group" key={group.title}>
              <span className="nav-group-title">{group.title}</span>
              {group.items
                .filter((item) => role === "admin" || item.href !== "/admin")
                .map((item) => {
                  const Icon = item.icon;
                  const active =
                    pathname === item.href ||
                    (item.href !== "/dashboard" &&
                      pathname.startsWith(`${item.href}/`));
                  return (
                    <Link
                      className={`sidebar-link ${active ? "is-active" : ""}`}
                      href={item.href}
                      key={item.href}
                      onClick={() => setMobileOpen(false)}
                    >
                      <Icon size={17} strokeWidth={1.8} />
                      <span>{item.label}</span>
                      {item.href === "/workspace" && (
                        <i className="sidebar-live-dot" />
                      )}
                    </Link>
                  );
                })}
            </div>
          ))}
          <div className="nav-group">
            <span className="nav-group-title">INSTITUTION</span>
            <Link
              href={institutionalItem.href}
              className={`sidebar-link ${pathname.startsWith("/institutional") ? "is-active" : ""}`}
              onClick={() => setMobileOpen(false)}
            >
              <GraduationCap size={17} />
              <span>Institutional</span>
            </Link>
          </div>
          {(role === "recruiter" || role === "admin") && (
            <div className="nav-group">
              <span className="nav-group-title">RECRUITER</span>
              <Link
                href={recruiterItem.href}
                className={`sidebar-link ${pathname.startsWith("/recruiter") ? "is-active" : ""}`}
                onClick={() => setMobileOpen(false)}
              >
                <BriefcaseBusiness size={17} />
                <span>Recruiter workspace</span>
              </Link>
            </div>
          )}
          {role === "admin" && (
            <div className="nav-group">
              <span className="nav-group-title">ADMIN</span>
              <Link
                href={adminItem.href}
                className={`sidebar-link ${pathname.startsWith("/admin") ? "is-active" : ""}`}
                onClick={() => setMobileOpen(false)}
              >
                <Shield size={17} />
                <span>Admin console</span>
              </Link>
            </div>
          )}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-status">
            <span className="status-pulse" />
            <span>
              {apiMode === "mock" ? "MOCK MODE" : "LIVE API"}{" "}
              <small>
                {apiMode === "mock" ? "ILLUSTRATIVE DATA" : "BACKEND-MANAGED"}
              </small>
            </span>
            <span className="status-chip">
              {apiMode === "mock" ? "DEMO" : "API"}
            </span>
          </div>
          <Link className="sidebar-help" href="/docs">
            <CircleHelp size={16} />
            <span>Demo guide</span>
            <ArrowUpRight size={13} />
          </Link>
          <div className="sidebar-profile">
            <span className="avatar">
              {role === "admin" ? "AD" : apiMode === "mock" ? "AM" : "YO"}
            </span>
            <span>
              <strong>
                {role === "admin"
                  ? apiMode === "mock"
                    ? "Skillora admin"
                    : "Administrator"
                  : apiMode === "mock"
                    ? "Alex Morgan"
                    : "Signed-in user"}
              </strong>
              <small>
                {role.toUpperCase()} ·{" "}
                {apiMode === "mock" ? "SAMPLE USER" : "SIGNED-IN USER"}
              </small>
            </span>
            <button
              type="button"
              title="Sign out"
              onClick={() => void logout()}
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>
      <div className="app-main">
        <header className="app-topbar">
          <button
            className="mobile-nav-button"
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={19} />
          </button>
          <div className="breadcrumbs">
            <span>SKILLORA</span>
            <b>/</b>
            <strong>{pageTitle}</strong>
            {sub && sub !== "compare" && (
              <>
                <b>/</b>
                <span>{sub}</span>
              </>
            )}
          </div>
          <div className="topbar-actions">
            <button
              type="button"
              className="global-search"
              onClick={() => setSearchOpen(true)}
            >
              <Search size={15} />
              <span>Search anything…</span>
              <kbd>⌘ K</kbd>
            </button>
            <div className="topbar-popover-wrap">
              <button
                type="button"
                className={`icon-button ${unreadCount > 0 ? "has-notice" : ""}`}
                onClick={() => {
                  setNotifications(!notifications);
                  setProfileMenu(false);
                }}
                aria-label={`Notifications (${unreadCount} unread)`}
              >
                <Bell size={17} />
                {unreadCount > 0 && <i />}
              </button>
              {notifications && (
                <GlassEffect className="topbar-popover notification-popover">
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "0.75rem",
                    }}
                  >
                    <span className="eyebrow">
                      NOTIFICATIONS · {unreadCount} UNREAD
                    </span>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        className="text-link"
                        onClick={() => void markAllNotificationsRead()}
                        style={{ fontSize: "0.75rem" }}
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  {notifLoading ? (
                    <small>Loading notifications…</small>
                  ) : notifError ? (
                    <small className="inline-error">{notifError}</small>
                  ) : notifItems.length === 0 ? (
                    <>
                      <strong>You are all caught up.</strong>
                      <small>
                        Events appear here when resumes parse, analyses finish,
                        roadmaps generate, or outcome reminders come due.
                      </small>
                    </>
                  ) : (
                    <div
                      style={{
                        display: "flex",
                        flexDirection: "column",
                        gap: "0.6rem",
                        maxHeight: "280px",
                        overflowY: "auto",
                      }}
                    >
                      {notifItems.map((item) => (
                        <div
                          key={item.id}
                          style={{
                            padding: "0.55rem 0.65rem",
                            borderRadius: "10px",
                            border: "1px solid rgba(255,255,255,0.08)",
                            background: item.is_read
                              ? "rgba(255,255,255,0.02)"
                              : "rgba(46,91,255,0.12)",
                          }}
                        >
                          <div
                            style={{
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "flex-start",
                              gap: "0.5rem",
                            }}
                          >
                            <strong style={{ fontSize: "0.84rem" }}>
                              {item.title}
                            </strong>
                            {!item.is_read && (
                              <button
                                type="button"
                                className="text-link"
                                onClick={() => void markNotificationRead(item.id)}
                                style={{ fontSize: "0.72rem", whiteSpace: "nowrap" }}
                              >
                                Mark read
                              </button>
                            )}
                          </div>
                          <small style={{ display: "block", opacity: 0.85 }}>
                            {item.message ?? item.body}
                          </small>
                          {(item.metadata?.href ?? item.action_url) && (
                            <Link
                              href={(item.metadata?.href ?? item.action_url)!}
                              onClick={() => {
                                if (!item.is_read) {
                                  void markNotificationRead(item.id);
                                }
                                setNotifications(false);
                              }}
                              style={{ fontSize: "0.75rem", marginTop: "0.25rem", display: "inline-flex", alignItems: "center", gap: "0.2rem" }}
                            >
                              Open <ArrowUpRight size={12} />
                            </Link>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                  <Link
                    href="/outcomes"
                    onClick={() => setNotifications(false)}
                  >
                    View outcomes <ArrowUpRight size={13} />
                  </Link>
                </GlassEffect>
              )}
            </div>
            <div className="topbar-popover-wrap">
              <button
                type="button"
                className="profile-button"
                onClick={() => {
                  setProfileMenu(!profileMenu);
                  setNotifications(false);
                }}
              >
                <span className="avatar small">
                  {role === "admin" ? "AD" : apiMode === "mock" ? "AM" : "YO"}
                </span>
                <span>
                  {role === "admin"
                    ? "Admin"
                    : apiMode === "mock"
                      ? "Alex Morgan"
                      : "Account"}
                </span>
                <ChevronDown size={13} />
              </button>
              {profileMenu && (
                <GlassEffect className="topbar-popover user-popover">
                  <span className="eyebrow">
                    {role.toUpperCase()} ·{" "}
                    {apiMode === "mock" ? "DEMO SESSION" : "LIVE SESSION"}
                  </span>
                  <Link href="/settings">
                    Account settings <Settings2 size={13} />
                  </Link>
                  <button type="button" onClick={() => void logout()}>
                    Sign out <LogOut size={13} />
                  </button>
                </GlassEffect>
              )}
            </div>
          </div>
        </header>
        <main className="app-content" id="main-content">
          {sessionReady ? (
            children
          ) : (
            <div className="live-session-loading" role="status">
              <span className="eyebrow">CHECKING API SESSION</span>
              <p>Restoring your secure backend session…</p>
            </div>
          )}
        </main>
        <footer className="app-footer">
          <span>SKILLORA · CAREER INTELLIGENCE</span>
          <span>COMPATIBILITY INDICATOR, NOT A HIRING PROBABILITY.</span>
          <span>{apiMode === "mock" ? "SAMPLE DATA" : "API DATA"}</span>
        </footer>
      </div>
      {mobileOpen && (
        <button
          className="sidebar-scrim"
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation overlay"
        />
      )}
      {searchOpen && (
        <div className="command-scrim" onClick={() => setSearchOpen(false)}>
          <GlassEffect
            className="command-panel"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="command-search">
              <Search size={18} />
              <input
                autoFocus
                value={searchValue}
                onChange={(event) => setSearchValue(event.target.value)}
                placeholder="Search pages…"
              />
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                aria-label="Close search"
              >
                <kbd>ESC</kbd>
              </button>
            </div>
            <span className="nav-group-title">NAVIGATE</span>
            {filtered.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  href={item.href}
                  className="command-item"
                  key={item.href}
                  onClick={() => setSearchOpen(false)}
                >
                  <Icon size={16} />
                  <span>{item.label}</span>
                  <ArrowUpRight size={13} />
                </Link>
              );
            })}
            {filtered.length === 0 && (
              <p className="empty-search">No matching pages.</p>
            )}
            <div className="command-footer">
              <span>
                <ArrowUp size={12} /> MOVE
              </span>
              <span>ENTER OPEN</span>
              <span>ESC CLOSE</span>
            </div>
          </GlassEffect>
        </div>
      )}
    </div>
  );
}
