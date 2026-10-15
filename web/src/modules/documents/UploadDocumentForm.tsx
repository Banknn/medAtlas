import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import {
  isIncomplete,
  NO_DATE,
  type PartialDateInput,
  toPartialDate,
} from "@/components/forms/PartialDateField";
import { Message } from "@/components/Message";
import { ProgressBar } from "@/components/ProgressBar";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { DOCUMENT_TYPES, type Document, type DocumentType } from "./api";
import { DocumentDateField } from "./DocumentDateField";
import { useSubjectOptions, useUploadDocument } from "./hooks";
import { UploadFileField } from "./UploadFileField";
import styles from "./UploadForm.module.css";

interface UploadDocumentFormProps {
  /** When given, every upload is assigned to this subject and no picker is shown. */
  subjectId?: string;
}

/** Upload a new document: the file, its type, a description, and (optionally) its subject. */
export function UploadDocumentForm({ subjectId }: UploadDocumentFormProps) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const upload = useUploadDocument();
  const subjects = useSubjectOptions({ enabled: subjectId === undefined });

  const [file, setFile] = useState<File | null>(null);
  const [fileKey, setFileKey] = useState(0);
  const [documentType, setDocumentType] = useState<DocumentType>("other");
  const [description, setDescription] = useState("");
  const [chosenSubject, setChosenSubject] = useState("");
  const [documentDate, setDocumentDate] = useState<PartialDateInput>(NO_DATE);
  const [dateError, setDateError] = useState<string>();
  const [fileError, setFileError] = useState<string>();
  const [progress, setProgress] = useState(0);
  const [uploaded, setUploaded] = useState<Document>();

  function submit(event: FormEvent) {
    event.preventDefault();
    setUploaded(undefined);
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
    upload.mutate(
      {
        file,
        documentType,
        sourceDescription: description.trim() || undefined,
        subjectId: subjectId ?? (chosenSubject || undefined),
        documentDate: toPartialDate(documentDate),
        onProgress: setProgress,
      },
      {
        onSuccess: (document) => {
          setUploaded(document);
          setFile(null);
          setFileKey((key) => key + 1);
          setDescription("");
          // A date belongs to one document: it is never carried over to the next upload.
          setDocumentDate(NO_DATE);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} noValidate className={styles.form} aria-labelledby="upload-heading">
      <h2 id="upload-heading" className="visually-hidden">
        {t("upload.heading")}
      </h2>
      <Message tone="info" announce={false}>
        {t("upload.syntheticReminder")}
      </Message>

      <UploadFileField
        error={fileError}
        disabled={upload.isPending}
        resetKey={fileKey}
        onChange={(chosen) => {
          setFile(chosen);
          setFileError(undefined);
        }}
      />

      <Field label={t("upload.type")}>
        {(control) => (
          <select
            {...control}
            value={documentType}
            onChange={(event) => setDocumentType(event.target.value as DocumentType)}
          >
            {DOCUMENT_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`documents.type.${type}`)}
              </option>
            ))}
          </select>
        )}
      </Field>

      <Field label={t("upload.description")}>
        {(control) => (
          <input
            {...control}
            value={description}
            maxLength={500}
            autoComplete="off"
            onChange={(event) => setDescription(event.target.value)}
          />
        )}
      </Field>

      {subjectId === undefined ? (
        <Field label={t("upload.subject")}>
          {(control) => (
            <select
              {...control}
              value={chosenSubject}
              disabled={!subjects.data}
              onChange={(event) => setChosenSubject(event.target.value)}
            >
              <option value="">{t("upload.subjectNone")}</option>
              {subjects.data?.subjects.map((subject) => (
                <option key={subject.id} value={subject.id}>
                  {subject.display_label}
                </option>
              ))}
            </select>
          )}
        </Field>
      ) : null}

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
      {uploaded ? (
        <Message tone="success">
          {t("upload.done", { name: uploaded.latest_version.original_filename })}{" "}
          <Link to={`/documents/${uploaded.id}`}>{t("upload.open")}</Link>
        </Message>
      ) : null}

      <Button type="submit" variant="primary" disabled={upload.isPending}>
        {upload.isPending ? t("upload.uploading") : t("upload.submit")}
      </Button>
    </form>
  );
}
