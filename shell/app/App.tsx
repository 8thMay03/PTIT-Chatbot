// Ứng dụng vỏ mô phỏng app di động của trường (mục 2.1.1): S1a trang chủ, S1b/S1c khung chat trong WebView.
import { useEffect, useRef, useState, type ComponentType, type Ref } from "react";
import { Pressable, SafeAreaView, StyleSheet, Text, View } from "react-native";
import { StatusBar } from "expo-status-bar";
import { WebView, type WebViewMessageEvent, type WebViewProps } from "react-native-webview";
import { CHAT_URL, SCHOOL_URL, colors } from "./theme";

// Kiểu lớp của WebView 14 chưa khớp @types/react 19: dùng đúng props đã khai báo.
const ChatWebView = WebView as unknown as ComponentType<WebViewProps & { ref?: Ref<WebView> }>;

interface Identity {
  student_code: string;
  full_name: string;
  timestamp: number;
  nonce: string;
  signature: string;
}

// App trường ký danh tính sinh viên đang đăng nhập; khung chat gửi lên /api/auth/shell.
async function fetchIdentity(): Promise<Identity> {
  const response = await fetch(`${SCHOOL_URL}/identity`, { method: "POST" });
  if (!response.ok) throw new Error(`school server ${response.status}`);
  return (await response.json()) as Identity;
}

function firstName(fullName: string): string {
  return fullName.trim().split(/\s+/).pop() ?? "";
}

function Home({ name, onOpenChat }: { name: string; onOpenChat: () => void }) {
  return (
    <View style={styles.home}>
      <View style={styles.homeHeader}>
        <Text style={styles.muted}>Ứng dụng vỏ (mô phỏng app của trường)</Text>
        <Text style={styles.hello}>Xin chào{name ? `, ${name}` : ""}</Text>
      </View>
      <Pressable style={styles.entry} onPress={onOpenChat} accessibilityRole="button" accessibilityLabel="Trợ lý hỏi đáp">
        <View style={styles.entryIcon}>
          <Text style={styles.entryIconText}>?</Text>
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.entryTitle}>Trợ lý hỏi đáp</Text>
          <Text style={styles.muted}>Mở khung chat trong WebView</Text>
        </View>
        <Text style={styles.chevron}>›</Text>
      </Pressable>
      <View style={styles.grid}>
        {Array.from({ length: 6 }, (_, i) => (
          <View key={i} style={styles.placeholder} />
        ))}
      </View>
      <Text style={styles.footnote}>
        Các ô xám là chức năng khác của app trường, ngoài phạm vi đồ án. App vỏ chỉ nhúng khung chat và truyền danh tính sinh viên sang (mục 2.1.1).
      </Text>
    </View>
  );
}

function ChatScreen({ onBack }: { onBack: () => void }) {
  const webview = useRef<WebView>(null);

  const onMessage = (event: WebViewMessageEvent) => {
    let data: { type?: string } = {};
    try {
      data = JSON.parse(event.nativeEvent.data);
    } catch {
      return;
    }
    if (data.type !== "ptit-chat-ready") return;
    fetchIdentity()
      .then((identity) => {
        const message = JSON.stringify({ type: "ptit-shell-identity", identity });
        webview.current?.injectJavaScript(`window.dispatchEvent(new MessageEvent("message", { data: ${message} })); true;`);
      })
      .catch(() => undefined);
  };

  return (
    <View style={{ flex: 1 }}>
      <View style={styles.navBar}>
        <Pressable onPress={onBack} style={styles.back} accessibilityRole="button" accessibilityLabel="Về trang chủ app">
          <Text style={styles.backText}>‹ Trang chủ</Text>
        </Pressable>
        <Text style={styles.navTitle} pointerEvents="none">
          Trợ lý hỏi đáp
        </Text>
      </View>
      <ChatWebView ref={webview} source={{ uri: `${CHAT_URL}/chat?embed=1` }} onMessage={onMessage} sharedCookiesEnabled style={{ flex: 1 }} />
    </View>
  );
}

export default function App() {
  const [screen, setScreen] = useState<"home" | "chat">("home");
  const [name, setName] = useState("");

  useEffect(() => {
    fetchIdentity()
      .then((identity) => setName(firstName(identity.full_name)))
      .catch(() => undefined);
  }, []);

  return (
    <SafeAreaView style={[styles.root, screen === "home" ? { backgroundColor: colors.surface } : null]}>
      <StatusBar style="dark" />
      {screen === "home" ? <Home name={name} onOpenChat={() => setScreen("chat")} /> : <ChatScreen onBack={() => setScreen("home")} />}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  home: { flex: 1, backgroundColor: colors.shellBg, paddingHorizontal: 18, gap: 16 },
  homeHeader: { backgroundColor: colors.surface, marginHorizontal: -18, paddingHorizontal: 18, paddingTop: 6, paddingBottom: 16 },
  hello: { fontSize: 24, fontWeight: "700", color: colors.text },
  muted: { fontSize: 13, color: colors.textMuted },
  entry: {
    backgroundColor: colors.surface,
    borderRadius: 20,
    padding: 16,
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    borderWidth: 2,
    borderColor: colors.brand,
  },
  entryIcon: { width: 48, height: 48, borderRadius: 16, backgroundColor: colors.brandSoft, alignItems: "center", justifyContent: "center" },
  entryIconText: { color: colors.brand, fontSize: 22, fontWeight: "700" },
  entryTitle: { fontWeight: "600", fontSize: 16, color: colors.text },
  chevron: { fontSize: 24, color: colors.textMuted },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  placeholder: { width: "30%", flexGrow: 1, height: 92, backgroundColor: colors.placeholder, borderRadius: 18 },
  footnote: { fontSize: 12, color: colors.textMuted, lineHeight: 18 },
  navBar: {
    height: 52,
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    justifyContent: "center",
  },
  back: { position: "absolute", left: 8, zIndex: 1, minHeight: 44, justifyContent: "center", paddingHorizontal: 8 },
  backText: { color: colors.brand, fontSize: 16 },
  navTitle: { textAlign: "center", fontWeight: "600", fontSize: 17, color: colors.text },
});
