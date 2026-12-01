import { useEffect, useState } from "react";
import { documents as documentsApi } from "@/api/admin";
import type { ParserOption } from "@/api/types";

/** Bộ trích xuất đọc được tệp đã chọn; rỗng khi chưa chọn tệp hoặc tệp sai định dạng. */
export function useParserOptions(file: File | null, accepted: boolean): ParserOption[] {
  const [options, setOptions] = useState<ParserOption[]>([]);
  const fileName = file && accepted ? file.name : "";

  useEffect(() => {
    if (!fileName) {
      setOptions([]);
      return undefined;
    }
    const controller = new AbortController();
    documentsApi
      .parsers(fileName, controller.signal)
      .then((data) => setOptions(data.parsers))
      // Không lấy được danh sách thì dùng bộ mặc định của backend, không chặn tải lên.
      .catch(() => !controller.signal.aborted && setOptions([]));
    return () => controller.abort();
  }, [fileName]);

  return options;
}
