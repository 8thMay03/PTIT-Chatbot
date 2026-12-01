// Màu của ứng dụng vỏ, cùng giá trị bảng Calm (documents/chuong-2/ui/calm-tokens.css).
export const colors = {
  bg: "#F6F5F2",
  surface: "#FFFFFF",
  shellBg: "#F1EFEA",
  placeholder: "#E6E3DD",
  border: "#ECEAE5",
  text: "#1C1B1A",
  textMuted: "#5F5B55",
  brand: "#8F1D1A",
  brandSoft: "#F6E7E6",
};

// Địa chỉ khung chat và máy chủ giả lập app trường; đổi qua biến EXPO_PUBLIC_* khi chạy trên điện thoại thật.
export const CHAT_URL = process.env.EXPO_PUBLIC_CHAT_URL ?? "http://localhost:5173";
export const SCHOOL_URL = process.env.EXPO_PUBLIC_SCHOOL_URL ?? "http://localhost:8787";
