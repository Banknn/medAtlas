import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import {
  isIncomplete,
  NO_DATE,
  type PartialDateInput,
  toPartialDate,
} from "@/components/forms/PartialDateField";
import { Message } from "@/components/Message";
import { ProgressBar } from "@/components/ProgressBar";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import type { UploadedVersion } from "./api";
import { DocumentDateField } from "./DocumentDateField";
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
  const [documentDate, setDocumentDate] = useState<PartialDateInput>(NO_DATE);
  const [dateError, setDateError] = useState<string>();
  // Whether a date was entered with an upload that stored nothing: it was not applied, and says so.
  const [dateNotApplied, setDateNotApplied] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    setResult(undefined);
    if (!file) {
      setFileError(t("upload.fileRequired"));
      return;
    }
    setFileError(undefined);
    if (isIncomplete(documentDate)) {
      setDateError(t("upload.documentDate.required"));
      return;
    }
    setDateError(undefined);
    setProgress(0);
    const entered = toPartialDate(documentDate);
    upload.mutate(
      { file, documentDate: entered, onProgress: setProgress },
      {
        onSuccess: (uploaded) => {
          setResult(uploaded);
          setDateNotApplied(!uploaded.created && entered !== undefined);
          setFile(null);
          setFileKey((key) => key + 1);
          setDocumentDate(NO_DATE);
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

      <DocumentDateField
        input={documentDate}
        onChange={(next) => {
          setDocumentDate(next);
          setDateError(undefined);
        }}
        error={dateError}
        disabled={upload.isPending}
      />

      {upload.isPending ? <ProgressBar label={t("upload.progress")} fraction={progress} /> : null}
      {upload.isError ? <Message tone="error">{errorMessage(upload.error)}</Message> : null}
      {result ? (
        <Message tone={result.created ? "success" : "info"}>
          {result.created
            ? t("upload.addVersion.added", { number: result.version.version_number })
            : t(
                dateNotApplied ? "upload.addVersion.dateNotApplied" : "upload.addVersion.unchanged",
                { number: result.version.version_number },
              )}
        </Message>
      ) : null}

      <Button type="submit" variant="primary" disabled={upload.isPending}>
        {upload.isPending ? t("upload.uploading") : t("upload.addVersion.submit")}
      </Button>
    </form>
  );
}
