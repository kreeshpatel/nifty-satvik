/**
 * useBook10l — the ₹10L paper book's record and the 60/40 benchmark beside it.
 * Backing endpoint: GET /api/research/book-10l (owner-only; { visible:false } for members until made public).
 */
import { useQuery } from '@tanstack/react-query';
import { fetchBook10l } from '@/services/api';

export const BOOK_10L_KEY = ['research', 'book-10l'];

export function useBook10l(options = {}) {
  return useQuery({ queryKey: BOOK_10L_KEY, queryFn: fetchBook10l, staleTime: 15 * 60 * 1000, gcTime: 30 * 60 * 1000, ...options });
}

export default useBook10l;
