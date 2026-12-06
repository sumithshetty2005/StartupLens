import { Component, type ErrorInfo, type ReactNode } from 'react';

interface DashboardErrorBoundaryProps {
    children: ReactNode;
    onBack: () => void;
}

interface DashboardErrorBoundaryState {
    error: Error | null;
}

export default class DashboardErrorBoundary extends Component<
    DashboardErrorBoundaryProps,
    DashboardErrorBoundaryState
> {
    state: DashboardErrorBoundaryState = { error: null };

    static getDerivedStateFromError(error: Error): DashboardErrorBoundaryState {
        return { error };
    }

    componentDidCatch(error: Error, info: ErrorInfo): void {
        console.error('Dashboard render failed.', error, info.componentStack);
    }

    private handleResetAndBack = (): void => {
        this.setState({ error: null });
        this.props.onBack();
    };

    render(): ReactNode {
        if (!this.state.error) return this.props.children;

        return (
            <main className="min-h-screen bg-[#F9FAFB] px-6 py-16 flex items-center justify-center">
                <section
                    role="alert"
                    className="w-full max-w-xl bg-white border border-red-200 shadow-sm p-8 text-[#111827]"
                >
                    <p className="text-xs font-bold uppercase tracking-widest text-red-600">Dashboard could not render</p>
                    <h1 className="mt-3 text-2xl font-bold">We hit a display error.</h1>
                    <p className="mt-3 text-sm text-[#4B5563]">
                        The report could not be displayed. Reset to return to the start screen, then try again.
                    </p>
                    <pre className="mt-4 max-h-36 overflow-auto whitespace-pre-wrap break-words bg-[#F3F4F6] p-3 text-xs text-[#374151]">
                        {this.state.error.message || 'Unknown dashboard render error'}
                    </pre>
                    <button
                        type="button"
                        onClick={this.handleResetAndBack}
                        className="mt-6 bg-[#111827] px-5 py-3 text-sm font-semibold text-white hover:bg-[#374151]"
                    >
                        Reset
                    </button>
                </section>
            </main>
        );
    }
}
