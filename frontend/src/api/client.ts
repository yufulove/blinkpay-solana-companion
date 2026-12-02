import type {
  ActionGetResponse,
  ActionPostResponse,
  HealthResponse,
  QuickPickItem,
  SplitBillRequest,
  SplitBillResponse,
  TokenSafetyCheckResponse,
  TrendingTokenItem,
} from '../types/api';

async function parseJsonOrThrow<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string };
      if (errBody?.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Non-JSON error body
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const resp = await fetch('/api/health');
  return parseJsonOrThrow<HealthResponse>(resp);
}

export async function fetchQuickPicks(): Promise<QuickPickItem[]> {
  const resp = await fetch('/api/consumer/quick-picks');
  const data = await parseJsonOrThrow<{ items: QuickPickItem[] }>(resp);
  return data.items;
}

export async function fetchTrendingTokens(limit = 6): Promise<TrendingTokenItem[]> {
  const resp = await fetch(`/api/consumer/trending?limit=${limit}`);
  return parseJsonOrThrow<TrendingTokenItem[]>(resp);
}

export async function fetchTokenSafetyCheck(query: string): Promise<TokenSafetyCheckResponse> {
  const resp = await fetch(`/api/consumer/token-check?query=${encodeURIComponent(query)}`);
  return parseJsonOrThrow<TokenSafetyCheckResponse>(resp);
}

export async function postSplitBill(payload: SplitBillRequest): Promise<SplitBillResponse> {
  const resp = await fetch('/api/consumer/split-bill', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<SplitBillResponse>(resp);
}

export interface BlinkFetchResult {
  action: ActionGetResponse;
  headers: Record<string, string>;
}

export async function fetchSolanaActionGet(endpointPath: string): Promise<BlinkFetchResult> {
  const resp = await fetch(endpointPath, {
    headers: { Accept: 'application/json' },
  });
  const action = await parseJsonOrThrow<ActionGetResponse>(resp);
  const headers: Record<string, string> = {};
  for (const key of ['x-action-version', 'x-blockchain-ids', 'access-control-allow-origin']) {
    const val = resp.headers.get(key);
    if (val) headers[key] = val;
  }
  return { action, headers };
}

export async function postSolanaActionTx(
  endpointHref: string,
  account: string
): Promise<ActionPostResponse> {
  const resp = await fetch(endpointHref, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ account }),
  });
  return parseJsonOrThrow<ActionPostResponse>(resp);
}
