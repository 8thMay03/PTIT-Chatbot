import { BookOpenText, ShieldCheck, Users } from "@phosphor-icons/react";
import { motion } from "motion/react";
import loginIllustration from "@/assets/login-illustration.svg";
import { CiteChip, useMotionPresets } from "@/components/common";

const DESKTOP_VALUES = [
  {
    icon: BookOpenText,
    title: "Có nguồn trích dẫn",
    desc: "Tên văn bản, Điều, Khoản",
  },
  {
    icon: Users,
    title: "Đúng khóa, ngành",
    desc: "Theo mã sinh viên của bạn",
  },
  {
    icon: ShieldCheck,
    title: "Văn bản còn hiệu lực",
    desc: "Bỏ qua bản đã bị thay thế",
  },
] as const;

/** W1 cột trái: giới thiệu, minh họa và 3 giá trị cốt lõi. */
export function LoginDesktopAside() {
  const presets = useMotionPresets();

  return (
    <aside className="hidden flex-1 flex-col justify-between border-r border-[var(--ui-border)] bg-[var(--secondary)] px-12 py-12 lg:flex xl:px-[72px]">
      <div className="flex items-center gap-2.5">
        <motion.span
          {...presets.pop}
          className="grid size-8 place-items-center rounded-[9px] bg-[var(--primary)] text-sm font-bold text-white shadow-[0_6px_16px_-6px_rgba(143,29,26,0.5)]"
        >
          P
        </motion.span>
        <span className="text-[15px] font-semibold leading-5 tracking-[-0.01em]">
          Trợ lý học vụ PTIT
        </span>
      </div>

      <div className="flex max-w-[520px] flex-col gap-8">
        <motion.div {...presets.riseSm} className="flex flex-col gap-3">
          <h1 className="text-[36px] font-semibold leading-[44px] tracking-[-0.025em]">
            Tra cứu quy định của Học viện trong vài giây
          </h1>
          <p className="text-[15px] leading-6 text-[var(--muted-foreground)]">
            Hỏi bằng tiếng Việt tự nhiên về quy chế đào tạo, học vụ, học phí, lịch thi và đời sống sinh viên.
            Câu trả lời luôn kèm nguồn văn bản để bạn đối chiếu.
          </p>
        </motion.div>

        <motion.figure
          {...presets.rise}
          className="relative m-0 h-[300px] overflow-hidden rounded-[16px] border border-[var(--input)] bg-[#efe9df]"
        >
          <img
            src={loginIllustration}
            alt="Minh họa: điện thoại hiển thị câu trả lời của trợ lý kèm thẻ văn bản gốc, phía sau là khuôn viên Học viện"
            className="block size-full object-cover"
          />
          <figcaption className="absolute bottom-4 left-4 flex items-center gap-2 rounded-full bg-white/90 py-1.5 pl-1.5 pr-3 shadow-[var(--v2-shadow-xs)]">
            <CiteChip id={1} active className="m-0 cursor-default" />
            <span className="text-xs font-medium text-[var(--foreground)]">
              Mỗi câu trả lời kèm Điều, Khoản của văn bản gốc
            </span>
          </figcaption>
        </motion.figure>

        <motion.div
          variants={presets.stagger(0.08)}
          initial="hidden"
          animate="show"
          className="grid grid-cols-3 gap-5"
        >
          {DESKTOP_VALUES.map(({ icon: Icon, title, desc }) => (
            <motion.div key={title} variants={presets.bentoItem} className="flex flex-col gap-2.5">
              <span className="grid size-9 place-items-center rounded-[10px] border border-[var(--ui-border)] bg-white text-[var(--muted-foreground)]">
                <Icon className="size-4" aria-hidden="true" />
              </span>
              <div>
                <div className="text-[13px] font-medium leading-[18px]">{title}</div>
                <div className="mt-0.5 text-xs leading-4 text-[var(--muted-foreground)]">{desc}</div>
              </div>
            </motion.div>
          ))}
        </motion.div>
      </div>

      <p className="text-xs text-[var(--subtle-foreground)]">
        Đồ án tốt nghiệp, Học viện Công nghệ Bưu chính Viễn thông
      </p>
    </aside>
  );
}
