import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Message } from "@/components/Message";
import { ProgressBar } from "@/components/ProgressBar";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import type { UploadedVersion } from "./api";
import { useUploadVersion } from "./hooks";
import { UploadFileField } from "./UploadFileField";
import styles from "./UploadForm.module.css";

/** Add new bytes to a document. Uploading bytes it already has changes nothing, and says so. */
export function AddVersionForm({ documentId }: { documentId: string }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const upload = useUploadVersion(documentId);

  const [file, setFile] = useState<File | null>(null);
  const [fileKey, setFileKey] = useState(0);
  const [fileError, setFileError] = useState<string>();
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<UploadedVersion>();

  function submit(event: FormEvent) {
    event.preventDefault();
    setResult(undefined);
    if (!file) {
      setFileError(t("upload.fileRequired"));
      return;
    }
    setFileError(undefined);
    setProgress(0);
    upload.mutate(
      { file, onProgress: setProgress },
      {
        onSuccess: (uploaded) => {
          setResult(uploaded);
          setFile(null);
          setFileKey((key) => key + 1);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} noValidate className={styles.form} aria-labelledby="add-version">
      <h3 id="add-version" className="visually-hidden">
        {t("upload.addVersion.heading")}
      </h3>
      <p className={styles.help}>{t("upload.addVersion.help")}</p>

      <UploadFileField
        error={fileError}
        disabled={upload.isPending}
        resetKey={fileKey}
        onChange={(chosen) => {
          setFile(chosen);
          setFileError(undefined);
        }}
      />

      {upload.isPending ? <ProgressBar label={t("upload.progress")} fraction={progress} /> : null}
      {upload.isError ? <Message tone="error">{errorMessage(upload.error)}</Message> : null}
      {result ? (
        <Message tone={result.created ? "success" : "info"}>
          {result.created
            ? t("upload.addVersion.added", { number: result.version.version_number })
            : t("upload.addVersion.unchanged", { number: result.version.version_number })}
        </Message>
      ) : null}

      <Button type="submit" variant="primary" disabled={upload.isPending}>
        {upload.isPending ? t("upload.uploading") : t("upload.addVersion.submit")}
      </Button>
    </form>
  );
}
