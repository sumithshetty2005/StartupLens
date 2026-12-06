import { useState, type FormEvent } from 'react';
import { Loader2, Lock, Unlock, X } from 'lucide-react';
import { supabase } from '../lib/supabase';

type RegisterPageProps = {
    onBack: () => void;
    onSignIn: () => void;
    onStartAsGuest: () => void;
};

export default function RegisterPage({ onBack, onSignIn, onStartAsGuest }: RegisterPageProps) {
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [confirmPassword, setConfirmPassword] = useState('');
    const [message, setMessage] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const register = async (event: FormEvent) => {
        event.preventDefault();
        setError('');
        setMessage('');
        if (password.length < 8) {
            setError('Use a password with at least 8 characters.');
            return;
        }
        if (password !== confirmPassword) {
            setError('The passwords do not match.');
            return;
        }

        setLoading(true);
        try {
            const { data, error: authError } = await supabase.auth.signUp({
                email: email.trim(),
                password,
                options: { emailRedirectTo: window.location.origin },
            });
            if (authError) throw authError;
            if (data.session) {
                setMessage('Your account is ready. Opening your dashboard…');
            } else {
                setMessage('Account created. Check your email for a confirmation link, then sign in.');
            }
        } catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not create your account.');
        } finally {
            setLoading(false);
        }
    };

    const signInWith = async (provider: 'google' | 'github') => {
        setError('');
        setLoading(true);
        try {
            const { error: authError } = await supabase.auth.signInWithOAuth({
                provider,
                options: { redirectTo: window.location.origin },
            });
            if (authError) throw authError;
        } catch (cause) {
            setError(cause instanceof Error ? cause.message : `Could not continue with ${provider}.`);
            setLoading(false);
        }
    };

    return (
        <main className="fixed inset-0 z-[100] flex items-center justify-center overflow-y-auto bg-black/60 p-4 backdrop-blur-sm animate-fade-in">
            <section className="relative flex w-full max-w-md flex-col rounded-none border border-[#C0C0C0] bg-white p-8 text-[#111827] shadow-2xl">
                <button aria-label="Back to StartupLens" onClick={onBack} className="absolute right-4 top-4 text-[#4B5563] transition-colors hover:text-[#111827]">
                    <X className="h-5 w-5" />
                </button>

                <div className="mb-6 text-center">
                    <span className="mb-3 inline-flex items-center justify-center border border-[#E5E7EB] bg-[#F3F4F6] p-2.5 text-[#111827]"><Lock className="h-5 w-5" /></span>
                    <h1 className="text-xl font-bold">Create your account</h1>
                    <p className="mt-1.5 text-xs leading-relaxed text-[#4B5563]">Save your reports and pick up your startup research any time.</p>
                </div>

                {error && <p role="alert" className="mb-4 border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
                {message && <p role="status" className="mb-4 border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{message}</p>}

                <button onClick={onStartAsGuest} className="mb-4 flex w-full flex-col items-center justify-center border border-[#E5E7EB] bg-[#F9FAFB] p-4 text-center transition-all hover:border-[#111827] hover:bg-neutral-50">
                    <span className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide"><Unlock className="h-3.5 w-3.5" /> Continue as Guest</span>
                    <span className="mt-1 font-mono text-[10px] text-[#4B5563]/60">Temporary session, no history saved</span>
                </button>

                <div className="relative mb-4 flex items-center py-2">
                    <div className="flex-grow border-t border-gray-200" />
                    <span className="mx-4 flex-shrink font-mono text-[10px] uppercase tracking-wider text-gray-400">or create an account</span>
                    <div className="flex-grow border-t border-gray-200" />
                </div>

                <div className="mb-4 grid grid-cols-2 gap-3">
                    <button type="button" disabled={loading} onClick={() => void signInWith('google')} className="border border-[#C0C0C0] px-3 py-2.5 text-xs font-bold text-[#111827] hover:border-[#111827] disabled:opacity-50">Continue with Google</button>
                    <button type="button" disabled={loading} onClick={() => void signInWith('github')} className="border border-[#C0C0C0] px-3 py-2.5 text-xs font-bold text-[#111827] hover:border-[#111827] disabled:opacity-50">Continue with GitHub</button>
                </div>

                <form onSubmit={register} className="space-y-3">
                    <label className="block font-mono text-[10px] font-bold uppercase tracking-wider text-[#4B5563]">
                        Email Address
                        <input autoComplete="email" required type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" className="mt-1 w-full rounded-none border border-[#C0C0C0] bg-white px-3 py-2 font-mono text-xs font-normal normal-case tracking-normal text-[#111827] outline-none focus:border-[#111827]" />
                    </label>
                    <label className="block font-mono text-[10px] font-bold uppercase tracking-wider text-[#4B5563]">
                        Password
                        <input autoComplete="new-password" required minLength={8} type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 8 characters" className="mt-1 w-full rounded-none border border-[#C0C0C0] bg-white px-3 py-2 font-mono text-xs font-normal normal-case tracking-normal text-[#111827] outline-none focus:border-[#111827]" />
                    </label>
                    <label className="block font-mono text-[10px] font-bold uppercase tracking-wider text-[#4B5563]">
                        Confirm password
                        <input autoComplete="new-password" required minLength={8} type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} placeholder="Enter your password again" className="mt-1 w-full rounded-none border border-[#C0C0C0] bg-white px-3 py-2 font-mono text-xs font-normal normal-case tracking-normal text-[#111827] outline-none focus:border-[#111827]" />
                    </label>
                    <button type="submit" disabled={loading} className="mt-4 flex w-full items-center justify-center gap-2 rounded-none border border-black bg-black px-4 py-2.5 font-mono text-xs font-bold uppercase tracking-wider text-white transition-colors hover:bg-neutral-950 disabled:opacity-60">
                        {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                        Create Account
                    </button>
                </form>

                <div className="mt-6 text-center">
                    <button onClick={onSignIn} className="font-mono text-[10px] tracking-wide text-[#4B5563] underline hover:text-[#111827]">Already have an account? Sign In</button>
                </div>
            </section>
        </main>
    );
}
