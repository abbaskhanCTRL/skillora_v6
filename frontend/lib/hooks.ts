import { useQuery } from "@tanstack/react-query";
import { apiMode, apiPathRequest } from "@/lib/api";
import type { ApiPath } from "@/lib/api";

export function useSkilloraResource<T>(
  resource: string,
  path: ApiPath,
  fallback: T,
  active = true,
) {
  return useQuery<T>({
    queryKey: ["skillora", resource],
    queryFn: () => apiPathRequest<typeof path, T>(path),
    enabled: apiMode === "live" && active,
    initialData: apiMode === "mock" ? fallback : undefined,
    staleTime: 30_000,
    retry: 1,
    refetchOnReconnect: true,
  });
}
