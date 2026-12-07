import { useQuery } from "@tanstack/react-query";
import { apiMode, apiRequest } from "@/lib/api";
import type { ApiPath } from "@/lib/api";

export function useSkilloraResource<T>(
  resource: string,
  path: ApiPath | (string & {}),
  fallback: T,
  active = true,
) {
  return useQuery<T>({
    queryKey: ["skillora", resource],
    queryFn: () => apiRequest<T>(path),
    enabled: apiMode === "live" && active,
    initialData: apiMode === "mock" ? fallback : undefined,
    staleTime: 30_000,
    retry: 1,
    refetchOnReconnect: true,
  });
}
