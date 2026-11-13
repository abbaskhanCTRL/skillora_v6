import { create } from "zustand";

export type AppRole = "candidate" | "recruiter" | "admin";
export type SessionRole = AppRole | null;

export type ToastState = {
  id: number;
  message: string;
  status: number;
  expiresAt: number;
  retryAfter: number;
};
type Store = {
  toast: ToastState | null;
  role: SessionRole;
  showToast: (toast: Omit<ToastState, "id">) => void;
  dismissToast: (id?: number) => void;
  setRole: (role: SessionRole) => void;
};

export const useUiStore = create<Store>((set) => ({
  toast: null,
  role: null,
  showToast: (toast) => set({ toast: { ...toast, id: Date.now() } }),
  dismissToast: (id) =>
    set((state) =>
      state.toast && (id === undefined || state.toast.id === id)
        ? { toast: null }
        : state,
    ),
  setRole: (role) => set({ role }),
}));
