import { createClient } from '@supabase/supabase-js';

const configuredUrl = (import.meta.env.VITE_SUPABASE_URL as string | undefined)?.trim() ?? '';
const configuredKey = (
    (import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined)
    ?? (import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined)
    ?? ''
).trim();

const isPlaceholder = (value: string) =>
    !value || /(?:your[-_ ]?(?:project|supabase)|placeholder|example\.com|change[-_ ]?me)/i.test(value);

const validateSupabaseUrl = (value: string): string | null => {
    if (isPlaceholder(value)) return null;
    try {
        const parsed = new URL(value);
        if (!['https:', 'http:'].includes(parsed.protocol) || !parsed.hostname) return null;
        return parsed.toString().replace(/\/$/, '');
    } catch {
        return null;
    }
};

export const supabaseUrl = validateSupabaseUrl(configuredUrl);
export const isSupabaseConfigured = Boolean(supabaseUrl && !isPlaceholder(configuredKey));

const fallbackUrl = 'http://127.0.0.1:54321';
const fallbackKey = 'supabase-auth-disabled';

export function clearStaleSupabaseKeys(): void {
    if (typeof window === 'undefined') return;
    try {
        const staleKeys: string[] = [];
        for (let index = 0; index < window.localStorage.length; index += 1) {
            const key = window.localStorage.key(index);
            if (key?.startsWith('sb-')) staleKeys.push(key);
        }
        staleKeys.forEach((key) => window.localStorage.removeItem(key));
    } catch {
        // Storage can be unavailable in private browsing or restricted contexts.
    }
}

if (!isSupabaseConfigured) {
    clearStaleSupabaseKeys();
}

const isRefreshRequest = (input: RequestInfo | URL, init?: RequestInit): boolean => {
    try {
        const url = input instanceof Request ? input.url : String(input);
        const parsed = new URL(url);
        if (!parsed.pathname.endsWith('/auth/v1/token')) return false;
        if (parsed.searchParams.get('grant_type') === 'refresh_token') return true;

        const body = init?.body;
        if (typeof body === 'string') {
            return new URLSearchParams(body).get('grant_type') === 'refresh_token';
        }
        if (body instanceof URLSearchParams) {
            return body.get('grant_type') === 'refresh_token';
        }
        return false;
    } catch {
        return false;
    }
};

const guardedFetch: typeof fetch = async (input, init) => {
    const isRefresh = isRefreshRequest(input, init);
    try {
        const response = await fetch(input, init);
        if (isRefresh && !response.ok) {
            clearStaleSupabaseKeys();
            return new Response(JSON.stringify({ message: 'Supabase refresh failed; the stale session was cleared.' }), {
                status: 400,
                headers: { 'Content-Type': 'application/json' },
            });
        }
        return response;
    } catch (error) {
        if (!isRefresh) throw error;
        clearStaleSupabaseKeys();
        // Return a non-retryable auth response so the SDK drops the stale
        // refresh token instead of repeatedly retrying an unreachable host.
        return new Response(JSON.stringify({ message: 'Supabase is unreachable; the stale session was cleared.' }), {
            status: 400,
            headers: { 'Content-Type': 'application/json' },
        });
    }
};

export const supabase = createClient(
    isSupabaseConfigured ? supabaseUrl! : fallbackUrl,
    isSupabaseConfigured ? configuredKey : fallbackKey,
    {
        auth: {
            flowType: 'pkce',
            autoRefreshToken: false,
            persistSession: isSupabaseConfigured,
            detectSessionInUrl: isSupabaseConfigured,
        },
        global: { fetch: guardedFetch },
    },
);

/** Return API authorization headers for a signed-in session; guests get none. */
export async function getAuthHeaders(): Promise<Record<string, string>> {
    const { data: { session } } = await supabase.auth.getSession();
    return session?.access_token
        ? { Authorization: `Bearer ${session.access_token}` }
        : {};
}

let authReadiness: Promise<boolean> | null = null;

/** Probe Supabase once before enabling periodic token refresh. */
export function ensureSupabaseAuthReady(): Promise<boolean> {
    if (!isSupabaseConfigured || !supabaseUrl) return Promise.resolve(false);
    if (authReadiness) return authReadiness;

    authReadiness = (async () => {
        const controller = new AbortController();
        const timeout = window.setTimeout(() => controller.abort(), 1800);
        try {
            const response = await fetch(`${supabaseUrl}/auth/v1/health`, {
                method: 'GET',
                headers: { apikey: configuredKey },
                cache: 'no-store',
                signal: controller.signal,
            });
            if (!response.ok) {
                clearStaleSupabaseKeys();
                return false;
            }
            await supabase.auth.startAutoRefresh();
            return true;
        } catch {
            clearStaleSupabaseKeys();
            return false;
        } finally {
            window.clearTimeout(timeout);
        }
    })();

    return authReadiness;
}
