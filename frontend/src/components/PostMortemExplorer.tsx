import { useState, type FormEvent } from 'react';
import { ArrowLeft, Search, AlertTriangle, BarChart3, LoaderCircle } from 'lucide-react';
import { getAuthHeaders } from '../lib/supabase';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

type ExplorerProps = {
    onSwitchToValidator: () => void;
    onBack: () => void;
};

const presets = [
    { label: 'All Sectors', query: 'Failed startup patterns across all sectors' },
    { label: 'High Cash Burn', query: 'Failed startups with high cash burn and capital intensity' },
    { label: 'SQL Sector Analytics', query: 'Which sectors have the most startup failures? Compare failure counts by sector.' },
    { label: 'Metaphorical Pitch', query: 'Uber for dog walking: failed startups with a similar marketplace model' },
];

const asRecord = (value: unknown): Record<string, any> =>
    value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, any> : {};
const asArray = (value: unknown): any[] => Array.isArray(value) ? value : [];
const asText = (value: unknown, fallback = 'N/A'): string =>
    typeof value === 'string' && value.trim() ? value : typeof value === 'number' ? String(value) : fallback;
const asNumber = (value: unknown): number => {
    const parsed = typeof value === 'number' ? value : Number.parseFloat(String(value ?? ''));
    return Number.isFinite(parsed) ? parsed : 0;
};

export default function PostMortemExplorer({ onSwitchToValidator, onBack }: ExplorerProps) {
    const [query, setQuery] = useState('');
    const [activePreset, setActivePreset] = useState('');
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const [result, setResult] = useState<Record<string, any> | null>(null);

    const submit = async (event?: FormEvent) => {
        event?.preventDefault();
        if (!query.trim() || loading) return;
        setLoading(true);
        setError('');
        try {
            const response = await fetch(`${API_BASE_URL}/api/failed-startups`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...await getAuthHeaders() },
                body: JSON.stringify({ query: query.trim() }),
            });
            const payload = asRecord(await response.json().catch(() => ({})));
            if (!response.ok) throw new Error(asText(payload.error, 'The post-mortem search failed.'));
            setResult(payload);
        } catch (cause) {
            setError(cause instanceof Error ? cause.message : 'Could not reach the CRAG service.');
            setResult(null);
        } finally {
            setLoading(false);
        }
    };

    const riskGraph = asRecord(result?.risk_graph);
    const clusters = asRecord(riskGraph?.clusters ?? result?.risk_clusters ?? {});
    const synthesis = asRecord(result?.synthesis);
    const contrarian = asRecord(synthesis?.contrarian_take ?? result?.contrarian_take ?? {});
    const startups = asArray(result?.startups ?? result?.top_failure_cases ?? []);
    const analytics = asRecord(result?.analytics_result ?? result?.sql_analytics ?? {});
    const analyticsSummary = analytics?.summary
        ?? result?.sql_analytics_summary
        ?? (result?.route === 'sql_analytics'
            || activePreset === 'SQL Sector Analytics'
            || /\b(count|average|median|distribution|compare|most common|which sectors)\b/i.test(query)
            ? result?.summary
            : undefined);

    return (
        <main className="min-h-screen bg-[#F9FAFB] text-[#111827] px-4 py-6 md:px-8 md:py-10">
            <div className="mx-auto max-w-6xl">
                <div className="mb-8 flex flex-wrap items-center justify-between gap-3 border-b border-black/10 pb-5">
                    <button onClick={onBack} className="inline-flex items-center gap-2 text-sm font-semibold text-[#4B5563] hover:text-black">
                        <ArrowLeft className="h-4 w-4" /> Back
                    </button>
                    <div className="flex flex-wrap gap-2" role="group" aria-label="Product mode">
                        <button onClick={onSwitchToValidator} className="border border-black/15 bg-white px-4 py-2 text-xs font-bold hover:border-black">
                            Venture Validator (6-Agent Suite)
                        </button>
                        <button aria-pressed className="border border-[#111827] bg-[#111827] px-4 py-2 text-xs font-bold text-white">
                            Failed Startup Explorer (CRAG)
                        </button>
                    </div>
                </div>

                <section className="mb-8">
                    <p className="font-mono text-xs font-bold uppercase tracking-[0.2em] text-[#4B5563]">Mode 2 · Standalone CRAG Explorer</p>
                    <h1 className="mt-3 text-3xl font-bold tracking-tight md:text-5xl">Explore startup post-mortems</h1>
                    <p className="mt-3 max-w-2xl text-sm leading-6 text-[#4B5563]">Search historical failure cases and patterns directly. This view calls the CRAG endpoint only.</p>
                </section>

                <form onSubmit={submit} className="border border-black/15 bg-white p-4 shadow-sm md:p-6">
                    <label htmlFor="postmortem-query" className="mb-2 block text-xs font-bold uppercase tracking-wider text-[#4B5563]">Natural-language search</label>
                    <div className="flex flex-col gap-3 sm:flex-row">
                        <input
                            id="postmortem-query"
                            value={query}
                            onChange={(event) => { setQuery(event.target.value); setActivePreset(''); }}
                            placeholder="e.g. Why did food delivery startups fail in India?"
                            className="min-w-0 flex-1 border border-black/20 px-4 py-3 text-sm outline-none focus:border-black"
                        />
                        <button type="submit" disabled={loading || !query.trim()} className="inline-flex items-center justify-center gap-2 bg-[#111827] px-5 py-3 text-sm font-bold text-white disabled:opacity-50">
                            {loading ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                            {loading ? 'Searching…' : 'Search post-mortems'}
                        </button>
                    </div>
                    <div className="mt-4 flex flex-wrap gap-2">
                        {presets.map((preset) => (
                            <button
                                key={preset.label}
                                type="button"
                                onClick={() => { setQuery(preset.query); setActivePreset(preset.label); }}
                                aria-pressed={activePreset === preset.label}
                                className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors ${activePreset === preset.label ? 'border-[#111827] bg-[#111827] text-white' : 'border-black/15 bg-[#F9FAFB] text-[#374151] hover:border-black'}`}
                            >
                                {preset.label}
                            </button>
                        ))}
                    </div>
                </form>

                {error && <div role="alert" className="mt-6 flex items-start gap-3 border border-red-200 bg-red-50 p-4 text-sm text-red-800"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />{error}</div>}

                {result && (
                    <div className="mt-8 space-y-6">
                        <section className="border border-black/10 bg-white p-5 md:p-7">
                            <div className="flex items-center gap-2"><BarChart3 className="h-5 w-5" /><h2 className="text-lg font-bold">CRAG summary</h2></div>
                            <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-[#374151]">{asText(result?.summary, 'No summary was returned.')}</p>
                            <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">Evidence confidence: {asText(result?.confidence_level, 'N/A')}</p>
                        </section>

                        {analyticsSummary && (
                            <section className="border border-indigo-200 bg-indigo-50 p-5 md:p-7">
                                <p className="text-xs font-bold uppercase tracking-wider text-indigo-800">SQL analytics</p>
                                <p className="mt-2 text-sm leading-6 text-indigo-950">{asText(analyticsSummary)}</p>
                            </section>
                        )}

                        <section>
                            <h2 className="mb-4 text-xl font-bold">Matched failed startups</h2>
                            {startups.length === 0 ? <p className="border border-dashed border-black/20 bg-white p-6 text-sm text-[#6B7280]">No matching cases were returned for this query.</p> : (
                                <div className="grid gap-4 md:grid-cols-2">
                                    {startups.map((raw, index) => {
                                        const startup = asRecord(raw);
                                        return <article key={`${asText(startup?.name, 'case')}-${index}`} className="border border-black/10 bg-white p-5 shadow-sm">
                                            <div className="flex items-start justify-between gap-3">
                                                <div><h3 className="text-lg font-bold">{asText(startup?.name)}</h3><p className="mt-1 text-xs font-semibold uppercase tracking-wide text-[#6B7280]">{asText(startup?.sector)}</p></div>
                                                <span className="shrink-0 bg-[#F3F4F6] px-2 py-1 text-xs font-bold">Similarity {startup?.similarity_percentage ?? 'N/A'}{startup?.similarity_percentage != null ? '%' : ''}</span>
                                            </div>
                                            <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
                                                <div><dt className="text-[#6B7280]">Years of operation</dt><dd className="mt-1 font-semibold">{asText(startup?.years_of_operation)}</dd></div>
                                                <div><dt className="text-[#6B7280]">Cash burned</dt><dd className="mt-1 font-semibold">{asText(startup?.cash_burned)}</dd></div>
                                            </dl>
                                            <div className="mt-4 space-y-3 border-t border-black/10 pt-4 text-sm leading-6">
                                                <p><span className="font-bold">Failure analysis:</span> {asText(startup?.failure_analysis)}</p>
                                                <p><span className="font-bold">Learning:</span> {asText(startup?.learnings)}</p>
                                            </div>
                                        </article>;
                                    })}
                                </div>
                            )}
                        </section>

                        <section className="grid gap-5 lg:grid-cols-2">
                            <div className="border border-black/10 bg-white p-5">
                                <h2 className="text-lg font-bold">Taxonomic risk distribution</h2>
                                {Object.keys(clusters ?? {}).length === 0 ? <p className="mt-3 text-sm text-[#6B7280]">No risk clusters were returned.</p> : <div className="mt-4 space-y-3">
                                    {Object.entries(clusters ?? {}).map(([name, score]) => {
                                        const percentage = asNumber(score);
                                        return (
                                            <div key={name}>
                                                <div className="mb-1 flex justify-between text-xs"><span>{name}</span><span className="font-bold">{percentage}%</span></div>
                                                <div className="h-2 bg-black/10"><div className="h-2 bg-[#111827]" style={{ width: `${Math.max(0, Math.min(100, percentage))}%` }} /></div>
                                            </div>
                                        );
                                    })}
                                </div>}
                                <p className="mt-4 text-xs leading-5 text-[#6B7280]">{asText(riskGraph?.summary, 'Risk distribution is unavailable.')}</p>
                            </div>
                            <div className="border border-black/10 bg-white p-5">
                                <h2 className="text-lg font-bold">Contrarian take</h2>
                                <div className="mt-4 space-y-4 text-sm leading-6">
                                    <p><span className="font-bold">Consensus:</span> {asText(contrarian?.consensus)}</p>
                                    <p><span className="font-bold">Reality:</span> {asText(contrarian?.reality)}</p>
                                </div>
                            </div>
                        </section>
                    </div>
                )}
            </div>
        </main>
    );
}
