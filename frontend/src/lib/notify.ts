import { toast, type ExternalToast } from "sonner";

const SUCCESS_DURATION_MS = 4000;

export type NotifyPromiseMessages<T> = {
  loading: string;
  success: string | ((data: T) => string);
  error: string | ((error: unknown) => string);
};

export const notify = {
  success(message: string, description?: string, options?: ExternalToast) {
    return toast.success(message, {
      description,
      duration: SUCCESS_DURATION_MS,
      ...options,
    });
  },
  error(message: string, description?: string, options?: ExternalToast) {
    // Thông báo lỗi giữ nguyên cho tới khi người dùng tự đóng.
    return toast.error(message, {
      description,
      duration: Infinity,
      ...options,
    });
  },
  info(message: string, description?: string, options?: ExternalToast) {
    return toast.info(message, {
      description,
      duration: SUCCESS_DURATION_MS,
      ...options,
    });
  },
  loading(message: string, description?: string, options?: ExternalToast) {
    return toast.loading(message, {
      description,
      ...options,
    });
  },
  dismiss(id?: string | number) {
    return toast.dismiss(id);
  },
  promise<T>(promise: Promise<T> | (() => Promise<T>), messages: NotifyPromiseMessages<T>) {
    return toast.promise(promise, {
      loading: messages.loading,
      success: (data) => ({
        message: typeof messages.success === "function" ? messages.success(data) : messages.success,
        duration: SUCCESS_DURATION_MS,
      }),
      error: (err) => ({
        message: typeof messages.error === "function" ? messages.error(err) : messages.error,
        duration: Infinity,
      }),
    });
  },
};
