import React, { Component, ErrorInfo, ReactNode } from 'react';

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  errorMessage: string;
}

export class ClinicalErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    errorMessage: '',
  };

  public static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      errorMessage: error?.message || 'Unexpected rendering error occurred.',
    };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('[ClinicalLens UI Error]', error, errorInfo);
  }

  private handleReload = () => {
    window.location.reload();
  };

  private handleResetAuth = () => {
    try {
      localStorage.removeItem('clinical_lens_jwt');
    } catch {
      // ignore storage errors
    }
    window.location.href = '/login';
  };

  public render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#F6F6F7] flex items-center justify-center p-6">
          <div className="max-w-md w-full bg-white border border-[#E6E6E9] rounded-[14px] p-6 shadow-md space-y-4">
            <div className="space-y-1">
              <span className="text-[11px] font-mono uppercase tracking-wider text-[#C8102E] font-bold">
                ClinicalLens Recovery
              </span>
              <h2 className="text-lg font-bold text-[#25272D]">
                Interface encountered an unexpected error
              </h2>
              <p className="text-xs text-[#6B7280] leading-relaxed">
                {this.state.errorMessage}
              </p>
            </div>
            <div className="flex flex-wrap gap-2 pt-2">
              <button
                type="button"
                onClick={this.handleReload}
                className="px-4 py-2 rounded-[8px] bg-[#C8102E] text-white text-xs font-semibold hover:bg-[#A90D26]"
              >
                Reload Page
              </button>
              <button
                type="button"
                onClick={this.handleResetAuth}
                className="px-4 py-2 rounded-[8px] bg-[#F6F6F7] text-[#25272D] border border-[#E6E6E9] text-xs font-semibold hover:bg-white"
              >
                Reset Session &amp; Sign In
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
