import { useState, useEffect } from 'react';
import Dashboard from './components/Dashboard';
import DashboardErrorBoundary from './components/DashboardErrorBoundary';
import LandingPage from './components/LandingPage';
import RegisterPage from './components/RegisterPage';
import { clearStaleSupabaseKeys, ensureSupabaseAuthReady, supabase } from './lib/supabase';
import type { User } from '@supabase/supabase-js';

const GUEST_MODE_KEY = 'startuplens_guest_mode';
const HISTORY_KEY = 'startuplens_history';

function getGuestModeMarker(): boolean {
  try { return sessionStorage.getItem(GUEST_MODE_KEY) === 'true'; } catch { return false; }
}

function clearGuestModeMarker(): void {
  try { sessionStorage.removeItem(GUEST_MODE_KEY); } catch { /* Storage may be unavailable. */ }
}

async function migrateGuestAnalyses(userId: string, stored: any[] | null): Promise<void> {
  if (stored === null) return;
  const guestItems = stored.filter((item) => item && (item.user_id === 'guest' || !item.user_id));
  if (guestItems.length === 0) {
    clearGuestModeMarker();
    return;
  }

  const rows = guestItems.map((item) => ({
    user_id: userId,
    title: item.title || String(item.idea || 'Saved analysis').trim().slice(0, 35),
    idea: item.idea,
    industry: item.industry,
    geographic_market: item.geographic_market || 'Global',
    data: item.data || {},
    ...(item.created_at ? { created_at: item.created_at } : {}),
    ...(typeof item.pinned === 'boolean' ? { pinned: item.pinned } : {}),
  }));
  const { error } = await supabase.from('analyses').insert(rows);
  if (error) {
    console.error('Guest analysis migration failed; local guest history was preserved.');
    return;
  }

  const guestIds = new Set(guestItems.map((item) => item.id).filter(Boolean));
  const remaining = stored.filter((item) => !guestIds.has(item?.id) && !(item?.user_id === 'guest' || !item?.user_id));
  try {
    if (remaining.length > 0) localStorage.setItem(HISTORY_KEY, JSON.stringify(remaining));
    else localStorage.removeItem(HISTORY_KEY);
    clearGuestModeMarker();
  } catch {
    console.error('Guest analyses were imported, but local history cleanup failed.');
  }
  window.dispatchEvent(new Event('startuplens-history-migrated'));
}

function App() {
  const [view, setView] = useState<'landing' | 'register' | 'dashboard'>('landing');
  const [user, setUser] = useState<User | null>(null);
  const [isGuest, setIsGuest] = useState(false);
  const [openSignInOnLanding, setOpenSignInOnLanding] = useState(false);

  useEffect(() => {
    let active = true;
    let subscription: { unsubscribe: () => void } | undefined;

    const initializeAuth = async () => {
      const authReady = await ensureSupabaseAuthReady();
      if (!active) return;
      if (!authReady) {
        setUser(null);
        return;
      }

      const authListener = supabase.auth.onAuthStateChange((event, session) => {
        if (!active) return;
        setUser(session?.user ?? null);
        if (session?.user) {
          if (event === 'SIGNED_IN' && (isGuest || getGuestModeMarker())) {
            const signedInUserId = session.user.id;
            let guestSnapshot: any[] | null = [];
            try {
              const saved = JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]');
              if (Array.isArray(saved)) guestSnapshot = saved.filter((item) => item && (item.user_id === 'guest' || !item.user_id));
            } catch {
              // Preserve the original local data if parsing fails.
              guestSnapshot = null;
            }
            // Defer Supabase calls until after the auth callback releases its internal lock.
            window.setTimeout(() => { void migrateGuestAnalyses(signedInUserId, guestSnapshot); }, 0);
          }
          setIsGuest(false);
          setView('dashboard');
        } else if (!isGuest) {
          setView('landing');
        }
      });
      subscription = authListener.data.subscription;

      try {
        const { data: { session }, error } = await supabase.auth.getSession();
        if (!active) return;
        if (error) {
          clearStaleSupabaseKeys();
          setUser(null);
          return;
        }
        if (!active) return;
        setUser(session?.user ?? null);
        if (session?.user) setView('dashboard');
      } catch {
        if (!active) return;
        clearStaleSupabaseKeys();
        setUser(null);
      }
    };

    void initializeAuth().catch(() => {
      if (!active) return;
      clearStaleSupabaseKeys();
      setUser(null);
    });
    return () => {
      active = false;
      subscription?.unsubscribe();
    };
  }, [isGuest]);

  const handleBack = (target?: string) => {
    setView('landing');
    if (target) {
      setTimeout(() => {
        const el = document.getElementById(target);
        if (el) {
          el.scrollIntoView({ behavior: 'smooth' });
        }
      }, 100);
    }
  };

  const handleStartAsGuest = () => {
    try { sessionStorage.setItem(GUEST_MODE_KEY, 'true'); } catch { /* Guest access must not depend on storage. */ }
    setIsGuest(true);
    setView('dashboard');
  };

  const handleSignInFromRegister = () => {
    setOpenSignInOnLanding(true);
    setView('landing');
  };

  const handleLogout = async () => {
    await supabase.auth.signOut();
    clearGuestModeMarker();
    setIsGuest(false);
    setUser(null);
    setView('landing');
  };

  return (
    <>
      {view !== 'dashboard' ? (
        <>
          <LandingPage
            onStart={() => setView('dashboard')}
            onStartAsGuest={handleStartAsGuest}
            onRegister={() => setView('register')}
            openSignInRequest={openSignInOnLanding}
            onSignInRequestHandled={() => setOpenSignInOnLanding(false)}
            user={user}
          />
          {view === 'register' && (
            <RegisterPage
              onBack={() => setView('landing')}
              onSignIn={handleSignInFromRegister}
              onStartAsGuest={handleStartAsGuest}
            />
          )}
        </>
      ) : (
        <DashboardErrorBoundary onBack={handleBack}>
          <Dashboard
            onBack={handleBack}
            user={user}
            isGuest={isGuest}
            onLogout={handleLogout}
          />
        </DashboardErrorBoundary>
      )}
    </>
  );
}

export default App;
