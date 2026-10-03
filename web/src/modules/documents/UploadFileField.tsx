import { useTranslation } from "react-i18next";
import { Field } from "@/components/forms/Field";

interface UploadFileFieldProps {
  error?: string | undefined;
  disabled?: boolean;
  /** Change this to clear the chosen file (a file input cannot be cleared any other way). */
  resetKey: number;
  onChange: (file: File | null) => void;
}

/** The file picker shared by both upload forms. The type filter is a hint; the server decides. */
export function UploadFileField({ error, disabled, resetKey, onChange }: UploadFileFieldProps) {
  const { t } = useTranslation();
  return (
    <Field label={t("upload.file")} hint={t("upload.fileHint")} error={error}>
      {(control) => (
        <input
          {...control}
          key={resetKey}
          type="file"
          accept=".txt,.md,.markdown,text/plain,text/markdown"
          disabled={disabled}
          onChange={(event) => onChange(event.target.files?.[0] ?? null)}
        />
      )}
    </Field>
  );
}
