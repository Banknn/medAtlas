import { useQuery } from "@tanstack/react-query";
import { getFactProvenance, getIntegrityReport } from "./api";

/** One fact's provenance. Its key starts with `facts`, so a new decision or extraction refreshes it. */
export function useFactProvenance(factId: string) {
  return useQuery({
    queryKey: ["facts", "provenance", factId],
    queryFn: ({ signal }) => getFactProvenance(factId, signal),
  });
}

/**
 * The data-health report. It scans every record, so it is not refetched on its own (not when the
 * window gains focus, and not when it is shown again): a person asks for a new run with a button.
 */
export function useIntegrityReport() {
  return useQuery({
    queryKey: ["integrity"],
    queryFn: ({ signal }) => getIntegrityReport(signal),
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
}
