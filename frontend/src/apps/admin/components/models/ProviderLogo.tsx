import { Server } from "lucide-react";
import { cn } from "@/lib/utils";
import azureLogo from "@/assets/providers/azure-color.svg";
import cohereLogo from "@/assets/providers/cohere-color.svg";
import geminiLogo from "@/assets/providers/gemini-color.svg";
import huggingfaceLogo from "@/assets/providers/huggingface-color.svg";
import jinaLogo from "@/assets/providers/jina.svg";
import openaiLogo from "@/assets/providers/openai.svg";
import voyageLogo from "@/assets/providers/voyage-color.svg";

// Logo giữ nguyên bản gốc (assets/providers/LICENSE.md). Sentence-Transformers, cross-encoder
// và TEI đều của Hugging Face. Tương thích OpenAI và Rerank API có thể là bất kỳ máy chủ nào,
// nên dùng icon máy chủ chung thay vì logo một hãng.
const LOGOS: Record<string, string> = {
  openai: openaiLogo,
  gemini: geminiLogo,
  azure: azureLogo,
  cohere: cohereLogo,
  jina: jinaLogo,
  voyage: voyageLogo,
  "sentence-transformers": huggingfaceLogo,
  "cross-encoder": huggingfaceLogo,
  tei: huggingfaceLogo,
};

// Chưa có nguồn logo: hiện chữ cái đầu.
const MONOGRAMS: Record<string, string> = { pinecone: "P", qwen: "Q" };

/** Ô logo nhà cung cấp, chỉ để trang trí: tên nhà cung cấp luôn có chữ đi kèm. */
export function ProviderLogo({ provider, size = 28, className }: { provider: string; size?: number; className?: string }) {
  const logo = LOGOS[provider];
  const icon = Math.round(size * 0.6);
  return (
    <span
      aria-hidden="true"
      data-provider-logo={provider}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-md border border-[var(--ui-border)] bg-white text-[var(--muted-foreground)]",
        className
      )}
      style={{ width: size, height: size }}
    >
      {logo ? (
        <img src={logo} alt="" width={icon} height={icon} draggable={false} />
      ) : MONOGRAMS[provider] ? (
        <span className="text-xs font-semibold text-[var(--foreground)]">{MONOGRAMS[provider]}</span>
      ) : (
        <Server style={{ width: icon, height: icon }} />
      )}
    </span>
  );
}
