/**
 * useIssuedCalls — every buy card the weekly scan has published, and what became of it.
 * Backing endpoint: GET /api/signals/issued-calls (results/issued_calls.json, written each Saturday).
 */
import { useQuery } from '@tanstack/react-query';
import { fetchIssuedCalls } from '@/services/api';

export const ISSUED_CALLS_KEY = ['issued-calls'];

export function useIssuedCalls(options = {}) {
  return useQuery({
    queryKey: ISSUED_CALLS_KEY,
    queryFn: fetchIssuedCalls,
    staleTime: 15 * 60 * 1000,
    gcTime: 30 * 60 * 1000,
    refetchOnWindowFocus: true,
    ...options,
  });
}

export default useIssuedCalls;
